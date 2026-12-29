import { AlertTriangle, Zap } from "lucide-react";
import type { DiscoveredSupplyInfo } from "../../../services/memoryProfiles";
import type { PowerLimitMode } from "../../../types/pmicScheduling";
import type { SupplyHeadroomRow } from "./supplyPowerHeadroom";

interface SupplyPowerLimitsInputProps {
  supplies: readonly DiscoveredSupplyInfo[];
  loadingSupplies: boolean;
  supplyLoadError: string | null;
  supplyInputs: Record<string, string>;
  supplyErrors: Record<string, string>;
  powerLimitMode: PowerLimitMode;
  onChangeLimit: (supplyId: string, value: string) => void;
  onClearAll: () => void;
}

export function SupplyPowerLimitsInput({
  supplies,
  loadingSupplies,
  supplyLoadError,
  supplyInputs,
  supplyErrors,
  powerLimitMode,
  onChangeLimit,
  onClearAll,
}: SupplyPowerLimitsInputProps) {
  const hasAnyValue = Object.values(supplyInputs).some((v) => v.trim().length > 0);

  return (
    <div className="rounded-lg border border-line/70 bg-slate-900/40 p-4 space-y-3" data-testid="supply-power-limits-section">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            POWER SUPPLY LIMITS
          </span>
          <p className="mt-0.5 text-[11px] text-slate-400">
            Leave blank to leave a supply uncapped. Enforced across all memories/controllers on each supply alongside the Global Power Limit in{" "}
            <strong className="text-slate-200">
              {powerLimitMode === "total" ? "Total Power (Active + Leakage)" : "Active Power"}
            </strong>{" "}
            mode.
          </p>
        </div>
        {hasAnyValue ? (
          <button
            type="button"
            onClick={onClearAll}
            className="rounded border border-line bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300 hover:border-slate-500 hover:text-white"
          >
            Clear Supply Limits
          </button>
        ) : null}
      </div>

      {loadingSupplies ? (
        <p className="text-xs text-slate-400">Discovering power supplies from memory profile catalog...</p>
      ) : supplyLoadError ? (
        <p className="text-xs text-amber-300" data-testid="supply-discovery-error">
          {supplyLoadError}
        </p>
      ) : supplies.length === 0 ? (
        <p className="text-xs text-slate-400">No power supplies discovered in dataset.</p>
      ) : (
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          {supplies.map((sup) => {
            const err = supplyErrors[sup.supplyId];
            return (
              <div
                key={sup.supplyId}
                className="rounded-lg border border-line/80 bg-slate-900/70 p-2.5 space-y-1.5"
              >
                <label
                  htmlFor={`supply-limit-${sup.supplyId}`}
                  className="flex flex-wrap items-center justify-between gap-1 text-xs font-mono font-semibold text-slate-200"
                >
                  <span>{sup.supplyId}</span>
                  <span className="text-[10px] font-normal text-slate-400">
                    {sup.memoryCount} mem{sup.controllers.length > 0 ? ` • ${sup.controllers.join(", ")}` : ""}
                  </span>
                </label>
                <div className="space-y-1">
                  <span className="block text-[10px] uppercase tracking-wider text-slate-400">
                    Configured Limit
                  </span>
                  <div className="relative flex items-center">
                    <input
                      id={`supply-limit-${sup.supplyId}`}
                      data-testid={`supply-limit-input-${sup.supplyId}`}
                      type="number"
                      step="0.01"
                      min="0.01"
                      placeholder="Uncapped"
                      value={supplyInputs[sup.supplyId] ?? ""}
                      onChange={(e) => onChangeLimit(sup.supplyId, e.target.value)}
                      className="w-full rounded border border-line bg-slate-950 px-2.5 py-1.5 pr-10 font-mono text-xs text-white placeholder:text-slate-500 focus:border-accent focus:outline-none"
                    />
                    <span className="pointer-events-none absolute right-2.5 text-[11px] text-slate-400">
                      mW
                    </span>
                  </div>
                </div>
                {sup.presetLimitsMw.length > 0 ? (
                  <div className="flex flex-wrap items-center justify-between gap-1.5 pt-0.5">
                    <span
                      className="text-[10px] text-slate-400"
                      title="Calculated dataset peak total demand (active + all supply leakage across assigned controllers). Click the chip to apply it as the configured limit."
                    >
                      Modeled Peak Demand (Total):
                    </span>
                    <div className="flex flex-wrap gap-1">
                      {sup.presetLimitsMw.slice(0, 1).map((preset) => {
                        const raw = (supplyInputs[sup.supplyId] ?? "").trim();
                        const isActive = raw !== "" && Math.abs(Number(raw) - preset) < 1e-6;
                        return (
                          <button
                            key={preset}
                            type="button"
                            data-testid={`supply-preset-${sup.supplyId}-${preset}`}
                            aria-pressed={isActive}
                            title={`Apply modeled peak demand (${preset} mW) as configured limit for ${sup.supplyId}`}
                            onClick={() => onChangeLimit(sup.supplyId, String(preset))}
                            className={`rounded border px-1.5 py-0.5 font-mono text-[10px] transition-colors ${
                              isActive
                                ? "border-accent bg-accent/20 text-accent font-semibold"
                                : "border-line/80 bg-slate-950/70 text-slate-300 hover:border-slate-500 hover:text-white"
                            }`}
                          >
                            {preset} mW
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : null}
                {err ? (
                  <p className="text-[11px] text-rose-400 flex items-center gap-1">
                    <AlertTriangle size={11} />
                    <span>{err}</span>
                  </p>
                ) : null}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

interface SupplyPowerHeadroomTableProps {
  rows: readonly SupplyHeadroomRow[];
  powerMode: PowerLimitMode;
}

export function SupplyPowerHeadroomTable({
  rows,
  powerMode,
}: SupplyPowerHeadroomTableProps) {
  if (rows.length === 0) {
    return null;
  }

  return (
    <div
      data-testid="supply-headroom-table"
      className="rounded-lg border border-line/70 bg-slate-900/40 p-3.5 space-y-2.5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs">
          <Zap size={14} className="text-accent" />
          <span className="font-semibold uppercase tracking-wider text-slate-300">
            Power Supply Headroom
          </span>
        </div>
        <span className="text-[11px] font-mono text-slate-400">
          Mode:{" "}
          <strong className="text-slate-200">
            {powerMode === "total"
              ? "Total Power (Active + Supply Leakage)"
              : "Active Power Only"}
          </strong>
        </span>
      </div>

      <div className="overflow-x-auto rounded border border-line/60">
        <table className="w-full text-left text-xs font-mono">
          <thead className="bg-slate-900/70 text-[11px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-3 py-2">Power Supply</th>
              <th className="px-3 py-2">Connected Controllers</th>
              <th className="px-3 py-2">Configured Limit</th>
              <th className="px-3 py-2">Scheduled Peak Active Power</th>
              <th className="px-3 py-2">Scheduled Peak Total Power (Active + Leakage)</th>
              <th className="px-3 py-2">Remaining Headroom</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line/40 text-slate-200">
            {rows.map((row) => (
              <tr key={row.supplyId}>
                <td className="px-3 py-2 font-semibold text-accent">
                  {row.supplyId}
                </td>
                <td className="px-3 py-2 text-slate-300">
                  {row.controllers.length > 0 ? row.controllers.join(", ") : "—"}
                </td>
                <td className="px-3 py-2">
                  {row.configuredLimitMw !== null ? (
                    `${row.configuredLimitMw.toFixed(2)} mW (${powerMode === "total" ? "Total" : "Active"})`
                  ) : (
                    <span className="text-slate-400">Uncapped</span>
                  )}
                </td>
                <td className="px-3 py-2 text-emerald-300">
                  {row.scheduledPeakActiveMw.toFixed(3)} mW
                </td>
                <td className="px-3 py-2 text-amber-300">
                  {row.scheduledPeakTotalMw !== null
                    ? `${row.scheduledPeakTotalMw.toFixed(3)} mW`
                    : "—"}
                </td>
                <td className="px-3 py-2">
                  {row.remainingHeadroomMw !== null ? (
                    <span
                      className={
                        row.remainingHeadroomMw >= 0 ? "text-emerald-400 font-semibold" : "text-rose-400 font-semibold"
                      }
                    >
                      {row.remainingHeadroomMw >= 0 ? "+" : ""}
                      {row.remainingHeadroomMw.toFixed(3)} mW
                    </span>
                  ) : (
                    <span className="text-slate-500">Uncapped (No limit set)</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
