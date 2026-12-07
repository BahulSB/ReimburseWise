"""Pydantic schemas shared across the backend API."""

from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
NonNegativeFloat = Annotated[float, Field(ge=0, allow_inf_nan=False)]
ConfidenceScore = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class HealthResponse(BaseModel):
    """Response body for the application health endpoint."""

    model_config = ConfigDict(frozen=True)

    status: Literal["ok"] = Field(default="ok", description="Current health status.")
    service: str = Field(description="Name of the running service.")
    version: str = Field(description="Application version.")
    environment: str = Field(description="Deployment environment.")


class RoleTier(str, Enum):
    """Supported employee role tiers."""

    INTERN = "intern"
    FULL_TIME = "full_time"
    EXECUTIVE = "executive"
    HR_ADMIN = "hr_admin"


class ChatRequest(BaseModel):
    """Incoming chat request."""

    session_id: NonEmptyStr
    user_id: NonEmptyStr
    role_tier: RoleTier
    query: NonEmptyStr
    mode: Literal["baseline_b0", "optimized_b4"] = "optimized_b4"


class StageCostBreakdown(BaseModel):
    """Per-stage cost breakdown for a single chat turn."""

    c_llm: NonNegativeFloat
    c_embed: NonNegativeFloat
    c_vectordb: NonNegativeFloat
    c_retrieve: NonNegativeFloat
    c_rerank: NonNegativeFloat
    c_context: NonNegativeFloat
    c_ingest_alloc: NonNegativeFloat
    c_infra_alloc: NonNegativeFloat
    total_cost_inr: NonNegativeFloat


class Citation(BaseModel):
    """Policy citation supporting a generated answer."""

    policy_id: NonEmptyStr
    section: NonEmptyStr
    clause_id: NonEmptyStr
    snippet: str


class ChatResponse(BaseModel):
    """Response returned for a completed chat turn."""

    session_id: NonEmptyStr
    turn_number: int
    rewritten_query: NonEmptyStr
    answer: str
    citations: list[Citation]
    route_taken: Literal[
        "semantic_cache_hit",
        "small_llm",
        "large_llm",
        "hr_escalation",
    ]
    confidence_score: ConfidenceScore
    cost_breakdown: StageCostBreakdown
    cumulative_session_cost_inr: NonNegativeFloat
    latency_ms: NonNegativeFloat
