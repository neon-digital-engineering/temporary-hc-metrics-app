# Greenhouse Metrics App (API)

FastAPI backend that orchestrates existing PowerShell report engines.

## Quick start
```powershell
cd C:\git\greenhouse-metrics-app\api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8000
```

## Key endpoints
- `GET /health`
- `GET /reports`
- `POST /report-runs`
- `GET /report-runs`
- `GET /report-runs/{run_id}`
- `POST /report-runs/{run_id}/cancel`
- `GET /report-runs/{run_id}/logs`
- `GET /report-runs/{run_id}/artifacts`
- `GET /report-runs/{run_id}/artifacts/{name}/download`
- `GET /report-runs/{run_id}/artifacts/{name}/preview`
- `DELETE /report-runs/{run_id}/artifacts`
- `GET /schedules`
- `POST /schedules`
- `PATCH /schedules/{schedule_id}/enabled`
- `DELETE /schedules/{schedule_id}`
- `POST /dashboard/rebuild`
- `GET /dashboard/overview`
- `GET /dashboard/resume-review`
- `GET /dashboard/interviewer-sla`
- `GET /dashboard/time-to-schedule`
- `GET /dashboard/series?report_type=&metric_key=&group=`

## Credential policy
- Primary: Windows Credential Manager (`keyring`)
- Fallback: `GREENHOUSE_HARVEST_API_KEY` environment variable
- No plaintext key storage in project files

## Notes
- Queue concurrency is fixed to 1 for v1.
- Execution engine scripts are sourced from:
  - default: `C:\git\utilities\powershell\greenhouse-metrics`
  - override: `GH_METRICS_SCRIPTS_ROOT`

## Dashboard Validation
Run lightweight parity checks against historical run artifacts:

```powershell
cd C:\git\greenhouse-metrics-app\api
.\.venv\Scripts\python.exe .\dashboard_regression_check.py
```
