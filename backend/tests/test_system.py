from fastapi.testclient import TestClient


def test_liveness(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "Meridian Expense POC"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-request-id"]


def test_readiness_checks_database(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "connected"}


def test_system_info_uses_service_and_repository(client: TestClient) -> None:
    response = client.get("/api/v1/system/info")
    payload = response.json()
    assert response.status_code == 200
    assert payload["version"] == "1.4.0"
    assert payload["reference_counts"]["employees"] >= 1
    assert payload["reference_counts"]["policy_rules"] >= 4
    assert payload["reference_counts"]["expenses"] >= 0
    assert len(payload["workflow"]) == 11
