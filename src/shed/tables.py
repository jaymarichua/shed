"""Documented Databricks system table schemas used by ingest and fixtures.

Column lists follow the Databricks system table references current as of
December 2026. Extra columns in a real export are ignored. Fixtures emit
every documented column.
"""

from __future__ import annotations

USAGE_METADATA_FIELDS = (
    "cluster_id",
    "job_id",
    "warehouse_id",
    "instance_pool_id",
    "node_type",
    "job_run_id",
    "notebook_id",
    "dlt_pipeline_id",
    "endpoint_name",
    "endpoint_id",
    "dlt_update_id",
    "dlt_maintenance_id",
    "metastore_id",
    "run_name",
    "job_name",
    "notebook_path",
    "central_clean_room_id",
    "source_region",
    "destination_region",
    "recipient_id",
    "associated_product",
    "networking_client",
    "app_id",
    "app_name",
    "private_endpoint_name",
    "budget_policy_id",
    "storage_api_type",
    "ai_runtime_workload_id",
    "uc_table_catalog",
    "uc_table_schema",
    "uc_table_name",
    "database_instance_id",
    "sharing_materialization_id",
    "usage_policy_id",
    "agent_bricks_id",
    "base_environment_id",
    "schema_id",
    "table_id",
)

IDENTITY_METADATA_FIELDS = ("run_as", "owned_by", "created_by")

PRODUCT_FEATURES_FIELDS = (
    "jobs_tier",
    "sql_tier",
    "dlt_tier",
    "is_serverless",
    "is_photon",
    "serving_type",
    "offering_type",
    "performance_target",
    "ai_runtime",
    "model_serving",
    "ai_gateway",
    "serverless_gpu",
    "ai_functions",
    "networking",
    "agent_bricks",
)

USAGE_COLUMNS = (
    "record_id",
    "account_id",
    "workspace_id",
    "sku_name",
    "cloud",
    "usage_start_time",
    "usage_end_time",
    "usage_date",
    "custom_tags",
    "usage_unit",
    "usage_quantity",
    "usage_metadata",
    "identity_metadata",
    "record_type",
    "ingestion_date",
    "billing_origin_product",
    "product_features",
    "usage_type",
)

LIST_PRICES_COLUMNS = (
    "price_start_time",
    "price_end_time",
    "account_id",
    "sku_name",
    "cloud",
    "currency_code",
    "usage_unit",
    "pricing",
)

JOBS_COLUMNS = (
    "account_id",
    "workspace_id",
    "job_id",
    "name",
    "description",
    "creator_id",
    "tags",
    "change_time",
    "delete_time",
    "run_as",
    "trigger",
    "trigger_type",
    "triggers",
    "run_as_user_name",
    "creator_user_name",
    "paused",
    "timeout_seconds",
    "health_rules",
    "deployment",
    "create_time",
)

JOB_RUN_TIMELINE_COLUMNS = (
    "account_id",
    "workspace_id",
    "job_id",
    "run_id",
    "period_start_time",
    "period_end_time",
    "trigger_type",
    "run_type",
    "run_name",
    "compute_ids",
    "result_state",
    "termination_code",
    "job_parameters",
    "source_task_run_id",
    "root_task_run_id",
    "compute",
    "termination_type",
    "setup_duration_seconds",
    "queue_duration_seconds",
    "run_duration_seconds",
    "cleanup_duration_seconds",
    "execution_duration_seconds",
)

CLUSTERS_COLUMNS = (
    "account_id",
    "workspace_id",
    "cluster_id",
    "cluster_name",
    "owned_by",
    "create_time",
    "delete_time",
    "driver_node_type",
    "worker_node_type",
    "worker_count",
    "min_autoscale_workers",
    "max_autoscale_workers",
    "auto_termination_minutes",
    "enable_elastic_disk",
    "tags",
    "cluster_source",
    "init_scripts",
    "aws_attributes",
    "azure_attributes",
    "gcp_attributes",
    "driver_instance_pool_id",
    "worker_instance_pool_id",
    "dbr_version",
    "change_time",
    "change_date",
    "data_security_mode",
    "policy_id",
)

