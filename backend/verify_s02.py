from data.chroma_client import ChromaClient
from data.gemini_client import GeminiClient

chroma = ChromaClient()
gemini = GeminiClient()

q = "How are pet names and birth dates validated?"
r = chroma.query(gemini.embed_texts([q])[0], n_results=5)
for x in r:
    print(f"  d={x['distance']:.3f}  {x['id']}")