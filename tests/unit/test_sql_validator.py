import pytest

from backend.sql.validator import (
    clean_sql_response,
    parse_sql,
    validate_sql,
)


# ============================================================
# VALID SQL
# ============================================================

@pytest.mark.parametrize(
    "sql",
    [
        """
        SELECT
            o.OrderStatus,
            COUNT(DISTINCT o.OrderKey) AS TotalOrders
        FROM dbo.FactOrders AS o
        GROUP BY o.OrderStatus
        """,
        """
        SELECT
            d.CalendarYear,
            d.MonthNumber,
            d.MonthName,
            SUM(oi.LineRevenue) AS TotalRevenue
        FROM dbo.FactOrderItems AS oi
        JOIN dbo.FactOrders AS o
            ON oi.OrderKey = o.OrderKey
        JOIN dbo.DimDate AS d
            ON o.OrderDateKey = d.DateKey
        GROUP BY
            d.CalendarYear,
            d.MonthNumber,
            d.MonthName
        ORDER BY
            d.CalendarYear,
            d.MonthNumber
        """,
        """
        SELECT TOP 10
            p.Brand,
            SUM(oi.LineRevenue) AS TotalRevenue
        FROM dbo.DimProduct AS p
        JOIN dbo.FactOrderItems AS oi
            ON p.ProductKey = oi.ProductKey
        GROUP BY p.Brand
        ORDER BY TotalRevenue DESC
        """,
        """
        SELECT
            o.OrderStatus,
            COUNT(*) AS TotalOrders
        FROM dbo.FactOrders AS o
        WHERE o.OrderStatus = 'Delivered'
        GROUP BY o.OrderStatus
        """,
    ],
)
def test_valid_select_queries(sql):
    result = validate_sql(sql)

    assert result["valid"] is True
    assert result["errors"] == []


# ============================================================
# INPUT AND OUTPUT NORMALIZATION
# ============================================================

def test_empty_sql_is_rejected():
    result = validate_sql("")

    assert result["valid"] is False
    assert "cannot be empty" in result["errors"][0]


def test_whitespace_sql_is_rejected():
    result = validate_sql("   ")

    assert result["valid"] is False


def test_non_string_sql_is_rejected():
    result = validate_sql(None)

    assert result["valid"] is False


def test_unable_to_generate_sql_is_rejected():
    result = validate_sql("UNABLE_TO_GENERATE_SQL")

    assert result["valid"] is False
    assert "could not generate SQL" in result["errors"][0]


def test_markdown_sql_fence_is_cleaned():
    sql = """
    ```sql
    SELECT o.OrderStatus
    FROM dbo.FactOrders AS o
    ```
    """

    result = validate_sql(sql)

    assert result["valid"] is True
    assert "```" not in result["sql"]


def test_clean_sql_response_removes_markdown():
    sql = "```sql\nSELECT 1\n```"

    cleaned = clean_sql_response(sql)

    assert cleaned == "SELECT 1"


# ============================================================
# SQL PARSING
# ============================================================

def test_parse_sql_valid_statement():
    tree, errors = parse_sql(
        "SELECT OrderStatus FROM dbo.FactOrders"
    )

    assert tree is not None
    assert errors == []


def test_parse_sql_rejects_multiple_statements():
    tree, errors = parse_sql(
        "SELECT OrderStatus FROM dbo.FactOrders; "
        "SELECT OrderKey FROM dbo.FactOrders;"
    )

    assert tree is None
    assert any("Exactly one SQL statement" in e for e in errors)


def test_parse_sql_rejects_invalid_syntax():
    tree, errors = parse_sql(
        "SELECT FROM WHERE"
    )

    assert tree is None
    assert errors


# ============================================================
# READ-ONLY SECURITY
# ============================================================

@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM dbo.FactOrders",
        "UPDATE dbo.FactOrders SET OrderStatus = 'Test'",
        "INSERT INTO dbo.FactOrders (OrderID) VALUES ('TEST')",
        "DROP TABLE dbo.FactOrders",
        "ALTER TABLE dbo.FactOrders ADD TestColumn INT",
        "CREATE TABLE dbo.TestTable (ID INT)",
        "MERGE dbo.FactOrders AS target USING dbo.FactOrders AS source "
        "ON target.OrderKey = source.OrderKey "
        "WHEN MATCHED THEN DELETE",
    ],
)
def test_data_modification_statements_are_rejected(sql):
    result = validate_sql(sql)

    assert result["valid"] is False


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM dbo.Users",
        "SELECT * FROM sys.tables",
        "SELECT * FROM INFORMATION_SCHEMA.TABLES",
    ],
)
def test_unauthorized_tables_are_rejected(sql):
    result = validate_sql(sql)

    assert result["valid"] is False


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM Sales.FactOrders",
        "SELECT * FROM sys.tables",
    ],
)
def test_unauthorized_schemas_are_rejected(sql):
    result = validate_sql(sql)

    assert result["valid"] is False


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT OPENROWSET('SQLNCLI', 'Server=localhost', "
        "'SELECT 1') AS Result",
        "SELECT OPENQUERY(ServerName, 'SELECT 1') AS Result",
        "SELECT OPENDATASOURCE('SQLNCLI', 'Server=localhost')."
        "master.sys.tables",
        "SELECT XP_CMDSHELL('dir')",
    ],
)
def test_forbidden_external_functions_are_rejected(sql):
    result = validate_sql(sql)

    assert result["valid"] is False


