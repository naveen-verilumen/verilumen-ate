import type { SessionView } from '../types/session'

interface AgentStatePanelProps {
  session: SessionView | null
  busy: boolean
  onRefresh: () => void
}

export function AgentStatePanel({ session, busy, onRefresh }: AgentStatePanelProps) {
  return (
    <section className="card">
      <div className="section-heading">
        <h2>Agent state</h2>
        <button type="button" className="secondary" onClick={onRefresh} disabled={busy}>
          Refresh state
        </button>
      </div>
      <dl className="state-list">
        <div>
          <dt>Die / Test ID</dt>
          <dd className="mono">{session ? session.die_id : '—'}</dd>
        </div>
        <div>
          <dt>Executed</dt>
          <dd>{session ? `${session.number_executed} / ${session.pattern_count}` : '—'}</dd>
        </div>
        <div>
          <dt>Observed PASS</dt>
          <dd>{session ? session.observed_passes : '—'}</dd>
        </div>
        <div>
          <dt>Observed FAIL</dt>
          <dd>{session ? session.observed_failures : '—'}</dd>
        </div>
        <div>
          <dt>Observations available</dt>
          <dd>{session ? session.observations_available : '—'}</dd>
        </div>
      </dl>
    </section>
  )
}
