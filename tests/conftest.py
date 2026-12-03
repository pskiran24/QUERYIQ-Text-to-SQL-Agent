import pytest
from fastapi.testclient import TestClient

from backend.api.main import app


@pytest.fixture
def api_client():
    return TestClient(app)


@pytest.fixture
def sample_question():
    return "How many orders were placed in each order status?"


@pytest.fixture
def sample_query_response():
    return {
        "success": True,
        "question": "How many orders were placed in each order status?",
        "sql": (
            "SELECT OrderStatus, COUNT(DISTINCT OrderKey) AS TotalOrders "
            "FROM FactOrders GROUP BY OrderStatus"
        ),
        "results": {
            "columns": ["OrderStatus", "TotalOrders"],
            "rows": [
                {"OrderStatus": "Delivered", "TotalOrders": 3927},
                {"OrderStatus": "Shipped", "TotalOrders": 483},
            ],
            "row_count": 2,
            "truncated": False,
        },
        "execution": {
            "execution_time_ms": 15.5,
            "error": None,
        },
        "generation": {
            "attempts": 1,
            "validation": {
                "structural_validation": {"valid": True},
                "semantic_validation": {
                    "valid": True,
                    "intent": "orders_by_status",
                },
            },
        },
        "error": None,
    }
