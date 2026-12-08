"""
Ingestion service — orchestrates the offline pipeline that turns a folder
of source files into a populated Neo4j graph.

Responsibilities (per ADR-001 §2 Decision 5):
  - Walk the target folder
  - Call data.parser.parse_file() for each source file
  - Call data.neo4j_client.* to persist nodes and DEFINED_IN edges
  - Log per-file failures and continue

This module contains NO Cypher and NO Tree-sitter calls — it only calls
the data layer. That is the point of the layered architecture.
"""

from pathlib import Path
from data.parser import parse_file, extract_imports
from data.neo4j_client import Neo4jClient


def ingest_folder(folder_path, client: Neo4jClient):
    """
    Ingest every .py file under `folder_path` into the graph.

    Pass 1 — create File, Class, Function nodes and DEFINED_IN edges.
    Pass 2 — resolve CALLS edges across all functions (requires all nodes
             to exist first, hence the two passes).

    Returns
    -------
    dict
        {
            "files_processed":    int,
            "files_failed":       int,
            "definitions_written": int,
            "calls_created":      int,     # CALLS edges successfully created
            "calls_unresolved":   int,     # calls that couldn't be resolved to a Function node
            "unresolved_samples": list,    # first few (caller, callee_name) pairs for diagnostics
        }
    """
    folder = Path(folder_path)
    if not folder.is_dir():
        raise ValueError(f"Not a directory: {folder_path}")

    files_processed = 0
    files_failed = 0
    definitions_written = 0
    all_functions = []  # keep every Function dict for pass-2 resolution

    # ---------- Pass 1: create nodes ----------
    for py_file in folder.rglob("*.py"):
        try:
            file_path_str = str(py_file)
            client.create_file(file_path_str, language="python")
            definitions = parse_file(py_file)

            for d in definitions:
                if d["kind"] == "Class":
                    client.create_class(
                        name=d["name"], file_path=d["file_path"],
                        start_line=d["start_line"], end_line=d["end_line"],
                    )
                else:  # Function
                    client.create_function(
                        name=d["name"], file_path=d["file_path"],
                        start_line=d["start_line"], end_line=d["end_line"],
                        is_method=d["is_method"], class_name=d["class_name"],
                    )
                    all_functions.append(d)  # remember for pass 2

                client.link_defined_in(
                    kind=d["kind"], name=d["name"], file_path=d["file_path"],
                    start_line=d["start_line"], file_node_path=file_path_str,
                )
                definitions_written += 1

            files_processed += 1
            print(f"  OK  {file_path_str}  ({len(definitions)} definitions)")

        except Exception as e:
            files_failed += 1
            print(f"  FAIL {py_file}: {type(e).__name__}: {e}")

    # ---------- Pass 2: resolve IMPORTS edges ----------
    # Build map: module_name (file stem) -> file_path
    module_map = {}
    for py_file in folder.rglob("*.py"):
        module_map[py_file.stem] = str(py_file)

    imports_created = 0
    imports_unresolved = 0
    imports_unresolved_samples = []

    for py_file in folder.rglob("*.py"):
        file_path_str = str(py_file)
        try:
            for imported_name in extract_imports(py_file):
                base_module = imported_name.split(".")[0]
                if base_module in module_map:
                    target_path = module_map[base_module]
                    if target_path != file_path_str:  # skip self-imports
                        client.create_imports_edge(file_path_str, target_path)
                        imports_created += 1
                else:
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

            client.create_calls_edge(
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
    }