import { useCallback, useEffect, useMemo, useState } from 'react'

const STATUSES = ['OPEN', 'INVESTIGATING', 'ESCALATED', 'CLOSED']
const PRIORITIES = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
const DISPOSITIONS = ['NONE', 'SUSPICIOUS', 'NOT_SUSPICIOUS', 'INSUFFICIENT_EVIDENCE']

export default function CaseManagementPage({ simId = '' }) {
  const [cases, setCases] = useState([])
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [priorityFilter, setPriorityFilter] = useState('ALL')
  const [search, setSearch] = useState('')
  const [selectedCase, setSelectedCase] = useState(null)
  const [draft, setDraft] = useState(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)

  const loadCases = useCallback(async () => {
    if (!simId) {
      setCases([])
      setLoading(false)
      return
    }
    setLoading(true)
    setError('')
    try {
      const response = await fetch(`/api/agents/cases?sim_id=${encodeURIComponent(simId)}`)
      if (!response.ok) throw new Error('Cases are unavailable')
      setCases((await response.json()).cases || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [simId])

  useEffect(() => {
    setSelectedCase(null)
    setDraft(null)
    loadCases()
  }, [simId, loadCases])

  const filteredCases = useMemo(() => cases.filter((item) => {
    const query = search.trim().toLowerCase()
    return (statusFilter === 'ALL' || item.status === statusFilter)
      && (priorityFilter === 'ALL' || item.priority === priorityFilter)
      && (!query || [item.case_id, item.result_id, item.assignee, item.disposition]
        .filter(Boolean).some((value) => String(value).toLowerCase().includes(query)))
  }), [cases, statusFilter, priorityFilter, search])

  const selectCase = async (item) => {
    setSelectedCase(item)
    setDetail(null)
    setDraft({
      status: item.status || 'OPEN',
      priority: item.priority || 'MEDIUM',
      disposition: item.disposition || 'NONE',
      assignee: item.assignee || '',
      notes: item.notes || '',
    })
    setMessage('')
    setDetailLoading(true)
    try {
      const response = await fetch(`/api/agents/cases/${encodeURIComponent(item.case_id)}?sim_id=${encodeURIComponent(simId)}`)
      if (!response.ok) throw new Error('Case evidence is unavailable')
      setDetail(await response.json())
    } catch (err) {
      setError(err.message)
    } finally {
      setDetailLoading(false)
    }
  }

  const saveCase = async () => {
    if (!selectedCase || !draft || !simId) return
    setSaving(true)
    setError('')
    setMessage('')
    try {
      const response = await fetch(`/api/agents/cases/${encodeURIComponent(selectedCase.case_id)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ simulation_id: simId, ...draft }),
      })
      if (!response.ok) throw new Error('Unable to update case')
      const updated = await response.json()
      setCases((items) => items.map((item) => item.case_id === updated.case_id ? updated : item))
      setSelectedCase(updated)
      setDraft({
        status: updated.status,
        priority: updated.priority,
        disposition: updated.disposition,
        assignee: updated.assignee || '',
        notes: updated.notes || '',
      })
      if (detail) {
        setDetail({ ...detail, case: updated })
      }
      setMessage('Case updated successfully')
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const counts = STATUSES.reduce((acc, status) => {
    acc[status] = cases.filter((item) => item.status === status).length
    return acc
  }, {})

  return (
    <div className="space-y-6">
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2>Case Management</h2>
            <p className="mt-1 text-sm text-slate-500">Investigate and disposition alerts for the selected simulation.</p>
          </div>
          <button type="button" className="secondary-btn" onClick={loadCases}>Refresh cases</button>
        </div>
        {error && <div className="mx-4 mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
        <div className="grid gap-3 p-4 md:grid-cols-4">
          <div className="metric-card"><div className="metric-header"><span>Total cases</span></div><div className="metric-value">{cases.length}</div></div>
          {STATUSES.slice(0, 3).map((status) => (
            <div className="metric-card" key={status}><div className="metric-header"><span>{status}</span></div><div className="metric-value">{counts[status]}</div></div>
          ))}
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.35fr_0.65fr]">
        <div className="panel">
          <div className="panel-header">
            <h3>Investigation queue</h3>
            <div className="flex flex-wrap gap-2">
              <input className="input" placeholder="Search cases" value={search} onChange={(event) => setSearch(event.target.value)} />
              <select className="input" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} aria-label="Filter cases by status">
                <option value="ALL">All statuses</option>
                {STATUSES.map((status) => <option key={status} value={status}>{status}</option>)}
              </select>
              <select className="input" value={priorityFilter} onChange={(event) => setPriorityFilter(event.target.value)} aria-label="Filter cases by priority">
                <option value="ALL">All priorities</option>
                {PRIORITIES.map((priority) => <option key={priority} value={priority}>{priority}</option>)}
              </select>
            </div>
          </div>
          {loading ? <div className="p-4 text-sm text-slate-500">Loading cases…</div> : filteredCases.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500">{simId ? 'No cases match the current filters.' : 'Select a simulation to view cases.'}</div>
          ) : (
            <div className="divide-y divide-slate-100">
              {filteredCases.map((item) => (
                <button type="button" key={item.case_id} onClick={() => selectCase(item)} className={`w-full p-4 text-left transition hover:bg-slate-50 ${selectedCase?.case_id === item.case_id ? 'bg-slate-50' : ''}`}>
                  <div className="flex items-center justify-between gap-3">
                    <strong className="text-sm text-slate-900">{item.case_id}</strong>
                    <span className="chip">{item.priority}</span>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-500">
                    <span>{item.status}</span><span>{item.disposition}</span><span>Alert: {item.result_id}</span><span>{item.assignee || 'Unassigned'}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="panel">
          <div className="panel-header"><h3>Case details</h3></div>
          {!draft ? <div className="p-6 text-sm text-slate-500">Select a case to review and update it.</div> : (
            <div className="space-y-4 p-4">
              <div className="text-xs text-slate-500">Case {selectedCase.case_id} · Finding {selectedCase.result_id}</div>
              {detailLoading && <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-500">Loading investigation evidence…</div>}
              {detail?.investigation?.finding && (
                <div className="rounded-lg border border-blue-100 bg-blue-50 p-3 text-sm">
                  <div className="font-semibold text-blue-900">Finding rationale</div>
                  <div className="mt-1 text-blue-800">
                    {detail.investigation.finding.agent_name} · {detail.investigation.finding.result_type?.replaceAll('_', ' ')} · Risk {detail.investigation.finding.result_data?.risk_score ?? '—'}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs text-blue-700">
                    <span>{detail.investigation.evidence?.transactions?.length || 0} transactions</span>
                    <span>{detail.investigation.evidence?.logins?.length || 0} logins</span>
                    <span>{detail.investigation.evidence?.graph_neighbors?.length || 0} graph links</span>
                    <span>{detail.investigation.evidence?.osint?.length || 0} OSINT records</span>
                  </div>
                </div>
              )}
              <label className="block text-sm text-slate-600">Status<select className="input mt-1 w-full" value={draft.status} onChange={(event) => setDraft({ ...draft, status: event.target.value })}>{STATUSES.map((value) => <option key={value}>{value}</option>)}</select></label>
              <label className="block text-sm text-slate-600">Priority<select className="input mt-1 w-full" value={draft.priority} onChange={(event) => setDraft({ ...draft, priority: event.target.value })}>{PRIORITIES.map((value) => <option key={value}>{value}</option>)}</select></label>
              <label className="block text-sm text-slate-600">Disposition<select className="input mt-1 w-full" value={draft.disposition} onChange={(event) => setDraft({ ...draft, disposition: event.target.value })}>{DISPOSITIONS.map((value) => <option key={value}>{value}</option>)}</select></label>
              <label className="block text-sm text-slate-600">Assignee<input className="input mt-1 w-full" value={draft.assignee} onChange={(event) => setDraft({ ...draft, assignee: event.target.value })} placeholder="Investigator name" /></label>
              <label className="block text-sm text-slate-600">Investigator notes<textarea className="input mt-1 min-h-32 w-full" value={draft.notes} onChange={(event) => setDraft({ ...draft, notes: event.target.value })} /></label>
              <button type="button" className="secondary-btn w-full" onClick={saveCase} disabled={saving}>{saving ? 'Saving…' : 'Save case'}</button>
              {message && <div className="text-sm text-emerald-700">{message}</div>}
              {detail?.audit?.length > 0 && (
                <div className="border-t border-slate-200 pt-4">
                  <h4 className="text-sm font-semibold text-slate-800">Audit history</h4>
                  <div className="mt-2 space-y-2">
                    {detail.audit.map((event) => (
                      <div key={event.event_id} className="rounded-lg bg-slate-50 p-2 text-xs text-slate-600">
                        <div className="flex justify-between gap-2 font-semibold">
                          <span>{event.event_type}</span>
                          <span>{event.created_at ? new Date(event.created_at).toLocaleString() : '—'}</span>
                        </div>
                        <div className="mt-1">{event.actor} · {Object.entries(event.changes || {}).map(([key, value]) => `${key}: ${value}`).join(', ') || 'No details'}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
