import React, { useEffect, useState } from 'react'

const API_BASE = '/api'

export default function OverviewPage({ simId = '' }) {
  const [report, setReport] = useState(null)
  const [activity, setActivity] = useState(null)
  const [scenarios, setScenarios] = useState([])
  const [validation, setValidation] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    setError('')
    if (!simId) {
      setReport(null)
      setActivity(null)
      setScenarios([])
      setValidation(null)
      return
    }
    let active = true
    const query = `?sim_id=${encodeURIComponent(simId)}`
    const loadOverview = async () => {
      try {
        const responses = await Promise.all([
          fetch(`${API_BASE}/overview/summary${query}`),
          fetch(`${API_BASE}/transactions/activity${query}`),
          fetch(`${API_BASE}/scenarios/prevalence${query}`),
          fetch(`${API_BASE}/validation/summary${query}`),
          fetch(`${API_BASE}/validation/checklist${query}`),
          fetch(`${API_BASE}/validation/data-quality${query}`),
        ])
        if (responses.some((response) => !response.ok)) {
          throw new Error('One or more live overview services are unavailable')
        }
        const [summary, activityData, scenarioData, validationSummary, checklistData, qualityData] =
          await Promise.all(responses.map((response) => response.json()))
        if (!active) return
        setReport(summary.summary || summary)
        setActivity(activityData)
        setScenarios(scenarioData.prevalence || [])
        setValidation({ ...validationSummary, checklist: checklistData.checklist || [], quality: qualityData })
      } catch (err) {
        if (active) setError(err.message)
      }
    }
    loadOverview()
    return () => { active = false }
  }, [simId])

  const summary = report?.summary || report || {}
  const dailyRows = activity?.days || []
  const maxDailyCount = Math.max(1, ...dailyRows.map((day) => Number(day.count || 0)))
  const validationChecks = validation?.checklist || []
  const metrics = [
    { label: 'Customers', value: summary.customers ?? '—' },
    { label: 'Accounts', value: summary.accounts ?? '—' },
    { label: 'Transactions', value: summary.transactions ?? '—' },
    { label: 'Companies', value: summary.companies ?? '—' },
    { label: 'Devices', value: summary.devices ?? '—' },
    { label: 'Suspicious transactions', value: summary.suspicious_transaction_pct != null ? `${Number(summary.suspicious_transaction_pct).toFixed(1)}%` : '—' },
  ]

  return (
    <div className="space-y-6">
      {error && <div className="panel text-red-700">Live overview data unavailable: {error}</div>}
      <div className="grid gap-4 md:grid-cols-3 xl:grid-cols-6">
        {metrics.map((m) => (
          <div key={m.label} className="metric-card">
            <div className="metric-header"><span>{m.label}</span></div>
            <div className="metric-value">{typeof m.value === 'number' ? m.value.toLocaleString() : m.value}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-6 xl:grid-cols-[0.9fr_1.8fr]">
        <div className="panel">
          <div className="panel-header">
            <div><h2>Simulation profile</h2><p className="mt-1 text-xs text-slate-400">{report?.simulation_id || simId}</p></div>
            <span className="chip">{summary.days ?? '—'} days</span>
          </div>
          <div className="overview-profile-grid">
            <div><span>Drift periods</span><strong>{Object.keys(report?.drift?.period_counts || {}).length || '—'}</strong></div>
            <div><span>Scenarios</span><strong>{summary.scenarios?.toLocaleString?.() ?? '—'}</strong></div>
            <div><span>Data issues</span><strong>{validation?.quality?.issues ?? '—'}</strong></div>
            <div><span>Validation</span><strong>{validation ? (validation.checks_passed ? 'Passed' : 'Review') : '—'}</strong></div>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header"><div><h2>Transaction activity</h2><p className="mt-1 text-xs text-slate-400">Daily observed transactions</p></div><span className="chip">{activity?.total?.toLocaleString?.() ?? '—'} total</span></div>
          <div className="overview-activity-chart" aria-label="Daily transaction volume">
            {dailyRows.length ? dailyRows.slice(-14).map((day) => (
              <div className="overview-activity-column" key={day.date} title={`${day.date}: ${Number(day.count).toLocaleString()} transactions`}>
                <span className="overview-activity-count">{Number(day.count).toLocaleString()}</span>
                <div className="overview-activity-bar" style={{ height: `${Math.max(3, (Number(day.count || 0) / maxDailyCount) * 100)}%` }} />
                <span className="overview-activity-date">{day.date.slice(5)}</span>
              </div>
            )) : <div className="overview-chart-empty">No transaction activity available.</div>}
          </div>
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.3fr_0.9fr]">
        <div className="panel">
          <div className="panel-header"><div><h2>Scenario prevalence</h2><p className="mt-1 text-xs text-slate-400">Ground-truth scenario inventory for this simulation</p></div><span className="chip">{scenarios.length} types</span></div>
          <div className="space-y-3">
            {scenarios.length ? scenarios.slice(0, 6).map((item, index) => (
              <div key={item.scenario} className="watch-row">
                <div><div className="watch-name">{item.scenario?.replaceAll('_', ' ')}</div><div className="watch-subtitle">scenario instances</div></div>
                <span className={`count-badge tone-${index % 4}`}>{Number(item.count).toLocaleString()}</span>
              </div>
            )) : <div className="overview-chart-empty">No scenario records for this simulation.</div>}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header"><div><h2>Data quality checks</h2><p className="mt-1 text-xs text-slate-400">Validation results, not assumed status</p></div><span className={`chip ${validation?.checks_passed ? 'overview-chip-good' : ''}`}>{validation ? (validation.checks_passed ? 'Passed' : 'Review') : 'Unavailable'}</span></div>
          <div className="note-list">
            {validationChecks.length ? validationChecks.map((item) => (
              <div className="note-row" key={item.name}>
                <span className={`note-status ${item.status === 'ok' ? 'ok' : ''}`}>{item.status}</span>
                <span>{item.name.replaceAll('_', ' ')}</span>
              </div>
            )) : <div className="overview-chart-empty">Validation checks are unavailable.</div>}
            {validation?.quality && <div className="overview-quality-footnote">{validation.quality.rows?.toLocaleString?.() ?? '—'} rows scanned · {validation.quality.issues ?? 0} integrity issues</div>}
        </div>
      </div>
    </div>
    </div>
  )
}
