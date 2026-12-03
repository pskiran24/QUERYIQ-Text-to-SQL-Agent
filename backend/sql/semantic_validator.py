
from __future__ import annotations

import re
from typing import Any

import sqlglot
from sqlglot import exp


# ============================================================
# 1. NORMALIZATION AND SQL PARSING
# ============================================================

def normalize_question(question: str) -> str:
    return re.sub(r"\s+", " ", question.lower().strip())


def parse_query(
    sql: str,
) -> tuple[exp.Expression | None, list[str]]:

    try:
        statements = sqlglot.parse(sql, read="tsql")

        if len(statements) != 1 or statements[0] is None:
            return None, ["Expected exactly one SQL statement."]

        return statements[0], []

    except Exception as exc:
        return None, [f"SQL parsing failed: {exc}"]


# ============================================================
# 2. SQL AST HELPER FUNCTIONS
# ============================================================

def unwrap_alias(expression: exp.Expression) -> exp.Expression:
    if isinstance(expression, exp.Alias):
        return expression.this

    return expression


def is_column(
    expression: exp.Expression,
    name: str,
) -> bool:

    expression = unwrap_alias(expression)

    return (
        isinstance(expression, exp.Column)
        and expression.name.lower() == name.lower()
    )


def is_sum_line_revenue(
    expression: exp.Expression,
) -> bool:

    expression = unwrap_alias(expression)

    return (
        isinstance(expression, exp.Sum)
        and isinstance(expression.this, exp.Column)
        and expression.this.name.lower() == "linerevenue"
    )


def is_count_distinct_orderkey(
    expression: exp.Expression,
) -> bool:

    expression = unwrap_alias(expression)

    if not isinstance(expression, exp.Count):
        return False

    argument = expression.this

    if not isinstance(argument, exp.Distinct):
        return False

    columns = list(argument.find_all(exp.Column))

    return (
        len(columns) == 1
        and columns[0].name.lower() == "orderkey"
    )


def get_table_names(tree: exp.Expression) -> set[str]:

    return {
        table.name.lower()
        for table in tree.find_all(exp.Table)
    }


def get_grouped_columns(tree: exp.Expression) -> set[str]:

    group = tree.args.get("group")

    if not group:
        return set()

    return {
        column.name.lower()
        for column in group.find_all(exp.Column)
    }


def has_group_by_column(
    tree: exp.Expression,
    column_name: str,
) -> bool:
    """Check whether a column appears in GROUP BY."""

    return column_name.lower() in get_grouped_columns(tree)


def get_select_expressions(
    tree: exp.Expression,
) -> list[exp.Expression]:

    if not isinstance(tree, exp.Select):
        return []

    return tree.expressions


def get_order_expressions(
    tree: exp.Expression,
) -> list[exp.Expression]:

    order = tree.args.get("order")

    if not order:
        return []

    return order.expressions


def has_descending_order(tree: exp.Expression) -> bool:

    return any(
        isinstance(item, exp.Ordered)
        and bool(item.args.get("desc"))
        for item in get_order_expressions(tree)
    )


def has_top_or_limit(tree: exp.Expression) -> bool:

    return bool(
        tree.args.get("limit")
        or tree.args.get("limit_options")
    )


def has_status_filter(
    tree: exp.Expression,
    expected_status: str,
) -> bool:

    for equality in tree.find_all(exp.EQ):

        left = equality.this
        right = equality.expression

        if not isinstance(left, exp.Column):
            continue

        if left.name.lower() != "orderstatus":
            continue

        if isinstance(right, exp.Literal):

            value = (
                right.this.strip("'")
                .strip('"')
                .lower()
            )

            if value == expected_status.lower():
                return True

    return False


def has_any_order_status_filter(
    tree: exp.Expression,
) -> bool:

    for column in tree.find_all(exp.Column):

        if column.name.lower() != "orderstatus":
            continue

        parent = column.parent

        while parent is not None:

            if isinstance(parent, (exp.Where, exp.Having)):
                return True

            parent = parent.parent

    return False


