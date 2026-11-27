import type { LotFailure } from '../types/session'

export function LotBreakdown({
  label,
  score,
  rank,
  support,
  lots,
}: {
  label: string
  score: string
  rank: string
  support: string
  lots: LotFailure[]
}) {
  return (
    <section className="card" data-testid="lot-breakdown">
      <h2>Historical lot breakdown</h2>
      <p className="pattern-name">{label}</p>
      <dl className="explanation-fields">
        <div>
          <dt>RF priority score</dt>
          <dd>{score}</dd>
        </div>
        <div>
          <dt>RF rank</dt>
          <dd>{rank}</dd>
        </div>
        <div>
          <dt>Historical structured-failure support</dt>
          <dd>{support}</dd>
        </div>
      </dl>
      {lots.length === 0 ? (
        <p className="hint">Historical lot counts appear after a session starts from the catalog.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Lot</th>
                <th>Failing dies</th>
                <th>Historical failure rate</th>
              </tr>
            </thead>
            <tbody>
              {lots.map((lot) => (
                <tr key={lot.lot_id}>
                  <td className="mono">{lot.lot_id}</td>
                  <td>
                    {lot.failure_count} / {lot.history_dies}
                  </td>
                  <td title="Historical dies in this lot with a structured failure, divided by the historical dies in that lot. The current die is not included.">
                    {lot.display}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
