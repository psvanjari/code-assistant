"""Smoke test for services/retrieval_service.py on samples/tiny_project."""

from data.neo4j_client import Neo4jClient
from data.chroma_client import ChromaClient
from data.gemini_client import GeminiClient
from services.retrieval_service import (
    vector_search, graph_search, hybrid_search, extract_seed_entity
)

neo4j = Neo4jClient()
chroma = ChromaClient()
gemini = GeminiClient()

print("=" * 60)
print("TEST 1: Seed extraction")
print("=" * 60)
for q in ["What calls add?", "Explain the compute function", "subtract numbers"]:
    seed = extract_seed_entity(q, neo4j)
    print(f"  query: {q!r:40}  seed: {seed}")

print()
print("=" * 60)
print("TEST 2: Vector search — 'arithmetic operation'")
print("=" * 60)
for r in vector_search("arithmetic operation", chroma, gemini, n_results=3):
    print(f"  {r['name']:<15} {r['file_path']}:{r['start_line']}  d={r['distance']:.3f}")

print()
print("=" * 60)
print("TEST 3: Graph search — 'add' (max_hops=2)")
print("=" * 60)
g = graph_search("add", neo4j, max_hops=2)
print(f"  seed:    {g['seed']}")
print(f"  callers: {[c['name'] + '@d' + str(c['distance']) for c in g['callers']]}")
print(f"  callees: {[c['name'] + '@d' + str(c['distance']) for c in g['callees']]}")

print()
print("=" * 60)
print("TEST 4: Hybrid — 'what calls add'")
print("=" * 60)
h = hybrid_search("what calls add", neo4j, chroma, gemini, n_results=3)
print(f"  seed: {h['seed']}")
print(f"  {'name':<15} {'source':<8} {'rrf_score':<10} {'file:line'}")
print(f"  {'-'*60}")
for r in h["results"]:
    print(f"  {r['name']:<15} {r['source']:<8} {r['rrf_score']:<10.5f} {r['file_path']}:{r['start_line']}")

neo4j.close()
print("\nOK: retrieval service working.")