# Greenhouse Metrics App

Standalone local-first application that wraps existing PowerShell report engines in a non-technical UI.

## Structure
- `api/` FastAPI + SQLite orchestrator
- `web/` React/Vite frontend
- `start-greenhouse-metrics-app.ps1` launcher

## Current Scope
- Run orchestration for 3 Greenhouse report utilities
- Artifact preview/download/delete and weekly scheduling
- Dashboard views with KPI tiles, trend charts, distributions, and run lineage links

## Decision profile
See implementation decisions at:
`C:\git\utilities\powershell\greenhouse-metrics\planning\greenhouse-metrics-implementation-clarifications.md`
