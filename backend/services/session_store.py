"""Temporary in-memory session storage for the Stage 5 prototype.

This store is process-local and is not suitable for production or multi-worker
deployments. It deliberately avoids any database dependency.
"""

from dataclasses import dataclass, replace
from threading import Lock

from backend.schemas import RoleTier


class SessionOwnershipError(Exception):
    """Raised when a session is accessed by a different user."""


@dataclass(frozen=True, slots=True)
class SessionRecord:
    """Prototype session state tracked between chat turns."""

    session_id: str
    user_id: str
    role_tier: RoleTier
    turn_count: int = 0
    cumulative_cost_inr: float = 0.0


class InMemorySessionStore:
    """Small thread-safe in-memory store for prototype chat sessions."""

    def __init__(self) -> None:
        self._sessions: dict[str, SessionRecord] = {}
        self._lock = Lock()

    def get_or_create(
        self,
        session_id: str,
        user_id: str,
        role_tier: RoleTier,
    ) -> SessionRecord:
        """Return an existing session or create a new one.

        Raises ``SessionOwnershipError`` if the session belongs to another user.
        """

        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                record = SessionRecord(
                    session_id=session_id,
                    user_id=user_id,
                    role_tier=role_tier,
                )
                self._sessions[session_id] = record
                return record

            if record.user_id != user_id:
                raise SessionOwnershipError(
                    f"Session {session_id!r} belongs to another user."
                )
            return record

    def complete_turn(self, session_id: str, cost_inr: float) -> SessionRecord:
        """Increment turn count and cumulative cost for a completed turn."""

        with self._lock:
            record = self._sessions[session_id]
            updated = replace(
                record,
                turn_count=record.turn_count + 1,
                cumulative_cost_inr=record.cumulative_cost_inr + cost_inr,
            )
            self._sessions[session_id] = updated
            return updated

    def clear(self) -> None:
        """Remove all sessions (primarily useful for tests)."""

        with self._lock:
            self._sessions.clear()
