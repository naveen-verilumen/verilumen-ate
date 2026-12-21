import { useEffect, useState } from 'react'

interface RankedEntity {
  entity_id: string
  entity_type: string
  executions: number
  passes: number
  failures: number
  raw_failure_rate: number
  smoothed_failure_rate: number
  rank: number
}

interface DieSummary {
  die_id: string
  execution_mode: string
  overall_result: string
  executed_patterns: number
  pass_count: number
  fail_count: number
  unknown_count: number
  first_failing_pattern: string | null
  total_execution_time_s: number
}

export default function App() {
  const [mode, setMode] = useState<'PRODUCTION' | 'CHARACTERIZATION'>('PRODUCTION')
  const [patternType, setPatternType] = useState<string>('')

  const [stilItems, setStilItems] = useState<RankedEntity[]>([])
  const [dies, setDies] = useState<DieSummary[]>([])
  const [error, setError] = useState<string | null>(null)

  const [selectedStil, setSelectedStil] = useState<string | null>(null)
  const [stilPatterns, setStilPatterns] = useState<RankedEntity[]>([])

  const rankByRawRate = (items: RankedEntity[]): RankedEntity[] => {
    const sorted = [...items].sort(
      (a, b) =>
        b.raw_failure_rate - a.raw_failure_rate ||
        b.failures - a.failures ||
        a.entity_id.localeCompare(b.entity_id)
    )
    return sorted.map((item, idx) => ({ ...item, rank: idx + 1 }))
  }

  useEffect(() => {
    if (!selectedStil) {
      setStilPatterns([])
      return
    }
    const p = new URLSearchParams({
      mode,
      stil_file: selectedStil,
      limit: '200',
    })
    if (patternType) p.set('pattern_type', patternType)
    fetch(`/api/rankings/patterns?${p.toString()}`)
      .then((r) => r.json())
      .then((d) => setStilPatterns(d.items ?? []))
      .catch((err) => setError(String(err)))
  }, [selectedStil, mode, patternType])

  useEffect(() => {
    const stilUrl = `/api/rankings/stil?mode=${mode}`
    const dieUrl = `/api/dies/summary?mode=${mode}`

    Promise.all([
      fetch(stilUrl).then((r) => r.json()),
      fetch(dieUrl).then((r) => r.json()),
    ])
      .then(([sData, dData]) => {
        setStilItems(rankByRawRate(sData.items ?? []))
        setDies(dData.dies ?? [])
        setError(null)
      })
      .catch((err) => setError(String(err)))
  }, [mode])

  const totalPass = dies.reduce((acc, d) => acc + d.pass_count, 0)
  const totalFail = dies.reduce((acc, d) => acc + d.fail_count, 0)
  const totalUnknown = dies.reduce((acc, d) => acc + d.unknown_count, 0)
  const totalPatterns = totalPass + totalFail + totalUnknown
  const failDies = dies.filter((d) => d.overall_result === 'FAIL').length

  const passPct = totalPatterns > 0 ? (totalPass / totalPatterns) * 100 : 0
  const failPct = totalPatterns > 0 ? (totalFail / totalPatterns) * 100 : 0
  const unkPct = totalPatterns > 0 ? (totalUnknown / totalPatterns) * 100 : 0
  const maxStilRate = Math.max(0.0001, ...stilItems.map((s) => s.raw_failure_rate))
  const topChartPatterns = stilPatterns.slice(0, 6)
  const maxPatRate = Math.max(0.0001, ...topChartPatterns.map((p) => p.raw_failure_rate))

  return (
    <div className="dashboard">
      <header className="topbar">
        <div className="title">Log Analyzer - Production</div>
        <div className="controls">
          <label className="control-group">
            Mode
            <select value={mode} onChange={(e) => setMode(e.target.value as 'PRODUCTION' | 'CHARACTERIZATION')}>
              <option value="PRODUCTION">Production (Stop-on-First-Fail)</option>
              <option value="CHARACTERIZATION">Characterization (Full 2,000)</option>
            </select>
          </label>
          <label className="control-group">
            Pattern Type
            <select value={patternType} onChange={(e) => setPatternType(e.target.value)}>
              <option value="">All</option>
              <option value="STUCK_AT">STUCK_AT</option>
              <option value="TRANSITION">TRANSITION</option>
            </select>
          </label>
        </div>
      </header>

      {error && <div style={{ color: '#F16B75', fontSize: 12 }}>API Error: {error}</div>}

      <section className="kpi-row">
        <div className="kpi-card">
          <div>
            <div className="kpi-label">Dies Evaluated</div>
            <div className="kpi-value" style={{ color: '#73B9F5' }}>{dies.length}</div>
          </div>
          <div className="kpi-sub">
            <span className="badge-pass">{dies.length - failDies} PASS</span> /{' '}
            <span className="badge-fail">{failDies} FAIL</span>
          </div>
        </div>

        <div className="kpi-card">
          <div>
            <div className="kpi-label">Total Patterns</div>
            <div className="kpi-value" style={{ color: '#FFFFFF' }}>
              {totalPatterns.toLocaleString()}
            </div>
          </div>
          <div className="kpi-sub">PASS + FAIL + UNKNOWN</div>
        </div>

        <div className="kpi-card">
          <div>
            <div className="kpi-label">Executed Patterns</div>
            <div className="kpi-value" style={{ color: '#35C7C0' }}>
              {(totalPass + totalFail).toLocaleString()}
            </div>
          </div>
          <div className="kpi-sub">
            <span className="badge-pass">{totalPass.toLocaleString()} PASS</span> /{' '}
            <span className="badge-fail">{totalFail.toLocaleString()} FAIL</span>
          </div>
        </div>

        <div className="kpi-card">
          <div>
            <div className="kpi-label">Unexecuted (UNKNOWN)</div>
            <div className="kpi-value" style={{ color: '#E9B44C' }}>
              {totalUnknown.toLocaleString()}
            </div>
          </div>
          <div className="kpi-sub">Excluded from ranking</div>
        </div>
      </section>

      <section className="charts-row">
        <div className="chart-card">
          <div className="panel-title">Execution Distribution</div>
          <div className="stacked-bar">
            <div style={{ width: `${passPct}%`, background: '#35B779' }} title={`PASS: ${passPct.toFixed(2)}%`} />
            <div style={{ width: `${failPct}%`, background: '#F16B75' }} title={`FAIL: ${failPct.toFixed(2)}%`} />
            <div style={{ width: `${unkPct}%`, background: '#E9B44C' }} title={`UNKNOWN: ${unkPct.toFixed(2)}%`} />
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: '#A0ADBA' }}>
            <span className="badge-pass">PASS {totalPass.toLocaleString()} ({passPct.toFixed(1)}%)</span>
            <span className="badge-fail">FAIL {totalFail.toLocaleString()} ({failPct.toFixed(2)}%)</span>
            <span className="badge-unk">UNK {totalUnknown.toLocaleString()} ({unkPct.toFixed(1)}%)</span>
          </div>
        </div>

        <div className="chart-card">
          <div className="panel-title">STIL-File Failure Rates</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
            {stilItems.slice(0, 5).map((s) => (
              <div key={s.entity_id} className="bar-row">
                <span style={{ color: '#73B9F5' }}>{s.entity_id}</span>
                <div className="bar-track">
                  <div
                    className="bar-fill"
                    style={{ width: `${(s.raw_failure_rate / maxStilRate) * 100}%`, background: '#35C7C0' }}
                  />
                </div>
                <span style={{ textAlign: 'right' }}>{(s.raw_failure_rate * 100).toFixed(3)}%</span>
              </div>
            ))}
          </div>
        </div>

        <div className="chart-card">
          <div className="panel-title">
            Pattern Priority {selectedStil ? `(${selectedStil})` : ''}
          </div>
          {!selectedStil ? (
            <div style={{ color: '#A0ADBA', fontSize: 11, paddingTop: 8 }}>
              Select a STIL file to view pattern priority chart.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              {topChartPatterns.map((p) => (
                <div key={p.entity_id} className="bar-row">
                  <span style={{ color: '#FFFFFF', overflow: 'hidden', textOverflow: 'ellipsis' }}>{p.entity_id}</span>
                  <div className="bar-track">
                    <div
                      className="bar-fill"
                      style={{
                        width: `${(p.raw_failure_rate / maxPatRate) * 100}%`,
                        background: p.failures > 0 ? '#F16B75' : '#35B779',
                      }}
                    />
                  </div>
                  <span style={{ textAlign: 'right' }}>{(p.raw_failure_rate * 100).toFixed(2)}%</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      <main className="main-grid">
        <section className="panel">
          <div className="panel-header">
            <span className="panel-title">STIL-File Prioritization ({stilItems.length})</span>
            <span style={{ color: '#A0ADBA', fontSize: 11 }}>{mode}</span>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>STIL File</th>
                  <th>Executions</th>
                  <th>Failures</th>
                  <th>Raw Failure Rate</th>
                </tr>
              </thead>
              <tbody>
                {stilItems.map((row) => (
                  <tr
                    key={row.entity_id}
                    className={`clickable-row ${selectedStil === row.entity_id ? 'selected-row' : ''}`}
                    onClick={() => setSelectedStil(row.entity_id)}
                    title="Click to view pattern prioritization for this STIL file"
                  >
                    <td>{row.rank}</td>
                    <td style={{ color: '#73B9F5', fontWeight: 600 }}>{row.entity_id}</td>
                    <td>{row.executions.toLocaleString()}</td>
                    <td className={row.failures > 0 ? 'badge-fail' : ''}>{row.failures}</td>
                    <td style={{ color: '#35C7C0', fontWeight: 600 }}>
                      {(row.raw_failure_rate * 100).toFixed(3)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel">
          <div className="panel-header">
            <span className="panel-title">
              Pattern Prioritization{selectedStil ? ` — ${selectedStil} (${stilPatterns.length})` : ''}
            </span>
            <span style={{ color: '#A0ADBA', fontSize: 11 }}>{patternType || 'ALL TYPES'}</span>
          </div>
          {!selectedStil ? (
            <div style={{ color: '#A0ADBA', padding: '24px 12px', textAlign: 'center' }}>
              Select a STIL file to view pattern priorities.
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Rank</th>
                    <th>Pattern ID</th>
                    <th>Executions</th>
                    <th>Failures</th>
                    <th>Raw Failure Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {stilPatterns.map((row) => (
                    <tr key={row.entity_id}>
                      <td>{row.rank}</td>
                      <td style={{ color: '#FFFFFF' }}>{row.entity_id}</td>
                      <td>{row.executions}</td>
                      <td className={row.failures > 0 ? 'badge-fail' : ''}>{row.failures}</td>
                      <td style={{ color: '#35C7C0', fontWeight: 600 }}>
                        {(row.raw_failure_rate * 100).toFixed(2)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </main>
    </div>
  )
}
