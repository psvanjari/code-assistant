"""
Retrieval service — vector, graph, and hybrid search.

Per ADR-001 §2 Decision 4, this module implements the three retrieval modes
that the router (router_service.py) chooses between. It does NOT decide
which mode to use — that is the router's job.

Each search function returns a uniform list of items:
    {
        "name": str,
        "kind": "Function" | "Class",
        "file_path": str,
        "start_line": int,
        "end_line": int,
        "description": str | None,   # populated for vector results
        "distance": float | None,    # populated for vector / graph results
        "source": "vector" | "graph" | "both",
        "rrf_score": float | None,   # only for hybrid
    }
"""

import re


def _item_id(name, file_path, start_line):
    """Composite key used to merge vector and graph results in RRF."""
    return f"{file_path}:{name}:{start_line}"


def extract_seed_entity(query, neo4j):
    """
    Find a Function name mentioned as a whole word in the query.

    Checks against the set of all Function names in the graph, longest
    first (so 'calculate' matches before 'calc'). Returns None if no
    name is found — the caller must handle that case.
    """
    names = neo4j.get_all_function_names()
    for name in sorted(names, key=len, reverse=True):
        if re.search(r"\b" + re.escape(name) + r"\b", query, re.IGNORECASE):
            return name
    return None


def vector_search(query, chroma, gemini, n_results=5):
    """Semantic search via ChromaDB. Returns a ranked list of items."""
    q_vec = gemini.embed_texts([query])[0]
    raw = chroma.query(q_vec, n_results=n_results)
    return [
        {
            "name": r["metadata"]["name"],
            "kind": r["metadata"]["kind"],
            "file_path": r["metadata"]["file_path"],
            "start_line": r["metadata"]["start_line"],
            "end_line": r["metadata"]["end_line"],
            "description": r["description"],
            "distance": r["distance"],
            "source": "vector",
            "rrf_score": None,
        }
        for r in raw
    ]


def graph_search(seed_name, neo4j, max_hops=2):
    """
    Structural search around a seed Function.

    Returns:
        {
            "seed": str,
            "callers": list[dict],   # functions that (transitively) call seed
            "callees": list[dict],   # functions that seed (transitively) calls
        }
    """
    callers = neo4j.get_callers_of_function(seed_name, max_hops=max_hops)
    callees = neo4j.get_callees_of_function(seed_name, max_hops=max_hops)
    return {
        "seed": seed_name,
        "callers": callers,
        "callees": callees,
    }


def hybrid_search(query, neo4j, chroma, gemini, n_results=5, max_hops=2):
    """
    Run vector and graph in parallel, fuse with Reciprocal Rank Fusion.

    RRF formula: score(item) = Σ 1 / (k + rank), where k = 60 (standard).
    Items appearing in both lists receive contributions from both.
    """
    vec_results = vector_search(query, chroma, gemini, n_results=n_results)

    seed = extract_seed_entity(query, neo4j)
    graph_items = []
    graph_raw = {"seed": seed, "callers": [], "callees": []}
    if seed:
        graph_raw = graph_search(seed, neo4j, max_hops=max_hops)
        for item in graph_raw["callers"] + graph_raw["callees"]:
            graph_items.append({
                "name": item["name"],
                "kind": "Function",
                "file_path": item["file_path"],
                "start_line": item["start_line"],
                "end_line": item["end_line"],
                "description": None,
                "distance": item["distance"],
                "source": "graph",
                "rrf_score": None,
            })

    # RRF fusion
    k = 60
    scores = {}
    items = {}

    for rank, item in enumerate(vec_results, start=1):
        iid = _item_id(item["name"], item["file_path"], item["start_line"])
        scores[iid] = scores.get(iid, 0.0) + 1.0 / (k + rank)
        items[iid] = item

    for rank, item in enumerate(graph_items, start=1):
        iid = _item_id(item["name"], item["file_path"], item["start_line"])
        scores[iid] = scores.get(iid, 0.0) + 1.0 / (k + rank)
        if iid in items:
            items[iid]["source"] = "both"
        else:
            items[iid] = item

    fused = []
    for iid in sorted(scores, key=lambda x: -scores[x]):
        entry = dict(items[iid])
        entry["rrf_score"] = scores[iid]
        fused.append(entry)

    return {
        "seed": seed,
        "results": fused,
        "graph_raw": graph_raw,
    }