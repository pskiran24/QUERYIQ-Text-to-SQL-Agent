
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import main
from backend.api.main import app


client = TestClient(app)

TEST_API_KEY = "queryiq-test-key-123456789"


def get_auth_headers():
    return {"X-API-Key": TEST_API_KEY}


# ============================================================
# PUBLIC ENDPOINT TESTS
# ============================================================

def test_root_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["version"] == "1.2.0"


def test_health_endpoint_database_connected():
    with patch("backend.api.main.engine.connect") as mock_connect:
        mock_connection = (
            mock_connect.return_value.__enter__.return_value
        )
        mock_connection.execute.return_value = None

        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


# ============================================================
# AUTHENTICATION TESTS
# ============================================================

def test_query_endpoint_rejects_missing_api_key(monkeypatch):
    monkeypatch.setattr(
        main,
        "QUERYIQ_API_KEY",
        TEST_API_KEY,
    )

    response = client.post(
        "/api/query",
        json={"question": "Show total revenue"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or missing API key."


def test_query_endpoint_rejects_invalid_api_key(monkeypatch):
    monkeypatch.setattr(
        main,
        "QUERYIQ_API_KEY",
        TEST_API_KEY,
    )

    response = client.post(
        "/api/query",
        headers={"X-API-Key": "wrong-api-key"},
        json={"question": "Show total revenue"},
    )

    assert response.status_code == 401


def test_query_endpoint_rejects_unconfigured_api_key(monkeypatch):
    monkeypatch.setattr(
        main,
        "QUERYIQ_API_KEY",
        "",
    )

    response = client.post(
        "/api/query",
        headers=get_auth_headers(),
        json={"question": "Show total revenue"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "API authentication is not configured."
    )


# ============================================================
# QUERY ENDPOINT TESTS
# ============================================================

def test_query_endpoint_success(
    sample_query_response,
    monkeypatch,
):
    monkeypatch.setattr(
        main,
        "QUERYIQ_API_KEY",
        TEST_API_KEY,
    )

    with patch(
        "backend.api.main.run_query",
        return_value=sample_query_response,
    ) as mock_run_query:

        response = client.post(
            "/api/query",
            headers=get_auth_headers(),
            json={
                "question": (
                    "How many orders were placed "
                    "in each order status?"
                ),
                "max_rows": 1000,
                "timeout_seconds": 30,
            },
        )

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert len(response.json()["results"]["rows"]) == 2

    mock_run_query.assert_called_once()


def test_query_endpoint_rejects_short_question(monkeypatch):
    monkeypatch.setattr(
        main,
        "QUERYIQ_API_KEY",
        TEST_API_KEY,
    )

    response = client.post(
        "/api/query",
        headers=get_auth_headers(),
        json={"question": "Hi"},
    )

    assert response.status_code == 422


def test_query_endpoint_rejects_invalid_max_rows(monkeypatch):
    monkeypatch.setattr(
        main,
        "QUERYIQ_API_KEY",
        TEST_API_KEY,
    )

    response = client.post(
        "/api/query",
        headers=get_auth_headers(),
        json={
            "question": "Show total revenue",
            "max_rows": 0,
        },
    )

    assert response.status_code == 422


def test_query_endpoint_rejects_invalid_timeout(monkeypatch):
    monkeypatch.setattr(
        main,
        "QUERYIQ_API_KEY",
        TEST_API_KEY,
    )

    response = client.post(
        "/api/query",
        headers=get_auth_headers(),
        json={
            "question": "Show total revenue",
            "timeout_seconds": 500,
        },
    )

    assert response.status_code == 422
