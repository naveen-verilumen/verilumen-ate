import type { DatasetLot } from "../types/api";
import { formatAnalysisTimestampIst } from "../services/format";

interface Props {
  selectedLotId: string;
  lots: DatasetLot[];
  generatedAt: string | null;
  onSelectLot: (lotId: string) => void;
  onRefresh?: () => void;
  refreshing?: boolean;
}

export function Header({ selectedLotId, lots, generatedAt, onSelectLot, onRefresh, refreshing }: Props) {
  const lastAnalysis = formatAnalysisTimestampIst(generatedAt);
  return (
    <header className="vl-header bg-[var(--panel-2)]/80 backdrop-blur-sm">
      <div className="mx-auto flex max-w-7xl flex-wrap items-end justify-between gap-4 px-6 py-5">
        <div>
          <p className="vl-label">Advisory analysis</p>
          <h1 className="font-display mt-1 text-2xl font-bold tracking-tight text-[var(--text-bright)]">
            Yield Advisor — Pre-Production
          </h1>
          <div className="mt-2 flex items-center gap-3">
            {lastAnalysis ? (
              <p className="font-mono text-xs text-[var(--muted)]">Last analysis: {lastAnalysis}</p>
            ) : null}
            {onRefresh && (
              <button
                type="button"
                onClick={onRefresh}
                disabled={refreshing}
                className="vl-btn-secondary px-2.5 py-1 text-xs disabled:opacity-50"
              >
                {refreshing ? "Re-running…" : "Re-run analysis"}
              </button>
            )}
          </div>
        </div>
        <label className="vl-label flex items-center gap-2">
          <span>Lot</span>
          <select
            aria-label="Lot"
            className="vl-field px-2.5 py-1.5 font-mono text-xs text-[var(--text)]"
            value={selectedLotId}
            onChange={(event) => onSelectLot(event.target.value)}
            disabled={lots.length === 0}
          >
            <option value="">All lots</option>
            {lots.map((lot) => (
              <option key={lot.lot_id} value={lot.lot_id}>
                {lot.display_name}
              </option>
            ))}
          </select>
        </label>
      </div>
    </header>
  );
}
