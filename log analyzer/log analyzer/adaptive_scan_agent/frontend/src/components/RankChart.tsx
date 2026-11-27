import type { ChartRow } from '../types/session'

function barWidth(rank: number, total: number): string {
  if (total <= 1) return '100%'
  const fraction = (total - rank) / (total - 1)
  return `${Math.max(6, fraction * 100)}%`
}

export function RankChart({ rows, patternCount }: { rows: ChartRow[]; patternCount: number }) {
  return (
    <section className="card">
      <h2>Ranking change</h2>
      <p className="hint">Longer bars are better ranks. Highlighted rows changed relative to the static order.</p>
      {rows.length === 0 ? (
        <p className="hint">No ranking to chart.</p>
      ) : (
        <div className="rank-chart">
          {rows.map((row) => (
            <div key={row.pattern_id} className={row.changed ? 'chart-row changed' : 'chart-row'}>
              <span className="mono chart-label">{row.label}</span>
              <div className="bars">
                <div className="bar-line">
                  <span>Static {row.static_rank}</span>
                  <div className="track">
                    <div className="bar static" style={{ width: barWidth(row.static_rank, patternCount) }} />
                  </div>
                </div>
                <div className="bar-line">
                  <span>Adaptive {row.adaptive_rank}</span>
                  <div className="track">
                    <div className="bar adaptive" style={{ width: barWidth(row.adaptive_rank, patternCount) }} />
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