@pytest.mark.parametrize(
    "sql",
    [
        "EXEC sp_help",
        "WAITFOR DELAY '00:00:01'",
        "BACKUP DATABASE FashionRetailDB TO DISK = 'test.bak'",
        "RESTORE DATABASE FashionRetailDB FROM DISK = 'test.bak'",
        "DBCC CHECKDB",
        "SHUTDOWN",
    ],
)
def test_forbidden_sql_server_commands_are_rejected(sql):
    result = validate_sql(sql)

    assert result["valid"] is False


def test_temporary_table_is_rejected():
    result = validate_sql(
        "SELECT * FROM #TemporaryOrders"
    )

    assert result["valid"] is False


# ============================================================
# COLUMN VALIDATION
# ============================================================

def test_invalid_column_is_rejected():
    result = validate_sql(
        """
        SELECT o.InvalidColumn
        FROM dbo.FactOrders AS o
        """
    )

    assert result["valid"] is False
    assert any("Invalid column" in e for e in result["errors"])


def test_invalid_alias_is_rejected():
    result = validate_sql(
        """
        SELECT x.OrderKey
        FROM dbo.FactOrders AS o
        """
    )

    assert result["valid"] is False
    assert any("Unknown table alias" in e for e in result["errors"])


def test_original_table_name_after_alias_is_rejected():
    result = validate_sql(
        """
        SELECT FactOrderItems.LineRevenue
        FROM dbo.FactOrderItems AS oi
        """
    )

    assert result["valid"] is False


def test_ambiguous_unqualified_column_is_rejected():
    result = validate_sql(
        """
        SELECT OrderKey
        FROM dbo.FactOrders AS o
        JOIN dbo.FactOrderItems AS oi
            ON o.OrderKey = oi.OrderKey
        """
    )

    assert result["valid"] is False
    assert any("Ambiguous" in e for e in result["errors"])


def test_unknown_unqualified_column_is_rejected():
    result = validate_sql(
        """
        SELECT UnknownColumn
        FROM dbo.FactOrders
        """
    )

    assert result["valid"] is False
    assert any("Unknown column" in e for e in result["errors"])


def test_order_by_output_alias_is_allowed():
    result = validate_sql(
        """
        SELECT
            OrderStatus,
            COUNT(*) AS TotalOrders
        FROM dbo.FactOrders
        GROUP BY OrderStatus
        ORDER BY TotalOrders DESC
        """
    )

    assert result["valid"] is True


# ============================================================
# CTE AND SUBQUERY VALIDATION
# ============================================================

def test_valid_cte_is_allowed():
    result = validate_sql(
        """
        WITH OrderSummary AS (
            SELECT
                fo.CustomerKey,
                COUNT(DISTINCT fo.OrderKey) AS TotalOrders
            FROM dbo.FactOrders AS fo
            GROUP BY fo.CustomerKey
        )
        SELECT
            os.CustomerKey,
            os.TotalOrders
        FROM OrderSummary AS os
        """
    )

    assert result["valid"] is True


def test_valid_derived_table_is_allowed():
    result = validate_sql(
        """
        SELECT
            summary.CustomerKey,
            summary.TotalOrders
        FROM (
            SELECT
                CustomerKey,
                COUNT(*) AS TotalOrders
            FROM dbo.FactOrders
            GROUP BY CustomerKey
        ) AS summary
        """
    )

    assert result["valid"] is True


def test_invalid_column_in_cte_is_rejected():
    result = validate_sql(
        """
        WITH OrderSummary AS (
            SELECT
                fo.CustomerKey,
                COUNT(*) AS TotalOrders
            FROM dbo.FactOrders AS fo
            GROUP BY fo.CustomerKey
        )
        SELECT
            os.InvalidColumn
        FROM OrderSummary AS os
        """
    )

    assert result["valid"] is False


# ============================================================
# MULTIPLE STATEMENT PROTECTION
# ============================================================

def test_select_followed_by_delete_is_rejected():
    result = validate_sql(
        """
        SELECT OrderKey FROM dbo.FactOrders;
        DELETE FROM dbo.FactOrders;
        """
    )

    assert result["valid"] is False
    assert any("Exactly one SQL statement" in e for e in result["errors"])


def test_select_into_is_rejected():
    result = validate_sql(
        """
        SELECT OrderKey
        INTO dbo.TestTable
        FROM dbo.FactOrders
        """
    )

    assert result["valid"] is False


