"""
Answer service — routes the query, retrieves context, calls Gemini,
returns a cited answer.

This is the top of the service layer: the only module the API layer
calls to answer a question. It composes:
  - router_service   (which mode?)
  - retrieval_service (retrieve items)
  - data.file_reader  (fetch source bodies)
  - data.gemini_client (generate the answer)

Per ADR §2 Decision 5, this module does not touch Cypher, Chroma, or
the raw Gemini SDK — it calls the layer-appropriate clients.
"""

import time
from services.router_service import route
from services.retrieval_service import (
    vector_search, graph_search, hybrid_search, extract_seed_entity,
)
from data.file_reader import read_code_snippet


SYSTEM_PREAMBLE = """You are a code assistant for a software project.
Answer the user's question using ONLY the context provided below.

Rules:
1. For every factual claim, cite the source as `file_path:start_line-end_line`
   (e.g., `samples/project/calculator.py:13-16`).
2. If the context does not contain enough information to answer, respond
   exactly: "I cannot determine this from the provided context."
   Do not guess, do not use outside knowledge.
3. Be concise and precise. Prefer specific references over generalities.
4. Do not repeat the context verbatim — synthesize it into an answer.

"""


def _format_vector_item(item):
    """Format one retrieved item as a context block."""
    header = f"### {item['kind']} `{item['name']}` at {item['file_path']}:{item['start_line']}-{item['end_line']}"
    lines = [header]
    if item.get("description"):
        lines.append(f"Description: {item['description']}")
    snippet = read_code_snippet(item["file_path"], item["start_line"], item["end_line"])
    if snippet:
        lines.append("Code:")
        lines.append("```")
        lines.append(snippet)
        lines.append("```")
    return "\n".join(lines)


def _format_graph_context(graph_raw):
    """Format the seed function and its callers/callees as readable text."""
    if not graph_raw or not graph_raw.get("seed"):
        return ""

    lines = [f"Call-graph context around `{graph_raw['seed']}`:"]

    if graph_raw["callers"]:
        lines.append(f"\nFunctions that (transitively) call `{graph_raw['seed']}`:")
        for c in graph_raw["callers"]:
            dist = c.get("distance", "?")
            lines.append(f"  - {c['name']} at {c['file_path']}:{c['start_line']}-{c['end_line']} (distance {dist})")

    if graph_raw["callees"]:
        lines.append(f"\nFunctions that `{graph_raw['seed']}` (transitively) calls:")
        for c in graph_raw["callees"]:
            dist = c.get("distance", "?")
            lines.append(f"  - {c['name']} at {c['file_path']}:{c['start_line']}-{c['end_line']} (distance {dist})")

    if not graph_raw["callers"] and not graph_raw["callees"]:
        lines.append(f"\n`{graph_raw['seed']}` has no callers and no callees in the graph.")

    return "\n".join(lines)


def _build_prompt(query, mode, vec_results, graph_raw):
    """Assemble the full prompt for Gemini."""
    parts = [SYSTEM_PREAMBLE]

    # Context block (mode-specific)
    parts.append("--- CONTEXT ---\n")

    if mode in ("vector", "hybrid") and vec_results:
        parts.append("## Code entities (semantic retrieval)\n")
        for item in vec_results:
            parts.append(_format_vector_item(item))
            parts.append("")  # blank line between items

    if mode in ("graph", "hybrid") and graph_raw and graph_raw.get("seed"):
        parts.append("## Call relationships (structural retrieval)\n")
        parts.append(_format_graph_context(graph_raw))
        parts.append("")

    parts.append("--- END CONTEXT ---\n")
    parts.append(f"--- QUESTION ---\n{query}\n")
    parts.append("--- ANSWER ---")
    return "\n".join(parts)


def _collect_sources(mode, vec_results, graph_raw):
    """Gather every retrieved item into a uniform sources list for the UI."""
    sources = []

    if mode in ("vector", "hybrid"):
        for item in vec_results or []:
            sources.append({
                "name": item["name"],
                "kind": item["kind"],
                "file_path": item["file_path"],
                "start_line": item["start_line"],
                "end_line": item["end_line"],
                "source": item.get("source", "vector"),
            })

    if mode in ("graph", "hybrid") and graph_raw:
        for item in (graph_raw.get("callers") or []) + (graph_raw.get("callees") or []):
            sources.append({
                "name": item["name"],
                "kind": "Function",
                "file_path": item["file_path"],
                "start_line": item["start_line"],
                "end_line": item["end_line"],
                "source": "graph",
            })

    # Dedupe by (file_path, name, start_line)
    seen = set()
    unique = []
    for s in sources:
        key = (s["file_path"], s["name"], s["start_line"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(s)
    return unique


def ask(query, neo4j, chroma, gemini, n_results=5, max_hops=2):
    """
    Answer a query end-to-end.

    Returns
    -------
    dict
        {
            "query":      str,
            "mode":       "vector" | "graph" | "hybrid",
            "seed":       str | None,   # graph seed entity if applicable
            "answer":     str,          # Gemini's cited answer
            "sources":    list[dict],   # all retrieved items with file:line
            "latency_ms": int,
            "error":      str | None,   # populated if Gemini call failed
        }
    """
    started = time.perf_counter()

    mode = route(query)
    seed = extract_seed_entity(query, neo4j)
    vec_results = []
    graph_raw = {"seed": None, "callers": [], "callees": []}

    # If router says "graph" but no seed was found, downgrade to hybrid.
    # Graph search with no seed has nothing to traverse.
    if mode == "graph" and not seed:
        mode = "hybrid"

    if mode == "vector":
        vec_results = vector_search(query, chroma, gemini, n_results=n_results)
    elif mode == "graph":
        graph_raw = graph_search(seed, neo4j, max_hops=max_hops)
    else:  # hybrid
        h = hybrid_search(query, neo4j, chroma, gemini,
                          n_results=n_results, max_hops=max_hops)
        vec_results = h["results"]
        graph_raw = h["graph_raw"]

    prompt = _build_prompt(query, mode, vec_results, graph_raw)
    sources = _collect_sources(mode, vec_results, graph_raw)

    error = None
    try:
        answer = gemini.generate(prompt)
    except Exception as e:
        answer = "I cannot determine this from the provided context."
        error = f"{type(e).__name__}: {e}"

    latency_ms = int((time.perf_counter() - started) * 1000)

    return {
        "query": query,
        "mode": mode,
        "seed": seed,
        "answer": answer,
        "sources": sources,
        "latency_ms": latency_ms,
        "error": error,
    }