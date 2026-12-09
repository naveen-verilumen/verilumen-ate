import type { HypothesisCardModel } from "../services/yieldImprovementViewModel";

interface Props {
  cards: HypothesisCardModel[];
  title?: string;
}

export function HypothesisCards({ cards, title = "Investigation Findings" }: Props) {
  return (
    <section className="vl-card px-5 py-4" aria-label="Investigation findings">
      <h2 className="vl-section-title">{title}</h2>
      {cards.length === 0 ? (
        <p className="mt-3 text-sm text-[var(--muted)]">No strong systematic signal was detected.</p>
      ) : (
        <div className="mt-3 space-y-4">
          {cards.map((card) => (
            <article key={card.hypothesisId} className="vl-surface-deep rounded-md px-4 py-3">
              <h3 className="font-medium text-[var(--text-bright)]">{card.title}</h3>
              <dl className="mt-3 space-y-2 text-sm text-[var(--text-soft)]">
                <div>
                  <dt className="vl-label">Finding</dt>
                  <dd className="mt-0.5 text-[var(--text)]">{card.finding}</dd>
                </div>
                <div>
                  <dt className="vl-label">Confidence</dt>
                  <dd className="mt-0.5 font-mono text-[var(--cyan)]">{card.confidence}</dd>
                </div>
                <div>
                  <dt className="vl-label">Next</dt>
                  <dd className="mt-0.5 text-[var(--text)]">{card.nextStep}</dd>
                </div>
              </dl>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
