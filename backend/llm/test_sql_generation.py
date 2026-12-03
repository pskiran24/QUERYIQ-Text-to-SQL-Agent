
import os

from backend.llm.factory import get_llm
from backend.llm.prompts import build_sql_generation_prompt


TEST_QUESTIONS = [
    "What was the total recorded revenue by month?",
    "Which are the top 10 brands by delivered-order revenue?",
    "How many orders were placed in each order status?",
]


def extract_response_text(content) -> str:
    """Handle both string and list-based LLM responses."""
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        text_parts = []

        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_parts.append(item.get("text", ""))

        return "\n".join(text_parts)

    return str(content)


def test_sql_generation():
    original_provider = os.getenv("LLM_PROVIDER", "gemini")

    providers = ["gemini", "ollama"]

    try:
        for provider in providers:
            print("\n" + "=" * 70)
            print(f"TESTING PROVIDER: {provider.upper()}")
            print("=" * 70)

            os.environ["LLM_PROVIDER"] = provider

            llm = get_llm()

            for index, question in enumerate(TEST_QUESTIONS, start=1):
                print(f"\nTest {index}: {question}")
                print("-" * 70)

                prompt = build_sql_generation_prompt(question)

                try:
                    response = llm.invoke(prompt)
                    sql = extract_response_text(response.content)

                    print("Generated SQL:")
                    print(sql)

                except Exception as error:
                    print(f"Generation failed: {error}")

    finally:
        os.environ["LLM_PROVIDER"] = original_provider


if __name__ == "__main__":
    test_sql_generation()
