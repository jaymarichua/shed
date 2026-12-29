from pathlib import Path

from tare.cli import main
from tare.names import SCHEMA_VERSION
from tare.schema import CANDIDATES_SCHEMA


def test_schema_command(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    out = tmp_path / "schema.json"
    rc = main(["schema", "--out", str(out)])
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert SCHEMA_VERSION in text
    assert CANDIDATES_SCHEMA["title"] == SCHEMA_VERSION
    assert "rewrite engine" in text
    assert "paid rewrite" not in text
