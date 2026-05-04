# greenhouse-metrics-app — Claude Code Agent Primer

**Tool:** greenhouse-metrics-app
**Stack:** FastAPI + Vite (React) + SQLite + background scheduler
**API port:** 8011 | **Frontend port:** 5173
**Standards repo:** `c:\git\neon-standards`

---

## Mandatory reads before writing code

1. `c:\git\neon-standards\agents\AI_PRIMER.md`
2. `c:\git\neon-standards\agents\AGENT_GOVERNANCE.md`
3. `c:\git\neon-standards\framework\NEON_INTERNAL_FRAMEWORK.md`
4. This file for greenhouse-metrics-app-specific context

---

## What this tool does

Greenhouse Metrics App pulls hiring pipeline data from the Greenhouse ATS (Applicant Tracking System) API and produces metrics reports for the Neon recruiting team. It runs a background scheduler that periodically fetches data from Greenhouse, stores it in SQLite, and makes it available through a dashboard. Data is Confidential (hiring pipeline data includes candidate names and role details).

---

## Repository layout

```
greenhouse-metrics-app/
├── api/
│   ├── main.py                # FastAPI entry point and route definitions
│   ├── config.py              # Path config (DB path, script engine root)
│   ├── credentials.py         # Greenhouse API credential handling
│   ├── db.py                  # SQLite connection helpers
│   ├── reports.py             # Report generation logic
│   ├── runner.py              # Script runner (calls PowerShell report engine)
│   ├── scheduler_service.py   # Background job scheduler
│   ├── dashboard_extract.py   # Dashboard data extraction
│   ├── requirements.txt
│   └── greenhouse_metrics_app.db   # SQLite database (not committed)
├── web/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── DashboardView.jsx
│   │   └── api.js
│   └── package.json
├── start-greenhouse-metrics-app.ps1
└── CLAUDE.md
```

---

## Environment setup

```powershell
.\start-greenhouse-metrics-app.ps1

# Health check (endpoint exists but needs shape update)
Invoke-RestMethod http://localhost:8011/health
```

**Environment variables** (no `.env.example` yet -- framework gap):

| Variable | Purpose |
|---|---|
| `ALLOW_ORIGINS` | Comma-separated CORS origins (MUST be set -- currently hardcoded, see below) |
| `GH_METRICS_SCRIPTS_ROOT` | Override path to PowerShell report engine root |

---

## Key files

| File | What it is |
|---|---|
| [api/main.py](api/main.py) | FastAPI app and all routes |
| [api/credentials.py](api/credentials.py) | Greenhouse API credential handling |
| [api/scheduler_service.py](api/scheduler_service.py) | Background data fetch scheduler |
| [api/config.py](api/config.py) | Path configuration |

---

## Architecture notes

- The app depends on a separate PowerShell-based report engine at `C:\git\utilities\powershell\greenhouse-metrics`. This path is set in `api/config.py` and can be overridden with `GH_METRICS_SCRIPTS_ROOT`. **This is a hard dependency on a path that may not exist on all machines** -- always check this path exists before running.
- SQLite database is at `api/greenhouse_metrics_app.db`. Delete it to reset.
- The background scheduler runs inside the FastAPI process. Restarts of the API also restart the scheduler.
- Hiring data is **Confidential**. Do not log candidate names, email addresses, or role details in message fields.

---

## Framework compliance gaps (fix these)

1. **CORS hardcoded** -- `api/main.py` hardcodes `["http://localhost:5173"]`. This is the highest-priority fix:
   ```python
   # Replace hardcoded origins with:
   import os
   origins = [o.strip() for o in os.getenv("ALLOW_ORIGINS", "http://localhost:5173").split(",")]
   ```
2. **Missing `.env.example`** -- create with `ALLOW_ORIGINS` and `GH_METRICS_SCRIPTS_ROOT`.
3. **`/health` response shape** -- endpoint exists but is missing `version` and `dependencies` fields.
4. **Missing `CHANGELOG.md`**.
5. **No JWT auth**.

---

## Common tasks

### Run the API
```powershell
cd api
python -m uvicorn main:app --reload --port 8011
```

### Run the frontend
```powershell
cd web
npm run dev
```

---

## Known issues and gotchas

- The PowerShell report engine path (`C:\git\utilities\powershell\greenhouse-metrics`) is a hardcoded Windows path in `config.py`. On a machine where this path does not exist, reports will fail. Check `api/config.py` and set `GH_METRICS_SCRIPTS_ROOT` if needed.
- No `.env.example` exists yet -- environment is configured via `config.py` directly. This is a compliance gap.

---

## Out of scope for this tool

- Does not manage job postings or candidates -- read-only reporting from Greenhouse only.
- No LLM integration.