QUERY_HISTORY_COLUMNS = (
    "account_id",
    "workspace_id",
    "statement_id",
    "session_id",
    "execution_status",
    "compute",
    "executed_by_user_id",
    "executed_by",
    "statement_text",
    "statement_type",
    "error_message",
    "client_application",
    "client_driver",
    "cache_origin_statement_id",
    "total_duration_ms",
    "waiting_for_compute_duration_ms",
    "waiting_at_capacity_duration_ms",
    "execution_duration_ms",
    "compilation_duration_ms",
    "total_task_duration_ms",
    "result_fetch_duration_ms",
    "start_time",
    "end_time",
    "update_time",
    "read_partitions",
    "pruned_files",
    "read_files",
    "read_rows",
    "produced_rows",
    "read_bytes",
    "pruned_files_bytes",
    "read_files_bytes",
    "read_io_cache_percent",
    "from_result_cache",
    "spilled_local_bytes",
    "written_bytes",
    "written_rows",
    "written_files",
    "shuffle_read_bytes",
    "query_source",
    "query_parameters",
    "executed_as",
    "executed_as_user_id",
    "query_tags",
)

TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "usage": USAGE_COLUMNS,
    "list_prices": LIST_PRICES_COLUMNS,
    "jobs": JOBS_COLUMNS,
    "job_run_timeline": JOB_RUN_TIMELINE_COLUMNS,
    "clusters": CLUSTERS_COLUMNS,
    "query_history": QUERY_HISTORY_COLUMNS,
}

# Columns required to price and attribute spend. Newer Databricks columns may
# appear; older exports may omit recently added optional columns.
REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "usage": (
        "sku_name",
        "usage_start_time",
        "usage_quantity",
        "usage_metadata",
        "usage_date",
    ),
    "list_prices": ("sku_name", "price_start_time", "pricing"),
    "jobs": ("workspace_id", "job_id", "name", "change_time"),
    "job_run_timeline": ("workspace_id", "job_id", "run_id", "period_start_time", "period_end_time"),
    "clusters": ("workspace_id", "cluster_id", "change_time"),
    "query_history": ("workspace_id", "statement_id", "read_bytes"),
}


def _struct(fields: tuple[str, ...], sql_type: str = "VARCHAR") -> str:
    inner = ", ".join(f"{name} {sql_type}" for name in fields)
    return f"STRUCT({inner})"


