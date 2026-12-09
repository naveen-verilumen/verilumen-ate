import { useEffect, useMemo, useState } from "react";
import { formatCount, formatRate } from "../services/format";
import { formatTestLabel } from "../services/formatTestLabel";
import type {
  TestCatalogEntry,
  WaferMapDie,
  WaferMapResponse,
} from "../types/api";

interface Props {
  data: WaferMapResponse | null | undefined;
  catalog: TestCatalogEntry[] | undefined;
  selectedLotId?: string | null;
}

interface FailureGroup {
  testId: string;
  failureCode: string;
  count: number;
}

interface PassFailSummary {
  n: number;
  passed: number;
  failed: number;
  fpy: number | null;
}

function dieKey(die: WaferMapDie): string {
  return `${die.lot_id}|${die.wafer_id}|${die.die_id}`;
}

function waferDies(dies: WaferMapDie[], lotId: string, waferId: string): WaferMapDie[] {
  return dies.filter((die) => die.lot_id === lotId && die.wafer_id === waferId);
}

function summarize(dies: WaferMapDie[]): PassFailSummary {
  const n = dies.length;
  const passed = dies.filter((die) => die.first_pass_result === "PASS").length;
  const failed = dies.filter((die) => die.first_pass_result === "FAIL").length;
  return { n, passed, failed, fpy: n > 0 ? passed / n : null };
}

function failureGroups(dies: WaferMapDie[]): FailureGroup[] {
  const counts = new Map<string, FailureGroup>();
  for (const die of dies) {
    if (die.first_pass_result !== "FAIL" || !die.failed_test_id) {
      continue;
    }
    const key = `${die.failed_test_id}|${die.failure_code ?? ""}`;
    const existing = counts.get(key);
    if (existing) {
      existing.count += 1;
    } else {
      counts.set(key, {
        testId: die.failed_test_id,
        failureCode: die.failure_code ?? "",
        count: 1,
      });
    }
  }
  return [...counts.values()].sort((a, b) => b.count - a.count || a.testId.localeCompare(b.testId));
}

function tooltipFor(die: WaferMapDie, catalog: TestCatalogEntry[] | undefined): string {
  if (die.first_pass_result === "PASS") {
    return `PASS\nDie ${die.die_id}\nPosition X: ${die.x ?? "—"}\nPosition Y: ${die.y ?? "—"}`;
  }
  const test = die.failed_test_id ? formatTestLabel(die.failed_test_id, catalog) : "Unavailable";
  const reason = die.failure_code ? `\nReason: ${die.failure_code}` : "";
  return `FAIL\nDie ${die.die_id}\n${test}${reason}`;
}

function StatRow({ label, stats }: { label: string; stats: PassFailSummary }) {
  return (
    <div className="vl-surface-deep rounded-md p-3">
      <p className="text-sm font-medium text-[var(--text-bright)]">{label}</p>
      <div className="mt-2 grid grid-cols-2 gap-2 text-sm text-[var(--text-soft)] sm:grid-cols-4">
        <div>
          <div className="vl-label">Dies</div>
          <div className="font-mono font-semibold text-[var(--text-bright)]">{formatCount(stats.n)}</div>
        </div>
        <div>
          <div className="vl-label">Passed</div>
          <div className="font-mono font-semibold text-[var(--green)]">{formatCount(stats.passed)}</div>
        </div>
        <div>
          <div className="vl-label">Failed</div>
          <div className="font-mono font-semibold text-[var(--red)]">{formatCount(stats.failed)}</div>
        </div>
        <div>
          <div className="vl-label">FPY</div>
          <div className="font-mono font-semibold text-[var(--cyan)]">{formatRate(stats.fpy)}</div>
        </div>
      </div>
    </div>
  );
}

