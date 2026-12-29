import json
from copy import deepcopy
from pathlib import Path

import jsonschema
import pytest
from jsonschema import Draft202012Validator

from shed.demo_data import generate_demo_exports
from shed.names import CANDIDATES_FILENAME, SCHEMA_FILENAME, SCHEMA_VERSION
from shed.scan import scan_exports
from shed.schema import CANDIDATES_SCHEMA, candidates_document, schema_json

ROOT = Path(__file__).resolve().parents[1]


def _validator() -> Draft202012Validator:
    schema = json.loads((ROOT / "schema" / SCHEMA_FILENAME).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def test_schema_files_match_code() -> None:
    expected = json.loads(schema_json())
    repo = json.loads((ROOT / "schema" / SCHEMA_FILENAME).read_text(encoding="utf-8"))
    packaged = json.loads(
        (ROOT / "src" / "shed" / "schema" / SCHEMA_FILENAME).read_text(encoding="utf-8")
    )
    assert repo == expected
    assert packaged == expected
    assert expected["title"] == SCHEMA_VERSION
    assert expected["properties"]["schema"]["const"] == SCHEMA_VERSION
    assert expected["properties"]["schema_version"]["const"] == 1
    assert "rewrite engine" in expected["description"]
    assert "paid rewrite" not in expected["description"]
    assert CANDIDATES_SCHEMA == expected


def test_demo_candidates_match_v1_contract(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    generate_demo_exports(fixtures)
    document = candidates_document(scan_exports(fixtures))
    _validator().validate(document)
    assert document["schema"] == SCHEMA_VERSION
    assert document["schema_version"] == 1
    assert document["candidates"]
    required = set(CANDIDATES_SCHEMA["properties"]["candidates"]["items"]["required"])
    for row in document["candidates"]:
        assert set(row) == required


def test_contract_rejects_unknown_and_missing_fields(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    generate_demo_exports(fixtures)
    document = candidates_document(scan_exports(fixtures))
    validator = _validator()

    extra = deepcopy(document)
    extra["candidates"][0]["unexpected"] = "no"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(extra)

    missing = deepcopy(document)
    del missing["candidates"][0]["reason"]
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(missing)

    wrong_version = deepcopy(document)
    wrong_version["schema_version"] = 2
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(wrong_version)


def test_written_candidates_file_validates(tmp_path: Path) -> None:
    from shed.cli import main

    fixtures = tmp_path / "fixtures"
    generate_demo_exports(fixtures)
    out = tmp_path / "out"
    assert main(["demo", "--fixtures", str(fixtures), "--out", str(out)]) == 0
    payload = json.loads((out / CANDIDATES_FILENAME).read_text(encoding="utf-8"))
    _validator().validate(payload)
