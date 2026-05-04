import os
from pathlib import Path
from typing import Any

from config import DEFAULT_OUTPUT_BASE, SCRIPT_ENGINE_ROOT, SCRIPT_ENGINE_ROOT_ENV


REPORT_DEFINITIONS: list[dict[str, Any]] = [
    {
        "report_type": "resume_review_compliance",
        "title": "Resume Review Compliance",
        "script_name": "greenhouse_resume_review_report.ps1",
        "description": "Identify resume review assignments that miss the 12-hour SLA.",
    },
    {
        "report_type": "weekly_interviewer_sla",
        "title": "Weekly Interviewer SLA",
        "script_name": "greenhouse_weekly_interviewer_sla_report.ps1",
        "description": "Track interviewer scorecard SLA compliance post-interview.",
    },
    {
        "report_type": "time_to_schedule",
        "title": "Time-to-Schedule",
        "script_name": "greenhouse_time_to_schedule_report.ps1",
        "description": "Measure recruiter scheduling action SLA and candidate response latency.",
    },
]


def list_reports() -> list[dict[str, Any]]:
    return REPORT_DEFINITIONS


def get_report_definition(report_type: str) -> dict[str, Any] | None:
    for definition in REPORT_DEFINITIONS:
        if definition["report_type"] == report_type:
            return definition
    return None


def get_engine_root() -> Path:
    env_value = os.getenv(SCRIPT_ENGINE_ROOT_ENV)
    if env_value:
        return Path(env_value)
    return SCRIPT_ENGINE_ROOT


def get_default_output_base() -> Path:
    return DEFAULT_OUTPUT_BASE


def ensure_report_supported(report_type: str) -> dict[str, Any]:
    definition = get_report_definition(report_type)
    if definition is None:
        raise ValueError(f"Unsupported report_type: {report_type}")
    return definition


def build_script_path(report_type: str) -> Path:
    definition = ensure_report_supported(report_type)
    script_root = get_engine_root()
    return script_root / definition["script_name"]


def _append_switch(args: list[str], switch_name: str, value: bool) -> None:
    if value:
        args.append(switch_name)


def _append_optional(args: list[str], key: str, value: Any) -> None:
    if value is None:
        return
    as_string = str(value).strip()
    if as_string == "":
        return
    args.extend([key, as_string])


def build_script_invocation(
    report_type: str,
    params: dict[str, Any],
    output_dir: Path,
    api_key: str,
) -> list[str]:
    script_path = build_script_path(report_type)
    if not script_path.exists():
        raise FileNotFoundError(f"Script not found: {script_path}")

    args: list[str] = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script_path),
        "-AuthMode",
        "LegacyHarvestToken",
        "-HarvestApiKey",
        api_key,
        "-OutputDirectory",
        str(output_dir),
    ]

    _append_optional(args, "-WindowStart", params.get("window_start"))
    _append_optional(args, "-WindowEnd", params.get("window_end"))

    if report_type == "resume_review_compliance":
        _append_optional(args, "-OverdueHours", params.get("overdue_hours"))
        _append_optional(
            args,
            "-ResumeReviewStagePattern",
            params.get("resume_review_stage_pattern"),
        )
        _append_switch(args, "-DisableStageFilter", bool(params.get("disable_stage_filter", False)))
    elif report_type == "weekly_interviewer_sla":
        _append_optional(args, "-SlaHours", params.get("sla_hours"))
    elif report_type == "time_to_schedule":
        _append_optional(args, "-SlaHours", params.get("sla_hours"))
        _append_optional(
            args,
            "-CandidateResponseHoursThreshold",
            params.get("candidate_response_hours_threshold"),
        )
        _append_optional(args, "-InterviewStagePattern", params.get("interview_stage_pattern"))
        _append_optional(args, "-FallbackEventsCsv", params.get("fallback_events_csv"))

    _append_optional(args, "-FixtureDirectory", params.get("fixture_directory"))
    _append_switch(args, "-VerboseMode", bool(params.get("verbose_mode", False)))
    _append_switch(
        args,
        "-EnableSummaryMarkdown",
        bool(params.get("enable_summary_markdown", True)),
    )

    return args
