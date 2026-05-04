const API_BASE = 'http://localhost:8000'

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })

  if (!response.ok) {
    let detail = 'Request failed'
    try {
      const json = await response.json()
      detail = json.detail || JSON.stringify(json)
    } catch {
      detail = await response.text()
    }
    throw new Error(`${response.status}: ${detail}`)
  }

  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    return response.json()
  }
  return response.text()
}

export const api = {
  health: () => request('/health'),
  reports: () => request('/reports'),
  credentialStatus: () => request('/credentials/status'),
  setSharedCredential: (harvest_api_key) => request('/credentials/shared', {
    method: 'POST',
    body: JSON.stringify({ harvest_api_key }),
  }),

  createRun: (payload) => request('/report-runs', {
    method: 'POST',
    body: JSON.stringify(payload),
  }),
  listRuns: () => request('/report-runs?limit=200'),
  getRun: (runId) => request(`/report-runs/${runId}`),
  cancelRun: (runId) => request(`/report-runs/${runId}/cancel`, { method: 'POST' }),
  runLogs: (runId) => request(`/report-runs/${runId}/logs?limit=5000`),
  runArtifacts: (runId) => request(`/report-runs/${runId}/artifacts`),
  previewArtifact: (runId, name) => request(`/report-runs/${runId}/artifacts/${encodeURIComponent(name)}/preview?limit=150`),
  artifactDownloadUrl: (runId, name) => `${API_BASE}/report-runs/${runId}/artifacts/${encodeURIComponent(name)}/download`,
  deleteArtifacts: (runId) => request(`/report-runs/${runId}/artifacts`, { method: 'DELETE' }),

  listSchedules: () => request('/schedules'),
  createSchedule: (payload) => request('/schedules', {
    method: 'POST',
    body: JSON.stringify(payload),
  }),
  setScheduleEnabled: (scheduleId, enabled) => request(`/schedules/${scheduleId}/enabled`, {
    method: 'PATCH',
    body: JSON.stringify({ enabled }),
  }),
  deleteSchedule: (scheduleId) => request(`/schedules/${scheduleId}`, { method: 'DELETE' }),

  dashboardOverview: () => request('/dashboard/overview'),
  dashboardResumeReview: () => request('/dashboard/resume-review'),
  dashboardInterviewerSla: () => request('/dashboard/interviewer-sla'),
  dashboardTimeToSchedule: () => request('/dashboard/time-to-schedule'),
  dashboardSeries: (report_type, metric_key, group = null, limit = 5000) => {
    const params = new URLSearchParams({ report_type, metric_key, limit: String(limit) })
    if (group) params.set('group', group)
    return request(`/dashboard/series?${params.toString()}`)
  },
  rebuildDashboard: (report_type = null) => {
    const q = report_type ? `?report_type=${encodeURIComponent(report_type)}` : ''
    return request(`/dashboard/rebuild${q}`, { method: 'POST' })
  },
}
