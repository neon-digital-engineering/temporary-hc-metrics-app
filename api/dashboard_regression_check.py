import json
import math
import sys
from pathlib import Path

import dashboard_extract
import db

SUMMARY_TO_METRIC = {
    "resume_review_compliance": {
        "TotalHiringManagerResumeReviewsAssignedInLastWeek": "kpi.assigned",
        "TotalHiringManagerResumeReviewsCompletedInLastWeek": "kpi.completed",
        "TotalOccurrencesOver12HoursForAssignmentsInLastWeek": "kpi.overdue",
        "CurrentlyOpenAndAlreadyOver12Hours": "kpi.open_overdue",
    },
    "weekly_interviewer_sla": {
        "PostInterviewCompletedCount": "kpi.post_interview_completed",
        "CompletedWithinSlaCount": "kpi.completed_within_sla",
        "CompletedOutOfSlaCount": "kpi.completed_out_of_sla",
        "CurrentlyOverduePendingCount": "kpi.pending_overdue",
    },
    "time_to_schedule": {
        "RecruiterMeasuredCount": "kpi.recruiter_measured",
        "RecruiterWithinSlaCount": "kpi.recruiter_within_sla",
        "RecruiterOutOfSlaCount": "kpi.recruiter_out_of_sla",
        "CandidateResponseMeasuredCount": "kpi.candidate_measured",
    },
}


def _summary_for_run(run_id: str) -> dict:
    artifact = db.get_artifact(run_id, "summary.json")
    if not artifact:
        return {}
    path = Path(artifact["path"])
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def _close_enough(a: float | None, b: float | None) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)


def main() -> int:
    db.init_db()
    dashboard_extract.rebuild_dashboard_from_historical_runs()

    failures: list[str] = []
    for report_type, pairs in SUMMARY_TO_METRIC.items():
        latest = db.get_latest_run_for_report(report_type)
        if not latest or latest.get("status") != "succeeded":
            print(f"[skip] {report_type}: no succeeded run")
            continue

        summary = _summary_for_run(latest["run_id"])
        snapshots = {
            row["metric_key"]: row["metric_value"]
            for row in db.list_dashboard_snapshots(report_type=report_type)
            if row.get("group_key") is None
        }

        print(f"[check] {report_type} run={latest['run_id']}")
        for summary_key, metric_key in pairs.items():
            summary_value = summary.get(summary_key)
            metric_value = snapshots.get(metric_key)
            ok = _close_enough(
                float(summary_value) if summary_value is not None else None,
                float(metric_value) if metric_value is not None else None,
            )
            status = "ok" if ok else "mismatch"
            print(f"  - {metric_key}: {status} (summary={summary_value}, snapshot={metric_value})")
            if not ok:
                failures.append(f"{report_type}::{metric_key}")

    if failures:
        print("")
        print("Regression check failed:")
        for item in failures:
            print(f"- {item}")
        return 1

    print("")
    print("Regression check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
