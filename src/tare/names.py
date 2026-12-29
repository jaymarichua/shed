"""Product names. Change these when the public name changes.

The packaging entry point in pyproject.toml must be updated in the same
change: `[project] name`, `[project.scripts]`, and the GitHub schema URL.
"""

PRODUCT_NAME = "tare"
CLI_NAME = "tare"
PACKAGE_NAME = "tare"
OUTPUT_PREFIX = "tare"
SCHEMA_VERSION = f"{OUTPUT_PREFIX}.candidates.v1"
SCHEMA_FILENAME = f"{SCHEMA_VERSION}.json"
SCHEMA_ID = f"https://github.com/jaymarichua/{PACKAGE_NAME}/schema/{SCHEMA_FILENAME}"
CANDIDATES_FILENAME = f"{OUTPUT_PREFIX}-candidates.json"
SUMMARY_FILENAME = f"{OUTPUT_PREFIX}-summary.json"
REPORT_MARKDOWN = f"{OUTPUT_PREFIX}-report.md"
REPORT_HTML = f"{OUTPUT_PREFIX}-report.html"
DEMO_OUT_DIR = f"{OUTPUT_PREFIX}-demo"
SCAN_OUT_DIR = f"{OUTPUT_PREFIX}-out"
PRIVACY_GUARANTEE = "Reads system tables only; zero business data leaves your VPC."