def has_monthly_date_grouping(
    tree: exp.Expression,
) -> bool:

    if "dimdate" not in get_table_names(tree):
        return False

    grouped = get_grouped_columns(tree)

    has_year = "calendaryear" in grouped

    has_month = bool(
        grouped.intersection({
            "monthnumber",
            "monthname",
            "monthyear",
        })
    )

    return has_year and has_month


def projection_has_alias_for_sum(
    tree: exp.Expression,
) -> set[str]:
    """Find aliases assigned to SUM(LineRevenue)."""

    aliases = set()

    for item in get_select_expressions(tree):

        if (
            isinstance(item, exp.Alias)
            and is_sum_line_revenue(item)
        ):
            aliases.add(item.alias.lower())

    return aliases


def order_by_sum_line_revenue(
    tree: exp.Expression,
) -> bool:
    """
    Check whether ORDER BY ranks by SUM(LineRevenue),
    either directly or through its SELECT alias.
    """

    valid_aliases = projection_has_alias_for_sum(tree)

    for item in get_order_expressions(tree):

        ordered_expression = (
            item.this
            if isinstance(item, exp.Ordered)
            else item
        )

        if is_sum_line_revenue(ordered_expression):
            return True

        if (
            isinstance(ordered_expression, exp.Column)
            and ordered_expression.name.lower() in valid_aliases
        ):
            return True

    return False


# ============================================================
# 3. QUESTION INTENT DETECTION
# ============================================================

def detect_question_intent(question: str) -> str:

    q = normalize_question(question)

    # Orders grouped by order status
    if (
        "order status" in q
        or "orders by status" in q
        or "each order status" in q
    ):
        return "orders_by_status"

    # Top or highest-ranking brands by revenue/sales
    if (
        ("top" in q or "highest" in q)
        and "brand" in q
        and ("revenue" in q or "sales" in q)
    ):
        return "top_brands_by_revenue"

    # Monthly revenue
    if (
        (
            "monthly" in q
            or "by month" in q
            or "each month" in q
            or "per month" in q
        )
        and ("revenue" in q or "sales" in q)
    ):
        return "monthly_revenue"

    # Delivered-order revenue
    if (
        "delivered" in q
        and ("revenue" in q or "sales" in q)
    ):
        return "delivered_revenue"

    # Total recorded revenue
    if (
        "total recorded revenue" in q
        or "total revenue" in q
        or "total sales" in q
    ):
        return "total_recorded_revenue"

    return "general"


# ============================================================
# 4. COMMON REVENUE VALIDATION
# ============================================================

def validate_revenue_query(
    tree: exp.Expression,
) -> list[str]:

    errors = []

    tables = get_table_names(tree)

    if "factorderitems" not in tables:
        errors.append(
            "Revenue queries must use FactOrderItems."
        )

    if not any(
        is_sum_line_revenue(item)
        for item in get_select_expressions(tree)
    ):
        errors.append(
            "The SELECT list must calculate "
            "SUM(FactOrderItems.LineRevenue)."
        )

    return errors


def validate_single_revenue_metric(
    tree: exp.Expression,
) -> list[str]:
    """Require exactly one selected metric: SUM(LineRevenue)."""

    errors = []

    expressions = get_select_expressions(tree)

    if len(expressions) != 1:
        errors.append(
            "This question requires exactly one selected "
            "metric: SUM(LineRevenue). Do not add unrelated metrics."
        )
        return errors

    if not is_sum_line_revenue(expressions[0]):
        errors.append(
            "The only selected metric must be SUM(LineRevenue)."
        )

    return errors


# ============================================================
# 5. TOTAL RECORDED REVENUE
# ============================================================

