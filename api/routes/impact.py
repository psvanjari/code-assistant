"""
POST /impact — change-impact analysis.

Given a function name, returns the set of functions that (transitively)
call it. This is the set a developer should inspect and retest if the
target function is modified.
"""

from fastapi import APIRouter, Request, HTTPException

from api.schemas import ImpactRequest, ImpactResponse


router = APIRouter()


@router.post(
    "/impact",
    response_model=ImpactResponse,
    summary="Change-impact analysis",
    description=(
        "Given a function name, returns the set of functions that transitively "
        "call it — i.e., the functions that could break if it is modified."
    ),
)
def impact_endpoint(body: ImpactRequest, request: Request):
    neo4j = request.app.state.neo4j

    try:
        affected = neo4j.get_impact_of_function(
            body.function_name, max_hops=body.max_hops
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Impact analysis failed: {type(e).__name__}: {e}",
        )

    return {
        "function_name": body.function_name,
        "affected": affected,
        "count": len(affected),
    }