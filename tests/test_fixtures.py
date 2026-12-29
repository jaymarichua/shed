from pathlib import Path

import duckdb

from tare.demo_data import generate_demo_exports, packaged_demo_dir
from tare.tables import TABLE_COLUMNS


def _describe(path: Path) -> list[tuple[str, str]]:
    con = duckdb.connect(database=":memory:")
    try:
        quoted = str(path).replace("'", "''")
        rows = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{quoted}')").fetchall()
    finally:
        con.close()
    return [(str(row[0]), str(row[1])) for row in rows]


def _assert_documented_schema(directory: Path) -> None:
    expected_types = {
        "usage": {
            "custom_tags": "MAP",
            "usage_metadata": "STRUCT",
            "identity_metadata": "STRUCT",
            "product_features": "STRUCT",
            "usage_quantity": "DECIMAL",
        },
        "list_prices": {"pricing": "STRUCT"},
        "jobs": {"tags": "MAP", "trigger": "STRUCT", "triggers": "STRUCT", "health_rules": "STRUCT"},
        "job_run_timeline": {"compute_ids": "VARCHAR[]", "job_parameters": "MAP", "compute": "STRUCT"},
        "clusters": {
            "tags": "MAP",
            "aws_attributes": "STRUCT",
            "azure_attributes": "STRUCT",
            "gcp_attributes": "STRUCT",
        },
        "query_history": {
            "compute": "STRUCT",
            "query_source": "STRUCT",
            "query_parameters": "STRUCT",
            "query_tags": "MAP",
        },
    }
    for table, columns in TABLE_COLUMNS.items():
        path = directory / f"{table}.parquet"
        assert path.is_file(), f"missing fixture {path}"
        described = _describe(path)
        names = [name for name, _type in described]
        assert names == list(columns), f"{table} columns {names} != {list(columns)}"
        types = dict(described)
        for column, prefix in expected_types[table].items():
            assert prefix in types[column], (
                f"{table}.{column} type {types[column]} does not contain {prefix}"
            )
            assert types[column] != "VARCHAR", f"{table}.{column} is flattened to VARCHAR"


def test_generated_fixtures_match_documented_schemas(tmp_path: Path) -> None:
    generate_demo_exports(tmp_path)
    _assert_documented_schema(tmp_path)


def test_packaged_fixtures_match_documented_schemas() -> None:
    _assert_documented_schema(packaged_demo_dir())