def validate_total_recorded_revenue(
    tree: exp.Expression,
    question: str,
) -> list[str]:

    errors = validate_revenue_query(tree)
    errors.extend(validate_single_revenue_metric(tree))

    q = normalize_question(question)

    explicitly_requests_status = any(
        term in q
        for term in (
            "delivered",
            "shipped",
            "processing",
            "cancelled",
            "canceled",
        )
    )

    if (
        has_any_order_status_filter(tree)
        and not explicitly_requests_status
    ):
        errors.append(
            "Total recorded revenue must include all order statuses. "
            "Do not add an unrequested OrderStatus filter."
        )

    return errors


# ============================================================
# 6. DELIVERED-ORDER REVENUE
# ============================================================

def validate_delivered_revenue(
    tree: exp.Expression,
) -> list[str]:

    errors = validate_revenue_query(tree)
    errors.extend(validate_single_revenue_metric(tree))

    tables = get_table_names(tree)

    if "factorders" not in tables:
        errors.append(
            "Delivered-order revenue must use FactOrders."
        )

    if not has_status_filter(tree, "Delivered"):
        errors.append(
            "Delivered-order revenue must filter "
            "OrderStatus = 'Delivered'."
        )

    return errors


# ============================================================
# 7. MONTHLY REVENUE
# ============================================================

def validate_monthly_revenue(
    tree: exp.Expression,
    question: str,
) -> list[str]:

    errors = validate_revenue_query(tree)

    tables = get_table_names(tree)

    if "factorders" not in tables:
        errors.append(
            "Monthly revenue must use FactOrders."
        )

    if not has_monthly_date_grouping(tree):
        errors.append(
            "Monthly revenue must use DimDate and group by "
            "CalendarYear and MonthNumber, MonthName, or MonthYear."
        )

    expressions = get_select_expressions(tree)

    selected_columns = set()
    has_revenue = False

    for item in expressions:

        if is_sum_line_revenue(item):
            has_revenue = True
            continue

        if is_column(item, "CalendarYear"):
            selected_columns.add("calendaryear")
            continue

        if is_column(item, "MonthNumber"):
            selected_columns.add("monthnumber")
            continue

        if is_column(item, "MonthName"):
            selected_columns.add("monthname")
            continue

        if is_column(item, "MonthYear"):
            selected_columns.add("monthyear")
            continue

        errors.append(
            "Monthly revenue must not include unrelated "
            "selected metrics or columns."
        )

    if not has_revenue:
        errors.append(
            "Monthly revenue must select SUM(LineRevenue)."
        )

    if "calendaryear" not in selected_columns:
        errors.append(
            "Monthly revenue must select CalendarYear."
        )

    if not selected_columns.intersection({
        "monthnumber",
        "monthname",
        "monthyear",
    }):
        errors.append(
            "Monthly revenue must select a month column."
        )

    q = normalize_question(question)

    explicitly_requests_status = any(
        term in q
        for term in (
            "delivered",
            "shipped",
            "processing",
            "cancelled",
            "canceled",
        )
    )

    if (
        has_any_order_status_filter(tree)
        and not explicitly_requests_status
    ):
        errors.append(
            "Monthly total recorded revenue must not silently "
            "exclude order statuses."
        )

    return errors


# ============================================================
# 8. TOP BRANDS BY DELIVERED REVENUE
# ============================================================

