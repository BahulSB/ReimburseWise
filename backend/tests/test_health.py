"""Tests for the Stage 1 application health endpoint."""

from fastapi.testclient import TestClient

from backend.config import get_settings
from backend.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    settings = get_settings()

    response = client.get(settings.health_url)

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }
