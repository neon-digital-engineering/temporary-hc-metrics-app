import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import db

REPORT_TITLES = {
    "resume_review_compliance": "Resume Review Compliance",
    "weekly_interviewer_sla": "Weekly Interviewer SLA",
    "time_to_schedule": "Time-to-Schedule",
}


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        lowered = text.lower()
        if lowered in ("true", "yes"):
            return 1.0
        if lowered in ("false", "no"):
            return 0.0
        return None


def _is_truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    lowered = str(value).strip().lower()
    return lowered in ("1", "true", "yes", "y")


def _read_json(
    path: Path,
    warnings: list[str] | None = None,
    artifact_name: str | None = None,
) -> dict[str, Any]:
    if not path.exists():
        if warnings is not None:
            warnings.append(f"Missing artifact: {artifact_name or path.name}")
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        if warnings is not None:
            warnings.append(f"Malformed JSON in {artifact_name or path.name}: {exc}")
        return {}


def _read_csv_rows(
    path: Path,
    warnings: list[str] | None = None,
    artifact_name: str | None = None,
) -> list[dict[str, Any]]:
    if not path.exists():
        if warnings is not None:
            warnings.append(f"Missing artifact: {artifact_name or path.name}")
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                rows.append(row)
    except Exception as exc:
        if warnings is not None:
            warnings.append(f"Malformed CSV in {artifact_name or path.name}: {exc}")
        return []
    return rows


def _add_point(
    points: list[dict[str, Any]],
    report_type: str,
    metric_key: str,
    metric_date_utc: str,
    run_id: str,
    metric_value: Any = None,
    metric_text: str | None = None,
    group_key: str | None = None,
    group_value: str | None = None,
    source_artifact: str | None = None,
) -> None:
    value = _to_float(metric_value)
    text_value = metric_text
    if value is None and metric_text is None and metric_value is not None:
        text_value = str(metric_value)

    points.append(
        {
            "report_type": report_type,
            "metric_key": metric_key,
            "metric_value": value,
            "metric_text": text_value,
            "metric_date_utc": metric_date_utc,
            "run_id": run_id,
            "group_key": group_key,
            "group_value": group_value,
            "source_artifact": source_artifact,
        }
    )


def _resume_points(
    run_id: str,
    metric_date_utc: str,
    summary: dict[str, Any],
    artifact_map: dict[str, Path],
    warnings: list[str],
) -> list[dict[str, Any]]:
    report_type = "resume_review_compliance"
    points: list[dict[str, Any]] = []

    assigned = summary.get("TotalHiringManagerResumeReviewsAssignedInLastWeek")
    completed = summary.get("TotalHiringManagerResumeReviewsCompletedInLastWeek")
    overdue = summary.get("TotalOccurrencesOver12HoursForAssignmentsInLastWeek")
    open_overdue = summary.get("CurrentlyOpenAndAlreadyOver12Hours")

    _add_point(points, report_type, "kpi.assigned", metric_date_utc, run_id, assigned, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.completed", metric_date_utc, run_id, completed, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.overdue", metric_date_utc, run_id, overdue, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.open_overdue", metric_date_utc, run_id, open_overdue, source_artifact="summary.json")

    _add_point(points, report_type, "trend.assigned", metric_date_utc, run_id, assigned, source_artifact="summary.json")
    _add_point(points, report_type, "trend.completed", metric_date_utc, run_id, completed, source_artifact="summary.json")
    _add_point(points, report_type, "trend.overdue", metric_date_utc, run_id, overdue, source_artifact="summary.json")
    _add_point(points, report_type, "trend.open_overdue", metric_date_utc, run_id, open_overdue, source_artifact="summary.json")

    excluded_missing = summary.get("ExcludedMissingStageContext")
    _add_point(points, report_type, "attention.unresolved", metric_date_utc, run_id, excluded_missing, source_artifact="summary.json")
    _add_point(points, report_type, "attention.open_overdue", metric_date_utc, run_id, open_overdue, source_artifact="summary.json")

    diagnostics = _read_csv_rows(
        artifact_map.get("resume_review_diagnostics.csv", Path("__missing__")),
        warnings=warnings,
        artifact_name="resume_review_diagnostics.csv",
    )
    exclusion_counts: dict[str, int] = defaultdict(int)
    for row in diagnostics:
        reason = (row.get("ExclusionReason") or "").strip()
        if reason:
            exclusion_counts[reason] += 1
    for reason, count in exclusion_counts.items():
        _add_point(
            points,
            report_type,
            "dist.exclusion_reason",
            metric_date_utc,
            run_id,
            count,
            group_key="reason",
            group_value=reason,
            source_artifact="resume_review_diagnostics.csv",
        )

    owners = _read_csv_rows(
        artifact_map.get("outstanding_over_12h_by_owner.csv", Path("__missing__")),
        warnings=warnings,
        artifact_name="outstanding_over_12h_by_owner.csv",
    )
    for row in owners:
        owner = (row.get("HiringManager") or row.get("HiringManagerUserId") or "unknown").strip()
        count = row.get("Count")
        _add_point(
            points,
            report_type,
            "dist.open_over12_owner",
            metric_date_utc,
            run_id,
            count,
            group_key="owner",
            group_value=owner,
            source_artifact="outstanding_over_12h_by_owner.csv",
        )

    completed_owners = _read_csv_rows(
        artifact_map.get("completed_over_12h_by_owner.csv", Path("__missing__")),
        warnings=warnings,
        artifact_name="completed_over_12h_by_owner.csv",
    )
    for row in completed_owners:
        owner = (row.get("HiringManager") or row.get("HiringManagerUserId") or "unknown").strip()
        count = row.get("Count")
        _add_point(
            points,
            report_type,
            "dist.completed_over12_owner",
            metric_date_utc,
            run_id,
            count,
            group_key="owner",
            group_value=owner,
            source_artifact="completed_over_12h_by_owner.csv",
        )

    return points


def _interviewer_points(
    run_id: str,
    metric_date_utc: str,
    summary: dict[str, Any],
    artifact_map: dict[str, Path],
    warnings: list[str],
) -> list[dict[str, Any]]:
    report_type = "weekly_interviewer_sla"
    points: list[dict[str, Any]] = []

    within = summary.get("CompletedWithinSlaCount")
    out = summary.get("CompletedOutOfSlaCount")
    pending = summary.get("CurrentlyOverduePendingCount")
    unresolved = summary.get("UnresolvedCount")
    completed = summary.get("PostInterviewCompletedCount")

    _add_point(points, report_type, "kpi.post_interview_completed", metric_date_utc, run_id, completed, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.completed_within_sla", metric_date_utc, run_id, within, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.completed_out_of_sla", metric_date_utc, run_id, out, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.pending_overdue", metric_date_utc, run_id, pending, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.unresolved", metric_date_utc, run_id, unresolved, source_artifact="summary.json")

    _add_point(points, report_type, "trend.completed_within_sla", metric_date_utc, run_id, within, source_artifact="summary.json")
    _add_point(points, report_type, "trend.completed_out_of_sla", metric_date_utc, run_id, out, source_artifact="summary.json")
    _add_point(points, report_type, "trend.pending_overdue", metric_date_utc, run_id, pending, source_artifact="summary.json")
    _add_point(points, report_type, "attention.pending_overdue", metric_date_utc, run_id, pending, source_artifact="summary.json")
    _add_point(points, report_type, "attention.unresolved", metric_date_utc, run_id, unresolved, source_artifact="summary.json")

    details = _read_csv_rows(
        artifact_map.get("interviewer_sla_details.csv", Path("__missing__")),
        warnings=warnings,
        artifact_name="interviewer_sla_details.csv",
    )
    state_counts: dict[str, int] = defaultdict(int)
    for row in details:
        state = (row.get("ClassificationState") or "Unknown").strip()
        state_counts[state] += 1
    for state, count in state_counts.items():
        _add_point(
            points,
            report_type,
            "dist.classification_state",
            metric_date_utc,
            run_id,
            count,
            group_key="classification_state",
            group_value=state,
            source_artifact="interviewer_sla_details.csv",
        )

    weekly = _read_csv_rows(
        artifact_map.get("interviewer_weekly_summary.csv", Path("__missing__")),
        warnings=warnings,
        artifact_name="interviewer_weekly_summary.csv",
    )
    for row in weekly:
        interviewer = (row.get("Interviewer") or row.get("InterviewerUserId") or "unknown").strip()
        count = row.get("CompletedOutOfSlaCount")
        _add_point(
            points,
            report_type,
            "dist.out_of_sla_interviewer",
            metric_date_utc,
            run_id,
            count,
            group_key="interviewer",
            group_value=interviewer,
            source_artifact="interviewer_weekly_summary.csv",
        )

    return points


def _time_to_schedule_points(
    run_id: str,
    metric_date_utc: str,
    summary: dict[str, Any],
    artifact_map: dict[str, Path],
    warnings: list[str],
) -> list[dict[str, Any]]:
    report_type = "time_to_schedule"
    points: list[dict[str, Any]] = []

    measured = summary.get("RecruiterMeasuredCount")
    within = summary.get("RecruiterWithinSlaCount")
    out = summary.get("RecruiterOutOfSlaCount")
    candidate_measured = summary.get("CandidateResponseMeasuredCount")
    unresolved = summary.get("UnresolvedCount")

    _add_point(points, report_type, "kpi.recruiter_measured", metric_date_utc, run_id, measured, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.recruiter_within_sla", metric_date_utc, run_id, within, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.recruiter_out_of_sla", metric_date_utc, run_id, out, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.candidate_measured", metric_date_utc, run_id, candidate_measured, source_artifact="summary.json")
    _add_point(points, report_type, "kpi.unresolved", metric_date_utc, run_id, unresolved, source_artifact="summary.json")
    _add_point(points, report_type, "attention.recruiter_out_of_sla", metric_date_utc, run_id, out, source_artifact="summary.json")
    _add_point(points, report_type, "attention.unresolved", metric_date_utc, run_id, unresolved, source_artifact="summary.json")

    pct = None
    w = _to_float(within)
    m = _to_float(measured)
    if w is not None and m is not None and m > 0:
        pct = round((w / m) * 100.0, 2)
    _add_point(points, report_type, "trend.recruiter_attainment_pct", metric_date_utc, run_id, pct, source_artifact="summary.json")

    weekly = _read_csv_rows(
        artifact_map.get("recruiter_weekly_time_to_schedule_summary.csv", Path("__missing__")),
        warnings=warnings,
        artifact_name="recruiter_weekly_time_to_schedule_summary.csv",
    )
    recruiter_medians: list[float] = []
    candidate_medians: list[float] = []
    for row in weekly:
        ra = _to_float(row.get("MedianRecruiterActionHours"))
        cr = _to_float(row.get("MedianCandidateResponseHours"))
        if ra is not None:
            recruiter_medians.append(ra)
        if cr is not None:
            candidate_medians.append(cr)

        recruiter = (row.get("Recruiter") or row.get("RecruiterUserId") or "unknown").strip()
        out_count = row.get("RecruiterOutOfSlaCount")
        _add_point(
            points,
            report_type,
            "dist.recruiter_out_of_sla",
            metric_date_utc,
            run_id,
            out_count,
            group_key="recruiter",
            group_value=recruiter,
            source_artifact="recruiter_weekly_time_to_schedule_summary.csv",
        )

    recruiter_med = None
    if recruiter_medians:
        recruiter_med = sorted(recruiter_medians)[len(recruiter_medians) // 2]
    candidate_med = None
    if candidate_medians:
        candidate_med = sorted(candidate_medians)[len(candidate_medians) // 2]

    _add_point(
        points,
        report_type,
        "trend.median_recruiter_action_hours",
        metric_date_utc,
        run_id,
        recruiter_med,
        source_artifact="recruiter_weekly_time_to_schedule_summary.csv",
    )
    _add_point(
        points,
        report_type,
        "trend.median_candidate_response_hours",
        metric_date_utc,
        run_id,
        candidate_med,
        source_artifact="recruiter_weekly_time_to_schedule_summary.csv",
    )

    details = _read_csv_rows(
        artifact_map.get("time_to_schedule_details.csv", Path("__missing__")),
        warnings=warnings,
        artifact_name="time_to_schedule_details.csv",
    )
    delay_owner_counts: dict[str, int] = defaultdict(int)
    trigger_source_counts: dict[str, int] = defaultdict(int)
    for row in details:
        delay = (row.get("DelayOwner") or "unresolved").strip()
        src = (row.get("TriggerSource") or "unresolved").strip()
        delay_owner_counts[delay] += 1
        trigger_source_counts[src] += 1

    for delay, count in delay_owner_counts.items():
        _add_point(
            points,
            report_type,
            "dist.delay_owner",
            metric_date_utc,
            run_id,
            count,
            group_key="delay_owner",
            group_value=delay,
            source_artifact="time_to_schedule_details.csv",
        )

    for src, count in trigger_source_counts.items():
        _add_point(
            points,
            report_type,
            "dist.trigger_source",
            metric_date_utc,
            run_id,
            count,
            group_key="trigger_source",
            group_value=src,
            source_artifact="time_to_schedule_details.csv",
        )

    return points


def extract_dashboard_for_run(
    run: dict[str, Any],
    rebuild_snapshot: bool = True,
) -> dict[str, Any]:
    run_id = run["run_id"]
    report_type = run["report_type"]
    metric_date_utc = run.get("finished_at_utc") or run.get("created_at_utc")
    warnings: list[str] = []

    artifacts = db.list_artifacts(run_id)
    artifact_map: dict[str, Path] = {}
    for artifact in artifacts:
        artifact_map[artifact["name"]] = Path(artifact["path"])

    summary_path = artifact_map.get("summary.json")
    if summary_path:
        summary = _read_json(summary_path, warnings=warnings, artifact_name="summary.json")
    else:
        summary = {}
        warnings.append("Missing artifact: summary.json")
    metric_date_utc = summary.get("ReportGeneratedAtUtc") or metric_date_utc
    if not metric_date_utc:
        metric_date_utc = db.utc_now_iso()

    points: list[dict[str, Any]] = []
    if report_type == "resume_review_compliance":
        points = _resume_points(run_id, metric_date_utc, summary, artifact_map, warnings)
    elif report_type == "weekly_interviewer_sla":
        points = _interviewer_points(run_id, metric_date_utc, summary, artifact_map, warnings)
    elif report_type == "time_to_schedule":
        points = _time_to_schedule_points(run_id, metric_date_utc, summary, artifact_map, warnings)
    else:
        return {
            "run_id": run_id,
            "report_type": report_type,
            "processed": False,
            "reason": "unsupported_report_type",
            "points_inserted": 0,
            "snapshot_rows": 0,
            "warnings": warnings,
        }

    db.clear_dashboard_points_for_run(run_id)
    if points:
        db.insert_dashboard_points(points)
    snapshot_rows = 0
    if rebuild_snapshot:
        snapshot_rows = db.rebuild_dashboard_snapshot(report_type=report_type)
    return {
        "run_id": run_id,
        "report_type": report_type,
        "processed": True,
        "points_inserted": len(points),
        "snapshot_rows": snapshot_rows,
        "warnings": warnings,
    }


def rebuild_dashboard_from_historical_runs(report_type: str | None = None) -> dict[str, Any]:
    runs = db.list_succeeded_runs(report_type=report_type)

    processed_runs = 0
    skipped_runs = 0
    failures = 0
    total_points = 0
    total_warnings = 0
    errors: list[dict[str, Any]] = []
    warning_samples: list[dict[str, Any]] = []

    for run in runs:
        try:
            result = extract_dashboard_for_run(run, rebuild_snapshot=False)
            if result.get("processed"):
                processed_runs += 1
                total_points += int(result.get("points_inserted", 0))
            else:
                skipped_runs += 1
            warnings = result.get("warnings") or []
            total_warnings += len(warnings)
            for warning in warnings[:3]:
                if len(warning_samples) >= 30:
                    break
                warning_samples.append(
                    {
                        "run_id": run["run_id"],
                        "report_type": run["report_type"],
                        "warning": warning,
                    }
                )
        except Exception as exc:
            failures += 1
            errors.append(
                {
                    "run_id": run["run_id"],
                    "report_type": run["report_type"],
                    "error": str(exc),
                }
            )

    if not report_type:
        snapshot_rows = db.rebuild_dashboard_snapshot(report_type=None)
    else:
        snapshot_rows = db.rebuild_dashboard_snapshot(report_type=report_type)

    return {
        "requested_report_type": report_type,
        "historical_runs": len(runs),
        "processed_runs": processed_runs,
        "skipped_runs": skipped_runs,
        "failures": failures,
        "points_inserted": total_points,
        "snapshot_rows": snapshot_rows,
        "warnings": total_warnings,
        "warning_samples": warning_samples,
        "errors": errors[:25],
    }


def _build_series(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(points, key=lambda p: (p["metric_date_utc"], p["point_id"]))
    return [
        {
            "metric_date_utc": p["metric_date_utc"],
            "metric_value": p["metric_value"],
            "run_id": p["run_id"],
            "group_value": p.get("group_value"),
        }
        for p in ordered
    ]


def _latest_distribution(
    report_type: str, metric_key: str, group_key: str
) -> list[dict[str, Any]]:
    points = db.list_dashboard_points(report_type=report_type, metric_key=metric_key, group_key=group_key, limit=20000)
    if not points:
        return []
    latest_date = max(p["metric_date_utc"] for p in points)
    subset = [p for p in points if p["metric_date_utc"] == latest_date]
    subset.sort(key=lambda p: (p.get("metric_value") or 0), reverse=True)
    return [
        {
            "group_value": p.get("group_value"),
            "metric_value": p.get("metric_value"),
            "run_id": p.get("run_id"),
            "metric_date_utc": p.get("metric_date_utc"),
        }
        for p in subset
    ]


def dashboard_overview() -> dict[str, Any]:
    report_types = [
        "resume_review_compliance",
        "weekly_interviewer_sla",
        "time_to_schedule",
    ]
    cards: list[dict[str, Any]] = []
    attention: list[dict[str, Any]] = []

    card_metric_keys = {
        "resume_review_compliance": ["kpi.assigned", "kpi.completed", "kpi.overdue", "kpi.open_overdue", "attention.unresolved"],
        "weekly_interviewer_sla": ["kpi.completed_within_sla", "kpi.completed_out_of_sla", "kpi.pending_overdue", "kpi.unresolved"],
        "time_to_schedule": ["kpi.recruiter_within_sla", "kpi.recruiter_out_of_sla", "kpi.candidate_measured", "kpi.unresolved"],
    }

    trend_metric_keys = {
        "resume_review_compliance": "trend.overdue",
        "weekly_interviewer_sla": "trend.completed_out_of_sla",
        "time_to_schedule": "trend.recruiter_attainment_pct",
    }
    attention_metric_keys = {
        "resume_review_compliance": ["attention.open_overdue", "attention.unresolved"],
        "weekly_interviewer_sla": ["kpi.pending_overdue", "attention.unresolved"],
        "time_to_schedule": ["kpi.recruiter_out_of_sla", "attention.unresolved"],
    }

    snapshots = db.list_dashboard_snapshots()
    snapshot_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for row in snapshots:
        if row.get("group_key") is None:
            snapshot_lookup[(row["report_type"], row["metric_key"])] = row

    for report_type in report_types:
        latest_run = db.get_latest_run_for_report(report_type)
        tiles: dict[str, Any] = {}
        for metric_key in card_metric_keys[report_type]:
            snap = snapshot_lookup.get((report_type, metric_key))
            if snap:
                tiles[metric_key] = {
                    "value": snap.get("metric_value"),
                    "run_id": snap.get("run_id"),
                    "metric_date_utc": snap.get("metric_date_utc"),
                }
            else:
                tiles[metric_key] = {"value": None, "run_id": None, "metric_date_utc": None}

        trend_key = trend_metric_keys[report_type]
        trend_points = db.list_dashboard_points(report_type=report_type, metric_key=trend_key, limit=1000)
        series = _build_series(trend_points[-80:]) if trend_points else []

        cards.append(
            {
                "report_type": report_type,
                "report_title": REPORT_TITLES.get(report_type, report_type),
                "latest_run_status": latest_run["status"] if latest_run else "none",
                "latest_run_id": latest_run["run_id"] if latest_run else None,
                "tiles": tiles,
                "trend_metric_key": trend_key,
                "trend_series": series,
            }
        )

        for metric_key in attention_metric_keys.get(report_type, []):
            metric = tiles.get(metric_key, {})
            value = metric.get("value")
            if value is not None and value > 0:
                attention.append(
                    {
                        "report_type": report_type,
                        "report_title": REPORT_TITLES.get(report_type, report_type),
                        "metric_key": metric_key,
                        "metric_value": value,
                        "run_id": metric.get("run_id"),
                        "metric_date_utc": metric.get("metric_date_utc"),
                    }
                )

    return {"generated_at_utc": db.utc_now_iso(), "cards": cards, "attention": attention}


def dashboard_report_view(report_type: str) -> dict[str, Any]:
    snapshots = db.list_dashboard_snapshots(report_type=report_type)
    tiles = [s for s in snapshots if s.get("group_key") is None and s["metric_key"].startswith("kpi.")]
    attention = [s for s in snapshots if s.get("group_key") is None and s["metric_key"].startswith("attention.")]

    trend_points = db.list_dashboard_points(report_type=report_type, limit=20000)
    trend_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for point in trend_points:
        key = point["metric_key"]
        if key.startswith("trend."):
            trend_map[key].append(point)

    trends = {
        metric_key: _build_series(points)
        for metric_key, points in trend_map.items()
    }

    distributions: dict[str, list[dict[str, Any]]] = {}
    distribution_specs = {
        "resume_review_compliance": [
            ("dist.exclusion_reason", "reason"),
            ("dist.open_over12_owner", "owner"),
            ("dist.completed_over12_owner", "owner"),
        ],
        "weekly_interviewer_sla": [
            ("dist.classification_state", "classification_state"),
            ("dist.out_of_sla_interviewer", "interviewer"),
        ],
        "time_to_schedule": [
            ("dist.delay_owner", "delay_owner"),
            ("dist.trigger_source", "trigger_source"),
            ("dist.recruiter_out_of_sla", "recruiter"),
        ],
    }

    for metric_key, group_key in distribution_specs.get(report_type, []):
        distributions[metric_key] = _latest_distribution(report_type, metric_key, group_key)

    latest_run = db.get_latest_run_for_report(report_type)
    drillthrough_artifacts: list[str] = []
    if latest_run:
        drillthrough_artifacts = [
            item["name"]
            for item in db.list_artifacts(latest_run["run_id"])
            if item["name"].lower().endswith((".csv", ".json", ".md"))
        ]
    return {
        "report_type": report_type,
        "report_title": REPORT_TITLES.get(report_type, report_type),
        "latest_run_id": latest_run["run_id"] if latest_run else None,
        "latest_run_status": latest_run["status"] if latest_run else None,
        "tiles": tiles,
        "attention": attention,
        "trends": trends,
        "distributions": distributions,
        "drillthrough_artifacts": drillthrough_artifacts,
    }


def dashboard_series(
    report_type: str,
    metric_key: str,
    group: str | None = None,
    limit: int = 5000,
) -> dict[str, Any]:
    points = db.list_dashboard_points(
        report_type=report_type,
        metric_key=metric_key,
        group_key=group,
        limit=limit,
    )

    if group:
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for point in points:
            bucket = point.get("group_value") or "unknown"
            grouped[bucket].append(point)
        return {
            "report_type": report_type,
            "metric_key": metric_key,
            "group_key": group,
            "series_by_group": [
                {"group_value": key, "series": _build_series(items)}
                for key, items in sorted(grouped.items(), key=lambda x: x[0])
            ],
            "point_count": len(points),
        }

    return {
        "report_type": report_type,
        "metric_key": metric_key,
        "group_key": None,
        "series": _build_series(points),
        "point_count": len(points),
    }
