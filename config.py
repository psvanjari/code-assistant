"""
Central configuration for the project.

This module loads environment variables from .env and exposes
them as constants that other modules can import. This keeps
secrets and settings out of the source code.
"""

import os
from dotenv import load_dotenv

# Load variables from .env into os.environ
load_dotenv()

# Gemini
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

# Fail fast: if the key is missing, tell the user immediately
# instead of letting the error surface later in some obscure place.
if not GEMINI_API_KEY:
    raise RuntimeError(
        "GEMINI_API_KEY is not set. "
        "Create a file named .env in the project root and add:\n"
        "  GEMINI_API_KEY=your_key_here"
    )

# Gemini model names (used across the project)
# Gemini model names (used across the project)
GEMINI_FLASH_MODEL = "gemini-3.5-flash"        # Main workhorse for answers and descriptions
GEMINI_PRO_MODEL   = "gemini-3.1-pro-preview"  # Optional: for harder reasoning (if you ever need it)