from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from backend.database.query_executor import execute_sql


SAMPLE_SQL = "SELECT OrderStatus FROM FactOrders"


def create_mock_database(row_count=2):
    connection = MagicMock()
    dbapi_connection = MagicMock()
    dbapi_connection.timeout = 30

    connection.connection.driver_connection = dbapi_connection

    transaction = MagicMock()
    connection.begin.return_value = transaction

    rows = [
        SimpleNamespace(_mapping={"OrderStatus": f"Status_{i}"})
        for i in range(row_count)
    ]

    result = MagicMock()
    result.returns_rows = True
    result.keys.return_value = ["OrderStatus"]
    result.fetchmany.return_value = rows

    connection.execute.return_value = result

    return connection, dbapi_connection, transaction, result


def valid_sql():
    return {"valid": True, "sql": SAMPLE_SQL, "errors": []}


def test_execute_sql_success():
    connection, dbapi, transaction, result = create_mock_database(2)

    with (
        patch("backend.database.query_executor.validate_sql", return_value=valid_sql()),
        patch("backend.database.query_executor.engine.connect", return_value=connection),
    ):
        response = execute_sql(SAMPLE_SQL)

    assert response["success"] is True
    assert response["row_count"] == 2
    assert response["columns"] == ["OrderStatus"]
    assert response["truncated"] is False
    assert response["error"] is None

    result.fetchmany.assert_called_once_with(1001)
    result.close.assert_called_once()
    transaction.rollback.assert_called_once()
    connection.close.assert_called_once()

    # Original timeout must be restored.
    assert dbapi.timeout == 30


def test_execute_sql_rejects_invalid_sql_before_database_access():
    connection = MagicMock()

    with (
        patch(
            "backend.database.query_executor.validate_sql",
            return_value={
                "valid": False,
                "sql": None,
                "errors": ["Unauthorized table"],
            },
        ),
        patch(
            "backend.database.query_executor.engine.connect",
            return_value=connection,
        ) as mock_connect,
    ):
        response = execute_sql(SAMPLE_SQL)

    assert response["success"] is False
    assert "SQL validation failed" in response["error"]
    mock_connect.assert_not_called()


@pytest.mark.parametrize(
    "sql,max_rows,timeout",
    [
        ("", 1000, 30),
        (SAMPLE_SQL, 0, 30),
        (SAMPLE_SQL, 5001, 30),
        (SAMPLE_SQL, True, 30),
        (SAMPLE_SQL, 1000, 0),
        (SAMPLE_SQL, 1000, 301),
        (SAMPLE_SQL, 1000, True),
    ],
)
def test_execute_sql_rejects_invalid_inputs(sql, max_rows, timeout):
    with patch(
        "backend.database.query_executor.engine.connect"
    ) as mock_connect:
        response = execute_sql(
            sql,
            max_rows=max_rows,
            timeout_seconds=timeout,
        )

    assert response["success"] is False
    assert response["error"] is not None
    mock_connect.assert_not_called()


def test_execute_sql_detects_row_truncation():
    connection, dbapi, transaction, result = create_mock_database(4)

    with (
        patch("backend.database.query_executor.validate_sql", return_value=valid_sql()),
        patch("backend.database.query_executor.engine.connect", return_value=connection),
    ):
        response = execute_sql(SAMPLE_SQL, max_rows=3)

    assert response["success"] is True
    assert response["row_count"] == 3
    assert response["truncated"] is True

    result.fetchmany.assert_called_once_with(4)
    result.close.assert_called_once()
    transaction.rollback.assert_called_once()
    connection.close.assert_called_once()
    assert dbapi.timeout == 30


def test_execute_sql_handles_database_error_and_cleans_up():
    connection, dbapi, transaction, result = create_mock_database(2)
    connection.execute.side_effect = RuntimeError("Simulated database failure")

    with (
        patch("backend.database.query_executor.validate_sql", return_value=valid_sql()),
        patch("backend.database.query_executor.engine.connect", return_value=connection),
    ):
        response = execute_sql(SAMPLE_SQL, timeout_seconds=60)

    assert response["success"] is False
    assert "Simulated database failure" in response["error"]

    transaction.rollback.assert_called_once()
    connection.close.assert_called_once()

    # Timeout must be restored even after execution fails.
    assert dbapi.timeout == 30


def test_execute_sql_applies_requested_timeout():
    connection, dbapi, transaction, result = create_mock_database(1)

    with (
        patch("backend.database.query_executor.validate_sql", return_value=valid_sql()),
        patch("backend.database.query_executor.engine.connect", return_value=connection),
    ):
        response = execute_sql(SAMPLE_SQL, timeout_seconds=60)

    assert response["success"] is True
    assert dbapi.timeout == 30


def test_execute_sql_handles_query_without_result_set():
    connection, dbapi, transaction, result = create_mock_database(0)
    result.returns_rows = False

    with (
        patch("backend.database.query_executor.validate_sql", return_value=valid_sql()),
        patch("backend.database.query_executor.engine.connect", return_value=connection),
    ):
        response = execute_sql(SAMPLE_SQL)

    assert response["success"] is False
    assert "did not return a result set" in response["error"]

    result.close.assert_called_once()
    transaction.rollback.assert_called_once()
    connection.close.assert_called_once()
    assert dbapi.timeout == 30
