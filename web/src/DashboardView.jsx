import { useEffect, useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from './api'

const reportTabs = [
  { key: 'resume_review_compliance', label: 'Resume Review' },
  { key: 'weekly_interviewer_sla', label: 'Interviewer SLA' },
  { key: 'time_to_schedule', label: 'Time-to-Schedule' },
]

function labelFromKey(metricKey = '') {
  return metricKey
    .replace(/^kpi\./, '')
    .replace(/^trend\./, '')
    .replace(/^attention\./, '')
    .replace(/^dist\./, '')
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (m) => m.toUpperCase())
}

function fmt(value) {
  if (value === null || value === undefined) return 'n/a'
  if (typeof value === 'number') {
    if (Number.isInteger(value)) return value.toLocaleString()
    return value.toFixed(2)
  }
  return String(value)
}

function dateLabel(value) {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  return d.toLocaleDateString()
}

function handlePointClick(state, onOpenRun) {
  const payload = state?.activePayload?.[0]?.payload
  if (payload?.run_id) onOpenRun(payload.run_id)
}

function TrendPanel({ title, series, onOpenRun }) {
  const points = useMemo(
    () =>
      (series || []).map((item) => ({
        label: dateLabel(item.metric_date_utc),
        value: item.metric_value ?? 0,
        run_id: item.run_id,
      })),
    [series],
  )

  return (
    <div className="dashboard-card">
      <h4>{title}</h4>
      {points.length ? (
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={points} onClick={(state) => handlePointClick(state, onOpenRun)}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="label" />
              <YAxis />
              <Tooltip />
              <Line type="monotone" dataKey="value" stroke="#57d6ff" strokeWidth={2} dot />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="empty-state">No trend data yet.</div>
      )}
    </div>
  )
}

