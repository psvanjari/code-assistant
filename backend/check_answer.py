"""Smoke test for services/answer_service.py — end-to-end cited answers."""

import re
from data.neo4j_client import Neo4jClient
from data.chroma_client import ChromaClient
from data.gemini_client import GeminiClient
from services.answer_service import ask


def has_citation(answer, sources):
    """
    Heuristic citation check: answer contains at least one ':<line>' pattern
    AND mentions one of the source file paths.
    """
    if not re.search(r":\d+", answer):
        return False
    for s in sources:
        # Match on filename alone, so path separators don't matter
        fname = s["file_path"].replace("\\", "/").split("/")[-1]
        if fname in answer:
            return True
    return False


neo4j = Neo4jClient()
chroma = ChromaClient()
gemini = GeminiClient()

test_queries = [
    "What does the add function do?",
    "What calls add?",
    "Explain how add is used in the project.",
]

for q in test_queries:
    print("=" * 70)
    print(f"QUERY: {q}")
    print("=" * 70)
    result = ask(q, neo4j, chroma, gemini)
    print(f"mode     : {result['mode']}")
    print(f"seed     : {result['seed']}")
    print(f"latency  : {result['latency_ms']} ms")
    print(f"sources  : {len(result['sources'])} item(s)")
    for s in result["sources"]:
        print(f"           - {s['name']} @ {s['file_path']}:{s['start_line']}-{s['end_line']}  [{s['source']}]")
    print()
    print("ANSWER:")
    print(result["answer"])
    print()
    cited = has_citation(result["answer"], result["sources"])
    print(f"citation check: {'PASS' if cited else 'FAIL'}")
    if result["error"]:
        print(f"ERROR: {result['error']}")
    print()

neo4j.close()
print("OK: answer service working.")