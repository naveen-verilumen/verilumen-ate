import type { TimelineRow } from '../types/session'

export function Timeline({ rows }: { rows: TimelineRow[] }) {
  const newestFirst = [...rows].sort((left, right) => right.step - left.step)
  return (
    <section className="card" data-testid="recent-execution">
      <h2>Recent execution</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Step</th>
              <th>Pattern</th>
              <th>Result</th>
            </tr>
          </thead>
          <tbody>
            {newestFirst.length === 0 ? (
              <tr>
                <td colSpan={3} className="empty">
                  No patterns executed yet.
                </td>
              </tr>
            ) : (
              newestFirst.map((row) => (
                <tr key={row.step}>
                  <td className="mono">{String(row.step).padStart(2, '0')}</td>
                  <td className="mono">{row.label}</td>
                  <td>
                    <span className={row.result === 'PASS' ? 'pill pass' : 'pill fail'}>{row.result}</span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  )
}
