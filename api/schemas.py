"""
Pydantic request/response models for the API.

Pydantic enforces types and generates OpenAPI documentation automatically.
The examples shown in /docs come from the `Field(..., examples=[...])`.
"""

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="The developer's question about the ingested codebase.",
        examples=["What calls the add function?"],
    )


class SourceRef(BaseModel):
    name: str
    kind: str
    file_path: str
    start_line: int
    end_line: int
    source: str  # "vector" | "graph" | "both"


class AskResponse(BaseModel):
    query: str
    mode: str        # "vector" | "graph" | "hybrid"
    seed: str | None
    answer: str
    sources: list[SourceRef]
    latency_ms: int
    error: str | None = None

class ImpactRequest(BaseModel):
    function_name: str = Field(
        ...,
        min_length=1,
        description="Name of the function whose change-impact is being analysed.",
        examples=["add"],
    )
    max_hops: int = Field(
        3,
        ge=1,
        le=10,
        description="Traversal depth (1 = direct callers only).",
    )


class ImpactedFunction(BaseModel):
    name: str
    file_path: str
    start_line: int
    end_line: int
    class_name: str | None = None
    distance: int


class ImpactResponse(BaseModel):
    function_name: str
    affected: list[ImpactedFunction]
    count: int