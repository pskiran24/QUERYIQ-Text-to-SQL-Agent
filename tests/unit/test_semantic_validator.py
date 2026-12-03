import pytest

from backend.sql.semantic_validator import (
    detect_question_intent,
    normalize_question,
    parse_query,
    validate_semantic_query,
)


# ------------------------------------------------------------
# 1. QUESTION NORMALIZATION AND INTENT DETECTION
# ------------------------------------------------------------

@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How many orders were placed in each order status?", "orders_by_status"),
        ("Show me the order status breakdown", "orders_by_status"),
        ("Top 10 brands by revenue", "top_brands_by_revenue"),
        ("Which brands have the highest sales?", "top_brands_by_revenue"),
        ("Show monthly revenue", "monthly_revenue"),
        ("Revenue by month", "monthly_revenue"),
        ("Revenue for delivered orders", "delivered_revenue"),
        ("What was the total recorded revenue?", "total_recorded_revenue"),
        ("What were the total sales?", "total_recorded_revenue"),
        ("Show customer names", "general"),
    ],
)
def test_detect_question_intent(question, expected):
    assert detect_question_intent(question) == expected


def test_normalize_question():
    assert normalize_question("  TOTAL   Revenue  ") == "total revenue"


# ------------------------------------------------------------
# 2. VALID BUSINESS QUERIES
# ------------------------------------------------------------

VALID_QUERIES = [
    (
        "Total recorded revenue",
        "What was the total recorded revenue?",
        """
        SELECT SUM(foi.LineRevenue) AS TotalRevenue
        FROM dbo.FactOrderItems AS foi;
        """,
        "total_recorded_revenue",
    ),
    (
        "Delivered-order revenue",
        "What was the delivered-order revenue?",
        """
        SELECT SUM(foi.LineRevenue) AS DeliveredRevenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        WHERE fo.OrderStatus = 'Delivered';
        """,
        "delivered_revenue",
    ),
    (
        "Monthly revenue",
        "What was the total recorded revenue by month?",
        """
        SELECT
            dd.CalendarYear,
            dd.MonthNumber,
            dd.MonthName,
            SUM(foi.LineRevenue) AS MonthlyRevenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        JOIN dbo.DimDate AS dd
            ON fo.OrderDateKey = dd.DateKey
        GROUP BY
            dd.CalendarYear,
            dd.MonthNumber,
            dd.MonthName;
        """,
        "monthly_revenue",
    ),
    (
        "Top brands by delivered revenue",
        "Which are the top 10 brands by delivered-order revenue?",
        """
        SELECT TOP (10)
            dp.Brand,
            SUM(foi.LineRevenue) AS DeliveredRevenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        JOIN dbo.DimProduct AS dp
            ON foi.ProductKey = dp.ProductKey
        WHERE fo.OrderStatus = 'Delivered'
        GROUP BY dp.Brand
        ORDER BY DeliveredRevenue DESC;
        """,
        "top_brands_by_revenue",
    ),
    (
        "Orders by status",
        "How many orders were placed in each order status?",
        """
        SELECT
            fo.OrderStatus,
            COUNT(DISTINCT fo.OrderKey) AS TotalOrders
        FROM dbo.FactOrders AS fo
        GROUP BY fo.OrderStatus;
        """,
        "orders_by_status",
    ),
]


@pytest.mark.parametrize(
    ("name", "question", "sql", "expected_intent"),
    VALID_QUERIES,
    ids=[case[0] for case in VALID_QUERIES],
)
def test_valid_business_queries(name, question, sql, expected_intent):
    result = validate_semantic_query(question, sql)

    assert result["valid"] is True, result["errors"]
    assert result["intent"] == expected_intent
    assert result["errors"] == []


# ------------------------------------------------------------
# 3. INVALID BUSINESS QUERIES
# ------------------------------------------------------------

