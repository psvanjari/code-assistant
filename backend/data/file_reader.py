"""
File reader — safe access to source-code line ranges.

Reads the actual code bodies cited by retrieval results so the answer
service can include them in the Gemini prompt. Without source code,
the LLM sees only "Function `add` at calculator.py:1-2" and cannot
describe what add does.

Security note: paths come from the ingestion pipeline (trusted), not
from user input. We still clamp line ranges to valid bounds to prevent
accidental crashes on stale graph data.
"""

from pathlib import Path


def read_code_snippet(file_path, start_line, end_line, max_lines=200):
    """
    Return the source text for the given line range (1-indexed, inclusive).

    Returns "" (empty string) if:
      - the file doesn't exist
      - the range is invalid (start > end, both <= 0)
      - any IO error occurs

    Clamps end_line so the snippet does not exceed `max_lines` of source —
    a defensive limit that keeps prompts bounded even if the graph has
    stale line numbers (e.g., after the file was edited).
    """
    try:
        path = Path(file_path)
        if not path.is_file():
            return ""

        start_line = max(1, int(start_line))
        end_line = max(start_line, int(end_line))

        # Read only the required range — avoid loading huge files fully
        lines = []
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f, start=1):
                if i < start_line:
                    continue
                if i > end_line:
                    break
                lines.append(line.rstrip("\n"))
                if len(lines) >= max_lines:
                    break

        return "\n".join(lines)
    except Exception:
        # Never let a read failure break the answer pipeline
        return ""