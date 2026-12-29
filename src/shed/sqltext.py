"""Inspect SQL or notebook text for tables, streaming, UDFs and ML."""

from __future__ import annotations

import re
from collections.abc import Iterable

_TABLE_RE = re.compile(
    r"\b(?:from|join|into|update|table)\s+"
    r"(?:delta\.`([^`]+)`|parquet\.`([^`]+)`|"
    r"([A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*){0,2}))",
    re.IGNORECASE,
)

STREAMING_PATTERNS = (
    re.compile(r"\bread_stream\b", re.I),
    re.compile(r"\breadStream\b"),
    re.compile(r"\bwriteStream\b"),
    re.compile(r"\bcloud_files\b", re.I),
    re.compile(r"\bSTREAM\s*\(", re.I),
    re.compile(r"\bTRIGGER\s+(?:ONCE|AVAILABLE_NOW|PROCESSINGTIME|CONTINUOUS)\b", re.I),
    re.compile(r"\bapply_changes\b", re.I),
    re.compile(r"\bCREATE\s+(?:OR\s+REFRESH\s+)?STREAMING\s+TABLE\b", re.I),
)

UDF_ML_PATTERNS = (
    re.compile(r"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:TEMPORARY\s+)?FUNCTION\b", re.I),
    re.compile(r"\bpython_udf\b", re.I),
    re.compile(r"\bpyspark\.sql\.functions\.udf\b", re.I),
    re.compile(r"\b@udf\b"),
    re.compile(r"\bmlflow\b", re.I),
    re.compile(r"\bspark\.ml\b", re.I),
    re.compile(r"\bsklearn\b", re.I),
    re.compile(r"\bxgboost\b", re.I),
    re.compile(r"\btensorflow\b", re.I),
    re.compile(r"\btorch\b", re.I),
    re.compile(r"\bautoml\b", re.I),
    re.compile(r"\bfeature_store\b", re.I),
    re.compile(r"\bpredict\s*\(", re.I),
)

NON_LAKEHOUSE_PATTERNS = (
    re.compile(r"\bjdbc\b", re.I),
    re.compile(r"\bmongodb\b", re.I),
    re.compile(r"\bkafka\b", re.I),
    re.compile(r"\bsnowflake\b", re.I),
    re.compile(r"\bbigquery\b", re.I),
    re.compile(r"\bread_files\s*\([^)]*format\s*=>\s*['\"]csv['\"]", re.I),
)

LAKEHOUSE_PATTERNS = (
    re.compile(r"\bdelta\b", re.I),
    re.compile(r"\bparquet\b", re.I),
    re.compile(r"\bread_files\b", re.I),
    re.compile(r"\buniform\b", re.I),
)

GPU_PATTERNS = (
    re.compile(r"\bgpu\b", re.I),
    re.compile(r"\bg[45]\.", re.I),
    re.compile(r"\bp[34]\.", re.I),
    re.compile(r"\ba10", re.I),
    re.compile(r"\ba100", re.I),
)


def _matches(text: str, patterns: Iterable[re.Pattern[str]]) -> bool:
    return any(p.search(text) for p in patterns)


def is_streaming(text: str | None, trigger_types: Iterable[str] = ()) -> bool:
    triggers = {t.upper() for t in trigger_types if t}
    if triggers & {"CONTINUOUS", "CONTINUOUS_EXACTLY_ONCE"}:
        return True
    if not text:
        return False
    return _matches(text, STREAMING_PATTERNS)


def has_udf_or_ml(text: str | None) -> bool:
    if not text:
        return False
    return _matches(text, UDF_ML_PATTERNS)


def has_non_lakehouse_source(text: str | None) -> bool:
    if not text:
        return False
    return _matches(text, NON_LAKEHOUSE_PATTERNS)


def has_lakehouse_read(text: str | None) -> bool:
    if not text:
        return False
    if has_non_lakehouse_source(text):
        return False
    if _matches(text, LAKEHOUSE_PATTERNS):
        return True
    # Unity Catalog three-part or two-part table names in FROM/JOIN.
    return bool(extract_tables(text))


def is_serving_query(text: str | None, statement_type: str | None = None) -> bool:
    kind = (statement_type or "").strip().upper()
    if kind in {"SELECT", "SHOW", "DESCRIBE", "DESC", "EXPLAIN"}:
        return True
    if kind in {"INSERT", "REPLACE", "CREATE", "MERGE", "UPDATE", "DELETE", "COPY"}:
        return False
    if not text:
        return False
    stripped = text.lstrip().lstrip("(").lstrip().upper()
    return stripped.startswith("SELECT") or stripped.startswith("WITH ")


def looks_like_gpu(sku_names: Iterable[str], node_types: Iterable[str], text: str | None) -> bool:
    blob = " ".join([*sku_names, *node_types, text or ""])
    if "GPU" in blob.upper() or "SERVERLESS_GPU" in blob.upper():
        return True
    return _matches(blob, GPU_PATTERNS)


def extract_tables(text: str | None) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    skip = {"select", "where", "lateral", "from", "join", "into", "update", "table"}
    for match in _TABLE_RE.finditer(text):
        ident = next((g for g in match.groups() if g), None)
        if not ident:
            continue
        cleaned = ident.replace("`", "").replace('"', "").strip()
        key = cleaned.lower()
        if key in skip:
            continue
        if key not in seen:
            seen.add(key)
            found.append(cleaned)
    return found
