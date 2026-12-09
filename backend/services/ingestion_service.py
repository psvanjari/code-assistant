"""
Ingestion service — orchestrates the offline pipeline that turns a folder
of source files into a populated Neo4j graph and a ChromaDB vector index.

Responsibilities (per ADR-001 §2 Decision 5):
  - Walk the target folder
  - Call data.parser.parse_file() / extract_imports() for each source file
  - Call data.neo4j_client.* to persist nodes and edges
  - Call data.chroma_client.* + data.gemini_client.* to persist embeddings
  - Log per-file failures and continue

This module contains NO Cypher and NO Tree-sitter calls — it only calls
the data layer. That is the point of the layered architecture.
"""

from pathlib import Path

from data.parser import parse_file, extract_imports
from data.neo4j_client import Neo4jClient
from data.chroma_client import ChromaClient
from data.gemini_client import GeminiClient


def build_description(d):
    """Build the natural-language description embedded for semantic search."""
    parts = [f"{d['kind']} `{d['name']}`"]
    if d.get("class_name"):
        parts.append(f"method of class `{d['class_name']}`")
    parts.append(f"in {d['file_path']} lines {d['start_line']}-{d['end_line']}")
    return ". ".join(parts) + "."

def _language_of(path):
    """Map file extension to language string, or None if unsupported."""
    ext = Path(path).suffix.lower()
    if ext == ".py":
        return "python"
    if ext == ".java":
        return "java"
    return None


