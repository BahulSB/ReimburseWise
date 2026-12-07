"""Cost-ledger repository interfaces for ReimburseWise.

The in-memory implementation is intentionally prototype-only. It does not use
SQL, migrations, tables, or any database connection.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from threading import Lock
from typing import Literal

from backend.schemas import StageCostBreakdown

ChatMode = Literal["baseline_b0", "optimized_b4"]
RouteTaken = Literal[
    "semantic_cache_hit",
    "small_llm",
    "large_llm",
    "hr_escalation",
]


@dataclass(frozen=True, slots=True)
class CostLedgerEntry:
    """One completed chat turn recorded in the cost ledger."""

    session_id: str
    turn_number: int
    mode: ChatMode
    route_taken: RouteTaken
    cost_breakdown: StageCostBreakdown
    latency_ms: float


class CostLedgerRepository(ABC):
    """Interface for recording and retrieving cost-ledger entries."""

    @abstractmethod
    def record(self, entry: CostLedgerEntry) -> None:
        """Persist one completed turn."""

    @abstractmethod
    def list_entries(
        self,
        session_id: str | None = None,
    ) -> list[CostLedgerEntry]:
        """Return entries, optionally filtered to one session."""


class InMemoryCostLedgerRepository(CostLedgerRepository):
    """Prototype cost ledger held in process memory."""

    def __init__(self) -> None:
        self._entries: list[CostLedgerEntry] = []
        self._lock = Lock()

    def record(self, entry: CostLedgerEntry) -> None:
        with self._lock:
            self._entries.append(entry)

    def list_entries(
        self,
        session_id: str | None = None,
    ) -> list[CostLedgerEntry]:
        with self._lock:
            if session_id is None:
                return list(self._entries)
            return [
                entry
                for entry in self._entries
                if entry.session_id == session_id
            ]

    def clear(self) -> None:
        """Remove all entries (primarily useful for tests)."""

        with self._lock:
            self._entries.clear()
