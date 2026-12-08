"""
POST /ask — answer a question about the ingested codebase.
"""

from fastapi import APIRouter, Request, HTTPException
from api.schemas import AskRequest, AskResponse
from services.answer_service import ask


router = APIRouter()


@router.post(
    "/ask",
    response_model=AskResponse,
    summary="Answer a developer question",
    description=(
        "Routes the query (vector / graph / hybrid), retrieves context, "
        "and returns a Gemini-generated answer with file:line citations."
    ),
)
def ask_endpoint(body: AskRequest, request: Request):
    """
    Note the `def` (not `async def`):
    `answer_service.ask` is synchronous I/O. FastAPI runs `def` endpoints
    in a thread pool, so they don't block the event loop. Using `async def`
    here would stall concurrent requests while Gemini responds.
    """
    neo4j = request.app.state.neo4j
    chroma = request.app.state.chroma
    gemini = request.app.state.gemini

    try:
        result = ask(body.question, neo4j, chroma, gemini)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Answer generation failed: {type(e).__name__}: {e}",
        )

    return result