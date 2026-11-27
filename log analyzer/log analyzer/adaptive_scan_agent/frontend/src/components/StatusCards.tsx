import type { SessionView } from '../types/session'

export function progressPercent(session: SessionView | null): number {
  if (!session || session.pattern_count <= 0) return 0
  return Math.round((session.number_executed / session.pattern_count) * 100)
}

export function StatusCards({ session }: { session: SessionView | null }) {
  const total = session ? String(session.pattern_count) : '—'
  const executed = session ? String(session.number_executed) : '—'
  const remaining = session ? String(session.number_remaining) : '—'
  const passes = session ? String(session.observed_passes) : '—'
  const failures = session ? String(session.observed_failures) : '—'
  const percent = progressPercent(session)
  return (
    <section className="card progress-card" data-testid="test-progress">
      <h2>Test progress</h2>
      <div className="kpi-grid">
        <article>
          <p className="stat-value" data-testid="total-patterns">
            {total}
          </p>
          <p className="stat-label">Total patterns</p>
        </article>
        <article>
          <p className="stat-value" data-testid="executed-count">
            {executed}
          </p>
          <p className="stat-label">Executed</p>
        </article>
        <article>
          <p className="stat-value" data-testid="remaining-count">
            {remaining}
          </p>
          <p className="stat-label">Remaining</p>
        </article>
        <article>
          <p className="stat-value pass-text" data-testid="pass-count">
            {passes}
          </p>
          <p className="stat-label">Observed PASS</p>
        </article>
        <article>
          <p className="stat-value fail-text" data-testid="fail-count">
            {failures}
          </p>
          <p className="stat-label">Observed FAIL</p>
        </article>
      </div>
      <div className="progress-block">
        <div className="section-heading">
          <p className="stat-label">Test progress</p>
          <p className="stat-label" data-testid="progress-percent">
            {session ? `${percent}%` : '—'}
          </p>
        </div>
        <div className="track progress-track" aria-hidden="true">
          <div className="bar progress-fill" style={{ width: `${percent}%` }} />
        </div>
      </div>
    </section>
  )
}