USAGE_METADATA_SQL = _struct(USAGE_METADATA_FIELDS)
IDENTITY_METADATA_SQL = _struct(IDENTITY_METADATA_FIELDS)
PRODUCT_FEATURES_SQL = (
    "STRUCT(jobs_tier VARCHAR, sql_tier VARCHAR, dlt_tier VARCHAR, "
    "is_serverless BOOLEAN, is_photon BOOLEAN, serving_type VARCHAR, "
    "offering_type VARCHAR, performance_target VARCHAR, "
    "ai_runtime STRUCT(compute_type VARCHAR), "
    "model_serving STRUCT(offering_type VARCHAR), "
    "ai_gateway STRUCT(feature_type VARCHAR), "
    "serverless_gpu STRUCT(workload_type VARCHAR), "
    "ai_functions STRUCT(ai_function VARCHAR), "
    "networking STRUCT(connectivity_type VARCHAR), "
    "agent_bricks STRUCT(problem_type VARCHAR, workload_type VARCHAR))"
)
PRICING_SQL = (
    'STRUCT("default" DECIMAL(38, 18), promotional STRUCT("default" DECIMAL(38, 18)), '
    'effective_list STRUCT("default" DECIMAL(38, 18)))'
)
TRIGGER_SQL = (
    "STRUCT("
    "file_arrival STRUCT(url VARCHAR, min_time_between_triggers_seconds INTEGER, "
    "wait_after_last_change_seconds INTEGER), "
    "periodic STRUCT(interval INTEGER, units VARCHAR), "
    "continuous STRUCT(enabled BOOLEAN), "
    "table_update STRUCT(table_names VARCHAR[], min_time_between_triggers_seconds BIGINT, "
    "wait_after_last_change_seconds BIGINT, condition VARCHAR), "
    "schedule STRUCT(quartz_cron_expression VARCHAR, timezone_id VARCHAR), "
    "pause_status VARCHAR)"
)
HEALTH_RULE_SQL = "STRUCT(metric VARCHAR, operator VARCHAR, value BIGINT)"
JOB_COMPUTE_SQL = 'STRUCT("type" VARCHAR, cluster_id VARCHAR, warehouse_id VARCHAR)'
QUERY_COMPUTE_SQL = 'STRUCT("type" VARCHAR, cluster_id VARCHAR, warehouse_id VARCHAR)'
QUERY_SOURCE_SQL = (
    "STRUCT(alert_id VARCHAR, sql_query_id VARCHAR, dashboard_id VARCHAR, "
    "notebook_id VARCHAR, job_info STRUCT(job_id VARCHAR, job_run_id VARCHAR, "
    "job_task_run_id VARCHAR), legacy_dashboard_id VARCHAR, genie_space_id VARCHAR)"
)
AWS_ATTR_SQL = (
    "STRUCT(first_on_demand BIGINT, availability VARCHAR, zone_id VARCHAR, "
    "instance_profile_arn VARCHAR, spot_bid_price_percent BIGINT, "
    "ebs_volume_type VARCHAR, ebs_volume_count BIGINT, ebs_volume_size BIGINT, "
    "ebs_volume_iops BIGINT, ebs_volume_throughput BIGINT)"
)
AZURE_ATTR_SQL = (
    "STRUCT(first_on_demand BIGINT, availability VARCHAR, spot_bid_max_price DOUBLE)"
)
GCP_ATTR_SQL = (
    "STRUCT(use_preemptible_executors BOOLEAN, google_service_account VARCHAR, "
    "boot_disk_size BIGINT, availability VARCHAR, zone_id VARCHAR, local_ssd_count BIGINT)"
)

