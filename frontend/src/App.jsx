import { useEffect, useState } from 'react'
import './App.css'
import TransactionPage from './pages/TransactionIntelligence/TransactionPage'
import OverviewPage from './pages/Overview/OverviewPage'
import BehaviorPage from './pages/Behavior/BehaviorPage'
import PopulationPage from './pages/Population/PopulationPage'
import AgentIntelligencePage from './pages/Agents/AgentIntelligencePage'
import CaseManagementPage from './pages/Cases/CaseManagementPage'
import LLMInvestigatorPage from './pages/LLM/LLMInvestigatorPage'

const API_BASE = '/api'

const navItems = [
  { section: 'Workspace', id: 'overview', label: 'Overview' },
  { section: 'Workspace', id: 'population', label: 'Population' },
  { section: 'Monitoring', id: 'transactions', label: 'Transactions' },
  { section: 'Monitoring', id: 'behavior', label: 'Behavior analytics' },
  { section: 'Monitoring', id: 'drift', label: 'Concept drift' },
  { section: 'Monitoring', id: 'scenarios', label: 'Scenarios' },
  { section: 'Monitoring', id: 'networks', label: 'Network intelligence' },
  { section: 'Investigation', id: 'agents', label: 'Agent findings' },
  { section: 'Investigation', id: 'cases', label: 'Case management' },
  { section: 'Investigation', id: 'llm', label: 'LLM reports' },
  { section: 'Governance', id: 'validation', label: 'Validation' },
  { section: 'Governance', id: 'reports', label: 'Reports' },
]

