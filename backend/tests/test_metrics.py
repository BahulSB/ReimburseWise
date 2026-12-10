"""Focused tests for Stage 6 cost-ledger and ablation metrics."""

import pytest
from fastapi.testclient import TestClient

from backend.integrations.cost_ledger import (
    CostLedgerEntry,
    InMemoryCostLedgerRepository,
)
from backend.main import app, cost_ledger, session_store
from backend.metrics import build_ablation_metrics
from backend.schemas import StageCostBreakdown

client = TestClient(app)
STAGE_FIELDS = (
    "c_llm",
    "c_embed",
    "c_vectordb",
    "c_retrieve",
    "c_rerank",
    "c_context",
    "c_ingest_alloc",
    "c_infra_alloc",
)


@pytest.fixture(autouse=True)
def clear_prototype_state() -> None:
    session_store.clear()
    cost_ledger.clear()
    yield
    session_store.clear()
    cost_ledger.clear()


def make_breakdown(
    *,
    c_llm: float = 0.0,
    c_embed: float = 0.0,
    c_vectordb: float = 0.0,
    c_retrieve: float = 0.0,
    c_rerank: float = 0.0,
    c_context: float = 0.0,
    c_ingest_alloc: float = 0.0,
    c_infra_alloc: float = 0.0,
) -> StageCostBreakdown:
    return StageCostBreakdown(
        c_llm=c_llm,
        c_embed=c_embed,
        c_vectordb=c_vectordb,
        c_retrieve=c_retrieve,
        c_rerank=c_rerank,
        c_context=c_context,
        c_ingest_alloc=c_ingest_alloc,
        c_infra_alloc=c_infra_alloc,
        total_cost_inr=(
            c_llm
            + c_embed
            + c_vectordb
            + c_retrieve
            + c_rerank
            + c_context
            + c_ingest_alloc
            + c_infra_alloc
        ),
    )


def make_entry(
    *,
    session_id: str,
    turn_number: int,
    mode: str,
    route_taken: str,
    breakdown: StageCostBreakdown,
    latency_ms: float,
) -> CostLedgerEntry:
    return CostLedgerEntry(
        session_id=session_id,
        turn_number=turn_number,
        mode=mode,
        route_taken=route_taken,
        cost_breakdown=breakdown,
        latency_ms=latency_ms,
    )


def test_cost_ledger_recording_and_retrieval() -> None:
    repository = InMemoryCostLedgerRepository()
    first = make_entry(
        session_id="session-1",
        turn_number=1,
        mode="baseline_b0",
        route_taken="large_llm",
        breakdown=make_breakdown(c_llm=1.0),
        latency_ms=100.0,
    )
    second = make_entry(
        session_id="session-2",
        turn_number=1,
        mode="optimized_b4",
        route_taken="small_llm",
        breakdown=make_breakdown(c_llm=0.5),
        latency_ms=50.0,
    )

    repository.record(first)
    repository.record(second)

    assert repository.list_entries() == [first, second]
    assert repository.list_entries("session-1") == [first]
    assert repository.list_entries("missing-session") == []


def test_ablation_metrics_calculations() -> None:
    entries = [
        make_entry(
            session_id="s1",
            turn_number=1,
            mode="baseline_b0",
            route_taken="large_llm",
            breakdown=make_breakdown(c_llm=1.0, c_embed=0.5),
            latency_ms=100.0,
        ),
        make_entry(
            session_id="s2",
            turn_number=1,
            mode="baseline_b0",
            route_taken="semantic_cache_hit",
            breakdown=make_breakdown(c_llm=2.0, c_retrieve=1.0),
            latency_ms=300.0,
        ),
        make_entry(
            session_id="s3",
            turn_number=1,
            mode="optimized_b4",
            route_taken="small_llm",
            breakdown=make_breakdown(c_llm=0.5, c_context=0.5),
            latency_ms=50.0,
        ),
    ]

    metrics = build_ablation_metrics(entries)
    baseline = metrics.baseline_b0
    optimized = metrics.optimized_b4

    assert baseline.turn_count == 2
    assert baseline.average_cost_per_turn_inr == pytest.approx(2.25)
    assert baseline.cache_hit_rate == pytest.approx(0.5)
    assert baseline.average_latency_ms == pytest.approx(200.0)
    assert baseline.stage_totals_inr.c_llm == pytest.approx(3.0)
    assert baseline.stage_totals_inr.c_embed == pytest.approx(0.5)
    assert baseline.stage_totals_inr.c_retrieve == pytest.approx(1.0)
    assert baseline.stage_totals_inr.total_cost_inr == pytest.approx(4.5)
    assert baseline.route_counts["large_llm"] == 1
    assert baseline.route_counts["semantic_cache_hit"] == 1

    assert optimized.turn_count == 1
    assert optimized.average_cost_per_turn_inr == pytest.approx(1.0)
    assert optimized.cache_hit_rate == 0.0
    assert optimized.average_latency_ms == pytest.approx(50.0)
    assert optimized.stage_totals_inr.c_context == pytest.approx(0.5)
    assert optimized.stage_totals_inr.total_cost_inr == pytest.approx(1.0)
    assert optimized.route_counts["small_llm"] == 1