TABLE_DDL: dict[str, str] = {
    "usage": f"""
        record_id VARCHAR,
        account_id VARCHAR,
        workspace_id VARCHAR,
        sku_name VARCHAR,
        cloud VARCHAR,
        usage_start_time TIMESTAMPTZ,
        usage_end_time TIMESTAMPTZ,
        usage_date DATE,
        custom_tags MAP(VARCHAR, VARCHAR),
        usage_unit VARCHAR,
        usage_quantity DECIMAL(38, 18),
        usage_metadata {USAGE_METADATA_SQL},
        identity_metadata {IDENTITY_METADATA_SQL},
        record_type VARCHAR,
        ingestion_date DATE,
        billing_origin_product VARCHAR,
        product_features {PRODUCT_FEATURES_SQL},
        usage_type VARCHAR
    """,
    "list_prices": f"""
        price_start_time TIMESTAMPTZ,
        price_end_time TIMESTAMPTZ,
        account_id VARCHAR,
        sku_name VARCHAR,
        cloud VARCHAR,
        currency_code VARCHAR,
        usage_unit VARCHAR,
        pricing {PRICING_SQL}
    """,
    "jobs": f"""
        account_id VARCHAR,
        workspace_id VARCHAR,
        job_id VARCHAR,
        name VARCHAR,
        description VARCHAR,
        creator_id VARCHAR,
        tags MAP(VARCHAR, VARCHAR),
        change_time TIMESTAMPTZ,
        delete_time TIMESTAMPTZ,
        run_as VARCHAR,
        "trigger" {TRIGGER_SQL},
        trigger_type VARCHAR,
        triggers {TRIGGER_SQL}[],
        run_as_user_name VARCHAR,
        creator_user_name VARCHAR,
        paused BOOLEAN,
        timeout_seconds BIGINT,
        health_rules {HEALTH_RULE_SQL}[],
        deployment STRUCT(kind VARCHAR, metadata_file_path VARCHAR),
        create_time TIMESTAMPTZ
    """,
    "job_run_timeline": f"""
        account_id VARCHAR,
        workspace_id VARCHAR,
        job_id VARCHAR,
        run_id VARCHAR,
        period_start_time TIMESTAMPTZ,
        period_end_time TIMESTAMPTZ,
        trigger_type VARCHAR,
        run_type VARCHAR,
        run_name VARCHAR,
        compute_ids VARCHAR[],
        result_state VARCHAR,
        termination_code VARCHAR,
        job_parameters MAP(VARCHAR, VARCHAR),
        source_task_run_id VARCHAR,
        root_task_run_id VARCHAR,
        compute {JOB_COMPUTE_SQL}[],
        termination_type VARCHAR,
        setup_duration_seconds BIGINT,
        queue_duration_seconds BIGINT,
        run_duration_seconds BIGINT,
        cleanup_duration_seconds BIGINT,
        execution_duration_seconds BIGINT
    """,
    "clusters": f"""
        account_id VARCHAR,
        workspace_id VARCHAR,
        cluster_id VARCHAR,
        cluster_name VARCHAR,
        owned_by VARCHAR,
        create_time TIMESTAMPTZ,
        delete_time TIMESTAMPTZ,
        driver_node_type VARCHAR,
        worker_node_type VARCHAR,
        worker_count BIGINT,
        min_autoscale_workers BIGINT,
        max_autoscale_workers BIGINT,
        auto_termination_minutes BIGINT,
        enable_elastic_disk BOOLEAN,
        tags MAP(VARCHAR, VARCHAR),
        cluster_source VARCHAR,
        init_scripts VARCHAR[],
        aws_attributes {AWS_ATTR_SQL},
        azure_attributes {AZURE_ATTR_SQL},
        gcp_attributes {GCP_ATTR_SQL},
        driver_instance_pool_id VARCHAR,
        worker_instance_pool_id VARCHAR,
        dbr_version VARCHAR,
        change_time TIMESTAMPTZ,
        change_date DATE,
        data_security_mode VARCHAR,
        policy_id VARCHAR
    """,
    "query_history": f"""
        account_id VARCHAR,
        workspace_id VARCHAR,
        statement_id VARCHAR,
        session_id VARCHAR,
        execution_status VARCHAR,
        compute {QUERY_COMPUTE_SQL},
        executed_by_user_id VARCHAR,
        executed_by VARCHAR,
        statement_text VARCHAR,
        statement_type VARCHAR,
        error_message VARCHAR,
        client_application VARCHAR,
        client_driver VARCHAR,
        cache_origin_statement_id VARCHAR,
        total_duration_ms BIGINT,
        waiting_for_compute_duration_ms BIGINT,
        waiting_at_capacity_duration_ms BIGINT,
        execution_duration_ms BIGINT,
        compilation_duration_ms BIGINT,
        total_task_duration_ms BIGINT,
        result_fetch_duration_ms BIGINT,
        start_time TIMESTAMPTZ,
        end_time TIMESTAMPTZ,
        update_time TIMESTAMPTZ,
        read_partitions BIGINT,
        pruned_files BIGINT,
        read_files BIGINT,
        read_rows BIGINT,
        produced_rows BIGINT,
        read_bytes BIGINT,
        pruned_files_bytes BIGINT,
        read_files_bytes BIGINT,
        read_io_cache_percent INTEGER,
        from_result_cache BOOLEAN,
        spilled_local_bytes BIGINT,
        written_bytes BIGINT,
        written_rows BIGINT,
        written_files BIGINT,
        shuffle_read_bytes BIGINT,
        query_source {QUERY_SOURCE_SQL},
        query_parameters STRUCT(named_parameters MAP(VARCHAR, VARCHAR), pos_parameters VARCHAR[], truncated BOOLEAN),
        executed_as VARCHAR,
        executed_as_user_id VARCHAR,
        query_tags MAP(VARCHAR, VARCHAR)
    """,
}


def pad_struct(fields: tuple[str, ...], values: dict[str, object] | None) -> dict[str, object]:
    src = values or {}
    return {name: src.get(name) for name in fields}
