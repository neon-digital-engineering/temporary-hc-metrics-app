# Greenhouse Metrics App (Web)

React + Vite frontend for running Greenhouse reports.

## Quick start
```powershell
cd C:\git\greenhouse-metrics-app\web
npm install
npm run dev
```

App URL: `http://localhost:5173`

## Features in v1
- Report cards for 3 report flows
- Run-now with advanced options collapsed by default
- Run history and status pills
- Cancel running/queued run
- Artifacts: preview/download/delete
- Shared credential status and update action
- Weekly schedule creation/enable/disable/delete

## Dashboard Views (v1)
- Dashboard navigation tab alongside the run console
- Global overview cards with latest run health and mini trends
- Needs-attention panel for unresolved/overdue signals
- Report-specific dashboards:
  - Resume Review Compliance
  - Weekly Interviewer SLA
  - Time-to-Schedule
- KPI tiles include run lineage links for quick jump to run history
