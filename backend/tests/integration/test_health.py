import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration


def test_liveness_returns_alive(client: TestClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_readiness_returns_ready_after_migrations_applied(client: TestClient) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readiness_echoes_client_supplied_correlation_id(client: TestClient) -> None:
    response = client.get("/health/ready", headers={"X-Correlation-Id": "test-correlation-id"})

    assert response.headers["x-correlation-id"] == "test-correlation-id"


def test_liveness_generates_correlation_id_when_absent(client: TestClient) -> None:
    response = client.get("/health/live")

    assert "x-correlation-id" in {key.lower() for key in response.headers}