export function WaferMap({ data, catalog, selectedLotId }: Props) {
  const lots = data?.lots ?? [];
  const requestedLotId =
    selectedLotId && lots.some((lot) => lot.lot_id === selectedLotId) ? selectedLotId : (lots[0]?.lot_id ?? "");
  const [waferId, setWaferId] = useState("");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const effectiveLotId = lots.some((lot) => lot.lot_id === requestedLotId) ? requestedLotId : (lots[0]?.lot_id ?? "");
  const selectedLot = lots.find((lot) => lot.lot_id === effectiveLotId) ?? null;
  const wafers = selectedLot?.wafers ?? [];
  const activeWaferId = wafers.includes(waferId) ? waferId : (wafers[0] ?? "");

  useEffect(() => {
    setWaferId("");
    setSelectedKey(null);
  }, [effectiveLotId]);

  const lotDies = useMemo(
    () => (data && selectedLot ? data.dies.filter((die) => die.lot_id === selectedLot.lot_id) : []),
    [data, selectedLot],
  );
  const dies = useMemo(
    () => (data && selectedLot && activeWaferId ? waferDies(data.dies, selectedLot.lot_id, activeWaferId) : []),
    [data, selectedLot, activeWaferId],
  );
  const selected = dies.find((die) => dieKey(die) === selectedKey) ?? null;

  const lotStats = summarize(lotDies);
  const waferStats = summarize(dies);
  const xs = dies.map((die) => die.x).filter((value): value is number => value !== null);
  const ys = dies.map((die) => die.y).filter((value): value is number => value !== null);
  const minX = xs.length ? Math.min(...xs) : 1;
  const maxX = xs.length ? Math.max(...xs) : 10;
  const minY = ys.length ? Math.min(...ys) : 1;
  const maxY = ys.length ? Math.max(...ys) : 10;
  const byCoord = new Map(dies.map((die) => [`${die.x},${die.y}`, die]));
  const summary = failureGroups(dies);
  const lotLabel = selectedLot?.display_name ?? "Unavailable";

  if (!data) {
    return null;
  }

  return (
    <section className="vl-card px-5 py-4" aria-label="Wafer map">
      <h2 className="vl-section-title">Wafer map</h2>
      <div className="mt-3 flex flex-col gap-3">
        <p className="text-sm text-[var(--muted)]">
          Lot <span className="font-mono font-medium text-[var(--text-bright)]">{lotLabel}</span>
        </p>
        <div>
          <p className="vl-label">Wafer</p>
          <div className="mt-2 flex flex-wrap gap-2" role="group" aria-label="Wafer map wafer">
            {wafers.map((id) => {
              const selectedWafer = id === activeWaferId;
              return (
                <button
                  key={id}
                  type="button"
                  aria-pressed={selectedWafer}
                  aria-label={`Wafer ${id}`}
                  className={`rounded-full px-3 py-1 font-mono text-xs font-medium transition-colors ${
                    selectedWafer
                      ? "border border-[var(--cyan)]/50 bg-[var(--cyan-dim)] text-[var(--cyan)]"
                      : "border border-[var(--line)] bg-[var(--panel-2)] text-[var(--text-soft)] hover:border-[var(--line-bright)]"
                  }`}
                  onClick={() => {
                    setWaferId(id);
                    setSelectedKey(null);
                  }}
                >
                  {id}
                </button>
              );
            })}
          </div>
        </div>
      </div>
      <div className="mt-4 space-y-3">
        <StatRow label={lotLabel} stats={lotStats} />
        <StatRow label={`Selected wafer: ${activeWaferId || "—"}`} stats={waferStats} />
      </div>
      <p className="mt-3 font-mono text-xs font-semibold uppercase tracking-wide text-[var(--cyan)]">
        {lotLabel} · WAFER {activeWaferId || "—"}
      </p>
      <p className="mt-2 text-xs text-[var(--muted)]">
        Each square represents one die. Select a wafer to view its dies, then select a die to see its first-pass test
        result and failure reason.
      </p>
      <div className="mt-4 grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.4fr)_20rem]">
        <div>
          <h3 className="vl-label">Wafer die map</h3>
          <div className="mt-3 flex gap-3">
            <div className="flex flex-col items-center justify-between py-8 text-[10px] font-mono uppercase tracking-wide text-[var(--muted-2)]">
              <span>Y</span>
              <span>↑</span>
            </div>
            <div className="min-w-0 flex-1">
              <div
                className="mx-auto grid max-w-xl gap-1.5"
                style={{ gridTemplateColumns: `repeat(${maxX - minX + 1}, minmax(0, 1fr))` }}
                aria-label="Wafer die map"
              >
                {Array.from({ length: maxY - minY + 1 }, (_, row) => maxY - row).flatMap((y) =>
                  Array.from({ length: maxX - minX + 1 }, (_, col) => {
                    const x = minX + col;
                    const die = byCoord.get(`${x},${y}`);
                    if (!die) {
                      return <div key={`empty-${x}-${y}`} className="aspect-square min-h-8 rounded-sm bg-white/[0.03]" />;
                    }
                    const selectedDie = dieKey(die) === selectedKey;
                    const passedDie = die.first_pass_result === "PASS";
                    return (
                      <button
                        key={dieKey(die)}
                        type="button"
                        title={tooltipFor(die, catalog)}
                        aria-label={`Die ${die.die_id} ${die.first_pass_result} X ${die.x} Y ${die.y}`}
                        aria-pressed={selectedDie}
                        className={`aspect-square min-h-8 rounded-sm transition-transform hover:scale-105 ${
                          passedDie
                            ? "bg-[var(--green)]/85 hover:bg-[var(--green)]"
                            : "bg-[var(--red)]/85 hover:bg-[var(--red)]"
                        } ${selectedDie ? "ring-2 ring-white ring-offset-1 ring-offset-[var(--bg)]" : ""}`}
                        onClick={() => setSelectedKey(dieKey(die))}
                      />
                    );
                  }),
                )}
              </div>
              <p className="mt-2 text-center text-[10px] font-mono uppercase tracking-wide text-[var(--muted-2)]">→ X</p>
            </div>
          </div>
          <ul className="mt-3 flex flex-wrap gap-4 text-xs text-[var(--muted)]">
            <li className="flex items-center gap-2">
              <span className="inline-block h-3 w-3 rounded-sm bg-[var(--green)]" /> PASS
            </li>
            <li className="flex items-center gap-2">
              <span className="inline-block h-3 w-3 rounded-sm bg-[var(--red)]" /> FAIL
            </li>
            <li className="flex items-center gap-2">
              <span className="inline-block h-3 w-3 rounded-sm bg-[var(--green)] ring-2 ring-white ring-offset-1 ring-offset-[var(--bg)]" />{" "}
              SELECTED
            </li>
          </ul>
        </div>
        <div className="space-y-4">
          <div>
            <h3 className="vl-label">First-pass failure summary</h3>
            {summary.length === 0 ? (
              <p className="mt-2 text-sm text-[var(--muted)]">No first-pass failures on this wafer.</p>
            ) : (
              <ul className="mt-2 space-y-2 text-sm text-[var(--text)]">
                {summary.map((row) => (
                  <li key={`${row.testId}-${row.failureCode}`} className="rounded border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2">
                    <div className="font-medium text-[var(--text-bright)]">{formatTestLabel(row.testId, catalog)}</div>
                    <div className="text-xs text-[var(--muted)]">{row.failureCode || "Unavailable"}</div>
                    <div className="font-mono text-xs text-[var(--red)]">{formatCount(row.count)} dies</div>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <h3 className="vl-label">Selected die</h3>
            {selected ? (
              <dl className="mt-2 space-y-1.5 rounded border border-[var(--line)] bg-[var(--panel-2)] p-3 text-sm text-[var(--text)]" data-testid="selected-die-panel">
                <div>
                  <dt className="vl-label">Die</dt>
                  <dd className="font-mono font-medium text-[var(--cyan)]">{selected.die_id}</dd>
                </div>
                <div>
                  <dt className="vl-label">Position</dt>
                  <dd className="font-mono text-xs">
                    X: {selected.x ?? "—"}
                    <br />
                    Y: {selected.y ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="vl-label">Result</dt>
                  <dd className={selected.first_pass_result === "PASS" ? "text-[var(--green)]" : "text-[var(--red)]"}>
                    {selected.first_pass_result === "PASS" ? "Passed" : "Failed"}
                  </dd>
                </div>
                {selected.first_pass_result === "PASS" ? (
                  <div>
                    <dt className="vl-label">First-pass result</dt>
                    <dd>Passed all tests</dd>
                  </div>
                ) : (
                  <>
                    <div>
                      <dt className="vl-label">Failed test</dt>
                      <dd>{selected.failed_test_id ? formatTestLabel(selected.failed_test_id, catalog) : "Unavailable"}</dd>
                    </div>
                    <div>
                      <dt className="vl-label">Failure reason</dt>
                      <dd>{selected.failure_code || "Unavailable"}</dd>
                    </div>
                    <div>
                      <dt className="vl-label">First-pass result</dt>
                      <dd>Failed</dd>
                    </div>
                  </>
                )}
                {selected.retest_available ? (
                  <div>
                    <dt className="vl-label">Retest</dt>
                    <dd className="text-[var(--amber)]">Retest available</dd>
                  </div>
                ) : null}
              </dl>
            ) : (
              <p className="mt-2 text-sm text-[var(--muted)]">Select a die on the map.</p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
