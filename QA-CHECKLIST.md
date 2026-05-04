# Greenhouse Metrics App QA Checklist (v1)

## Prerequisites
1. API and web are running.
2. Shared credential is available in Credential Manager or `GREENHOUSE_HARVEST_API_KEY`.
3. Output base path is writable.

## Functional Smoke Tests
1. Run each report manually from UI:
- Resume Review Compliance
- Weekly Interviewer SLA
- Time-to-Schedule
2. Confirm run statuses transition: `queued -> running -> succeeded|failed|canceled`.
3. Confirm cancel works for queued and running jobs.
4. Confirm artifacts list appears after successful runs.
5. Confirm CSV preview renders in-app.
6. Confirm artifact download works.
7. Confirm artifact delete removes files and UI list.
8. Confirm weekly schedule can be created, enabled/disabled, and deleted.

## Report Acceptance Sampling (10 per report)
1. Resume Review report:
- Verify 10 sampled rows against Greenhouse for SLA and classification fields.
- Confirm excluded rows include `ExclusionReason`.
2. Weekly Interviewer SLA report:
- Verify 10 sampled rows for pre/post interview state logic.
- Confirm no `PreInterview` rows are flagged overdue.
3. Time-to-Schedule report:
- Verify 10 sampled rows for recruiter action timing and candidate response timing.
- Confirm each row contains `TriggerSource`.

## Security and Data Handling Checks
1. Confirm API key is not written to project files.
2. Confirm logs do not print full secret values.
3. Confirm output retention/deletion behavior works with 60-day policy operations.
