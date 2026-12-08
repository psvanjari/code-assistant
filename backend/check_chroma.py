"""Smoke test for ChromaDB semantic search."""

from data.chroma_client import ChromaClient
from data.gemini_client import GeminiClient

chroma = ChromaClient()
gemini = GeminiClient()

print(f"Total entries in Chroma: {chroma.count()}\n")

for query in ["arithmetic operation", "calculator method", "subtract numbers"]:
    print(f"Query: '{query}'")
    # Embed the query using the same model
    q_vec = gemini.embed_texts([query])[0]
    results = chroma.query(q_vec, n_results=3)
    for r in results:
        print(f"  {r['distance']:.3f}  {r['id']}")
    print()