def test_empty_ablation_metrics() -> None:
    metrics = build_ablation_metrics([])

    assert metrics.data_source == "prototype_in_memory"
    for mode in (metrics.baseline_b0, metrics.optimized_b4):
        assert mode.turn_count == 0
        assert mode.average_cost_per_turn_inr == 0.0
        assert mode.cache_hit_rate == 0.0
        assert mode.average_latency_ms == 0.0
        assert mode.stage_totals_inr.total_cost_inr == 0.0
        assert all(
            getattr(mode.stage_totals_inr, field) == 0.0
            for field in STAGE_FIELDS
        )
        assert all(count == 0 for count in mode.route_counts.values())


def post_chat(*, session_id: str, mode: str, role: str):
    return client.post(
        "/api/chat",
        headers={"X-Role-Tier": role},
        json={
            "session_id": session_id,
            "user_id": f"user-{session_id}",
            "role_tier": role,
            "query": "What is the travel policy?",
            "mode": mode,
        },
    )


def test_chat_records_ledger_and_both_modes_appear_in_metrics() -> None:
    baseline = post_chat(
        session_id="baseline-session",
        mode="baseline_b0",
        role="executive",
    )
    optimized = post_chat(
        session_id="optimized-session",
        mode="optimized_b4",
        role="intern",
    )

    assert baseline.status_code == 200
    assert optimized.status_code == 200
    assert len(cost_ledger.list_entries()) == 2

    response = client.get("/api/metrics/ablation")
    assert response.status_code == 200
    payload = response.json()

    assert payload["data_source"] == "prototype_in_memory"
    assert "in-memory" in payload["note"]
    assert payload["baseline_b0"]["turn_count"] == 1
    assert payload["optimized_b4"]["turn_count"] == 1
    assert payload["baseline_b0"]["average_cost_per_turn_inr"] == pytest.approx(
        baseline.json()["cost_breakdown"]["total_cost_inr"]
    )
    assert payload["baseline_b0"]["average_latency_ms"] == pytest.approx(
        baseline.json()["latency_ms"]
    )
    assert payload["optimized_b4"]["average_cost_per_turn_inr"] == pytest.approx(
        optimized.json()["cost_breakdown"]["total_cost_inr"]
    )
    assert payload["optimized_b4"]["average_latency_ms"] == pytest.approx(
        optimized.json()["latency_ms"]
    )
    assert payload["baseline_b0"]["route_counts"]["large_llm"] == 1
    assert payload["optimized_b4"]["route_counts"]["small_llm"] == 1
    assert payload["baseline_b0"]["stage_totals_inr"]["total_cost_inr"] == (
        pytest.approx(baseline.json()["cost_breakdown"]["total_cost_inr"])
    )


def test_metrics_endpoint_handles_empty_data() -> None:
    response = client.get("/api/metrics/ablation")

    assert response.status_code == 200
    payload = response.json()
    assert payload["data_source"] == "prototype_in_memory"
    assert payload["baseline_b0"]["turn_count"] == 0
    assert payload["optimized_b4"]["turn_count"] == 0
    assert payload["baseline_b0"]["average_cost_per_turn_inr"] == 0.0
    assert payload["optimized_b4"]["average_latency_ms"] == 0.0
