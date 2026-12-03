
import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import inspect, text

from backend.database.connection import engine


# Project configuration
PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_FILE = PROJECT_ROOT / "config" / "schema_metadata.json"

# Only expose verified analytical tables to the agent.
ALLOWED_TABLES = [
    "DimCustomer",
    "DimDate",
    "DimProduct",
    "FactOrders",
    "FactOrderItems",
]

# Business descriptions based on our database discovery.
TABLE_DESCRIPTIONS = {
    "DimCustomer": "Customer information and segmentation.",
    "DimDate": "Calendar and date dimension for time-based analysis.",
    "DimProduct": "Product information, brands, prices and discounts.",
    "FactOrders": "Order-level information including customer, date, status and payment method.",
    "FactOrderItems": "Individual products, quantities and recorded revenue within orders.",
}


def extract_schema():
    """Extract tables, columns, primary keys and foreign keys."""

    inspector = inspect(engine)

    metadata = {
        "database": "FashionRetailDB",
        "schema": "dbo",
        "generated_at": datetime.now().astimezone().isoformat(),
        "tables": {},
        "relationships": [],
    }

    # Extract table metadata
    for table_name in ALLOWED_TABLES:

        columns = inspector.get_columns(
            table_name,
            schema="dbo"
        )

        pk_info = inspector.get_pk_constraint(
            table_name,
            schema="dbo"
        )

        primary_keys = pk_info.get("constrained_columns") or []

        table_metadata = {
            "description": TABLE_DESCRIPTIONS[table_name],
            "primary_keys": primary_keys,
            "columns": [],
        }

        for column in columns:

            column_metadata = {
                "name": column["name"],
                "data_type": str(column["type"]),
                "nullable": column["nullable"],
                "default": (
                    str(column["default"])
                    if column["default"] is not None
                    else None
                ),
                "primary_key": column["name"] in primary_keys,
            }

            table_metadata["columns"].append(column_metadata)

        metadata["tables"][table_name] = table_metadata

    # Extract foreign key relationships between allowed tables
    for table_name in ALLOWED_TABLES:

        foreign_keys = inspector.get_foreign_keys(
            table_name,
            schema="dbo"
        )

        for fk in foreign_keys:

            referred_table = fk["referred_table"]

            # Exclude relationships to staging or other non-analytical tables.
            if referred_table not in ALLOWED_TABLES:
                continue

            metadata["relationships"].append({
                "from_table": table_name,
                "from_columns": fk["constrained_columns"],
                "to_table": referred_table,
                "to_columns": fk["referred_columns"],
                "relationship_type": "foreign_key",
            })

    # Save JSON metadata
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            metadata,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("Schema extraction successful!")
    print(f"Database: {metadata['database']}")
    print(f"Tables extracted: {len(metadata['tables'])}")
    print(f"Relationships extracted: {len(metadata['relationships'])}")
    print(f"Output file: {OUTPUT_FILE}")

    return metadata


if __name__ == "__main__":
    extract_schema()
