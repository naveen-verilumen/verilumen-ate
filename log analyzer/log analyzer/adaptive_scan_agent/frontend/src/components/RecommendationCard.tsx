import type { Recommendation } from '../types/session'

export function RecommendationCard({
  recommendation,
  previewLabel = null,
}: {
  recommendation: Recommendation | null
  /** Shown before any pattern is executed, when the selected ranking row is not the live recommendation. */
  previewLabel?: string | null
}) {
  return (
    <section className="card recommendation">
      <p className="eyebrow">Next recommended pattern</p>
      <p className="pattern" data-testid="recommended-pattern">
        {previewLabel ?? recommendation?.label ?? '—'}
      </p>
    </section>
  )
}