def validate_top_brands_by_revenue(
    tree: exp.Expression,
) -> list[str]:

    # Top-brand queries legitimately select two expressions.
    errors = validate_revenue_query(tree)

    tables = get_table_names(tree)

    if "factorders" not in tables:
        errors.append(
            "Top brands queries must use FactOrders."
        )

    if "dimproduct" not in tables:
        errors.append(
            "Top brands queries must use DimProduct."
        )

    if not has_status_filter(tree, "Delivered"):
        errors.append(
            "Top brands by delivered revenue must filter "
            "OrderStatus = 'Delivered'."
        )

    if not has_group_by_column(tree, "Brand"):
        errors.append(
            "Top brands queries must group by Brand."
        )

    expressions = get_select_expressions(tree)

    has_brand = False
    has_revenue = False

    if len(expressions) != 2:
        errors.append(
            "Top brands queries must select exactly two values: "
            "Brand and SUM(LineRevenue). Do not add other metrics."
        )

    for item in expressions:

        if is_column(item, "Brand"):
            has_brand = True

        elif is_sum_line_revenue(item):
            has_revenue = True

        else:
            errors.append(
                "Top brands queries must not select additional "
                "metrics such as average revenue per order."
            )

    if not has_brand:
        errors.append(
            "Top brands query must select DimProduct.Brand."
        )

    if not has_revenue:
        errors.append(
            "Top brands query must select SUM(LineRevenue)."
        )

    if not order_by_sum_line_revenue(tree):
        errors.append(
            "Top brands must be ranked by "
            "SUM(FactOrderItems.LineRevenue) DESC. "
            "Do not rank by average revenue or revenue per order."
        )

    if not has_descending_order(tree):
        errors.append(
            "Top brands must use descending ranking."
        )

    if not has_top_or_limit(tree):
        errors.append(
            "Top brands queries must include TOP or LIMIT."
        )

    return errors


# ============================================================
# 9. ORDERS BY STATUS
# ============================================================

def validate_orders_by_status(
    tree: exp.Expression,
) -> list[str]:

    errors = []

    tables = get_table_names(tree)

    if tables != {"factorders"}:
        errors.append(
            "Orders-by-status queries must use FactOrders only. "
            "Unnecessary joins can introduce unrelated metrics "
            "or duplicate order records."
        )

    expressions = get_select_expressions(tree)

    if len(expressions) != 2:
        errors.append(
            "Orders-by-status queries must select exactly two "
            "values: OrderStatus and COUNT(DISTINCT OrderKey). "
            "Do not add unrelated metrics."
        )
        return errors

    has_status = False
    has_order_count = False

    for item in expressions:

        if is_column(item, "OrderStatus"):
            has_status = True

        elif is_count_distinct_orderkey(item):
            has_order_count = True

        else:
            errors.append(
                "Only OrderStatus and COUNT(DISTINCT OrderKey) "
                "are allowed in the SELECT list."
            )

    if not has_status:
        errors.append(
            "Orders-by-status queries must select OrderStatus."
        )

    if not has_order_count:
        errors.append(
            "Orders-by-status queries must calculate "
            "COUNT(DISTINCT OrderKey)."
        )

    if not has_group_by_column(tree, "OrderStatus"):
        errors.append(
            "Orders-by-status queries must group by OrderStatus."
        )

    return errors


# ============================================================
# 10. MAIN SEMANTIC VALIDATOR
# ============================================================

def validate_semantic_query(
    question: str,
    sql: str,
) -> dict[str, Any]:
    """
    Validate SQL against supported business intents.

    This is a rule-based semantic validation layer.
    It does not replace structural validation or database
    permission controls.
    """

    tree, parse_errors = parse_query(sql)

    if parse_errors:
        return {
            "valid": False,
            "intent": "unknown",
            "errors": parse_errors,
        }

    if not isinstance(tree, exp.Select):
        return {
            "valid": False,
            "intent": "unknown",
            "errors": [
                "Semantic validation requires a SELECT query."
            ],
        }

    intent = detect_question_intent(question)

    if intent == "orders_by_status":

        errors = validate_orders_by_status(tree)

    elif intent == "total_recorded_revenue":

        errors = validate_total_recorded_revenue(
            tree,
            question,
        )

    elif intent == "delivered_revenue":

        errors = validate_delivered_revenue(tree)

    elif intent == "monthly_revenue":

        errors = validate_monthly_revenue(
            tree,
            question,
        )

    elif intent == "top_brands_by_revenue":

        errors = validate_top_brands_by_revenue(tree)

    else:
        errors = []

    return {
        "valid": len(errors) == 0,
        "intent": intent,
        "errors": errors,
    }
