import type { DashboardViewModel } from "../services/yieldImprovementViewModel";

interface Props {
  opportunity: DashboardViewModel["opportunity"];
  title?: string;
}

export function OpportunitySection({ opportunity, title = "Yield Opportunity" }: Props) {
  return (
    <section className="vl-card px-5 py-4" aria-label="Yield opportunity">
      <h2 className="vl-section-title">{title}</h2>
      <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
        <div className="vl-stat">
          <dt className="vl-label">Current FPY</dt>
          <dd className="vl-metric-value mt-1 text-lg text-[var(--green)]">{opportunity.fpy}</dd>
        </div>
        <div className="vl-stat">
          <dt className="vl-label">FPY Loss</dt>
          <dd className="vl-metric-value mt-1 text-lg text-[var(--amber)]">{opportunity.fpyLoss}</dd>
        </div>
      </dl>
      {opportunity.rows.length > 0 ? (
        <table className="mt-4 w-full text-left text-sm">
          <thead>
            <tr className="border-b border-[var(--line)] vl-label">
              <th className="py-2 pr-3 font-semibold">Finding</th>
              <th className="py-2 font-semibold">Potential opportunity</th>
            </tr>
          </thead>
          <tbody>
            {opportunity.rows.map((row) => (
              <tr key={row.id} className="border-b border-[var(--line)]/60">
                <td className="py-2 pr-3 text-[var(--text)]">{row.title}</td>
                <td className="py-2 font-mono text-[var(--cyan)]">{row.potential}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="mt-3 text-sm text-[var(--muted)]">No investigation opportunity estimates are available.</p>
      )}
      <p className="mt-3 text-xs text-[var(--muted)]">{opportunity.overlapNote}</p>
    </section>
  );
}