INVALID_QUERIES = [
    (
        "Total revenue missing FactOrderItems",
        "What was the total recorded revenue?",
        """
        SELECT SUM(fo.OrderKey) AS TotalRevenue
        FROM dbo.FactOrders AS fo;
        """,
        "total_recorded_revenue",
    ),
    (
        "Total revenue with unrequested status filter",
        "What was the total recorded revenue?",
        """
        SELECT SUM(foi.LineRevenue) AS TotalRevenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        WHERE fo.OrderStatus = 'Delivered';
        """,
        "total_recorded_revenue",
    ),
    (
        "Total revenue with unrelated selected metric",
        "What was the total recorded revenue?",
        """
        SELECT
            SUM(foi.LineRevenue) AS TotalRevenue,
            COUNT(*) AS TotalItems
        FROM dbo.FactOrderItems AS foi;
        """,
        "total_recorded_revenue",
    ),
    (
        "Delivered revenue missing FactOrders",
        "What was the delivered-order revenue?",
        """
        SELECT SUM(foi.LineRevenue) AS Revenue
        FROM dbo.FactOrderItems AS foi;
        """,
        "delivered_revenue",
    ),
    (
        "Delivered revenue missing delivered filter",
        "What was the delivered-order revenue?",
        """
        SELECT SUM(foi.LineRevenue) AS Revenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey;
        """,
        "delivered_revenue",
    ),
    (
        "Monthly revenue missing DimDate",
        "Show monthly revenue",
        """
        SELECT
            SUM(foi.LineRevenue) AS Revenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        GROUP BY fo.OrderDateKey;
        """,
        "monthly_revenue",
    ),
    (
        "Monthly revenue missing year grouping",
        "Show monthly revenue",
        """
        SELECT
            dd.MonthNumber,
            SUM(foi.LineRevenue) AS Revenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        JOIN dbo.DimDate AS dd
            ON fo.OrderDateKey = dd.DateKey
        GROUP BY dd.MonthNumber;
        """,
        "monthly_revenue",
    ),
    (
        "Monthly revenue silently excludes statuses",
        "Show total recorded revenue by month",
        """
        SELECT
            dd.CalendarYear,
            dd.MonthNumber,
            SUM(foi.LineRevenue) AS Revenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        JOIN dbo.DimDate AS dd
            ON fo.OrderDateKey = dd.DateKey
        WHERE fo.OrderStatus IN ('Delivered', 'Shipped')
        GROUP BY dd.CalendarYear, dd.MonthNumber;
        """,
        "monthly_revenue",
    ),
    (
        "Top brands missing delivered filter",
        "Show top 10 brands by revenue",
        """
        SELECT TOP (10)
            dp.Brand,
            SUM(foi.LineRevenue) AS Revenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        JOIN dbo.DimProduct AS dp
            ON foi.ProductKey = dp.ProductKey
        GROUP BY dp.Brand
        ORDER BY Revenue DESC;
        """,
        "top_brands_by_revenue",
    ),
    (
        "Top brands ranked by average instead of revenue",
        "Show top 10 brands by revenue",
        """
        SELECT TOP (10)
            dp.Brand,
            AVG(foi.LineRevenue) AS AverageRevenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        JOIN dbo.DimProduct AS dp
            ON foi.ProductKey = dp.ProductKey
        WHERE fo.OrderStatus = 'Delivered'
        GROUP BY dp.Brand
        ORDER BY AverageRevenue DESC;
        """,
        "top_brands_by_revenue",
    ),
    (
        "Top brands missing DimProduct",
        "Show top 10 brands by revenue",
        """
        SELECT TOP (10)
            fo.OrderStatus,
            SUM(foi.LineRevenue) AS Revenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        WHERE fo.OrderStatus = 'Delivered'
        GROUP BY fo.OrderStatus
        ORDER BY Revenue DESC;
        """,
        "top_brands_by_revenue",
    ),
    (
        "Top brands missing descending ranking",
        "Show top 10 brands by revenue",
        """
        SELECT TOP (10)
            dp.Brand,
            SUM(foi.LineRevenue) AS Revenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        JOIN dbo.DimProduct AS dp
            ON foi.ProductKey = dp.ProductKey
        WHERE fo.OrderStatus = 'Delivered'
        GROUP BY dp.Brand
        ORDER BY Revenue ASC;
        """,
        "top_brands_by_revenue",
    ),
    (
        "Top brands missing TOP or LIMIT",
        "Show top brands by revenue",
        """
        SELECT
            dp.Brand,
            SUM(foi.LineRevenue) AS Revenue
        FROM dbo.FactOrderItems AS foi
        JOIN dbo.FactOrders AS fo
            ON foi.OrderKey = fo.OrderKey
        JOIN dbo.DimProduct AS dp
            ON foi.ProductKey = dp.ProductKey
        WHERE fo.OrderStatus = 'Delivered'
        GROUP BY dp.Brand
        ORDER BY Revenue DESC;
        """,
        "top_brands_by_revenue",
    ),
    (
        "Orders by status with unnecessary join",
        "How many orders were placed in each order status?",
        """
        SELECT
            fo.OrderStatus,
            COUNT(DISTINCT fo.OrderKey) AS TotalOrders
        FROM dbo.FactOrders AS fo
        JOIN dbo.FactOrderItems AS foi
            ON fo.OrderKey = foi.OrderKey
        GROUP BY fo.OrderStatus;
        """,
        "orders_by_status",
    ),
    (
        "Orders by status with COUNT instead of COUNT DISTINCT",
        "How many orders were placed in each order status?",
        """
        SELECT
            fo.OrderStatus,
            COUNT(fo.OrderKey) AS TotalOrders
        FROM dbo.FactOrders AS fo
        GROUP BY fo.OrderStatus;
        """,
        "orders_by_status",
    ),
    (
        "Orders by status without grouping",
        "How many orders were placed in each order status?",
        """
        SELECT
            fo.OrderStatus,
            COUNT(DISTINCT fo.OrderKey) AS TotalOrders
        FROM dbo.FactOrders AS fo;
        """,
        "orders_by_status",
    ),
]


