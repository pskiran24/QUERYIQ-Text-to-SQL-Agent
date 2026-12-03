
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import traverse_scope


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SCHEMA_CONTEXT_PATH = (
    PROJECT_ROOT / "config" / "schema_context.json"
)

SQL_DIALECT = "tsql"

APPROVED_TABLES = {
    "dimcustomer",
    "dimdate",
    "dimproduct",
    "factorders",
    "factorderitems",
}

FORBIDDEN_EXPRESSIONS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Command,
    exp.Merge,
    exp.Into,
)

# SQL Server features that should not be available to this agent.
FORBIDDEN_FUNCTIONS = {
    "OPENROWSET",
    "OPENQUERY",
    "OPENDATASOURCE",
    "XP_CMDSHELL",
    "SP_EXECUTESQL",
}

FORBIDDEN_KEYWORDS = re.compile(
    r"\b("
    r"EXEC|EXECUTE|"
    r"BACKUP|RESTORE|"
    r"DBCC|"
    r"BULK\s+INSERT|"
    r"WAITFOR|"
    r"SHUTDOWN"
    r")\b",
    flags=re.IGNORECASE,
)


# ============================================================
# 2. LOAD DATABASE SCHEMA
# ============================================================

def load_schema_context() -> dict:
    """Load the unified database schema."""

    if not SCHEMA_CONTEXT_PATH.exists():
        raise FileNotFoundError(
            f"Schema context not found: {SCHEMA_CONTEXT_PATH}"
        )

    with open(
        SCHEMA_CONTEXT_PATH,
        "r",
        encoding="utf-8",
    ) as file:
        return json.load(file)


def get_allowed_schema() -> dict:
    """
    Build a mapping of approved tables and their columns.
    """

    schema_context = load_schema_context()

    tables = schema_context.get("tables", {})

    allowed_schema = {}

    for table_name, table_info in tables.items():

        normalized_table = table_name.lower()

        if normalized_table not in APPROVED_TABLES:
            continue

        columns = {
            column["name"].lower()
            for column in table_info.get("columns", [])
        }

        allowed_schema[normalized_table] = columns

    missing_tables = APPROVED_TABLES - set(allowed_schema)

    if missing_tables:
        raise ValueError(
            "Schema context is missing approved tables: "
            + ", ".join(sorted(missing_tables))
        )

    return allowed_schema


# ============================================================
# 3. STANDARD VALIDATION RESPONSE
# ============================================================

def validation_result(
    valid: bool,
    sql: str,
    errors: list[str],
) -> dict:

    return {
        "valid": valid,
        "sql": sql,
        "errors": errors,
    }


# ============================================================
# 4. CLEAN MODEL OUTPUT
# ============================================================

def clean_sql_response(sql: str) -> str:
    """
    Remove surrounding Markdown SQL code fences.

    This is output normalization, not a security check.
    """

    sql = sql.strip()

    sql = re.sub(
        r"^\s*```(?:sql)?\s*",
        "",
        sql,
        flags=re.IGNORECASE,
    )

    sql = re.sub(
        r"\s*```\s*$",
        "",
        sql,
    )

    return sql.strip()


# ============================================================
# 5. PARSE SQL
# ============================================================

def parse_sql(sql: str):
    """
    Parse SQL using the SQL Server dialect.

    Exactly one statement is permitted.
    """

    try:

        statements = sqlglot.parse(
            sql,
            read=SQL_DIALECT,
        )

        statements = [
            statement
            for statement in statements
            if statement is not None
        ]

        if len(statements) != 1:
            return None, [
                "Exactly one SQL statement is allowed."
            ]

        return statements[0], []

    except Exception as error:

        return None, [
            f"SQL parsing failed: {type(error).__name__}: {error}"
        ]


# ============================================================
# 6. VALIDATE READ-ONLY QUERY
# ============================================================

