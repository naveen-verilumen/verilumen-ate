import type { RlOutput } from '../services/api'

export function RlOutputPanel({
  sessionId,
  output,
  error,
}: {
  sessionId: string | null
  output: RlOutput | null
  error: string | null
}) {
  const dqn = output?.dqn ?? null
  const patterns = dqn?.status === 'ready' ? dqn.patterns.slice(0, 10) : []
  const comparison = dqn?.comparison ?? null

  return (
    <section className="card rl-panel" aria-label="DQN">
      <h2>DQN</h2>
      <p className="hint">Random Forest chooses the next pattern. This panel shows the DQN ranking.</p>
      {!sessionId ? <p>Start a die to request a DQN ranking.</p> : null}
      {error ? <p role="status">{error}</p> : null}
      {output && dqn ? (
        <>
          <dl className="rl-facts">
            <div>
              <dt>Die</dt>
              <dd>
                {output.lot_id} / {output.die_id}
              </dd>
            </div>
            <div>
              <dt>Executed</dt>
              <dd>{output.number_executed}</dd>
            </div>
            <div>
              <dt>Remaining</dt>
              <dd>{output.number_remaining}</dd>
            </div>
            <div>
              <dt>Latest revealed result</dt>
              <dd>
                {output.latest_outcome
                  ? `${output.latest_outcome.label} ${output.latest_outcome.result}`
                  : 'None yet'}
              </dd>
            </div>
            <div>
              <dt>Model</dt>
              <dd>
                {dqn.model_version ?? '—'} ({dqn.artifact_status ?? 'unavailable'})
              </dd>
            </div>
          </dl>
          <p role="status">{dqn.message}</p>
          {dqn.status === 'ready' ? (
            <table>
              <caption>First 10 remaining patterns by DQN Q-value</caption>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Pattern</th>
                  <th>Q-value</th>
                </tr>
              </thead>
              <tbody>
                {patterns.map((row) => (
                  <tr key={row.pattern_id}>
                    <td>#{row.rank}</td>
                    <td>{row.label}</td>
                    <td>{formatQ(row.q_value ?? row.score)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
          {comparison ? (
            <div className="rl-compare">
              <h3>Top 10 compared with Random Forest</h3>
              <p>In both: {formatIds(comparison.both)}</p>
              <p>Random Forest only: {formatIds(comparison.rf_only)}</p>
              <p>DQN only: {formatIds(comparison.rl_only)}</p>
            </div>
          ) : null}
        </>
      ) : null}
    </section>
  )
}

function formatQ(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return '—'
  return value.toFixed(4)
}

function formatIds(ids: number[]): string {
  if (ids.length === 0) return 'None'
  return ids.map((id) => `P${id}`).join(', ')
}
