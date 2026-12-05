from __future__ import annotations

from fastapi.testclient import TestClient


def test_missing_token_returns_401(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 401
    body = resp.json()
    assert body["error"]["code"] == "UNAUTHORIZED"


def test_invalid_token_returns_401(client: TestClient) -> None:
    resp = client.get("/api/v1/health", headers={"X-App-Token": "wrong-token"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"


def test_disallowed_origin_returns_403(client: TestClient, auth_headers: dict[str, str]) -> None:
    headers = {**auth_headers, "Origin": "https://evil.example.com"}
    resp = client.get("/api/v1/health", headers=headers)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN_ORIGIN"


def test_disallowed_host_returns_403(client: TestClient, auth_headers: dict[str, str]) -> None:
    headers = {**auth_headers, "Host": "evil.example.com:8000"}
    resp = client.get("/api/v1/health", headers=headers)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN_ORIGIN"


def test_health_and_capabilities_do_not_leak_secrets_or_paths(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    health_resp = client.get("/api/v1/health", headers=auth_headers)
    assert health_resp.status_code == 200
    health_data = health_resp.json()
    assert health_data["status"] == "ok"
    assert health_data["database"] == "ok"
    assert health_data["worker"]["workers_online"] == 1

    caps_resp = client.get("/api/v1/system/capabilities", headers=auth_headers)
    assert caps_resp.status_code == 200
    raw = caps_resp.text
    assert "sk-secret-must-never-leak" not in raw
    assert "data_root" not in raw
    assert "C:\\" not in raw
    caps = caps_resp.json()
    assert "openai" in caps["translation_providers_configured"]
