
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_FILE = PROJECT_ROOT / "config" / "schema_metadata.json"

with open(SCHEMA_FILE, "r", encoding="utf-8") as file:
    metadata = json.load(file)

print("\n========== DATABASE TABLES ==========\n")

for table_name, table_info in metadata["tables"].items():
    print(
        f"{table_name}: "
        f"{len(table_info['columns'])} columns | "
        f"PK: {table_info['primary_keys']}"
    )

print("\n========== FOREIGN KEY RELATIONSHIPS ==========\n")

for relationship in metadata["relationships"]:
    child_table = relationship["from_table"]
    child_column = relationship["from_columns"][0]

    parent_table = relationship["to_table"]
    parent_column = relationship["to_columns"][0]

    print(
        f"{child_table}.{child_column} "
        f"-> {parent_table}.{parent_column}"
    )

print("\n========== VERIFICATION ==========\n")

print("Total tables:", len(metadata["tables"]))
print("Total relationships:", len(metadata["relationships"]))

assert len(metadata["tables"]) == 5
assert len(metadata["relationships"]) == 4

print("\nSchema verification passed!")