def validate_read_only_query(tree) -> list[str]:
    """
    Ensure the query is a read-only SELECT statement.

    Nested SELECT statements and CTEs are permitted.
    Data modification operations are rejected.
    """

    errors = []

    if not isinstance(tree, exp.Select):
        errors.append(
            "Only a SELECT query is allowed."
        )

    for node in tree.walk():

        if isinstance(node, FORBIDDEN_EXPRESSIONS):
            errors.append(
                "Forbidden SQL operation detected: "
                f"{type(node).__name__}"
            )

        # Reject SQL Server table hints that can bypass
        # normal isolation expectations or force unsafe behavior.
        if isinstance(node, exp.Table):

            if node.catalog:
                errors.append(
                    "Four-part or catalog-qualified table "
                    "references are not allowed."
                )

            if node.name.startswith("#"):
                errors.append(
                    "Temporary tables are not allowed."
                )

        # Reject potentially dangerous external/system functions.
        if isinstance(node, exp.Anonymous):

            function_name = node.name.upper()

            if function_name in FORBIDDEN_FUNCTIONS:
                errors.append(
                    f"Forbidden SQL function: {function_name}"
                )

    # Additional keyword checks for SQL Server commands that
    # should not appear in generated queries.
    if FORBIDDEN_KEYWORDS.search(tree.sql(dialect=SQL_DIALECT)):
        errors.append(
            "A forbidden SQL Server command or keyword was detected."
        )

    return list(dict.fromkeys(errors))


# ============================================================
# 7. VALIDATE PHYSICAL TABLE REFERENCES
# ============================================================

def validate_tables(
    tree,
    allowed_schema: dict,
) -> tuple[list[str], set[str]]:
    """
    Validate physical tables using SQLGlot query scopes.

    CTE names and derived-table aliases are not mistaken
    for physical database tables.
    """

    errors = []
    referenced_tables = set()

    try:
        scopes = list(traverse_scope(tree))

    except Exception as error:
        return [
            f"Unable to analyze SQL query scopes: {error}"
        ], set()

    if not scopes:
        return [
            "Unable to identify SQL query scopes."
        ], set()

    for scope in scopes:

        for alias, source in scope.sources.items():

            # A Scope represents a CTE or derived query.
            # Its underlying physical tables are validated
            # in their own scopes.
            if not isinstance(source, exp.Table):
                continue

            table = source

            table_name = table.name.lower()

            schema_name = (
                table.db.lower()
                if table.db
                else "dbo"
            )

            if schema_name != "dbo":
                errors.append(
                    f"Unauthorized schema: {schema_name}"
                )
                continue

            if table.catalog:
                errors.append(
                    "Catalog-qualified or linked-server "
                    "table references are not allowed."
                )
                continue

            if table_name not in APPROVED_TABLES:
                errors.append(
                    f"Unauthorized table referenced: {table_name}"
                )
                continue

            if table_name not in allowed_schema:
                errors.append(
                    f"Table missing from schema context: {table_name}"
                )
                continue

            referenced_tables.add(table_name)

    return list(dict.fromkeys(errors)), referenced_tables


# ============================================================
# 8. GET AVAILABLE COLUMNS FOR A SOURCE
# ============================================================

def get_source_columns(
    source: Any,
    allowed_schema: dict,
) -> set[str]:
    """
    Get columns available from a physical table or derived query.

    For CTEs and subqueries, use their projected output columns.
    """

    if isinstance(source, exp.Table):

        table_name = source.name.lower()

        return allowed_schema.get(table_name, set())

    # SQLGlot Scope: CTE or derived table.
    if hasattr(source, "expression"):

        expression = source.expression

        if isinstance(expression, exp.Select):

            return {
                name.lower()
                for name in expression.named_selects
                if name and name != "*"
            }

    return set()


# ============================================================
# 9. CHECK ORDER BY OUTPUT ALIASES
# ============================================================

def is_order_by_column(column: exp.Column) -> bool:
    """Check whether a column reference occurs inside ORDER BY."""

    parent = column.parent

    while parent is not None:

        if isinstance(parent, exp.Order):
            return True

        if isinstance(parent, (exp.Select, exp.Where, exp.Group)):
            return False

        parent = parent.parent

    return False


