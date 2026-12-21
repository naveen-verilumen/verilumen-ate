import type { CatalogLot } from '../types/session'

export type DashboardMode = 'production' | 'replay'

interface DieSelectorProps {
  mode: DashboardMode
  lots: CatalogLot[]
  lotId: string
  dieId: string
  busy: boolean
  onLotChange: (lotId: string) => void
  onDieChange: (dieId: string) => void
  onStart: () => void
  onReset: () => void
}

export function DieSelector({
  mode,
  lots,
  lotId,
  dieId,
  busy,
  onLotChange,
  onDieChange,
  onStart,
  onReset,
}: DieSelectorProps) {
  const dies = lots.find((lot) => lot.lot_id === lotId)?.dies ?? []
  const production = mode === 'production'
  return (
    <section className={production ? 'card controls' : 'card controls replay-controls'}>
      <h2>{production ? 'NEW DIE TEST' : 'SYNTHETIC REPLAY'}</h2>
      <div className="control-row">
        <label>
          Lot
          <select value={lotId} onChange={(event) => onLotChange(event.target.value)} disabled={busy}>
            <option value="">Select lot</option>
            {lots.map((lot) => (
              <option key={lot.lot_id} value={lot.lot_id}>
                {lot.lot_id}
              </option>
            ))}
          </select>
        </label>
        {production ? null : (
          <label>
            Die
            <select value={dieId} onChange={(event) => onDieChange(event.target.value)} disabled={busy || !lotId}>
              <option value="">Select die</option>
              {dies.map((die) => (
                <option key={die} value={die}>
                  {die}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="control-actions">
          <button type="button" onClick={onStart} disabled={busy}>
            {busy ? 'Working…' : production ? 'Start New Die Test' : 'Start Synthetic Replay'}
          </button>
          <button type="button" className="secondary" onClick={onReset} disabled={busy}>
            Reset
          </button>
        </div>
      </div>
    </section>
  )
}