@pytest.mark.parametrize(
    ("name", "question", "sql", "expected_intent"),
    INVALID_QUERIES,
    ids=[case[0] for case in INVALID_QUERIES],
)
def test_invalid_business_queries(name, question, sql, expected_intent):
    result = validate_semantic_query(question, sql)

    assert result["valid"] is False
    assert result["intent"] == expected_intent
    assert len(result["errors"]) > 0


# ------------------------------------------------------------
# 4. PARSING AND QUERY TYPE VALIDATION
# ------------------------------------------------------------

def test_invalid_sql_returns_parse_error():
    result = validate_semantic_query(
        "What was the total recorded revenue?",
        "SELECT FROM WHERE",
    )

    assert result["valid"] is False
    assert result["intent"] == "unknown"
    assert any("SQL parsing failed" in error for error in result["errors"])


def test_multiple_sql_statements_are_rejected():
    result = validate_semantic_query(
        "What was the total recorded revenue?",
        """
        SELECT SUM(LineRevenue) FROM FactOrderItems;
        SELECT COUNT(*) FROM FactOrders;
        """,
    )

    assert result["valid"] is False
    assert result["intent"] == "unknown"
    assert "Expected exactly one SQL statement." in result["errors"]


def test_non_select_statement_is_rejected():
    result = validate_semantic_query(
        "What was the total recorded revenue?",
        "DELETE FROM dbo.FactOrders;",
    )

    assert result["valid"] is False
    assert result["intent"] == "unknown"
    assert any(
        "requires a SELECT query" in error
        for error in result["errors"]
    )


def test_general_intent_does_not_apply_specialized_rules():
    result = validate_semantic_query(
        "Show me the customer names",
        """
        SELECT CustomerName
        FROM dbo.DimCustomer;
        """,
    )

    assert result["valid"] is True
    assert result["intent"] == "general"
    assert result["errors"] == []


# ------------------------------------------------------------
# 5. PARSER HELPER TESTS
# ------------------------------------------------------------

def test_parse_query_accepts_valid_select():
    tree, errors = parse_query(
        "SELECT CustomerName FROM dbo.DimCustomer;"
    )

    assert tree is not None
    assert errors == []


def test_parse_query_rejects_invalid_sql():
    tree, errors = parse_query("SELECT FROM")

    assert tree is None
    assert len(errors) > 0