def get_output_aliases(scope) -> set[str]:
    """Get aliases defined by the current SELECT statement."""

    aliases = set()

    expression = scope.expression

    if not isinstance(expression, exp.Select):
        return aliases

    for projection in expression.expressions:

        if isinstance(projection, exp.Alias):
            aliases.add(projection.alias.lower())

    return aliases


# ============================================================
# 10. VALIDATE COLUMN REFERENCES
# ============================================================

def validate_columns(
    tree,
    allowed_schema: dict,
    referenced_tables: set,
) -> list[str]:
    """
    Validate columns within their individual SQL query scopes.

    Features:
      - Correct alias resolution.
      - Rejects original table names when an alias is assigned.
      - Detects unknown columns.
      - Detects ambiguous unqualified columns.
      - Supports CTE and derived-table output columns.
      - Allows SELECT aliases in ORDER BY.
    """

    errors = []

    try:
        scopes = list(traverse_scope(tree))

    except Exception as error:
        return [
            f"Unable to validate column scopes: {error}"
        ]

    for scope in scopes:

        # Sources are aliases visible in the current query scope.
        sources = scope.sources

        output_aliases = get_output_aliases(scope)

        for column in scope.columns:

            column_name = column.name.lower()

            if column.is_star:
                continue

            # ------------------------------------------------
            # QUALIFIED COLUMN
            # ------------------------------------------------

            if column.table:

                qualifier = column.table.lower()

                if qualifier not in sources:

                    errors.append(
                        f"Unknown table alias '{qualifier}' "
                        f"used with column '{column_name}'. "
                        "Use the declared table alias."
                    )

                    continue

                source = sources[qualifier]

                available_columns = get_source_columns(
                    source,
                    allowed_schema,
                )

                if column_name not in available_columns:

                    errors.append(
                        f"Invalid column '{column_name}' "
                        f"for source alias '{qualifier}'."
                    )

                continue

            # ------------------------------------------------
            # ORDER BY OUTPUT ALIAS
            # ------------------------------------------------

            if (
                column_name in output_aliases
                and is_order_by_column(column)
            ):
                continue

            # ------------------------------------------------
            # UNQUALIFIED COLUMN
            # ------------------------------------------------

            matching_sources = []

            for alias, source in sources.items():

                available_columns = get_source_columns(
                    source,
                    allowed_schema,
                )

                if column_name in available_columns:
                    matching_sources.append(alias)

            if len(matching_sources) == 0:

                errors.append(
                    f"Unknown column referenced: {column_name}"
                )

            elif len(matching_sources) > 1:

                errors.append(
                    f"Ambiguous unqualified column: {column_name}. "
                    "Use a table alias."
                )

    return list(dict.fromkeys(errors))


# ============================================================
# 11. MAIN SQL VALIDATOR
# ============================================================

def validate_sql(sql: str) -> dict:
    """
    Validate LLM-generated SQL.

    Validation includes:
      1. Input normalization.
      2. Schema loading.
      3. SQL parsing.
      4. Read-only restrictions.
      5. Approved physical table checks.
      6. Scope-aware column validation.

    This function DOES NOT execute SQL.
    """

    if not isinstance(sql, str) or not sql.strip():

        return validation_result(
            False,
            "",
            ["SQL query cannot be empty."],
        )

    sql = clean_sql_response(sql)

    if sql.upper() == "UNABLE_TO_GENERATE_SQL":

        return validation_result(
            False,
            sql,
            ["The model could not generate SQL."],
        )

    try:
        allowed_schema = get_allowed_schema()

    except Exception as error:

        return validation_result(
            False,
            sql,
            [f"Schema loading failed: {error}"],
        )

    # --------------------------------------------------------
    # STEP 1: PARSING
    # --------------------------------------------------------

    tree, parse_errors = parse_sql(sql)

    if parse_errors:

        return validation_result(
            False,
            sql,
            parse_errors,
        )

    # --------------------------------------------------------
    # STEP 2: READ-ONLY VALIDATION
    # --------------------------------------------------------

    errors = validate_read_only_query(tree)

    if errors:

        return validation_result(
            False,
            sql,
            errors,
        )

    # --------------------------------------------------------
    # STEP 3: TABLE VALIDATION
    # --------------------------------------------------------

    table_errors, referenced_tables = validate_tables(
        tree,
        allowed_schema,
    )

    if table_errors:

        return validation_result(
            False,
            sql,
            table_errors,
        )

    # --------------------------------------------------------
    # STEP 4: COLUMN VALIDATION
    # --------------------------------------------------------

    column_errors = validate_columns(
        tree,
        allowed_schema,
        referenced_tables,
    )

    if column_errors:

        return validation_result(
            False,
            sql,
            column_errors,
        )

    # --------------------------------------------------------
    # STEP 5: SUCCESS
    # --------------------------------------------------------

    return validation_result(
        True,
        sql,
        [],
    )


