import type { Recommendation, SessionView } from '../types/session'

function support(recommendation: Recommendation | null): string {
  const frequency = recommendation?.frequency_display || ''
  const rate = recommendation?.rate_display || ''
  if (frequency && rate) return `${frequency} (${rate})`
  return frequency || rate || '—'
}

export function ExplanationPanel({ session }: { session: SessionView | null }) {
  const recommendation = session?.recommendation ?? null
  if (!recommendation) {
    return (
      <section className="card">
        <h2>Why this pattern?</h2>
        <p className="hint">Start a die to see the RF priority returned by the agent.</p>
      </section>
    )
  }
  const score = recommendation.rf_score_display || recommendation.static_score_display || recommendation.adaptive_score_display
  return (
    <section className="card">
      <h2>Why this pattern?</h2>
      <dl className="explanation-fields">
        <div>
          <dt data-testid="why-score-label">Random Forest priority score</dt>
          <dd data-testid="why-score">{score}</dd>
        </div>
        <div>
          <dt>Historical structured-failure support</dt>
          <dd data-testid="why-frequency">{support(recommendation)}</dd>
        </div>
        <div>
          <dt>Current status</dt>
          <dd data-testid="why-status">Highest remaining RF rank</dd>
        </div>
        <div>
          <dt>Observations</dt>
          <dd data-testid="why-observations">{session?.observations_available ?? 0}</dd>
        </div>
      </dl>
      <p className="summary" data-testid="why-note">
        This pattern received the highest RF priority score among the remaining patterns.
      </p>
    </section>
  )
}
