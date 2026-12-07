"""Prototype ablation metrics built from in-memory cost-ledger entries.

These metrics are not backed by a database and do not represent real AI or
provider usage. They are intended for the current prototype only.
"""

from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel

from backend.integrations.cost_ledger import (
    ChatMode,
    CostLedgerEntry,
    RouteTaken,
)
from backend.schemas import StageCostBreakdown

_STAGE_FIELDS = (
    "c_llm",
    "c_embed",
    "c_vectordb",
    "c_retrieve",
    "c_rerank",
    "c_context",
    "c_ingest_alloc",
    "c_infra_alloc",
)
_ROUTE_VALUES: tuple[RouteTaken, ...] = (
    "semantic_cache_hit",
    "small_llm",
    "large_llm",
    "hr_escalation",
)


class ModeAblationMetrics(BaseModel):
    """Prototype metrics for one chat mode."""

    turn_count: int
    average_cost_per_turn_inr: float
    cache_hit_rate: float
    average_latency_ms: float
    stage_totals_inr: StageCostBreakdown
    route_counts: dict[str, int]


class AblationMetricsResponse(BaseModel):
    """Ablation metrics grouped by the two prototype chat modes."""

    data_source: Literal["prototype_in_memory"] = "prototype_in_memory"
    note: str = (
        "Prototype only: metrics are computed from in-memory cost-ledger "
        "records; no database persistence or real AI usage is represented."
    )
    baseline_b0: ModeAblationMetrics
    optimized_b4: ModeAblationMetrics


def _mode_metrics(entries: list[CostLedgerEntry]) -> ModeAblationMetrics:
    turn_count = len(entries)
    stage_totals = {
        field: sum(
            getattr(entry.cost_breakdown, field) for entry in entries
        )
        for field in _STAGE_FIELDS
    }
    route_counts = {route: 0 for route in _ROUTE_VALUES}
    for entry in entries:
        route_counts[entry.route_taken] += 1

    return ModeAblationMetrics(
        turn_count=turn_count,
        average_cost_per_turn_inr=(
            sum(entry.cost_breakdown.total_cost_inr for entry in entries)
            / turn_count
            if turn_count
            else 0.0
        ),
        cache_hit_rate=(
            route_counts["semantic_cache_hit"] / turn_count
            if turn_count
            else 0.0
        ),
        average_latency_ms=(
            sum(entry.latency_ms for entry in entries) / turn_count
            if turn_count
            else 0.0
        ),
        stage_totals_inr=StageCostBreakdown(
            **stage_totals,
            total_cost_inr=sum(stage_totals.values()),
        ),
        route_counts=route_counts,
    )


def build_ablation_metrics(
    entries: Iterable[CostLedgerEntry],
) -> AblationMetricsResponse:
    """Aggregate ledger entries into baseline and optimized mode metrics."""

    all_entries = list(entries)

    def for_mode(mode: ChatMode) -> ModeAblationMetrics:
        return _mode_metrics(
            [entry for entry in all_entries if entry.mode == mode]
        )

    return AblationMetricsResponse(
        baseline_b0=for_mode("baseline_b0"),
        optimized_b4=for_mode("optimized_b4"),
    )
