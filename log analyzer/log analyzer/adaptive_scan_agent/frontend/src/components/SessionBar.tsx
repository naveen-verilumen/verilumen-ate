import type { DashboardMode } from './DieSelector'
import type { SessionView } from '../types/session'

interface SessionBarProps {
  mode: DashboardMode
  lotId: string
  session: SessionView | null
}

export function SessionBar({ mode, lotId, session }: SessionBarProps) {
  const production = mode === 'production'
  const lot = session?.lot_id || lotId || '—'
  const identity = session?.die_id || '—'
  const sessionState = !session ? 'Idle' : production ? 'Active' : 'Replay'
  return (
    <section className={production ? 'session-bar production' : 'session-bar replay'} data-testid="session-bar">
      <div>
        <p className="stat-label">Mode</p>
        <p className="session-value" data-testid="session-mode">
          {production ? 'New die test' : 'Synthetic replay'}
        </p>
      </div>
      <div>
        <p className="stat-label">Lot</p>
        <p className="session-value mono" data-testid="session-lot">
          {lot}
        </p>
      </div>
      <div>
        <p className="stat-label">{production ? 'Die / Test ID' : 'Catalog die'}</p>
        <p className="session-value mono" data-testid="die-test-id">
          {identity}
        </p>
      </div>
      <div>
        <p className="stat-label">Session</p>
        <p className={session ? 'session-value session-live' : 'session-value'} data-testid="session-state">
          {sessionState}
        </p>
      </div>
      {production ? null : (
        <p className="replay-note">
          <span className="sim-tag">Simulation mode</span>
          Synthetic replay uses catalog-die results for validation and demonstration.
        </p>
      )}
    </section>
  )
}
