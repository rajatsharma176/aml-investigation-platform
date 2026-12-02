import { useCallback, useEffect, useMemo, useState } from 'react'

const API_BASE = '/api'

function responseError(data, fallback) {
  return data?.detail || fallback
}

function providerLabel(provider) {
  if (provider === 'ollama') return 'Ollama'
  if (provider === 'openai-compatible') return 'OpenAI-compatible local API'
  return 'Local model service'
}

export default function LLMInvestigatorPage({ simId = '' }) {
  const [status, setStatus] = useState(null)
  const [runs, setRuns] = useState([])
  const [selectedRunId, setSelectedRunId] = useState('')
  const [findings, setFindings] = useState([])
  const [model, setModel] = useState('')
  const [question, setQuestion] = useState('')
  const [generatedReport, setGeneratedReport] = useState(null)
  const [loading, setLoading] = useState(true)
  const [analyzing, setAnalyzing] = useState(false)
  const [error, setError] = useState('')

  const loadWorkspace = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const statusResponse = await fetch(`${API_BASE}/llm/status`)
      const statusData = await statusResponse.json()
      if (!statusResponse.ok) throw new Error(responseError(statusData, 'Unable to load model status'))
      setStatus(statusData)
      setModel((current) => current && statusData.models?.includes(current) ? current : statusData.model || '')

      if (!simId) {
        setRuns([])
        setSelectedRunId('')
        setFindings([])
        return
      }
      const runResponse = await fetch(`${API_BASE}/agents/runs?sim_id=${encodeURIComponent(simId)}`)
      const runData = await runResponse.json()
      if (!runResponse.ok) throw new Error(responseError(runData, 'Unable to load agent runs'))
      const availableRuns = runData.runs || []
      setRuns(availableRuns)
      setSelectedRunId((current) => availableRuns.some((run) => run.run_id === current)
        ? current
        : availableRuns[0]?.run_id || '')
    } catch (err) {
      setError(err.message)
      setRuns([])
      setFindings([])
    } finally {
      setLoading(false)
    }
  }, [simId])

  useEffect(() => {
    setGeneratedReport(null)
    loadWorkspace()
  }, [loadWorkspace])

  useEffect(() => {
    if (!simId || !selectedRunId) {
      setFindings([])
      return
    }
    let active = true
    const params = new URLSearchParams({
      sim_id: simId,
      run_id: selectedRunId,
      limit: '1000',
    })
    fetch(`${API_BASE}/agents/results?${params}`)
      .then(async (response) => {
        const data = await response.json()
        if (!response.ok) throw new Error(responseError(data, 'Unable to load agent findings'))
        if (active) setFindings(data.results || [])
      })
      .catch((err) => {
        if (active) {
          setError(err.message)
          setFindings([])
        }
      })
    return () => { active = false }
  }, [simId, selectedRunId])

  const runReport = async (event) => {
    event.preventDefault()
    if (!selectedRunId || !simId || analyzing) return
    setAnalyzing(true)
    setError('')
    setGeneratedReport(null)
    try {
      const response = await fetch(`${API_BASE}/llm/report`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          simulation_id: simId,
          run_id: selectedRunId,
          model,
          question,
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(responseError(data, 'LLM report generation failed'))
      setGeneratedReport(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setAnalyzing(false)
    }
  }

  const agentCounts = useMemo(() => {
    const counts = new Map()
    findings.forEach((finding) => {
      counts.set(finding.agent_name, (counts.get(finding.agent_name) || 0) + 1)
    })
    return Array.from(counts, ([agentName, count]) => ({ agentName, count }))
      .sort((left, right) => left.agentName.localeCompare(right.agentName))
  }, [findings])
  const selectedRun = runs.find((run) => run.run_id === selectedRunId)
  const serviceReady = Boolean(status?.available && status?.model_available)

  return (
    <div className="llm-workspace">
      <section className="llm-hero">
        <div className="llm-hero-copy">
          <div className="llm-kicker">Agent report drafting · local inference</div>
          <h2>Multi-agent investigation report</h2>
          <p>Generate a draft that synthesizes every agent finding from one run. The model summarizes context; the human investigator owns all decisions.</p>
        </div>
        <div className={`llm-service-state ${serviceReady ? 'is-ready' : ''}`}>
          <span className="service-indicator" />
          <div>
            <strong>{serviceReady ? 'Model ready' : status?.available ? 'Model not installed' : 'Local model offline'}</strong>
            <span>{status?.provider ? `${providerLabel(status.provider)} · ${status.model}` : 'Checking local model service'}</span>
          </div>
          <button type="button" className="llm-refresh" onClick={loadWorkspace} disabled={loading}>
            {loading ? 'Checking…' : 'Refresh'}
          </button>
        </div>
      </section>

      {!serviceReady && (
        <section className="llm-setup panel">
          <div>
            <strong>Run report generation locally</strong>
            {status?.provider === 'openai-compatible' ? (
              <p>Start your local OpenAI-compatible server at {status.endpoint}. Configure the backend to use this provider and model; agent context stays on this machine.</p>
            ) : (
              <p>Install Ollama, start its local service, and download a model. Agent context is sent only to the loopback Ollama service.</p>
            )}
          </div>
          <code>{status?.provider === 'openai-compatible'
            ? 'AML_LLM_PROVIDER=openai-compatible · AML_LLM_BASE_URL=http://127.0.0.1:1234 · AML_LLM_MODEL=phi-3-mini-4k-instruct'
            : 'ollama pull llama3.1:8b'}</code>
          {status?.error && <span className="llm-config-error" role="alert">{status.error}</span>}
          <span>Then refresh this page.</span>
        </section>
      )}

      {error && <div className="llm-error" role="alert">{error}</div>}

      <div className="llm-grid">
        <section className="panel llm-alert-panel">
          <div className="panel-header">
            <div>
              <h3>Agent run context</h3>
              <p className="llm-subtitle">{simId || 'Select a simulation to load agent runs'}</p>
            </div>
            <span className="chip">{agentCounts.length} agents · {findings.length} findings</span>
          </div>

          <label className="llm-field-label" htmlFor="llm-run">Select an agent run</label>
          <select
            id="llm-run"
            className="input w-full"
            value={selectedRunId}
            onChange={(event) => {
              setSelectedRunId(event.target.value)
              setGeneratedReport(null)
              setError('')
            }}
            disabled={loading || !runs.length}
          >
            {!runs.length && <option value="">{loading ? 'Loading agent runs…' : 'No agent runs available'}</option>}
            {runs.map((run) => (
              <option key={run.run_id} value={run.run_id}>
                {run.run_id} · {Number(run.finding_count || 0).toLocaleString()} findings
              </option>
            ))}
          </select>

          {selectedRun ? (
            <div className="llm-finding-card">
              <div className="llm-finding-topline">
                <span className="llm-risk-label">Complete run context</span>
                <strong>{Number(selectedRun.finding_count || 0).toLocaleString()}<small> findings</small></strong>
              </div>
              <dl className="llm-finding-meta">
                <div><dt>Run ID</dt><dd>{selectedRun.run_id}</dd></div>
                <div><dt>Simulation</dt><dd>{selectedRun.simulation_id}</dd></div>
                <div><dt>Agents included</dt><dd>{agentCounts.length}</dd></div>
                <div><dt>Findings loaded</dt><dd>{findings.length}</dd></div>
              </dl>
              <div className="llm-signal-list">
                {agentCounts.map(({ agentName, count }) => (
                  <span key={agentName}>{agentName} · {count}</span>
                ))}
                {!agentCounts.length && <span>Loading findings from this run…</span>}
              </div>
            </div>
          ) : (
            <div className="llm-empty-state">
              <strong>{loading ? 'Loading agent runs' : 'No agent runs yet'}</strong>
              <span>{loading ? 'Fetching persisted results from all agents.' : 'Run the AML agents for this simulation before generating a report.'}</span>
            </div>
          )}

          <form className="llm-question-form" onSubmit={runReport}>
            <label className="llm-field-label" htmlFor="llm-model">Local model</label>
            <select id="llm-model" className="input w-full" value={model} onChange={(event) => setModel(event.target.value)} disabled={!status?.models?.length}>
              {status?.models?.length
                ? status.models.map((item) => <option key={item} value={item}>{item}</option>)
                : <option value={model}>{model || 'No model detected'}</option>}
            </select>
            <label className="llm-field-label" htmlFor="llm-question">Report focus <span>Optional</span></label>
            <textarea
              id="llm-question"
              className="input llm-question-input"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              maxLength={1000}
              placeholder="e.g. Emphasize how findings from different agents relate."
            />
            <button type="submit" className="primary-btn llm-run-button" disabled={!serviceReady || !selectedRunId || !findings.length || analyzing}>
              {analyzing ? 'Generating report…' : 'Generate agent report'}
            </button>
          </form>
        </section>

        <section className="panel llm-analysis-panel">
          <div className="panel-header">
            <div>
              <h3>Draft investigation report</h3>
              <p className="llm-subtitle">All-agent synthesis · finding references · human review required</p>
            </div>
            {generatedReport && <span className="llm-model-badge">{generatedReport.source_finding_count} findings</span>}
          </div>

          {analyzing ? (
            <div className="llm-thinking" aria-live="polite">
              <span className="llm-spinner" />
              <div><strong>Synthesizing agent findings</strong><span>Organizing the selected run into a source-linked report…</span></div>
            </div>
          ) : generatedReport ? (
            <div className="llm-analysis-content">
              <div className="llm-summary-block">
                <span className="llm-section-label">{generatedReport.report.report_title}</span>
                <p>{generatedReport.report.executive_summary}</p>
              </div>
              <div className="llm-evidence-block">
                <span className="llm-section-label">Agent findings</span>
                {generatedReport.report.agent_sections.map((section, index) => (
                  <article className="llm-evidence-item" key={`${section.agent_name}-${index}`}>
                    <span className="llm-evidence-source">{section.agent_name}</span>
                    <p>{section.summary}</p>
                    <div className="llm-signal-list">
                      {section.source_result_ids.map((resultId) => <span key={resultId}>{resultId}</span>)}
                    </div>
                  </article>
                ))}
              </div>
              <div className="llm-recommendations">
                <span className="llm-section-label">Cross-agent observations</span>
                {generatedReport.report.cross_agent_observations.length ? (
                  <ol>{generatedReport.report.cross_agent_observations.map((item, index) => (
                    <li key={`${index}-${item.observation}`}>
                      {item.observation}
                      {item.source_result_ids.length > 0 && <span className="llm-muted"> Sources: {item.source_result_ids.join(', ')}</span>}
                    </li>
                  ))}</ol>
                ) : <p className="llm-muted">No cross-agent observations were returned.</p>}
              </div>
              {generatedReport.report.limitations.length > 0 && (
                <div className="llm-limitations">
                  <strong>Report limitations</strong>
                  <ul>{generatedReport.report.limitations.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul>
                </div>
              )}
              <div className="llm-disclaimer">{generatedReport.disclaimer}</div>
            </div>
          ) : (
            <div className="llm-empty-state llm-analysis-empty">
              <div className="llm-empty-mark">AI</div>
              <strong>Your agent report will appear here</strong>
              <span>Select a run to synthesize every agent finding. The model drafts a report only; a human reviewer remains responsible for decisions.</span>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
