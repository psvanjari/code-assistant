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
from data.parser import parse_file
from data.neo4j_client import Neo4jClient


def ingest_folder(folder_path, client: Neo4jClient):
    """
    Ingest every .py file under `folder_path` into the graph.

    Returns
    -------
    dict
        {
            "files_processed": int,     # files successfully parsed + written
            "files_failed": int,        # files that raised during parsing/writing
            "definitions_written": int, # total Function+Class nodes touched
        }
    """
    folder = Path(folder_path)
    if not folder.is_dir():
        raise ValueError(f"Not a directory: {folder_path}")

    files_processed = 0
    files_failed = 0
    definitions_written = 0

    # rglob("*") walks the folder tree recursively; filter to .py
    for py_file in folder.rglob("*.py"):
        try:
            file_path_str = str(py_file)

            # 1. Create the File node first — DEFINED_IN edges will point at it
            client.create_file(file_path_str, language="python")

            # 2. Parse the file
            definitions = parse_file(py_file)

            # 3. For each definition: create its node, then link it to the File
            for d in definitions:
                if d["kind"] == "Class":
                    client.create_class(
                        name=d["name"],
                        file_path=d["file_path"],
                        start_line=d["start_line"],
                        end_line=d["end_line"],
                    )
                else:  # Function
                    client.create_function(
                        name=d["name"],
                        file_path=d["file_path"],
                        start_line=d["start_line"],
                        end_line=d["end_line"],
                        is_method=d["is_method"],
                        class_name=d["class_name"],
                    )

                client.link_defined_in(
                    kind=d["kind"],
                    name=d["name"],
                    file_path=d["file_path"],
                    start_line=d["start_line"],
                    file_node_path=file_path_str,
                )
                definitions_written += 1

            files_processed += 1
            print(f"  OK  {file_path_str}  ({len(definitions)} definitions)")

        except Exception as e:
            files_failed += 1
            print(f"  FAIL {py_file}: {type(e).__name__}: {e}")

    return {
        "files_processed": files_processed,
        "files_failed": files_failed,
        "definitions_written": definitions_written,
    }