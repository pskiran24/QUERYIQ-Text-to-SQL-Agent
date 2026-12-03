
import json
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SCHEMA_FILE = PROJECT_ROOT / "config" / "schema_metadata.json"
GLOSSARY_FILE = PROJECT_ROOT / "config" / "business_glossary.json"
OUTPUT_FILE = PROJECT_ROOT / "config" / "schema_context.json"


def load_json(path):
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def simplify_data_type(data_type):
    """Remove SQL Server collation details from data type descriptions."""
    return re.sub(
        r'\s+COLLATE\s+.*$',
        "",
        data_type,
        flags=re.IGNORECASE
    )


def build_schema_context():
    schema = load_json(SCHEMA_FILE)
    glossary = load_json(GLOSSARY_FILE)

    allowed_tables = glossary["agent_restrictions"]["allowed_tables"]

    context = {
        "database": schema["database"],
        "schema": schema["schema"],
        "business_context": glossary["business_context"],
        "tables": {},
        "relationships": schema["relationships"],
        "metrics": glossary["metrics"],
        "business_rules": glossary["business_rules"],
        "known_order_statuses": glossary["known_order_statuses"],
        "known_payment_methods": glossary["known_payment_methods"],
        "agent_restrictions": glossary["agent_restrictions"]
    }

    for table_name in allowed_tables:

        if table_name not in schema["tables"]:
            raise ValueError(
                f"Allowed table missing from schema: {table_name}"
            )

        table = schema["tables"][table_name]

        context["tables"][table_name] = {
            "description": table["description"],
            "primary_keys": table["primary_keys"],
            "columns": [
                {
                    "name": column["name"],
                    "data_type": simplify_data_type(
                        column["data_type"]
                    ),
                    "nullable": column["nullable"],
                    "primary_key": column["primary_key"]
                }
                for column in table["columns"]
            ]
        }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            context,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("Unified schema context created successfully!")
    print(f"Database: {context['database']}")
    print(f"Tables: {len(context['tables'])}")
    print(f"Relationships: {len(context['relationships'])}")
    print(f"Business metrics: {len(context['metrics'])}")
    print(f"Business rules: {len(context['business_rules'])}")
    print(f"Output: {OUTPUT_FILE}")

    return context


if __name__ == "__main__":
    build_schema_context()
