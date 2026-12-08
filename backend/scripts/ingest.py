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
from data.chroma_client import ChromaClient
from data.gemini_client import GeminiClient


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/ingest.py <folder>")
        sys.exit(1)

    folder = sys.argv[1]
    print(f"Ingesting {folder} ...\n")

    neo4j = Neo4jClient()
    chroma = ChromaClient()
    gemini = GeminiClient()
    try:
        neo4j.verify_connection()
        neo4j.delete_all()
        chroma.reset()
        print("Cleared existing graph and vector store.\n")

        summary = ingest_folder(folder, neo4j, chroma, gemini)
    finally:
        neo4j.close()
    print()
    print("=" * 50)
    print(f"Files processed : {summary['files_processed']}")
    print(f"Files failed    : {summary['files_failed']}")
    print(f"Definitions     : {summary['definitions_written']}")
    print(f"CALLS edges     : {summary['calls_created']}")
    print(f"Calls unresolved: {summary['calls_unresolved']}")
    print(f"IMPORTS edges   : {summary['imports_created']}")
    print(f"Imports unresolved: {summary['imports_unresolved']}")
    print(f"Chroma entries  : {summary['chroma_entries']}")
    if summary["imports_unresolved_samples"]:
        print(f"  Sample unresolved imports: {summary['imports_unresolved_samples']}")
    if summary["unresolved_samples"]:
        print(f"  Sample unresolved: {summary['unresolved_samples']}")
    print("=" * 50)


if __name__ == "__main__":
    main()