def ingest_folder(folder_path, neo4j: Neo4jClient, chroma: ChromaClient, gemini: GeminiClient):
    """
    Ingest every .py file under `folder_path` into the graph and vector store.

    Pass 1 — create File / Class / Function nodes + DEFINED_IN edges,
             and accumulate Chroma entries for every Class and Function.
    Chroma — embed all accumulated descriptions in one batch and store them.
    Pass 2 — resolve IMPORTS edges (file → file).
    Pass 3 — resolve CALLS edges (function → function), requires all nodes
             to exist first, hence the ordering.

    Returns
    -------
    dict
        Summary statistics for the CLI to print.
    """
    folder = Path(folder_path)
    if not folder.is_dir():
        raise ValueError(f"Not a directory: {folder_path}")

    files_processed = 0
    files_failed = 0
    definitions_written = 0
    all_functions = []   # keep every Function dict for pass-3 resolution
    chroma_items = []    # keep every Class/Function entry for Chroma

    # ---------- Pass 1: create nodes + collect Chroma entries ----------
    for src_file in folder.rglob("*"):
        lang = _language_of(src_file)
        if lang is None:
            continue
        try:
            file_path_str = str(src_file)
            neo4j.create_file(file_path_str, language=lang)
            definitions = parse_file(src_file)

            for d in definitions:
                if d["kind"] == "Class":
                    neo4j.create_class(
                        name=d["name"], file_path=d["file_path"],
                        start_line=d["start_line"], end_line=d["end_line"],
                    )
                else:  # Function
                    neo4j.create_function(
                        name=d["name"], file_path=d["file_path"],
                        start_line=d["start_line"], end_line=d["end_line"],
                        is_method=d["is_method"], class_name=d["class_name"],
                    )
                    all_functions.append(d)  # remember for pass 3

                # Chroma entry — runs for BOTH Class and Function nodes
                chroma_items.append({
                    "id": f"{d['file_path']}:{d['name']}:{d['start_line']}",
                    "description": build_description(d),
                    "metadata": {
                        "name": d["name"],
                        "kind": d["kind"],
                        "file_path": d["file_path"],
                        "start_line": d["start_line"],
                        "end_line": d["end_line"],
                    },
                })

                neo4j.link_defined_in(
                    kind=d["kind"], name=d["name"], file_path=d["file_path"],
                    start_line=d["start_line"], file_node_path=file_path_str,
                )
                definitions_written += 1

            files_processed += 1
            print(f"  OK  {file_path_str}  ({len(definitions)} definitions)")

        except Exception as e:
            files_failed += 1
            print(f"  FAIL {py_file}: {type(e).__name__}: {e}")

    # ---------- Chroma population (after pass 1) ----------
    chroma_entries = 0
    if chroma_items:
        ids = [item["id"] for item in chroma_items]
        descriptions = [item["description"] for item in chroma_items]
        metadatas = [item["metadata"] for item in chroma_items]
    try:
        embeddings = gemini.embed_texts(descriptions)
        chroma.add_many(ids, descriptions, embeddings, metadatas)
        chroma_entries = len(ids)
        print(f"  Chroma: indexed {chroma_entries} entities")
    except Exception as e:
        # Chroma failure means vector and hybrid modes are non-functional.
        # Not a warning — a real failure that must surface.
        print(f"  ERROR: Chroma population failed: {type(e).__name__}: {e}")
        print("  WARNING: Vector search will return no results. Re-run ingestion after fixing the embedding error.")
    # ---------- Pass 2: resolve IMPORTS edges ----------
    # Build map: file stem -> path, for ALL supported files
    module_map = {}
    for src_file in folder.rglob("*"):
        if _language_of(src_file) is not None:
            module_map[src_file.stem] = str(src_file)

    imports_created = 0
    imports_unresolved = 0
    imports_unresolved_samples = []

    for src_file in folder.rglob("*"):
        if _language_of(src_file) is None:
            continue
        file_path_str = str(src_file)
        try:
            for imported_name in extract_imports(src_file):
                if src_file.suffix.lower() == ".py":
                    # Python: first segment (top-level package)
                    candidates = [imported_name.split(".")[0]]
                else:
                    # Java: last segment (class name, matches file stem by convention)
                    candidates = [imported_name.split(".")[-1]]

                resolved = False
                for cand in candidates:
                    if cand in module_map:
                        target_path = module_map[cand]
                        if target_path != file_path_str:
                            neo4j.create_imports_edge(file_path_str, target_path)
                            imports_created += 1
                            resolved = True
                            break
                if not resolved:
                    imports_unresolved += 1
                    if len(imports_unresolved_samples) < 10:
                        imports_unresolved_samples.append((file_path_str, imported_name))
        except Exception as e:
            print(f"  WARN imports in {file_path_str}: {type(e).__name__}: {e}")

    # ---------- Pass 3: resolve CALLS edges ----------
    # Build lookup: name -> [list of function dicts with that name]
    name_to_funcs = {}
    for fd in all_functions:
        name_to_funcs.setdefault(fd["name"], []).append(fd)

    calls_created = 0
    calls_unresolved = 0
    unresolved_samples = []

    for caller in all_functions:
        for callee_name in caller.get("calls", []):
            candidates = name_to_funcs.get(callee_name, [])

            # Resolution heuristic (ADR-001 §2 Decision 4)
            target = None
            if not candidates:
                # No Function with this name at all (builtin, class, external, library)
                target = None
            else:
                same_file = [c for c in candidates if c["file_path"] == caller["file_path"]]
                if same_file:
                    target = same_file[0]
                elif len(candidates) == 1:
                    target = candidates[0]
                else:
                    # Ambiguous — multiple matches, no same-file preference
                    target = None

            if target is None or target is caller:
                calls_unresolved += 1
                if len(unresolved_samples) < 10:
                    unresolved_samples.append((caller["name"], callee_name))
                continue

            neo4j.create_calls_edge(
                caller_name=caller["name"], caller_file=caller["file_path"], caller_start=caller["start_line"],
                callee_name=target["name"], callee_file=target["file_path"], callee_start=target["start_line"],
            )
            calls_created += 1

    return {
        "files_processed": files_processed,
        "files_failed": files_failed,
        "definitions_written": definitions_written,
        "calls_created": calls_created,
        "calls_unresolved": calls_unresolved,
        "unresolved_samples": unresolved_samples,
        "imports_created": imports_created,
        "imports_unresolved": imports_unresolved,
        "imports_unresolved_samples": imports_unresolved_samples,
        "chroma_entries": chroma_entries,
    }