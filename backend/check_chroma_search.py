"""Manual smoke test: does semantic search return sensible results on PetClinic?"""

from data.chroma_client import ChromaClient
from data.gemini_client import GeminiClient

chroma = ChromaClient()
gemini = GeminiClient()

print(f"Total entries: {chroma.count()}\n")

queries = [
    "find an owner by last name",
    "validate a pet's birth date",
    "load a pet with its visit data",
    "list all veterinarians",
]

for q in queries:
    print(f"Query: {q!r}")
    q_vec = gemini.embed_texts([q])[0]
    results = chroma.query(q_vec, n_results=3)
    for r in results:
        print(f"  d={r['distance']:.3f}  {r['id']}")
    print()