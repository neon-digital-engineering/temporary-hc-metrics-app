from pathlib import Path


APP_ROOT = Path(__file__).parent
DB_PATH = APP_ROOT / "greenhouse_metrics_app.db"

# Existing PowerShell report engine root (kept as source of truth for v1).
SCRIPT_ENGINE_ROOT = Path(
    r"C:\git\utilities\powershell\greenhouse-metrics"
)

# If an environment variable is supplied, prefer it.
SCRIPT_ENGINE_ROOT_ENV = "GH_METRICS_SCRIPTS_ROOT"

DEFAULT_OUTPUT_BASE = Path(
    r"C:\git\utilities\powershell\greenhouse-metrics\outputs"
)
