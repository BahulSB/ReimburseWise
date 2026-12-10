"""Focused tests for the Stage 5 prototype chat endpoint."""

import pytest
from fastapi.testclient import TestClient

from backend.integrations import mock_rag
from backend.main import app, session_store
from backend.schemas import RoleTier

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_sessions() -> None:
    session_store.clear()
    yield
    session_store.clear()


def post_chat(
    *,
    session_id: str = "session-1",
    user_id: str = "user-1",
    body_role: str = "intern",
    header_role: str | None = "intern",
    query: str = "What is the travel policy?",
    mode: str = "optimized_b4",
):
    headers = {} if header_role is None else {"X-Role-Tier": header_role}
    return client.post(
        "/api/chat",
        headers=headers,
        json={
            "session_id": session_id,
            "user_id": user_id,
            "role_tier": body_role,
            "query": query,
            "mode": mode,
        },
    )


def test_successful_chat_request() -> None:
    response = post_chat()

    assert response.status_code == 200
    payload = response.json()
    assert payload["session_id"] == "session-1"
    assert payload["turn_number"] == 1
    assert payload["route_taken"] == "small_llm"
    assert payload["answer"].startswith("[MOCK/DEMO]")
    assert payload["cost_breakdown"]["total_cost_inr"] > 0
    assert payload["cumulative_session_cost_inr"] == pytest.approx(
        payload["cost_breakdown"]["total_cost_inr"]
    )

    record = session_store.get_or_create(
        "session-1", "user-1", RoleTier.INTERN
    )
    assert record.turn_count == 1


def test_both_modes_and_tiered_routing() -> None:
    baseline = post_chat(
        session_id="baseline-session",
        mode="baseline_b0",
        body_role="executive",
        header_role="executive",
    )
    optimized_intern = post_chat(
        session_id="optimized-intern",
        mode="optimized_b4",
        body_role="intern",
        header_role="intern",
    )
    optimized_executive = post_chat(
        session_id="optimized-executive",
        mode="optimized_b4",
        body_role="executive",
        header_role="executive",
    )

    assert baseline.status_code == 200
    assert baseline.json()["route_taken"] == "large_llm"
    assert optimized_intern.json()["route_taken"] == "small_llm"
    assert optimized_executive.json()["route_taken"] == "large_llm"
    assert optimized_intern.json()["rewritten_query"].startswith(
        "Mock rewritten query:"
    )
    assert baseline.json()["cost_breakdown"]["total_cost_inr"] > (
        optimized_intern.json()["cost_breakdown"]["total_cost_inr"]
    )


def test_role_validation_and_mismatch() -> None:
    assert post_chat(header_role=None).status_code == 401
    assert post_chat(header_role="not-a-role").status_code == 422
    mismatch = post_chat(body_role="intern", header_role="full_time")
    assert mismatch.status_code == 403


def test_pii_is_masked_before_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, str] = {}
    real_run_rag_pipeline = mock_rag.run_rag_pipeline

    def fake_run_rag_pipeline(*, query: str, mode: str, role_tier: RoleTier):
        captured["query"] = query
        return real_run_rag_pipeline(
            query=query,
            mode=mode,
            role_tier=role_tier,
        )

    monkeypatch.setattr("backend.main.run_rag_pipeline", fake_run_rag_pipeline)

    response = post_chat(
        query="Email alice@example.com or call 9876543210 about my claim."
    )

    assert response.status_code == 200
    assert captured["query"] == (
        "Email [MASKED] or call [MASKED] about my claim."
    )
    assert "alice@example.com" not in captured["query"]
    assert "9876543210" not in captured["query"]


def test_session_turn_limit_escalates() -> None:
    for _ in range(15):
        response = post_chat()
        assert response.status_code == 200
        assert response.json()["route_taken"] != "hr_escalation"

    escalated = post_chat()

    assert escalated.status_code == 200
    payload = escalated.json()
    assert payload["turn_number"] == 16
    assert payload["route_taken"] == "hr_escalation"
    assert payload["citations"] == []


def test_session_cost_limit_escalates() -> None:
    session_store.get_or_create("cost-session", "user-1", RoleTier.INTERN)
    session_store.complete_turn("cost-session", 5.01)

    escalated = post_chat(session_id="cost-session")

    assert escalated.status_code == 200
    payload = escalated.json()
    assert payload["route_taken"] == "hr_escalation"
    assert payload["cumulative_session_cost_inr"] > 5.00


def test_session_ownership_is_enforced() -> None:
    first = post_chat(session_id="owned-session", user_id="user-1")
    other_user = post_chat(session_id="owned-session", user_id="user-2")

    assert first.status_code == 200
    assert other_user.status_code == 403


def test_health_endpoint_still_works() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
