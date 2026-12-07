"""FastAPI application entry point for ReimburseWise."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status

from backend.config import get_settings
from backend.cost_meter import CostMeter
from backend.integrations.cost_ledger import (
    CostLedgerEntry,
    InMemoryCostLedgerRepository,
)
from backend.integrations.mock_rag import MockUsage, run_rag_pipeline
from backend.metrics import AblationMetricsResponse, build_ablation_metrics
from backend.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    RoleTier,
    StageCostBreakdown,
)
from backend.security import check_session_limits, get_role_tier, mask_pii
from backend.services.session_store import (
    InMemorySessionStore,
    SessionOwnershipError,
)

settings = get_settings()
session_store = InMemorySessionStore()
cost_ledger = InMemoryCostLedgerRepository()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
)


def _record_mock_usage(meter: CostMeter, usage: MockUsage) -> None:
    """Record simulated adapter usage in the cost meter."""

    meter.record_llm_usage(
        input_tokens=usage.llm_input_tokens,
        output_tokens=usage.llm_output_tokens,
    )
    meter.record_embedding_tokens(usage.embedding_tokens)
    meter.record_vectordb_queries(usage.vectordb_queries)
    meter.record_candidates_fetched(usage.candidate_passages)
    meter.record_rerank_pairs(usage.rerank_pairs)
    meter.record_context_compression_tokens(usage.context_compression_tokens)


def _escalation_response(
    request: ChatRequest,
    masked_query: str,
    turn_number: int,
    cumulative_cost_inr: float,
    cost_breakdown: StageCostBreakdown,
) -> ChatResponse:
    """Build a valid response for a session that must be escalated to HR."""

    return ChatResponse(
        session_id=request.session_id,
        turn_number=turn_number,
        rewritten_query=masked_query,
        answer=(
            "[MOCK/DEMO] Session limit reached. This request is escalated to "
            "HR. No real AI call was made."
        ),
        citations=[],
        route_taken="hr_escalation",
        confidence_score=0.0,
        cost_breakdown=cost_breakdown,
        cumulative_session_cost_inr=cumulative_cost_inr,
        latency_ms=0.0,
    )


@app.get(
    settings.health_url,
    response_model=HealthResponse,
    tags=["health"],
    summary="Application health check",
)
async def health() -> HealthResponse:
    """Return basic liveness information for the application."""

    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


@app.post(
    f"{settings.api_prefix.rstrip('/')}/chat",
    response_model=ChatResponse,
    tags=["chat"],
    summary="Run a prototype chat turn with mock RAG",
)
async def chat(
    request: ChatRequest,
    authenticated_role: Annotated[RoleTier, Depends(get_role_tier)],
) -> ChatResponse:
    """Run one prototype chat turn using an in-memory session and mock RAG.

    The ``X-Role-Tier`` header is prototype-only authentication. Its role is
    authoritative and must match the body's ``role_tier``. User text is PII
    masked before it reaches the adapter, and no unmasked text is logged.
    """

    if request.role_tier != authenticated_role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role tier does not match the authenticated role.",
        )

    try:
        session = session_store.get_or_create(
            session_id=request.session_id,
            user_id=request.user_id,
            role_tier=authenticated_role,
        )
    except SessionOwnershipError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Session belongs to a different user.",
        ) from None

    masked_query = mask_pii(request.query)
    next_turn = session.turn_count + 1

    limits = check_session_limits(
        turn_number=next_turn,
        cumulative_session_cost_inr=session.cumulative_cost_inr,
    )
    if limits.should_escalate_to_hr:
        with CostMeter(settings) as escalation_meter:
            escalation_cost = escalation_meter.to_breakdown()
        updated = session_store.complete_turn(
            session_id=request.session_id,
            cost_inr=escalation_cost.total_cost_inr,
        )
        cost_ledger.record(
            CostLedgerEntry(
                session_id=request.session_id,
                turn_number=updated.turn_count,
                mode=request.mode,
                route_taken="hr_escalation",
                cost_breakdown=escalation_cost,
                latency_ms=0.0,
            )
        )
        return _escalation_response(
            request=request,
            masked_query=masked_query,
            turn_number=updated.turn_count,
            cumulative_cost_inr=updated.cumulative_cost_inr,
            cost_breakdown=escalation_cost,
        )

    with CostMeter(settings) as meter:
        result = run_rag_pipeline(
            query=masked_query,
            mode=request.mode,
            role_tier=authenticated_role,
        )
        _record_mock_usage(meter, result.usage)
        cost_breakdown = meter.to_breakdown()

    updated = session_store.complete_turn(
        session_id=request.session_id,
        cost_inr=cost_breakdown.total_cost_inr,
    )
    cost_ledger.record(
        CostLedgerEntry(
            session_id=request.session_id,
            turn_number=updated.turn_count,
            mode=request.mode,
            route_taken=result.route_taken,
            cost_breakdown=cost_breakdown,
            latency_ms=result.latency_ms,
        )
    )

    return ChatResponse(
        session_id=request.session_id,
        turn_number=updated.turn_count,
        rewritten_query=result.rewritten_query,
        answer=result.answer,
        citations=result.citations,
        route_taken=result.route_taken,
        confidence_score=result.confidence_score,
        cost_breakdown=cost_breakdown,
        cumulative_session_cost_inr=updated.cumulative_cost_inr,
        latency_ms=result.latency_ms,
    )


@app.get(
    f"{settings.api_prefix.rstrip('/')}/metrics/ablation",
    response_model=AblationMetricsResponse,
    tags=["metrics"],
    summary="Prototype ablation metrics from in-memory records",
)
async def ablation_metrics() -> AblationMetricsResponse:
    """Return prototype metrics grouped by baseline and optimized modes."""

    return build_ablation_metrics(cost_ledger.list_entries())
