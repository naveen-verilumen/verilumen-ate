import type { SessionView, TimelineRow } from '../types/session'

function latestObservation(rows: TimelineRow[]): TimelineRow | null {
  if (rows.length === 0) return null
  return rows.reduce((latest, row) => (row.step > latest.step ? row : latest))
}

export function AgentDecision({ session }: { session: SessionView | null }) {
  const last = latestObservation(session?.timeline ?? [])
  const next = session?.recommendation?.label
  return (
    <section className="card" data-testid="agent-decision">
      <h2>Agent decision</h2>
      <p className="decision-kicker">Random Forest priority</p>
      <p className="summary" data-testid="decision-note">
        {session?.recommendation
          ? 'This pattern received the highest RF priority score among the remaining patterns.'
          : 'Start a test to receive the RF pattern ranking.'}
      </p>
      {last ? (
        <p className="summary">
          {last.label} was observed as {last.result}. The remaining patterns keep their RF ranking.
        </p>
      ) : null}
      {next ? (
        <p className="decision-next">
          Next pattern <span className="mono">{next}</span>
        </p>
      ) : null}
    </section>
  )
}
