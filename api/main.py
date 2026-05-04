import csv
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import db
from config import DEFAULT_OUTPUT_BASE
from credentials import get_credential_status, set_shared_harvest_api_key
from dashboard_extract import (
    dashboard_overview,
    dashboard_report_view,
    dashboard_series,
    rebuild_dashboard_from_historical_runs,
)
from reports import get_default_output_base, list_reports
from runner import RunManager, delete_run_artifacts
from scheduler_service import WeeklyScheduleService


class CreateRunRequest(BaseModel):
    report_type: str
    output_base_path: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class UpdateCredentialRequest(BaseModel):
    harvest_api_key: str = Field(min_length=10)


class CreateScheduleRequest(BaseModel):
    report_type: str
    day_of_week: int = Field(ge=0, le=6, description="0=Monday, 6=Sunday")
    run_time_local: str = Field(pattern=r"^\d{2}:\d{2}$")
    output_base_path: str | None = None
    enabled: bool = True
    params: dict[str, Any] = Field(default_factory=dict)


class UpdateScheduleEnabledRequest(BaseModel):
    enabled: bool


_raw_origins = os.getenv("ALLOW_ORIGINS", "http://localhost:5173")
_allow_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app = FastAPI(title="Greenhouse Metrics App API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

run_manager = RunManager(max_concurrent_runs=1)
schedule_service = WeeklyScheduleService(run_manager)


@app.on_event("startup")
def on_startup() -> None:
    db.init_db()
    run_manager.start()
    schedule_service.start()


@app.on_event("shutdown")
def on_shutdown() -> None:
    schedule_service.shutdown()
    run_manager.stop()


@app.get("/health")
def health() -> dict[str, Any]:
    credential = get_credential_status()
    return {
        "status": "ok",
        "credential_available": credential.available,
        "credential_source": credential.source,
    }


@app.get("/reports")
def reports() -> list[dict[str, Any]]:
    return list_reports()


@app.get("/credentials/status")
def credentials_status() -> dict[str, Any]:
    status = get_credential_status()
    return {
        "available": status.available,
        "source": status.source,
    }


@app.post("/credentials/shared")
def set_shared_credential(payload: UpdateCredentialRequest) -> dict[str, Any]:
    set_shared_harvest_api_key(payload.harvest_api_key)
    return {"status": "ok"}


@app.post("/report-runs")
def create_report_run(payload: CreateRunRequest) -> dict[str, Any]:
    output_base = payload.output_base_path or str(get_default_output_base())
    run_id = run_manager.create_run(
        report_type=payload.report_type,
        params=payload.params,
        output_base_path=output_base,
    )
    return {"run_id": run_id}


@app.get("/report-runs")
def list_report_runs(limit: int = Query(default=100, ge=1, le=500)) -> list[dict[str, Any]]:
    return db.list_runs(limit=limit)


@app.get("/report-runs/{run_id}")
def get_report_run(run_id: str) -> dict[str, Any]:
    run = db.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@app.post("/report-runs/{run_id}/cancel")
def cancel_report_run(run_id: str) -> dict[str, Any]:
    success = run_manager.cancel_run(run_id)
    if not success:
        raise HTTPException(status_code=409, detail="Run cannot be canceled")
    return {"status": "cancel_requested"}


@app.get("/report-runs/{run_id}/logs")
def get_run_logs(run_id: str, limit: int = Query(default=2000, ge=1, le=10000)) -> list[dict[str, Any]]:
    run = db.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return db.list_run_logs(run_id, limit=limit)


@app.get("/report-runs/{run_id}/artifacts")
def get_run_artifacts(run_id: str) -> list[dict[str, Any]]:
    run = db.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return db.list_artifacts(run_id)


@app.delete("/report-runs/{run_id}/artifacts")
def delete_artifacts(run_id: str) -> dict[str, Any]:
    success = delete_run_artifacts(run_id)
    if not success:
        raise HTTPException(status_code=404, detail="Run not found")
    return {"status": "deleted"}


@app.get("/report-runs/{run_id}/artifacts/{name}/download")
def download_artifact(run_id: str, name: str):
    artifact = db.get_artifact(run_id, name)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    path = Path(artifact["path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Artifact file missing")

    return FileResponse(path=str(path), filename=path.name)


@app.get("/report-runs/{run_id}/artifacts/{name}/preview")
def preview_artifact(run_id: str, name: str, limit: int = Query(default=100, ge=1, le=1000)) -> dict[str, Any]:
    artifact = db.get_artifact(run_id, name)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    path = Path(artifact["path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Artifact file missing")

    if path.suffix.lower() != ".csv":
        raise HTTPException(status_code=400, detail="Preview is only supported for CSV artifacts")

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for index, row in enumerate(reader):
            rows.append(row)
            if index + 1 >= limit:
                break

    return {
        "columns": reader.fieldnames or [],
        "rows": rows,
    }


@app.post("/dashboard/rebuild")
def rebuild_dashboard(report_type: str | None = Query(default=None)) -> dict[str, Any]:
    return rebuild_dashboard_from_historical_runs(report_type=report_type)


@app.get("/dashboard/overview")
def get_dashboard_overview() -> dict[str, Any]:
    return dashboard_overview()


@app.get("/dashboard/resume-review")
def get_dashboard_resume_review() -> dict[str, Any]:
    return dashboard_report_view("resume_review_compliance")


@app.get("/dashboard/interviewer-sla")
def get_dashboard_interviewer_sla() -> dict[str, Any]:
    return dashboard_report_view("weekly_interviewer_sla")


@app.get("/dashboard/time-to-schedule")
def get_dashboard_time_to_schedule() -> dict[str, Any]:
    return dashboard_report_view("time_to_schedule")


@app.get("/dashboard/series")
def get_dashboard_series(
    report_type: str = Query(...),
    metric_key: str = Query(...),
    group: str | None = Query(default=None),
    limit: int = Query(default=5000, ge=1, le=50000),
) -> dict[str, Any]:
    try:
        return dashboard_series(
            report_type=report_type,
            metric_key=metric_key,
            group=group,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/schedules")
def list_schedule_items() -> list[dict[str, Any]]:
    return db.list_schedules()


@app.post("/schedules")
def create_schedule(payload: CreateScheduleRequest) -> dict[str, Any]:
    schedule_id = str(uuid4())
    output_base_path = payload.output_base_path or str(DEFAULT_OUTPUT_BASE)
    db.insert_schedule(
        schedule_id=schedule_id,
        report_type=payload.report_type,
        day_of_week=payload.day_of_week,
        run_time_local=payload.run_time_local,
        enabled=payload.enabled,
        output_base_path=output_base_path,
        params=payload.params,
    )
    schedule_service.reload_from_db()
    return {"schedule_id": schedule_id}


@app.patch("/schedules/{schedule_id}/enabled")
def set_schedule_enabled(schedule_id: str, payload: UpdateScheduleEnabledRequest) -> dict[str, Any]:
    schedule = db.get_schedule(schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    db.update_schedule_enabled(schedule_id, payload.enabled)
    schedule_service.reload_from_db()
    return {"status": "ok"}


@app.delete("/schedules/{schedule_id}")
def remove_schedule(schedule_id: str) -> dict[str, Any]:
    schedule = db.get_schedule(schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    db.delete_schedule(schedule_id)
    schedule_service.reload_from_db()
    return {"status": "deleted"}