function DistributionPanel({ title, items, onOpenRun }) {
  const data = useMemo(
    () =>
      (items || []).slice(0, 12).map((item, idx) => ({
        name: item.group_value || 'Unknown',
        value: item.metric_value ?? 0,
        run_id: item.run_id,
        fill: idx % 2 === 0 ? '#8d9eff' : '#5ad7a8',
      })),
    [items],
  )

  return (
    <div className="dashboard-card">
      <h4>{title}</h4>
      {data.length ? (
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={data} onClick={(state) => handlePointClick(state, onOpenRun)}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="name" angle={-20} textAnchor="end" height={60} interval={0} />
              <YAxis />
              <Tooltip />
              <Bar dataKey="value">
                {data.map((entry) => (
                  <Cell key={`${entry.name}-${entry.run_id}`} fill={entry.fill} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="empty-state">No distribution data yet.</div>
      )}
    </div>
  )
}

export default function DashboardView({ onOpenRun }) {
  const [activeReport, setActiveReport] = useState('resume_review_compliance')
  const [overview, setOverview] = useState(null)
  const [reportData, setReportData] = useState(null)
  const [error, setError] = useState('')
  const [rebuildBusy, setRebuildBusy] = useState(false)

  const fetchReport = async (reportType) => {
    if (reportType === 'resume_review_compliance') return api.dashboardResumeReview()
    if (reportType === 'weekly_interviewer_sla') return api.dashboardInterviewerSla()
    return api.dashboardTimeToSchedule()
  }

  const load = async () => {
    try {
      const [overviewData, detailData] = await Promise.all([api.dashboardOverview(), fetchReport(activeReport)])
      setOverview(overviewData)
      setReportData(detailData)
      setError('')
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    load()
    const id = setInterval(load, 6000)
    return () => clearInterval(id)
  }, [activeReport])

  const runRebuild = async () => {
    setRebuildBusy(true)
    try {
      await api.rebuildDashboard(activeReport)
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setRebuildBusy(false)
    }
  }

  const cards = overview?.cards || []
  const attention = overview?.attention || []
  const kpis = (reportData?.tiles || []).filter((tile) => tile.metric_key?.startsWith('kpi.'))
  const reportAttention = reportData?.attention || []
  const trends = Object.entries(reportData?.trends || {})
  const distributions = Object.entries(reportData?.distributions || {})

  return (
    <section className="dashboard-shell">
      <div className="dashboard-toolbar">
        <div className="tab-row">
          {reportTabs.map((report) => (
            <button
              key={report.key}
              className={`btn tiny ${activeReport === report.key ? '' : 'secondary'}`}
              onClick={() => setActiveReport(report.key)}
            >
              {report.label}
            </button>
          ))}
        </div>
        <button className="btn secondary" onClick={runRebuild} disabled={rebuildBusy}>
          {rebuildBusy ? 'Rebuilding...' : 'Rebuild Dashboard Data'}
        </button>
      </div>

      {error ? <div className="error">{error}</div> : null}

      <div className="dashboard-overview-grid">
        {cards.map((card) => (
          <div className="dashboard-card" key={card.report_type}>
            <div className="run-top">
              <h3>{card.report_title || labelFromKey(card.report_type)}</h3>
              <span className={`pill ${(card.latest_run_status || '').toLowerCase()}`}>{card.latest_run_status || 'none'}</span>
            </div>
            <div className="small line-break">{card.latest_run_id || 'No run yet'}</div>
            <div className="tile-row">
              {(Object.entries(card.tiles || {})).slice(0, 4).map(([key, tile]) => (
                <div className="tile" key={key}>
                  <div className="small">{labelFromKey(key)}</div>
                  <strong>{fmt(tile.value)}</strong>
                </div>
              ))}
            </div>
            <TrendPanel title={labelFromKey(card.trend_metric_key)} series={card.trend_series} onOpenRun={onOpenRun} />
          </div>
        ))}
      </div>

      <div className="dashboard-card">
        <h3>Needs Attention</h3>
        {attention.length ? (
          <div className="attention-list">
            {attention.map((item, idx) => (
              <button key={`${item.report_type}-${item.metric_key}-${idx}`} className="attention-item" onClick={() => item.run_id && onOpenRun(item.run_id)}>
                <span>{item.report_title || labelFromKey(item.report_type)}: {labelFromKey(item.metric_key)}</span>
                <strong>{fmt(item.metric_value)}</strong>
              </button>
            ))}
          </div>
        ) : (
          <div className="empty-state">No current attention signals.</div>
        )}
      </div>

      <div className="dashboard-card">
        <div className="run-top">
          <h3>{reportData?.report_title || labelFromKey(activeReport)}</h3>
          <button className="btn tiny secondary" disabled={!reportData?.latest_run_id} onClick={() => reportData?.latest_run_id && onOpenRun(reportData.latest_run_id)}>
            Open Latest Run
          </button>
        </div>
        <div className="tile-row">
          {kpis.length ? (
            kpis.map((tile) => (
              <div className="tile" key={tile.metric_key}>
                <div className="small">{labelFromKey(tile.metric_key)}</div>
                <strong>{fmt(tile.metric_value)}</strong>
                <button className="btn tiny secondary" disabled={!tile.run_id} onClick={() => tile.run_id && onOpenRun(tile.run_id)}>
                  Run
                </button>
              </div>
            ))
          ) : (
            <div className="empty-state">No KPI data yet.</div>
          )}
        </div>

        {reportAttention.length ? (
          <div className="attention-list">
            {reportAttention.map((tile, idx) => (
              <button key={`${tile.metric_key}-${idx}`} className="attention-item" onClick={() => tile.run_id && onOpenRun(tile.run_id)}>
                <span>{labelFromKey(tile.metric_key)}</span>
                <strong>{fmt(tile.metric_value)}</strong>
              </button>
            ))}
          </div>
        ) : null}
      </div>

      <div className="dashboard-detail-grid">
        {trends.map(([key, series]) => (
          <TrendPanel key={key} title={labelFromKey(key)} series={series} onOpenRun={onOpenRun} />
        ))}
        {distributions.map(([key, items]) => (
          <DistributionPanel key={key} title={labelFromKey(key)} items={items} onOpenRun={onOpenRun} />
        ))}
      </div>
    </section>
  )
}