# ============================================================
# 12. COMMAND-LINE TESTS
# ============================================================

if __name__ == "__main__":

    test_queries = [

        {
            "name": "Valid SELECT with table alias",
            "sql": """
                SELECT
                    o.OrderStatus,
                    COUNT(DISTINCT o.OrderKey) AS TotalOrders
                FROM dbo.FactOrders AS o
                GROUP BY o.OrderStatus
            """,
            "expected": True,
        },

        {
            "name": "Valid monthly revenue",
            "sql": """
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
            "expected": True,
        },

        {
            "name": "Unauthorized table",
            "sql": """
                SELECT *
                FROM dbo.Users
            """,
            "expected": False,
        },

        {
            "name": "Invalid column",
            "sql": """
                SELECT o.InvalidColumn
                FROM dbo.FactOrders AS o
            """,
            "expected": False,
        },

        {
            "name": "Invalid alias",
            "sql": """
                SELECT x.OrderKey
                FROM dbo.FactOrders AS o
            """,
            "expected": False,
        },

        {
            "name": "Incorrect original table reference after alias",
            "sql": """
                SELECT
                    SUM(FactOrderItems.LineRevenue) AS TotalRevenue
                FROM dbo.FactOrderItems AS oi
            """,
            "expected": False,
        },

        {
            "name": "Correct alias reference after alias",
            "sql": """
                SELECT
                    SUM(oi.LineRevenue) AS TotalRevenue
                FROM dbo.FactOrderItems AS oi
            """,
            "expected": True,
        },

        {
            "name": "Ambiguous unqualified column",
            "sql": """
                SELECT OrderKey
                FROM dbo.FactOrders AS o
                JOIN dbo.FactOrderItems AS oi
                    ON o.OrderKey = oi.OrderKey
            """,
            "expected": False,
        },

        {
            "name": "Valid CTE",
            "sql": """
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
            """,
            "expected": True,
        },

        {
            "name": "Unauthorized schema",
            "sql": """
                SELECT *
                FROM sys.tables
            """,
            "expected": False,
        },

        {
            "name": "DELETE statement",
            "sql": """
                DELETE FROM dbo.FactOrders
            """,
            "expected": False,
        },

        {
            "name": "Multiple statements",
            "sql": """
                SELECT OrderKey FROM dbo.FactOrders;
                DELETE FROM dbo.FactOrders;
            """,
            "expected": False,
        },
    ]

    print("\n" + "=" * 70)
    print("STRUCTURAL SQL VALIDATOR TESTS")
    print("=" * 70)

    passed = 0

    for test in test_queries:

        result = validate_sql(test["sql"])

        success = result["valid"] == test["expected"]

        if success:
            passed += 1

        print(
            f"\n{'PASS' if success else 'FAIL'}: "
            f"{test['name']}"
        )

        print("Expected:", test["expected"])
        print("Actual:  ", result["valid"])

        if result["errors"]:

            for error in result["errors"]:
                print("Error:", error)

    print("\n" + "=" * 70)
    print(
        f"RESULT: {passed}/{len(test_queries)} TESTS PASSED"
    )
    print("=" * 70)

    if passed == len(test_queries):
        print("All structural validator tests passed!")
    else:
        print("Some tests failed. Review the errors above.")
