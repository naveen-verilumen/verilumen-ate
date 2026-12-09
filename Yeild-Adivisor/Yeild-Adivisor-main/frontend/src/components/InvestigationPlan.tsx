interface Props {
  steps: string[];
  noConfidentHypothesis: boolean;
}

export function InvestigationPlan({ steps, noConfidentHypothesis }: Props) {
  return (
    <section className="vl-card px-5 py-4" aria-label="Recommended next investigation">
      <h2 className="vl-section-title">Recommended next investigation</h2>
      {noConfidentHypothesis || steps.length === 0 ? (
        <p className="mt-3 text-sm text-[var(--muted)]">
          No strong systematic signal was detected. Additional data or investigation is required.
        </p>
      ) : (
        <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-sm text-[var(--text-soft)]">
          {steps.map((step, index) => (
            <li key={`${index}-${step}`}>{step}</li>
          ))}
        </ol>
      )}
    </section>
  );
}
