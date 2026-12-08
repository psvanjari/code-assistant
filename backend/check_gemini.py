"""
Smoke test for the Gemini API connection (google-genai SDK).

Run this to verify:
  1. .env loads correctly
  2. config.py validates the API key
  3. The Gemini API is reachable
  4. The configured model name is valid
"""

import config  # triggers fail-fast validation of GEMINI_API_KEY
from google import genai

# Create a single client. The new SDK reads GEMINI_API_KEY
# from the environment automatically if api_key is not passed.
client = genai.Client(api_key=config.GEMINI_API_KEY)

print(f"Model : {config.GEMINI_FLASH_MODEL}")
print("Sending request...\n")

# The actual API call through the client's models service
response = client.models.generate_content(
    model=config.GEMINI_FLASH_MODEL,
    contents="Say exactly: Hello from Gemini",
)

print("Response received:")
print("-" * 50)
print(response.text)
print("-" * 50)
print("\nOK: Gemini API is working.")