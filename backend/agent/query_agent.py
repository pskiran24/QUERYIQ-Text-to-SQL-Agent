
from typing import Any

from backend.agent.sql_generation import generate_sql
from backend.database.query_executor import execute_sql


def run_query(
    question: str,
    max_rows: int = 1000,
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    """
    Complete Text-to-SQL workflow:

    1. Generate SQL using Gemini or Ollama.
    2. Perform structural validation.
    3. Perform semantic validation.
    4. Execute validated SQL against SQL Server.
    5. Return SQL and query results.
    """

    # --------------------------------------------------------
    # STEP 1: Generate and validate SQL
    # --------------------------------------------------------

    generation = generate_sql(question)

    if not generation["success"]:

        return {
            "success": False,
            "question": question,
            "sql": generation.get("sql"),
            "generation": generation,
            "execution": None,
            "results": None,
            "error": "SQL generation or validation failed.",
        }

    validated_sql = generation["sql"]

    # --------------------------------------------------------
    # STEP 2: Execute validated SQL
    # --------------------------------------------------------

    execution = execute_sql(
        sql=validated_sql,
        max_rows=max_rows,
        timeout_seconds=timeout_seconds,
    )

    if not execution["success"]:

        return {
            "success": False,
            "question": question,
            "sql": validated_sql,
            "generation": generation,
            "execution": execution,
            "results": None,
            "error": execution["error"],
        }

    # --------------------------------------------------------
    # STEP 3: Return complete response
    # --------------------------------------------------------

    return {
        "success": True,
        "question": question,
        "sql": validated_sql,
        "generation": generation,
        "execution": execution,
        "results": {
            "columns": execution["columns"],
            "rows": execution["rows"],
            "row_count": execution["row_count"],
            "truncated": execution["truncated"],
        },
        "error": None,
    }


# ============================================================
# COMMAND-LINE TEST
# ============================================================

if __name__ == "__main__":

    test_questions = [
        "What was the total recorded revenue by month?",
        "Which are the top 10 brands by delivered-order revenue?",
        "How many orders were placed in each order status?",
    ]

    for index, question in enumerate(test_questions, start=1):

        print("\n" + "=" * 70)
        print(f"TEST {index}: {question}")
        print("=" * 70)

        try:

            response = run_query(question)

            print("\nOverall success:", response["success"])

            if response["success"]:

                print("\nGenerated SQL:")
                print(response["sql"])

                print("\nExecution details:")
                print(
                    "Rows returned:",
                    response["results"]["row_count"],
                )

                print(
                    "Execution time:",
                    response["execution"]["execution_time_ms"],
                    "ms",
                )

                print("\nResults:")

                for row in response["results"]["rows"][:10]:
                    print(row)

            else:

                print("\nPipeline failed:")
                print(response["error"])

                if response["generation"]:
                    print(
                        "Generation attempts:",
                        response["generation"]["attempts"],
                    )

        except Exception as error:

            print("\nUnexpected error:", error)

    print("\n" + "=" * 70)
    print("TEXT-TO-SQL AGENT TEST COMPLETED")
    print("=" * 70)
