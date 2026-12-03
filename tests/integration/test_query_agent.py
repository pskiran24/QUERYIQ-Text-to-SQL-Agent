from unittest.mock import patch

from backend.agent.query_agent import run_query


SAMPLE_SQL = (
    "SELECT OrderStatus, COUNT(DISTINCT OrderKey) AS TotalOrders "
    "FROM FactOrders GROUP BY OrderStatus"
)


def successful_generation():
    return {
        "success": True,
        "sql": SAMPLE_SQL,
        "attempts": 1,
        "validation": {
            "structural_validation": {"valid": True},
            "semantic_validation": {
                "valid": True,
                "intent": "orders_by_status",
            },
        },
    }


def successful_execution():
    return {
        "success": True,
        "columns": ["OrderStatus", "TotalOrders"],
        "rows": [
            {"OrderStatus": "Delivered", "TotalOrders": 3927},
            {"OrderStatus": "Shipped", "TotalOrders": 483},
        ],
        "row_count": 2,
        "truncated": False,
        "execution_time_ms": 15.5,
        "error": None,
    }


def test_run_query_success():
    with (
        patch(
            "backend.agent.query_agent.generate_sql",
            return_value=successful_generation(),
        ) as mock_generate,
        patch(
            "backend.agent.query_agent.execute_sql",
            return_value=successful_execution(),
        ) as mock_execute,
    ):
        response = run_query(
            "How many orders were placed in each order status?"
        )

    assert response["success"] is True
    assert response["sql"] == SAMPLE_SQL
    assert response["results"]["row_count"] == 2
    assert len(response["results"]["rows"]) == 2
    assert response["error"] is None

    mock_generate.assert_called_once()
    mock_execute.assert_called_once_with(
        sql=SAMPLE_SQL,
        max_rows=1000,
        timeout_seconds=30,
    )


def test_run_query_generation_failure():
    failed_generation = {
        "success": False,
        "sql": None,
        "attempts": 3,
        "error": "SQL validation failed.",
    }

    with (
        patch(
            "backend.agent.query_agent.generate_sql",
            return_value=failed_generation,
        ),
        patch(
            "backend.agent.query_agent.execute_sql",
        ) as mock_execute,
    ):
        response = run_query("Show invalid business data")

    assert response["success"] is False
    assert response["sql"] is None
    assert response["execution"] is None
    assert response["results"] is None
    assert response["error"] == "SQL generation or validation failed."

    mock_execute.assert_not_called()


def test_run_query_execution_failure():
    failed_execution = {
        "success": False,
        "columns": [],
        "rows": [],
        "row_count": 0,
        "truncated": False,
        "execution_time_ms": 10.0,
        "error": "SQL execution timed out.",
    }

    with (
        patch(
            "backend.agent.query_agent.generate_sql",
            return_value=successful_generation(),
        ),
        patch(
            "backend.agent.query_agent.execute_sql",
            return_value=failed_execution,
        ),
    ):
        response = run_query("Show total orders")

    assert response["success"] is False
    assert response["sql"] == SAMPLE_SQL
    assert response["results"] is None
    assert response["execution"]["success"] is False
    assert response["error"] == "SQL execution timed out."


def test_run_query_passes_execution_parameters():
    with (
        patch(
            "backend.agent.query_agent.generate_sql",
            return_value=successful_generation(),
        ),
        patch(
            "backend.agent.query_agent.execute_sql",
            return_value=successful_execution(),
        ) as mock_execute,
    ):
        response = run_query(
            "Show total orders",
            max_rows=500,
            timeout_seconds=60,
        )

    assert response["success"] is True

    mock_execute.assert_called_once_with(
        sql=SAMPLE_SQL,
        max_rows=500,
        timeout_seconds=60,
    )
