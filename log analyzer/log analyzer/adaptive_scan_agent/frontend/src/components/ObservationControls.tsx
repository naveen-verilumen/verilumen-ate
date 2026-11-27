import type { SessionView, TimelineRow } from '../types/session'

interface ObservationControlsProps {
  disabled: boolean
  session: SessionView | null
  showSimulation: boolean
  onObserve: (result: 'PASS' | 'FAIL') => void
  onSimulate: () => void
}

function latestObservation(rows: TimelineRow[]): TimelineRow | null {
  if (rows.length === 0) return null
  return rows.reduce((latest, row) => (row.step > latest.step ? row : latest))
}

export function ObservationControls({ disabled, session, showSimulation, onObserve, onSimulate }: ObservationControlsProps) {
  const last = latestObservation(session?.timeline ?? [])
  const next = session?.recommendation?.label ?? '—'
  return (
    <section className="card execute-panel">
      <h2>Record test result</h2>
      <div className="observe-row">
        <button type="button" className="pass" onClick={() => onObserve('PASS')} disabled={disabled}>
          PASS
        </button>
        <button type="button" className="fail" onClick={() => onObserve('FAIL')} disabled={disabled}>
          FAIL
        </button>
      </div>
      <dl className="result-readout">
        <div>
          <dt>Last result</dt>
          <dd data-testid="last-result">{last ? `${last.label} → ${last.result}` : 'No result recorded yet.'}</dd>
        </div>
        <div>
          <dt>Next pattern</dt>
          <dd className="mono" data-testid="next-pattern">
            {next}
          </dd>
        </div>
      </dl>
      {showSimulation ? (
        <div className="simulation">
          <p className="eyebrow">Simulation mode</p>
          <p className="hint">
            The simulator reveals only the selected pattern&apos;s generated result, then the agent observes that one result.
            {session && !session.simulation_available ? ' Generated compare results are not loaded for this session.' : ''}
          </p>
          <button type="button" className="secondary" onClick={onSimulate} disabled={disabled}>
            Simulate selected pattern
          </button>
        </div>
      ) : null}
    </section>
  )
}
