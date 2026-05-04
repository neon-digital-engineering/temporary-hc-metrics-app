import { useEffect, useMemo, useState } from 'react'
import { api } from './api'
import DashboardView from './DashboardView'

const defaultOutputBasePath = 'C:\\git\\utilities\\powershell\\greenhouse-metrics\\outputs'

const reportDefaults = {
  resume_review_compliance: {
    overdue_hours: 12,
    resume_review_stage_pattern: '(?i)resume|application review|hiring manager review',
    disable_stage_filter: false,
  },
  weekly_interviewer_sla: {
    sla_hours: 12,
  },
  time_to_schedule: {
    sla_hours: 24,
    candidate_response_hours_threshold: 24,
    interview_stage_pattern: '(?i)interview',
    fallback_events_csv: '',
  },
}

function formatDateTimeLocal(date = new Date()) {
  const pad = (n) => String(n).padStart(2, '0')
  const y = date.getFullYear()
  const m = pad(date.getMonth() + 1)
  const d = pad(date.getDate())
  const hh = pad(date.getHours())
  const mm = pad(date.getMinutes())
  return `${y}-${m}-${d}T${hh}:${mm}`
}

function toIsoMaybe(localValue) {
  if (!localValue) return undefined
  const dt = new Date(localValue)
  if (Number.isNaN(dt.getTime())) return undefined
  return dt.toISOString()
}

function StatusPill({ value }) {
  const normalized = (value || '').toLowerCase()
  return <span className={`pill ${normalized}`}>{value || 'unknown'}</span>
}

