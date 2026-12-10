"""Deterministic mock RAG adapter for the Stage 5 prototype.

This module only simulates a RAG pipeline. It does not create embeddings, query
a vector database, ingest policies, or call an LLM. All returned content is
mock/demo data.
"""

from dataclasses import dataclass
from typing import Literal

from backend.schemas import Citation, RoleTier

ChatMode = Literal["baseline_b0", "optimized_b4"]
RouteTaken = Literal[
    "semantic_cache_hit",
    "small_llm",
    "large_llm",
    "hr_escalation",
]


@dataclass(frozen=True, slots=True)
class MockUsage:
    """Simulated usage units returned by the mock adapter."""

    llm_input_tokens: int
    llm_output_tokens: int
    embedding_tokens: int
    vectordb_queries: int
    candidate_passages: int
    rerank_pairs: int
    context_compression_tokens: int


@dataclass(frozen=True, slots=True)
class MockRagResult:
    """Deterministic mock result returned to the chat orchestrator."""

    rewritten_query: str
    answer: str
    citations: list[Citation]
    confidence_score: float
    route_taken: RouteTaken
    usage: MockUsage
    latency_ms: float


def _mock_citations() -> list[Citation]:
    return [
        Citation(
            policy_id="MOCK-POLICY-001",
            section="Demo Section",
            clause_id="MOCK-1.1",
            snippet=(
                "Mock citation only. No policy ingestion or vector search "
                "was performed."
            ),
        )
    ]


def run_rag_pipeline(
    *,
    query: str,
    mode: ChatMode,
    role_tier: RoleTier,
) -> MockRagResult:
    """Return deterministic mock output for ``baseline_b0`` or ``optimized_b4``.

    ``baseline_b0`` simulates a large-LLM path with full history and top-k 12.
    ``optimized_b4`` simulates query rewriting, top-k 5, reranking 5 pairs, and
    role-tiered routing. These are simulations only, not real optimizations.
    """

    if mode == "baseline_b0":
        return MockRagResult(
            rewritten_query=query,
            answer=(
                f"[MOCK/DEMO] Simulated baseline_b0 response for "
                f"{role_tier.value}. Full-history routing and top-k 12 are "
                "simulated; no real AI or retrieval was used."
            ),
            citations=_mock_citations(),
            confidence_score=0.72,
            route_taken="large_llm",
            usage=MockUsage(
                llm_input_tokens=5_000,
                llm_output_tokens=1_000,
                embedding_tokens=128,
                vectordb_queries=1,
                candidate_passages=12,
                rerank_pairs=0,
                context_compression_tokens=0,
            ),
            latency_ms=950.0,
        )

    optimized_route: RouteTaken = (
        "large_llm"
        if role_tier in {RoleTier.EXECUTIVE, RoleTier.HR_ADMIN}
        else "small_llm"
    )

    return MockRagResult(
        rewritten_query=f"Mock rewritten query: {query}",
        answer=(
            f"[MOCK/DEMO] Simulated optimized_b4 response for "
            f"{role_tier.value}. Query rewriting, top-k 5, reranking to top "
            "3, and role-tiered routing are simulated; no real AI or "
            "retrieval was used."
        ),
        citations=_mock_citations(),
        confidence_score=0.84,
        route_taken=optimized_route,
        usage=MockUsage(
            llm_input_tokens=900,
            llm_output_tokens=220,
            embedding_tokens=128,
            vectordb_queries=1,
            candidate_passages=5,
            rerank_pairs=5,
            context_compression_tokens=400,
        ),
        latency_ms=420.0,
    )
