"""
Router service — chooses the retrieval mode for a query.

Per ADR-001 §2 Decision 4, this is a rule-based classifier. The rules
are intentionally simple, auditable, and easy to evaluate (the confusion
matrix goes in the results chapter). An embedding-based classifier is
listed as future work.

Public API:
    route(query) -> "vector" | "graph" | "hybrid"
"""

GRAPH_KEYWORDS = {
    "calls", "call",
    "depends", "depend", "dependency", "dependencies",
    "imports", "import",
    "inherits", "inherit", "inheritance",
    "extends", "extend",
    "implements", "implement",
    "affected", "affects", "impact",
    "uses", "use", "usage",
    "references", "reference",
    "invokes", "invoke",
}

VECTOR_KEYWORDS = {
    "what does", "what is", "what's",
    "explain", "description", "describe",
    "purpose", "summarize", "summary",
    "how does", "how is", "how do",
    "meaning",
}


def route(query):
    """
    Return the retrieval mode for a query: "graph", "vector", or "hybrid".

    Rules (case-insensitive):
      - graph keywords present, no vector keywords → "graph"
      - vector keywords present, no graph keywords → "vector"
      - both or neither → "hybrid"
    """
    q = query.lower()

    has_graph = any(kw in q for kw in GRAPH_KEYWORDS)
    has_vector = any(kw in q for kw in VECTOR_KEYWORDS)

    if has_graph and not has_vector:
        return "graph"
    if has_vector and not has_graph:
        return "vector"
    return "hybrid"