export default function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem('gm_theme') || 'dark')
  const [reports, setReports] = useState([])
  const [runs, setRuns] = useState([])
  const [schedules, setSchedules] = useState([])
  const [selectedReportType, setSelectedReportType] = useState('')
  const [selectedRunId, setSelectedRunId] = useState('')
  const [selectedRun, setSelectedRun] = useState(null)
  const [logs, setLogs] = useState([])
  const [artifacts, setArtifacts] = useState([])
  const [preview, setPreview] = useState({ columns: [], rows: [], name: '' })
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const [activeView, setActiveView] = useState('runs')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const [credentialStatus, setCredentialStatus] = useState({ available: false, source: 'missing' })
  const [credentialInput, setCredentialInput] = useState('')

  const [form, setForm] = useState({
    output_base_path: defaultOutputBasePath,
    window_start: formatDateTimeLocal(new Date(Date.now() - 7 * 24 * 60 * 60 * 1000)),
    window_end: formatDateTimeLocal(new Date()),
    enable_summary_markdown: true,
    verbose_mode: false,
    ...reportDefaults.resume_review_compliance,
  })

  const [scheduleForm, setScheduleForm] = useState({
    day_of_week: 0,
    run_time_local: '09:00',
    output_base_path: defaultOutputBasePath,
    enabled: true,
  })

  const selectedReport = useMemo(
    () => reports.find((r) => r.report_type === selectedReportType) || null,
    [reports, selectedReportType],
  )

  useEffect(() => {
    localStorage.setItem('gm_theme', theme)
    document.body.className = theme === 'dark' ? 'theme-dark' : 'theme-light'
  }, [theme])

  useEffect(() => {
    const load = async () => {
      try {
        const [reportsData, runsData, schedulesData, credentialData] = await Promise.all([
          api.reports(),
          api.listRuns(),
          api.listSchedules(),
          api.credentialStatus(),
        ])
        setReports(reportsData)
        setRuns(runsData)
        setSchedules(schedulesData)
        setCredentialStatus(credentialData)
        if (!selectedReportType && reportsData.length > 0) {
          setSelectedReportType(reportsData[0].report_type)
        }
      } catch (e) {
        setError(e.message)
      }
    }

    load()
    const id = setInterval(load, 3000)
    return () => clearInterval(id)
  }, [selectedReportType])

  useEffect(() => {
    if (!selectedRunId) return

    const loadRun = async () => {
      try {
        const [run, runLogs, runArtifacts] = await Promise.all([
          api.getRun(selectedRunId),
          api.runLogs(selectedRunId),
          api.runArtifacts(selectedRunId),
        ])
        setSelectedRun(run)
        setLogs(runLogs)
        setArtifacts(runArtifacts)
      } catch (e) {
        setError(e.message)
      }
    }

    loadRun()
    const id = setInterval(loadRun, 2000)
    return () => clearInterval(id)
  }, [selectedRunId])

  const handleReportTypeChange = (reportType) => {
    setSelectedReportType(reportType)
    setForm((prev) => ({
      ...prev,
      ...reportDefaults[reportType],
    }))
  }

  const buildRunPayload = () => {
    const params = {
      window_start: toIsoMaybe(form.window_start),
      window_end: toIsoMaybe(form.window_end),
      enable_summary_markdown: !!form.enable_summary_markdown,
      verbose_mode: !!form.verbose_mode,
    }

    if (selectedReportType === 'resume_review_compliance') {
      params.overdue_hours = Number(form.overdue_hours || 12)
      params.resume_review_stage_pattern = form.resume_review_stage_pattern || undefined
      params.disable_stage_filter = !!form.disable_stage_filter
    }

    if (selectedReportType === 'weekly_interviewer_sla') {
      params.sla_hours = Number(form.sla_hours || 12)
    }

    if (selectedReportType === 'time_to_schedule') {
      params.sla_hours = Number(form.sla_hours || 24)
      params.candidate_response_hours_threshold = Number(form.candidate_response_hours_threshold || 24)
      params.interview_stage_pattern = form.interview_stage_pattern || undefined
      params.fallback_events_csv = form.fallback_events_csv || undefined
    }

    return {
      report_type: selectedReportType,
      output_base_path: form.output_base_path || defaultOutputBasePath,
      params,
    }
  }

  const runNow = async () => {
    setBusy(true)
    setError('')
    try {
      const payload = buildRunPayload()
      const result = await api.createRun(payload)
      setSelectedRunId(result.run_id)
      setPreview({ columns: [], rows: [], name: '' })
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const cancelSelectedRun = async () => {
    if (!selectedRunId) return
    try {
      await api.cancelRun(selectedRunId)
    } catch (e) {
      setError(e.message)
    }
  }

  const deleteSelectedArtifacts = async () => {
    if (!selectedRunId) return
    try {
      await api.deleteArtifacts(selectedRunId)
      setArtifacts([])
      setPreview({ columns: [], rows: [], name: '' })
    } catch (e) {
      setError(e.message)
    }
  }

  const previewArtifact = async (artifactName) => {
    if (!selectedRunId) return
    try {
      const data = await api.previewArtifact(selectedRunId, artifactName)
      setPreview({ ...data, name: artifactName })
    } catch (e) {
      setError(e.message)
    }
  }

  const saveCredential = async () => {
    try {
      await api.setSharedCredential(credentialInput)
      setCredentialInput('')
      const status = await api.credentialStatus()
      setCredentialStatus(status)
    } catch (e) {
      setError(e.message)
    }
  }

  const createSchedule = async () => {
    try {
      const payload = {
        report_type: selectedReportType,
        day_of_week: Number(scheduleForm.day_of_week),
        run_time_local: scheduleForm.run_time_local,
        output_base_path: scheduleForm.output_base_path || defaultOutputBasePath,
        enabled: !!scheduleForm.enabled,
        params: buildRunPayload().params,
      }
      await api.createSchedule(payload)
      const schedulesData = await api.listSchedules()
      setSchedules(schedulesData)
    } catch (e) {
      setError(e.message)
    }
  }

  const toggleSchedule = async (scheduleId, enabled) => {
    try {
      await api.setScheduleEnabled(scheduleId, enabled)
      const schedulesData = await api.listSchedules()
      setSchedules(schedulesData)
    } catch (e) {
      setError(e.message)
    }
  }

  const removeSchedule = async (scheduleId) => {
    try {
      await api.deleteSchedule(scheduleId)
      const schedulesData = await api.listSchedules()
      setSchedules(schedulesData)
    } catch (e) {
      setError(e.message)
    }
  }

  const openRunFromDashboard = (runId) => {
    if (!runId) return
    setSelectedRunId(runId)
    setActiveView('runs')
  }

  return (
    <div className={`app ${theme}`}>
      <header className="topbar">
        <div>
          <h1>Greenhouse Metrics App</h1>
          <p>Local-first report runner for non-technical users.</p>
        </div>
        <button className="btn secondary" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
          {theme === 'dark' ? 'Light Mode' : 'Dark Mode'}
        </button>
      </header>

      <section className="view-switch">
        <button className={`btn tiny ${activeView === 'runs' ? '' : 'secondary'}`} onClick={() => setActiveView('runs')}>
          Runs
        </button>
        <button className={`btn tiny ${activeView === 'dashboards' ? '' : 'secondary'}`} onClick={() => setActiveView('dashboards')}>
          Dashboards
        </button>
      </section>

      {activeView === 'runs' ? (
        <>

      <section className="credential-panel">
        <div>
          <strong>Shared credential:</strong> {credentialStatus.available ? 'Available' : 'Missing'} ({credentialStatus.source})
        </div>
        <div className="credential-actions">
          <input
            type="password"
            placeholder="Set shared Harvest API key"
            value={credentialInput}
            onChange={(e) => setCredentialInput(e.target.value)}
          />
          <button className="btn" onClick={saveCredential} disabled={!credentialInput}>Save to Credential Manager</button>
        </div>
      </section>

      <section className="report-cards">
        {reports.map((report) => (
          <button
            key={report.report_type}
            className={`report-card ${selectedReportType === report.report_type ? 'selected' : ''}`}
            onClick={() => handleReportTypeChange(report.report_type)}
          >
            <h3>{report.title}</h3>
            <p>{report.description}</p>
          </button>
        ))}
      </section>

      {error ? <div className="error">{error}</div> : null}

      <main className="layout">
        <section className="panel">
          <h2>Run Report</h2>
          <label>Output base path</label>
          <input
            value={form.output_base_path}
            onChange={(e) => setForm((prev) => ({ ...prev, output_base_path: e.target.value }))}
          />

          <label>Window start</label>
          <input
            type="datetime-local"
            value={form.window_start}
            onChange={(e) => setForm((prev) => ({ ...prev, window_start: e.target.value }))}
          />

          <label>Window end</label>
          <input
            type="datetime-local"
            value={form.window_end}
            onChange={(e) => setForm((prev) => ({ ...prev, window_end: e.target.value }))}
          />

          <div className="toggles">
            <label><input type="checkbox" checked={!!form.enable_summary_markdown} onChange={(e) => setForm((prev) => ({ ...prev, enable_summary_markdown: e.target.checked }))} /> summary.md</label>
            <label><input type="checkbox" checked={!!form.verbose_mode} onChange={(e) => setForm((prev) => ({ ...prev, verbose_mode: e.target.checked }))} /> verbose mode</label>
          </div>

          <button className="btn secondary" onClick={() => setAdvancedOpen((v) => !v)}>
            {advancedOpen ? 'Hide Advanced Options' : 'Show Advanced Options'}
          </button>

          {advancedOpen ? (
            <div className="advanced">
              {selectedReportType === 'resume_review_compliance' ? (
                <>
                  <label>Overdue hours</label>
                  <input type="number" value={form.overdue_hours} onChange={(e) => setForm((prev) => ({ ...prev, overdue_hours: e.target.value }))} />
                  <label>Resume stage pattern</label>
                  <input value={form.resume_review_stage_pattern || ''} onChange={(e) => setForm((prev) => ({ ...prev, resume_review_stage_pattern: e.target.value }))} />
                  <label><input type="checkbox" checked={!!form.disable_stage_filter} onChange={(e) => setForm((prev) => ({ ...prev, disable_stage_filter: e.target.checked }))} /> Disable stage filter</label>
                </>
              ) : null}

              {selectedReportType === 'weekly_interviewer_sla' ? (
                <>
                  <label>SLA hours</label>
                  <input type="number" value={form.sla_hours} onChange={(e) => setForm((prev) => ({ ...prev, sla_hours: e.target.value }))} />
                </>
              ) : null}

              {selectedReportType === 'time_to_schedule' ? (
                <>
                  <label>SLA hours</label>
                  <input type="number" value={form.sla_hours} onChange={(e) => setForm((prev) => ({ ...prev, sla_hours: e.target.value }))} />
                  <label>Candidate response threshold hours</label>
                  <input type="number" value={form.candidate_response_hours_threshold} onChange={(e) => setForm((prev) => ({ ...prev, candidate_response_hours_threshold: e.target.value }))} />
                  <label>Interview stage pattern</label>
                  <input value={form.interview_stage_pattern || ''} onChange={(e) => setForm((prev) => ({ ...prev, interview_stage_pattern: e.target.value }))} />
                  <label>Fallback events CSV</label>
                  <input value={form.fallback_events_csv || ''} onChange={(e) => setForm((prev) => ({ ...prev, fallback_events_csv: e.target.value }))} />
                </>
              ) : null}
            </div>
          ) : null}

          <div className="actions">
            <button className="btn" onClick={runNow} disabled={busy || !selectedReport}>Run Now</button>
            <button className="btn danger" onClick={cancelSelectedRun} disabled={!selectedRun || !['queued', 'running'].includes(selectedRun.status)}>Cancel Selected Run</button>
          </div>

          <h3>Weekly Scheduling</h3>
          <label>Day of week (0=Mon ... 6=Sun)</label>
          <input type="number" min="0" max="6" value={scheduleForm.day_of_week} onChange={(e) => setScheduleForm((prev) => ({ ...prev, day_of_week: e.target.value }))} />
          <label>Run time (local)</label>
          <input type="time" value={scheduleForm.run_time_local} onChange={(e) => setScheduleForm((prev) => ({ ...prev, run_time_local: e.target.value }))} />
          <label>Schedule output base path</label>
          <input value={scheduleForm.output_base_path} onChange={(e) => setScheduleForm((prev) => ({ ...prev, output_base_path: e.target.value }))} />
          <button className="btn secondary" onClick={createSchedule} disabled={!selectedReport}>Create Weekly Schedule</button>

          <div className="schedule-list">
            {schedules.map((schedule) => (
              <div key={schedule.schedule_id} className="schedule-item">
                <div>{schedule.report_type} | day {schedule.day_of_week} @ {schedule.run_time_local}</div>
                <div className="schedule-actions">
                  <button className="btn tiny" onClick={() => toggleSchedule(schedule.schedule_id, !schedule.enabled)}>{schedule.enabled ? 'Disable' : 'Enable'}</button>
                  <button className="btn tiny danger" onClick={() => removeSchedule(schedule.schedule_id)}>Delete</button>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="panel">
          <h2>Run History</h2>
          <div className="run-list">
            {runs.map((run) => (
              <button key={run.run_id} className={`run-item ${selectedRunId === run.run_id ? 'selected' : ''}`} onClick={() => setSelectedRunId(run.run_id)}>
                <div className="run-top">
                  <strong>{run.report_type}</strong>
                  <StatusPill value={run.status} />
                </div>
                <div className="small">{run.run_id}</div>
                <div className="small">{run.created_at_utc}</div>
              </button>
            ))}
          </div>

          {selectedRun ? (
            <>
              <h3>Selected Run</h3>
              <div className="small">Run ID: {selectedRun.run_id}</div>
              <div className="small">Output: {selectedRun.output_dir}</div>

              <div className="actions">
                <button className="btn secondary" onClick={deleteSelectedArtifacts}>Delete Artifacts</button>
              </div>

              <h3>Artifacts</h3>
              <div className="artifact-list">
                {artifacts.map((artifact) => (
                  <div key={artifact.artifact_id} className="artifact-item">
                    <div>
                      <strong>{artifact.name}</strong>
                      <div className="small">{artifact.size_bytes} bytes</div>
                    </div>
                    <div className="artifact-actions">
                      {artifact.name.toLowerCase().endsWith('.csv') ? (
                        <button className="btn tiny" onClick={() => previewArtifact(artifact.name)}>Preview</button>
                      ) : null}
                      <a className="btn tiny" href={api.artifactDownloadUrl(selectedRun.run_id, artifact.name)} target="_blank" rel="noreferrer">Download</a>
                    </div>
                  </div>
                ))}
              </div>

              {preview.rows.length > 0 ? (
                <>
                  <h3>Preview: {preview.name}</h3>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          {preview.columns.map((column) => <th key={column}>{column}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {preview.rows.map((row, rowIndex) => (
                          <tr key={rowIndex}>
                            {preview.columns.map((column) => <td key={column}>{row[column]}</td>)}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : null}

              <h3>Logs</h3>
              <pre className="logs">
                {logs.map((log) => `[${log.timestamp_utc}] ${log.stream}: ${log.message}`).join('\n')}
              </pre>
            </>
          ) : (
            <p>Select a run to inspect details.</p>
          )}
        </section>
      </main>
        </>
      ) : (
        <DashboardView onOpenRun={openRunFromDashboard} />
      )}
    </div>
  )
}
