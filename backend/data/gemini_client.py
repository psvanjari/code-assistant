"""
Gemini API client — the ONLY module that talks to Google.

Per ADR-001 §2 Decision 5 (layered architecture), all external AI calls
go through this module. Services never import `google.genai` directly.
"""

import config
from google import genai


class GeminiClient:
    def __init__(self):
        self._client = genai.Client(api_key=config.GEMINI_API_KEY)

    def embed_texts(self, texts):
        """
        Embed a list of strings. Returns a list of float vectors, same order.

        A single API call handles the whole batch — required for ingestion
        where we may embed hundreds of descriptions at once.
        """
        if not texts:
            return []

        response = self._client.models.embed_content(
            model=config.GEMINI_EMBEDDING_MODEL,
            contents=texts,
        )
        # response.embeddings is a list of Embedding objects, each with .values
        return [list(e.values) for e in response.embeddings]

    def generate(self, prompt):
        """Generate text from a prompt. Used by the answer service (Phase 3)."""
        response = self._client.models.generate_content(
            model=config.GEMINI_FLASH_MODEL,
            contents=prompt,
        )
        return response.text