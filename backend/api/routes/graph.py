"""
GET /graph — return the code graph as Cytoscape.js elements.

The frontend's GraphView component calls this on mount and feeds the
result directly to <CytoscapeComponent elements={...} />.
"""

from fastapi import APIRouter, Request, Query, HTTPException

router = APIRouter()


def _to_cytoscape(node_records, edge_records):
    """Convert raw Neo4j results to Cytoscape elements array."""
    elements = []

    for r in node_records:
        props = r["props"] or {}
        # Node label: name for Function/Class, path for File
        label = (
            props.get("name")
            or props.get("path")
            or "(unnamed)"
        )
        # Prefer the most specific label if there are multiple
        node_type = r["labels"][0] if r["labels"] else "Node"

        elements.append({
            "data": {
                "id": r["id"],
                "label": label,
                "type": node_type,
                "file_path": props.get("file_path") or props.get("path") or "",
                "start_line": props.get("start_line", 0),
                "end_line": props.get("end_line", 0),
            }
        })

    for e in edge_records:
        elements.append({
            "data": {
                "id": e["id"],
                "source": e["source"],
                "target": e["target"],
                "label": e["type"],
            }
        })

    return elements


@router.get(
    "/graph",
    summary="Code graph for visualization",
    description=(
        "Returns all nodes and edges in Cytoscape.js element format. "
        "Used by the frontend's graph panel."
    ),
)
def graph_endpoint(
    request: Request,
    limit: int = Query(500, ge=1, le=5000, description="Maximum nodes to return"),
):
    neo4j = request.app.state.neo4j

    try:
        nodes, edges = neo4j.get_graph_for_visualization(limit=limit)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Graph fetch failed: {type(e).__name__}: {e}",
        )

    elements = _to_cytoscape(nodes, edges)
    return {
        "elements": elements,
        "node_count": len(nodes),
        "edge_count": len(edges),
    }