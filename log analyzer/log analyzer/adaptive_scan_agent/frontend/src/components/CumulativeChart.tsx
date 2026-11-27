import type { SessionView, TimelineRow } from '../types/session'

interface LivePoint {
  executed: number
  failures: number
}

export function observedFailureCurve(timeline: TimelineRow[]): LivePoint[] {
  const ordered = [...timeline].sort((left, right) => left.step - right.step)
  const points: LivePoint[] = [{ executed: 0, failures: 0 }]
  let failures = 0
  for (const row of ordered) {
    if (row.result === 'FAIL') failures += 1
    points.push({ executed: row.step, failures })
  }
  return points
}

export function CumulativeChart({ session }: { session: SessionView | null }) {
  const points = observedFailureCurve(session?.timeline ?? [])
  const executed = session?.number_executed ?? 0
  const failures = session?.observed_failures ?? 0
  const width = 640
  const height = 220
  const pad = { left: 44, right: 16, top: 16, bottom: 36 }
  const innerWidth = width - pad.left - pad.right
  const innerHeight = height - pad.top - pad.bottom
  const maxX = Math.max(1, ...points.map((point) => point.executed))
  const maxY = Math.max(1, ...points.map((point) => point.failures))

  function x(step: number): number {
    return pad.left + (step / maxX) * innerWidth
  }

  function y(value: number): number {
    return pad.top + (1 - value / maxY) * innerHeight
  }

  const line = points.map((point) => `${x(point.executed)},${y(point.failures)}`).join(' ')
  const encoded = points.map((point) => `${point.executed},${point.failures}`).join(' ')

  return (
    <section className="card">
      <h2>Cumulative observed failures</h2>
      <p className="hint">Failures observed during the current test session.</p>
      <div className="live-counts">
        <article>
          <p className="stat-value" data-testid="patterns-executed">
            {executed}
          </p>
          <p className="stat-label">Patterns executed</p>
        </article>
        <article>
          <p className="stat-value" data-testid="failures-discovered">
            {failures}
          </p>
          <p className="stat-label">Observed FAILs</p>
        </article>
      </div>
      <svg className="curve" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Cumulative observed failures">
        <line className="axis" x1={pad.left} y1={pad.top} x2={pad.left} y2={height - pad.bottom} />
        <line className="axis" x1={pad.left} y1={height - pad.bottom} x2={width - pad.right} y2={height - pad.bottom} />
        <text className="axis-label" x={pad.left + innerWidth / 2} y={height - 8} textAnchor="middle">
          Patterns Executed
        </text>
        <text className="axis-label" x={14} y={pad.top + innerHeight / 2} textAnchor="middle" transform={`rotate(-90 14 ${pad.top + innerHeight / 2})`}>
          Observed FAILs
        </text>
        <polyline data-testid="live-failure-line" data-points={encoded} points={line} fill="none" stroke="#3dd6c6" strokeWidth="2" />
        {points.map((point) => (
          <circle key={`${point.executed}-${point.failures}`} cx={x(point.executed)} cy={y(point.failures)} r="3.5" fill="#3dd6c6" />
        ))}
      </svg>
      <p className="hint">The line increases only when an executed pattern is observed as FAIL.</p>
    </section>
  )
}
