"""
CLI for the ingestion pipeline.

Usage:
    python scripts/ingest.py <folder>

Example:
    python scripts/ingest.py samples/tiny_project
"""

import sys
from pathlib import Path

# Ensure the project root is on sys.path so `from services.ingestion_service ...` works
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.neo4j_client import Neo4jClient
from services.ingestion_service import ingest_folder


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/ingest.py <folder>")
        sys.exit(1)

    folder = sys.argv[1]
    print(f"Ingesting {folder} ...\n")

    client = Neo4jClient()
    try:
        client.verify_connection()
        client.delete_all()
        print("Cleared existing graph.\n")

        summary = ingest_folder(folder, client)
    finally:
        client.close()

    print()
    print("=" * 50)
    print(f"Files processed : {summary['files_processed']}")
    print(f"Files failed    : {summary['files_failed']}")
    print(f"Definitions     : {summary['definitions_written']}")
    print(f"CALLS edges     : {summary['calls_created']}")
    print(f"Calls unresolved: {summary['calls_unresolved']}")
    print(f"IMPORTS edges   : {summary['imports_created']}")
    print(f"Imports unresolved: {summary['imports_unresolved']}")
    if summary["imports_unresolved_samples"]:
        print(f"  Sample unresolved imports: {summary['imports_unresolved_samples']}")
    if summary["unresolved_samples"]:
        print(f"  Sample unresolved: {summary['unresolved_samples']}")
    print("=" * 50)


if __name__ == "__main__":
    main()