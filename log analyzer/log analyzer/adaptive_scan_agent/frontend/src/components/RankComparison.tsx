import type { RankRow, SessionView } from '../types/session'

function Column({ title, rows }: { title: string; rows: RankRow[] }) {
  return (
    <div>
      <h3>{title}</h3>
      <ol className="rank-list">
        {rows.length === 0 ? (
          <li className="empty">—</li>
        ) : (
          rows.map((row) => (
            <li key={`${title}-${row.pattern_id}`} className={row.changed ? 'changed' : undefined}>
              <span className="rank-index">{row.rank_display}</span>
              <span className="mono">{row.label}</span>
            </li>
          ))
        )}
      </ol>
    </div>
  )
}

export function RankComparison({ session }: { session: SessionView | null }) {
  const changes = session?.ranking_changes ?? 0
  const moved = session?.patterns_moved ?? 0
  const average = session ? session.average_rank_movement.toFixed(1) : '—'
  return (
    <section className="card">
      <h2>Static vs adaptive</h2>
      <div className="movement">
        <span>Ranking changes: {session ? changes : '—'}</span>
        <span>Patterns moved: {session ? moved : '—'}</span>
        <span>Average rank movement: {average}</span>
      </div>
      <div className="rank-columns">
        <Column title="Static ranking" rows={session?.static_ranking ?? []} />
        <Column title="Adaptive ranking" rows={session?.adaptive_ranking ?? []} />
      </div>
    </section>
  )
}
