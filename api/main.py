"""
FastAPI application entry point.

Run from the project root:
    uvicorn api.main:app --reload

Then open:
    http://127.0.0.1:8000/docs     ← interactive documentation
    http://127.0.0.1:8000/health    ← health check
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from data.neo4j_client import Neo4jClient
from data.chroma_client import ChromaClient
from data.gemini_client import GeminiClient

from api.routes import ask as ask_route
from api.routes import impact as impact_route
from api.routes import graph as graph_route

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup/shutdown lifecycle:
      - On startup: create clients once and store on app.state
      - On shutdown: close the Neo4j driver cleanly
    """
    app.state.neo4j = Neo4jClient()
    app.state.chroma = ChromaClient()
    app.state.gemini = GeminiClient()
    app.state.neo4j.verify_connection()
    yield
    app.state.neo4j.close()


app = FastAPI(
    title="Code Assistant API",
    version="0.3.0",
    description="Adaptive Graph-Enhanced RAG developer assistant.",
    lifespan=lifespan,
)

# CORS — required for the React frontend (Phase 4)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routers
app.include_router(ask_route.router, tags=["qa"])
app.include_router(impact_route.router, tags=["impact"])
app.include_router(graph_route.router, tags=["graph"])

@app.get("/health", tags=["meta"])
def health():
    """Liveness probe — returns 200 when the API and its clients are up."""
    return {"status": "ok", "version": "0.3.0"}


@app.get("/", tags=["meta"])
def root():
    """Redirect hint for humans landing on the bare host."""
    return {
        "message": "Code Assistant API",
        "docs": "/docs",
        "health": "/health",
    }