import type { Recommendation } from '../types/session'
import { SORT_LABELS, type SortMode } from './TopPatterns'

function rfScore(recommendation: Recommendation): string {
  return recommendation.rf_score_display || recommendation.static_score_display || recommendation.adaptive_score_display
}

function support(recommendation: Recommendation): string {
  const frequency = recommendation.frequency_display || ''
  const rate = recommendation.rate_display || ''
  if (frequency && rate) return `${frequency} (${rate})`
  return frequency || rate || '—'
}

export function RecommendationCard({
  recommendation,
  patternCount,
  complete,
  tableView = 'ml',
}: {
  recommendation: Recommendation | null
  patternCount: number | null
  complete: boolean
  tableView?: SortMode
}) {
  const rank =
    recommendation && patternCount
      ? `${recommendation.rank_display} / ${patternCount}`
      : recommendation
        ? recommendation.rank_display
        : '—'
  const status = !recommendation ? 'Waiting' : complete ? 'Complete' : 'Ready to execute'
  return (
    <section className="card recommendation">
      <p className="eyebrow">Next recommended pattern</p>
      <p className="pattern" data-testid="recommended-pattern">
        {recommendation ? recommendation.label : '—'}
      </p>
      <dl className="recommendation-meta">
        <div>
          <dt>RF score</dt>
          <dd data-testid="priority-score">{recommendation ? rfScore(recommendation) : '—'}</dd>
        </div>
        <div>
          <dt>Current rank</dt>
          <dd data-testid="current-rank">{rank}</dd>
        </div>
        <div>
          <dt>Historical support</dt>
          <dd data-testid="historical-support">{recommendation ? support(recommendation) : '—'}</dd>
        </div>
        <div>
          <dt>Execution step</dt>
          <dd>{recommendation ? recommendation.execution_step : '—'}</dd>
        </div>
        <div>
          <dt>Status</dt>
          <dd data-testid="pattern-status">{status}</dd>
        </div>
        <div>
          <dt>Source</dt>
          <dd data-testid="recommendation-source">{recommendation ? 'Random Forest' : '—'}</dd>
        </div>
        <div>
          <dt>Active recommendation</dt>
          <dd data-testid="active-recommendation">RF Model</dd>
        </div>
        <div>
          <dt>Table view</dt>
          <dd data-testid="table-view">{SORT_LABELS[tableView]}</dd>
        </div>
      </dl>
    </section>
  )
}
