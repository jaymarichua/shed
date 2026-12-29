"""Map SKU names and billing origin to a compute type."""

from __future__ import annotations

from shed.models import ComputeType


def classify_compute(
    sku_name: str | None,
    billing_origin_product: str | None,
    is_serverless: bool | None,
    sql_tier: str | None,
) -> ComputeType:
    sku = (sku_name or "").upper()
    origin = (billing_origin_product or "").upper()
    tier = (sql_tier or "").upper()

    if "GPU" in sku or origin in {"AI_RUNTIME", "MODEL_SERVING"} and "GPU" in sku:
        return "gpu"
    if origin == "MODEL_SERVING" or "MODEL_SERVING" in sku or "INFERENCE" in sku:
        return "model_serving"
    if origin == "DLT" or "DLT" in sku or "PIPELINE" in sku:
        return "dlt"
    if origin == "SQL" or "SQL" in sku:
        if is_serverless or "SERVERLESS" in sku:
            return "sql_serverless"
        if tier == "PRO" or "PRO" in sku:
            return "sql_pro"
        return "sql_classic"
    if origin == "INTERACTIVE" or "SERVERLESS_INTERACTIVE" in sku:
        return "interactive_serverless"
    if origin == "JOBS" or "JOBS" in sku:
        if is_serverless or "SERVERLESS" in sku:
            return "jobs_serverless"
        return "jobs"
    if origin == "ALL_PURPOSE" or "ALL_PURPOSE" in sku:
        return "all_purpose"
    if "ALL_PURPOSE" in sku:
        return "all_purpose"
    return "other"


def dominant_compute(types: list[ComputeType]) -> ComputeType:
    if not types:
        return "other"
    priority: list[ComputeType] = [
        "gpu",
        "model_serving",
        "dlt",
        "sql_serverless",
        "sql_pro",
        "sql_classic",
        "jobs_serverless",
        "jobs",
        "interactive_serverless",
        "all_purpose",
        "other",
    ]
    present = set(types)
    for item in priority:
        if item in present:
            return item
    return "other"
