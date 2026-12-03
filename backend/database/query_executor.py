
import time
import traceback
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.database.connection import engine
from backend.sql.validator import validate_sql


# ============================================================
# CONFIGURATION
# ============================================================

DEFAULT_QUERY_TIMEOUT = 30
DEFAULT_MAX_ROWS = 1000
MAX_ALLOWED_ROWS = 5000


# ============================================================
# FAILURE RESPONSE
# ============================================================

def failure_result(
    error: str,
    start_time: float,
) -> dict[str, Any]:

    return {
        "success": False,
        "columns": [],
        "rows": [],
        "row_count": 0,
        "truncated": False,
        "max_rows": DEFAULT_MAX_ROWS,
        "execution_time_ms": round(
            (time.perf_counter() - start_time) * 1000,
            2,
        ),
        "error": error,
    }


# ============================================================
# SQL EXECUTOR
# ============================================================

def execute_sql(
    sql: str,
    max_rows: int = DEFAULT_MAX_ROWS,
    timeout_seconds: int = DEFAULT_QUERY_TIMEOUT,
) -> dict[str, Any]:

    start_time = time.perf_counter()

    connection = None
    transaction = None

    dbapi_connection = None
    original_timeout = None
    timeout_changed = False

    result = None

    # --------------------------------------------------------
    # 1. Validate input
    # --------------------------------------------------------

    if not isinstance(sql, str) or not sql.strip():
        return failure_result(
            "SQL query cannot be empty.",
            start_time,
        )

    if (
        not isinstance(max_rows, int)
        or isinstance(max_rows, bool)
        or not 1 <= max_rows <= MAX_ALLOWED_ROWS
    ):
        return failure_result(
            f"max_rows must be between 1 and {MAX_ALLOWED_ROWS}.",
            start_time,
        )

    if (
        not isinstance(timeout_seconds, int)
        or isinstance(timeout_seconds, bool)
        or not 1 <= timeout_seconds <= 300
    ):
        return failure_result(
            "timeout_seconds must be between 1 and 300.",
            start_time,
        )

    # --------------------------------------------------------
    # 2. Structural SQL validation
    # --------------------------------------------------------

    try:

        validation = validate_sql(sql)

        if not validation.get("valid", False):

            errors = validation.get("errors", [])

            return failure_result(
                "SQL validation failed: " + "; ".join(errors),
                start_time,
            )

        validated_sql = validation.get("sql")

        if not validated_sql:
            return failure_result(
                "Validator did not return SQL.",
                start_time,
            )

    except Exception as error:

        print("\nSQL VALIDATION ERROR:")
        traceback.print_exc()

        return failure_result(
            f"{type(error).__name__}: {error}",
            start_time,
        )

    # --------------------------------------------------------
    # 3. Execute SQL
    # --------------------------------------------------------

    try:

        # Open SQLAlchemy connection.
        connection = engine.connect()

        # ----------------------------------------------------
        # 3.1 Configure pyodbc query timeout
        # ----------------------------------------------------

        # SQLAlchemy 2.x exposes the underlying DBAPI
        # connection through driver_connection.

        dbapi_connection = (
            connection.connection.driver_connection
        )

        original_timeout = dbapi_connection.timeout

        dbapi_connection.timeout = timeout_seconds

        timeout_changed = True

        # ----------------------------------------------------
        # 3.2 Begin transaction
        # ----------------------------------------------------

        transaction = connection.begin()

        # ----------------------------------------------------
        # 3.3 Execute validated SELECT
        # ----------------------------------------------------

        result = connection.execute(
            text(validated_sql)
        )

        if not result.returns_rows:

            result.close()
            result = None

            return failure_result(
                "The query did not return a result set.",
                start_time,
            )

        # ----------------------------------------------------
        # 3.4 Extract columns and rows
        # ----------------------------------------------------

        columns = list(result.keys())

        fetched_rows = result.fetchmany(max_rows + 1)

        truncated = len(fetched_rows) > max_rows

        fetched_rows = fetched_rows[:max_rows]

        rows = [
            dict(row._mapping)
            for row in fetched_rows
        ]

        result.close()
        result = None

        # ----------------------------------------------------
        # 3.5 Roll back transaction
        # ----------------------------------------------------

        transaction.rollback()
        transaction = None

        elapsed_ms = round(
            (time.perf_counter() - start_time) * 1000,
            2,
        )

        return {
            "success": True,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "truncated": truncated,
            "max_rows": max_rows,
            "execution_time_ms": elapsed_ms,
            "error": None,
        }

    except SQLAlchemyError as error:

        print("\nDATABASE EXECUTION ERROR:")
        traceback.print_exc()

        return failure_result(
            f"{type(error).__name__}: {error}",
            start_time,
        )

    except Exception as error:

        print("\nUNEXPECTED EXECUTION ERROR:")
        traceback.print_exc()

        return failure_result(
            f"{type(error).__name__}: {error}",
            start_time,
        )

    finally:

        # ----------------------------------------------------
        # 4. Cleanup
        # ----------------------------------------------------

        if result is not None:
            try:
                result.close()
            except Exception:
                pass

        if transaction is not None:
            try:
                transaction.rollback()
            except Exception:
                traceback.print_exc()

        # Restore the original connection timeout.
        if timeout_changed and dbapi_connection is not None:

            try:
                dbapi_connection.timeout = original_timeout
            except Exception:
                traceback.print_exc()

        if connection is not None:
            connection.close()


# ============================================================
# TEST EXECUTION
# ============================================================

if __name__ == "__main__":

    test_queries = [

        (
            "Orders by status",
            """
            SELECT
                o.OrderStatus,
                COUNT(DISTINCT o.OrderKey) AS TotalOrders
            FROM dbo.FactOrders AS o
            GROUP BY o.OrderStatus
            ORDER BY TotalOrders DESC
            """,
        ),

        (
            "Monthly recorded revenue",
            """
            SELECT
                d.CalendarYear,
                d.MonthNumber,
                d.MonthName,
                SUM(oi.LineRevenue) AS TotalRecordedRevenue
            FROM dbo.FactOrderItems AS oi
            INNER JOIN dbo.FactOrders AS o
                ON oi.OrderKey = o.OrderKey
            INNER JOIN dbo.DimDate AS d
                ON o.OrderDateKey = d.DateKey
            GROUP BY
                d.CalendarYear,
                d.MonthNumber,
                d.MonthName
            ORDER BY
                d.CalendarYear,
                d.MonthNumber
            """,
        ),

    ]

    print("\n" + "=" * 65)
    print("SQL QUERY EXECUTOR TESTS")
    print("=" * 65)

    for name, query in test_queries:

        print("\n" + "=" * 65)
        print(f"TEST: {name}")
        print("=" * 65)

        output = execute_sql(query)

        print(f"\nSuccess: {output['success']}")
        print(f"Rows returned: {output['row_count']}")
        print(f"Execution time: {output['execution_time_ms']} ms")
        print(f"Truncated: {output['truncated']}")

        if output["success"]:

            print("\nColumns:")
            print(output["columns"])

            print("\nFirst five rows:")

            for row in output["rows"][:5]:
                print(row)

        else:

            print("\nExecution failed:")
            print(output["error"])

    print("\n" + "=" * 65)
    print("QUERY EXECUTOR TEST COMPLETED")
    print("=" * 65)
