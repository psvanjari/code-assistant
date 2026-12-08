"""
ChromaDB client — vector store for semantic code search.

Each entry corresponds 1:1 with a Function or Class node in Neo4j.
The Chroma ID format ({file_path}:{name}:{start_line}) matches Neo4j's
MERGE key, so lookups between the two stores are deterministic.
"""

import chromadb
import config


class ChromaClient:
    def __init__(self):
        self._client = chromadb.PersistentClient(path=config.CHROMA_PATH)

    def _get_collection(self):
        return self._client.get_or_create_collection(
            name=config.CHROMA_COLLECTION,
            metadata={"hnsw:space": "cosine"},
        )

    def reset(self):
        """Delete and recreate the collection — used between ingestion runs."""
        try:
            self._client.delete_collection(config.CHROMA_COLLECTION)
        except Exception:
            pass  # collection didn't exist; that's fine
        self._get_collection()

    def add_many(self, ids, descriptions, embeddings, metadatas):
        """Batch-add entries. All four lists must be the same length."""
        if not ids:
            return
        collection = self._get_collection()
        collection.add(
            ids=ids,
            documents=descriptions,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    def count(self):
        return self._get_collection().count()

    def query(self, query_embedding, n_results=5):
        """
        Semantic search. Returns a list of dicts, most similar first.
        Each dict: {id, description, metadata, distance}
        """
        collection = self._get_collection()
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
        )
        out = []
        for i in range(len(results["ids"][0])):
            out.append({
                "id": results["ids"][0][i],
                "description": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i],
            })
        return out