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

    def embed_texts(self, texts, batch_size=50, sleep_seconds=55, max_retries=3):
        """
        Embed a list of strings in batches, respecting the free-tier quota.

        Free tier: 100 embed-content requests/minute. Each *item* in a batch
        counts as one request, so a batch of 50 uses half the minute's quota.
        We sleep `sleep_seconds` between batches and retry on 429 with backoff.

        A 246-item ingestion therefore takes ~5 batches × 55s ≈ 4.5 minutes.
        This is expected and unavoidable on the free tier — it's a one-time
        cost per full ingestion, not per query.
        """
        import time
        if not texts:
            return []

        all_embeddings = []
        num_batches = (len(texts) + batch_size - 1) // batch_size

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batch_num = (i // batch_size) + 1
            print(f"  Embedding batch {batch_num}/{num_batches} ({len(batch)} items)...")

            for attempt in range(1, max_retries + 1):
                try:
                    response = self._client.models.embed_content(
                        model=config.GEMINI_EMBEDDING_MODEL,
                        contents=batch,
                    )
                    all_embeddings.extend([list(e.values) for e in response.embeddings])
                    break
                except Exception as e:
                    msg = str(e)
                    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                        if attempt < max_retries:
                            wait = sleep_seconds
                            print(f"    Rate limited; waiting {wait}s before retry {attempt}/{max_retries - 1}...")
                            time.sleep(wait)
                        else:
                            raise
                    else:
                        raise

            # Sleep between successful batches to stay under quota
            if i + batch_size < len(texts):
                print(f"    Sleeping {sleep_seconds}s before next batch...")
                time.sleep(sleep_seconds)

        print(f"  Embedding complete: {len(all_embeddings)} vectors.")
        return all_embeddings

    def generate(self, prompt):
        """Generate text from a prompt. Used by the answer service (Phase 3)."""
        response = self._client.models.generate_content(
            model=config.GEMINI_FLASH_MODEL,
            contents=prompt,
        )
        return response.text