function App() {
  const [active, setActive] = useState('overview')
  const [apiHealth, setApiHealth] = useState('checking')
  const [driftPeriods, setDriftPeriods] = useState([])
  const [scenarioData, setScenarioData] = useState({ scenarios: [], prevalence: [] })
  const [networkData, setNetworkData] = useState({ graph: null, metrics: null, structures: [] })
  const [validationData, setValidationData] = useState({ summary: null, checklist: [], quality: null })
  const [reportData, setReportData] = useState({ simulation: null, behavior: null, drift: null, network: null, validation: null })
  const [simulations, setSimulations] = useState([])
  const [selectedSimulation, setSelectedSimulation] = useState('')
  const [runningAgents, setRunningAgents] = useState(false)
  const [generatingSimulation, setGeneratingSimulation] = useState(false)
  const [agentStatus, setAgentStatus] = useState('')
  const [agentRefreshKey, setAgentRefreshKey] = useState(0)
  const [dashboardError, setDashboardError] = useState('')
  const [globalSearch, setGlobalSearch] = useState('')
  const [submittedSearch, setSubmittedSearch] = useState('')

  useEffect(() => {
    setDashboardError('')
    Promise.all([
      fetch(`${API_BASE}/simulations`),
      fetch(`${API_BASE}/health`),
    ])
      .then(async ([simulationsResponse, healthResponse]) => {
        if (!simulationsResponse.ok || !healthResponse.ok) throw new Error('Dashboard services are unavailable')
        return [await simulationsResponse.json(), await healthResponse.json()]
      })
      .then(([data, health]) => {
        const available = data.simulations || []
        setSimulations(available)
        setSelectedSimulation(available[available.length - 1] || '')
        setApiHealth(health.status === 'ok' ? 'online' : 'degraded')
      })
      .catch((error) => {
        setApiHealth('offline')
        setDashboardError(error.message)
      })
  }, [])

  useEffect(() => {
    setDashboardError('')
    const simParam = selectedSimulation ? `?sim_id=${encodeURIComponent(selectedSimulation)}` : ''
    const loadDrift = async () => {
      try {
        const res = await fetch(`${API_BASE}/drift/periods${simParam}`)
        if (!res.ok) throw new Error('drift unavailable')
        setDriftPeriods((await res.json()).periods || [])
      } catch (error) {
        setDashboardError(error.message)
        setDriftPeriods([])
      }
    }

    const loadScenarios = async () => {
      try {
        const [summary, prevalence] = await Promise.all([
          fetch(`${API_BASE}/scenarios${simParam}`),
          fetch(`${API_BASE}/scenarios/prevalence${simParam}`),
        ])
        if (!summary.ok || !prevalence.ok) throw new Error('Scenario data is unavailable')
        setScenarioData({
          scenarios: (await summary.json()).scenarios || [],
          prevalence: (await prevalence.json()).prevalence || [],
        })
      } catch (error) {
        setDashboardError(error.message)
        setScenarioData({ scenarios: [], prevalence: [] })
      }
    }

    const loadNetworks = async () => {
      try {
        const [graph, metrics, structures] = await Promise.all([
          fetch(`${API_BASE}/networks/graph?center_account=ACC_10001${selectedSimulation ? `&sim_id=${encodeURIComponent(selectedSimulation)}` : ''}`),
          fetch(`${API_BASE}/networks/metrics?center_account=ACC_10001${selectedSimulation ? `&sim_id=${encodeURIComponent(selectedSimulation)}` : ''}`),
          fetch(`${API_BASE}/networks/suspicious-structures${simParam}`),
        ])
        if (!graph.ok || !metrics.ok || !structures.ok) throw new Error('Network analytics are unavailable')
        setNetworkData({
          graph: await graph.json(),
          metrics: await metrics.json(),
          structures: (await structures.json()).structures || [],
        })
      } catch (error) {
        setDashboardError(error.message)
        setNetworkData({ graph: null, metrics: null, structures: [] })
      }
    }

    const loadValidation = async () => {
      try {
        const [summary, checklist, quality] = await Promise.all([
          fetch(`${API_BASE}/validation/summary${simParam}`),
          fetch(`${API_BASE}/validation/checklist${simParam}`),
          fetch(`${API_BASE}/validation/data-quality${simParam}`),
        ])
        if (!summary.ok || !checklist.ok || !quality.ok) throw new Error('Validation data is unavailable')
        setValidationData({
          summary: await summary.json(),
          checklist: (await checklist.json()).checklist || [],
          quality: await quality.json(),
        })
      } catch (error) {
        setDashboardError(error.message)
        setValidationData({ summary: null, checklist: [], quality: null })
      }
    }

    const loadReports = async () => {
      try {
        const [simulation, behavior, drift, network, validation] = await Promise.all([
          fetch(`${API_BASE}/reports/simulation${simParam}`),
          fetch(`${API_BASE}/reports/behavior${simParam}`),
          fetch(`${API_BASE}/reports/drift${simParam}`),
          fetch(`${API_BASE}/reports/network${simParam}`),
          fetch(`${API_BASE}/reports/validation${simParam}`),
        ])
        if (![simulation, behavior, drift, network, validation].every((response) => response.ok)) {
          throw new Error('Report data is unavailable')
        }
        setReportData({
          simulation: await simulation.json(),
          behavior: await behavior.json(),
          drift: await drift.json(),
          network: await network.json(),
          validation: await validation.json(),
        })
      } catch (error) {
        setDashboardError(error.message)
        setReportData({ simulation: null, behavior: null, drift: null, network: null, validation: null })
      }
    }

    loadDrift()
    loadScenarios()
    loadNetworks()
    loadValidation()
    loadReports()
  }, [selectedSimulation])

  const renderDrift = () => (
    <div className="panel">
      <div className="panel-header">
        <h2>Concept Drift</h2>
        <span className="chip">Live API</span>
      </div>
      <div className="p-4 space-y-4">
        <div className="grid gap-3 md:grid-cols-2">
          {driftPeriods.length ? driftPeriods.map((period) => (
            <div key={period.id} className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="text-sm font-medium">{period.label}</div>
              <div className="text-xs text-slate-500">{period.start_day}–{period.end_day}</div>
            </div>
          )) : <div className="text-slate-500">Loading drift periods…</div>}
        </div>
        <div className="rounded border border-slate-200 p-3 text-sm text-slate-600">
          Drift captures period change in transaction volume, channel mix, international share, and device reuse.
        </div>
      </div>
    </div>
  )

  const renderScenarios = () => (
    <div className="panel">
      <div className="panel-header">
        <h2>Scenarios</h2>
        <span className="chip">Inventory</span>
      </div>
      <div className="grid gap-4 p-4 md:grid-cols-2">
        {(scenarioData.scenarios || []).map((scenario) => (
          <div key={scenario.id} className="rounded border border-slate-200 bg-slate-50 p-3">
            <div className="font-medium">{scenario.type}</div>
            <div className="text-xs text-slate-500">{scenario.id} • {scenario.difficulty}</div>
            <div className="mt-2 text-sm">Participants: {scenario.participants} • Transactions: {scenario.transactions}</div>
          </div>
        ))}
      </div>
      <div className="px-4 pb-4">
        <div className="text-sm font-medium mb-2">Prevalence</div>
        <div className="space-y-2">
          {(scenarioData.prevalence || []).map((item) => (
            <div key={item.scenario} className="flex justify-between text-sm text-slate-600">
              <span>{item.scenario}</span>
              <span>{item.count}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )

  const renderNetworks = () => (
    <div className="panel">
      <div className="panel-header">
        <h2>Network Intelligence</h2>
        <span className="chip">Live graph</span>
      </div>
      <div className="grid gap-4 p-4 md:grid-cols-2">
        <div className="rounded border border-slate-200 p-3">
          <div className="text-sm font-medium mb-2">Graph</div>
          <div className="text-xs text-slate-600">
            Nodes: {(networkData.graph?.nodes || []).length} • Edges: {(networkData.graph?.edges || []).length}
          </div>
        </div>
        <div className="rounded border border-slate-200 p-3">
          <div className="text-sm font-medium mb-2">Metrics</div>
          <div className="text-xs text-slate-600">
            {networkData.metrics ? (
              <>
                Degree centrality: {networkData.metrics.degree_centrality} <br />
                Betweenness: {networkData.metrics.betweenness} <br />
                Clustering: {networkData.metrics.clustering}
              </>
            ) : 'Loading metrics…'}
          </div>
        </div>
      </div>
      <div className="px-4 pb-4">
        <div className="text-sm font-medium mb-2">Suspicious structures</div>
        <div className="space-y-2 text-sm text-slate-600">
          {(networkData.structures || []).map((item, idx) => (
            <div key={`${item.type}-${idx}`} className="rounded border border-slate-200 p-2">
              {item.type}
            </div>
          ))}
        </div>
      </div>
    </div>
  )

  const renderValidation = () => (
    <div className="panel">
      <div className="panel-header">
        <h2>Validation</h2>
        <span className="chip">{validationData.summary?.validation_score ?? '98.6%'}</span>
      </div>
      <div className="p-4 space-y-4">
        <div className="score-ring"><span>{validationData.summary?.validation_score ?? '98.6%'}</span></div>
        <div className="space-y-2">
          {(validationData.checklist || []).map((item) => (
            <div key={item.name} className="flex justify-between text-sm text-slate-600">
              <span>{item.name}</span>
              <span>{item.status}</span>
            </div>
          ))}
        </div>
        <div className="text-sm text-slate-600">
          Missing values: {validationData.quality?.missing_values_pct ?? '0.02'}% • Duplicates: {validationData.quality?.duplicate_rows ?? 12}
        </div>
      </div>
    </div>
  )

  const renderReports = () => (
    <div className="panel">
      <div className="panel-header">
        <h2>Reports</h2>
        <span className="chip">Export center</span>
      </div>
      <div className="report-grid p-4">
        {[
          { label: 'Simulation Summary', url: reportData.simulation?.export_links?.csv || reportData.simulation?.report_url },
          { label: 'Behavior Analysis', url: reportData.behavior?.report_url },
          { label: 'Drift Analysis', url: reportData.drift?.report_url },
          { label: 'Network Analysis', url: reportData.network?.report_url },
          { label: 'Validation Report', url: reportData.validation?.report_url },
        ].map((report) => (
          <div key={report.label} className="report-card">
            <div>{report.label}</div>
            <div className="mt-2 text-[10px] text-slate-500">{report.url || 'Unavailable'}</div>
          </div>
        ))}
      </div>
    </div>
  )

  const runAgents = async () => {
    if (!selectedSimulation || runningAgents) return
    setRunningAgents(true)
    setAgentStatus('')
    try {
      const response = await fetch(`${API_BASE}/simulations/${encodeURIComponent(selectedSimulation)}/agents/run`, {
        method: 'POST',
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Agent execution failed')
      setAgentRefreshKey((value) => value + 1)
      setActive('agents')
      setAgentStatus(`Agents completed: ${data.count ?? 0} findings for ${selectedSimulation}`)
    } catch (error) {
      setAgentStatus(`Agent execution failed: ${error.message}`)
    } finally {
      setRunningAgents(false)
    }
  }

  const generateSimulation = async () => {
      if (generatingSimulation || runningAgents) return
      setGeneratingSimulation(true)
      setAgentStatus('')
      try {
        const response = await fetch(`${API_BASE}/simulations/generate`, { method: 'POST' })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Simulation generation failed')
        const simulationsResponse = await fetch(`${API_BASE}/simulations`)
        const simulationsData = await simulationsResponse.json()
        const available = simulationsData.simulations || []
        setSimulations(available)
        setSelectedSimulation(data.simulation_id)
        setAgentStatus(`New transactions generated: ${data.simulation_id}`)
      } catch (error) {
        setAgentStatus(`Transaction generation failed: ${error.message}`)
      } finally {
        setGeneratingSimulation(false)
      }
  }

  const pages = {
    overview: <OverviewPage simId={selectedSimulation} />,
    population: <PopulationPage simId={selectedSimulation} />,
    transactions: <TransactionPage simId={selectedSimulation} initialSearch={submittedSearch} />,
    behavior: <BehaviorPage simId={selectedSimulation} />,
    drift: renderDrift(),
    scenarios: renderScenarios(),
    networks: renderNetworks(),
    agents: <AgentIntelligencePage refreshKey={agentRefreshKey} simId={selectedSimulation} />,
    cases: <CaseManagementPage simId={selectedSimulation} />,
    llm: <LLMInvestigatorPage simId={selectedSimulation} />,
    validation: renderValidation(),
    reports: renderReports(),
  }

  return (
    <div className="dashboard-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">SBS</div>
          <div><div className="brand-label">CLEARCASE</div><div className="brand-caption">AML intelligence</div></div>
        </div>

        <nav className="nav-stack">
          {['Workspace', 'Monitoring', 'Investigation', 'Governance'].map((section) => (
            <div className="nav-group" key={section}>
              <div className="nav-section-label">{section}</div>
              {navItems.filter((item) => item.section === section).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`nav-button ${active === item.id ? 'active' : ''}`}
                  onClick={() => setActive(item.id)}
                  aria-current={active === item.id ? 'page' : undefined}
                >
                  <span className={`nav-icon nav-icon-${item.id}`} aria-hidden="true" />
                  {item.label}
                </button>
              ))}
            </div>
          ))}
          <div className="sidebar-footer">
            <span className={`health-dot health-dot-${apiHealth}`} />
            <span>API {apiHealth}</span>
            <span className="sidebar-sim-count">{simulations.length} simulations</span>
          </div>
        </nav>
      </aside>

      <main className="main-panel">
        {dashboardError && <div className="panel text-red-700">Live dashboard data unavailable: {dashboardError}</div>}
        <header className="topbar">
          <form className="search-box" onSubmit={(event) => {
            event.preventDefault()
            setSubmittedSearch(globalSearch)
            setActive('transactions')
          }}>
            <span className="search-label">Search</span>
            <input
              className="search-input"
              type="search"
              value={globalSearch}
              onChange={(event) => setGlobalSearch(event.target.value)}
              placeholder="Search transactions, accounts, beneficiaries"
              aria-label="Search transaction or entity"
            />
            <button type="submit" className="search-submit">Search</button>
          </form>

          <div className="header-actions">
            <label className="header-pill">
              Simulation:{' '}
              <select
                value={selectedSimulation}
                onChange={(event) => setSelectedSimulation(event.target.value)}
                disabled={!simulations.length}
                aria-label="Select simulation"
              >
                {!simulations.length && <option value="">No simulations</option>}
                {simulations.map((simulation) => (
                  <option key={simulation} value={simulation}>{simulation}</option>
                ))}
              </select>
            </label>
            <span className={`header-pill ${apiHealth === 'online' ? 'success' : ''}`}>API {apiHealth}</span>
            <button type="button" className="secondary-btn" onClick={generateSimulation} disabled={generatingSimulation || runningAgents}>
              {generatingSimulation ? 'Generating…' : 'New simulation'}
            </button>
            <button type="button" className="secondary-btn" onClick={runAgents} disabled={!selectedSimulation || runningAgents || generatingSimulation}>
              {runningAgents ? 'Running agents…' : 'Run Agents'}
            </button>
            <button type="button" className="secondary-btn" onClick={() => setActive('llm')}>Open investigator</button>
          </div>
        </header>
        {agentStatus && (
          <div className={`mx-6 mt-4 rounded-lg border p-3 text-sm ${agentStatus.startsWith('Agents completed') ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : 'border-rose-200 bg-rose-50 text-rose-700'}`}>
            {agentStatus}
          </div>
        )}

        <section className="page-header">
          <div>
            <div className="eyebrow">Financial crime operations</div>
            <h1>{navItems.find((item) => item.id === active)?.label || 'Overview'}</h1>
            <p className="page-context">{selectedSimulation ? `Reviewing ${selectedSimulation}` : 'Generate or select a simulation to begin analysis.'}</p>
          </div>
          <div className={`health-pill ${apiHealth !== 'online' ? 'health-pill-muted' : ''}`}><span className={`health-dot health-dot-${apiHealth}`} />{apiHealth === 'online' ? 'Services online' : `Services ${apiHealth}`}</div>
        </section>

        {pages[active]}
      </main>
    </div>
  )
}

export default App
