"use client";

import { useEffect, useMemo } from "react";
import {
  X,
  ChevronLeft,
  ChevronRight,
  CheckCircle2,
  AlertTriangle,
  MinusCircle,
  Clock,
  Sparkles,
  Layers,
  Wrench,
  Gauge,
} from "lucide-react";
import {
  FLOW_ORDER_BLOCKS,
  type TestBlockDefinition,
  NET_MS,
} from "@/lib/testTimeData";

interface BlockDetailModalProps {
  blockId: string | null;
  onClose: () => void;
  onSelectBlock: (blockId: string) => void;
}

export function BlockDetailModal({
  blockId,
  onClose,
  onSelectBlock,
}: BlockDetailModalProps) {
  // Find current block
  const currentBlockIndex = useMemo(() => {
    if (!blockId) return -1;
    return FLOW_ORDER_BLOCKS.findIndex((b) => b.id === blockId);
  }, [blockId]);

  const block: TestBlockDefinition | null = useMemo(() => {
    if (currentBlockIndex === -1) return null;
    return FLOW_ORDER_BLOCKS[currentBlockIndex];
  }, [currentBlockIndex]);

  // Handle keyboard navigation
  useEffect(() => {
    if (!block) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      } else if (e.key === "ArrowLeft") {
        const prevIdx =
          (currentBlockIndex - 1 + FLOW_ORDER_BLOCKS.length) %
          FLOW_ORDER_BLOCKS.length;
        onSelectBlock(FLOW_ORDER_BLOCKS[prevIdx].id);
      } else if (e.key === "ArrowRight") {
        const nextIdx = (currentBlockIndex + 1) % FLOW_ORDER_BLOCKS.length;
        onSelectBlock(FLOW_ORDER_BLOCKS[nextIdx].id);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [block, currentBlockIndex, onClose, onSelectBlock]);

  if (!block) return null;

  // Navigate prev / next
  const handlePrev = () => {
    const prevIdx =
      (currentBlockIndex - 1 + FLOW_ORDER_BLOCKS.length) %
      FLOW_ORDER_BLOCKS.length;
    onSelectBlock(FLOW_ORDER_BLOCKS[prevIdx].id);
  };

  const handleNext = () => {
    const nextIdx = (currentBlockIndex + 1) % FLOW_ORDER_BLOCKS.length;
    onSelectBlock(FLOW_ORDER_BLOCKS[nextIdx].id);
  };

  // Dynamic calculations based on current risk budget
  const savedMs = block.nominalSavedMs;
  const remainingMs = Math.max(0, block.baselineMs - savedMs);
  const dieSharePct = ((remainingMs / NET_MS) * 100).toFixed(1);

  // Position timeline calculations (total sequence = {NET_MS.toLocaleString("en-US")} ms)
  const posStartPct = Math.min(100, Math.max(0, (block.flowPosition.startMs / NET_MS) * 100));
  const posWidthPct = Math.min(
    100 - posStartPct,
    Math.max(2, ((block.flowPosition.endMs - block.flowPosition.startMs) / NET_MS) * 100)
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 bg-black/80 backdrop-blur-md animate-in fade-in duration-200"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-4xl max-h-[92vh] flex flex-col rounded-2xl bg-[#09111c] border border-[var(--line-bright,#2c3a50)] shadow-2xl shadow-sky-950/40 text-white overflow-hidden animate-in zoom-in-95 duration-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* ─────────────────────────────────────────────────────────────────────────────
            HEADER WITH TOP BLOCK NUMBER, NAV BUTTONS & TITLE
            ───────────────────────────────────────────────────────────────────────────── */}
        <div className="p-5 sm:p-6 border-b border-[var(--line,#1a2433)] bg-gradient-to-r from-[#0c1422] via-[#09111c] to-[#0c1422]">
          <div className="flex items-center justify-between gap-4">
            {/* Top Micro-label */}
            <div className="font-mono text-[11px] font-bold tracking-wider text-[var(--cyan,#6bc1f2)] uppercase flex items-center gap-2">
              <span>
                BLOCK {String(block.flowOrder).padStart(2, "0")} OF 12 · PROC-YA · WS1
              </span>
            </div>

            {/* Navigation and Close Buttons */}
            <div className="flex items-center gap-1.5">
              <button
                onClick={handlePrev}
                title="Previous block (ArrowLeft)"
                className="h-8 w-8 rounded-lg border border-[var(--line,#1a2433)] bg-white/[0.04] hover:bg-white/[0.08] hover:text-[var(--cyan,#6bc1f2)] flex items-center justify-center transition-colors text-slate-300"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <button
                onClick={handleNext}
                title="Next block (ArrowRight)"
                className="h-8 w-8 rounded-lg border border-[var(--line,#1a2433)] bg-white/[0.04] hover:bg-white/[0.08] hover:text-[var(--cyan,#6bc1f2)] flex items-center justify-center transition-colors text-slate-300"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
              <button
                onClick={onClose}
                title="Close (Escape)"
                className="h-8 w-8 rounded-lg border border-[var(--line,#1a2433)] bg-white/[0.04] hover:bg-red-500/20 hover:border-red-500/40 hover:text-red-400 flex items-center justify-center transition-colors text-slate-400 ml-1"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Block Name and Status Badge */}
          <div className="mt-3 flex items-center gap-3 flex-wrap">
            <h2 className="text-xl sm:text-2xl font-bold tracking-tight text-white">
              {block.label}
            </h2>

            {block.status === "pass" && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-950/40 px-2.5 py-0.5 font-mono text-xs font-semibold text-[var(--green,#6ee7a8)]">
                <CheckCircle2 className="h-3 w-3 text-emerald-400" />
                Pass
              </span>
            )}
            {block.status === "fail" && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-red-500/40 bg-red-950/50 px-2.5 py-0.5 font-mono text-xs font-bold text-red-400 animate-pulse">
                <AlertTriangle className="h-3 w-3 text-red-400" />
                Fail
              </span>
            )}
            {block.status === "not_run" && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-900/60 px-2.5 py-0.5 font-mono text-xs font-medium text-slate-400">
                <MinusCircle className="h-3 w-3 text-slate-400" />
                Not run
              </span>
            )}

            <span className="text-xs font-mono text-slate-500">
              #{block.flowCode}
            </span>
          </div>

          <p className="mt-2 text-xs sm:text-sm text-slate-300 leading-relaxed max-w-3xl">
            {block.parameterDefinition}
          </p>
        </div>

        {/* ─────────────────────────────────────────────────────────────────────────────
            SCROLLABLE MODAL BODY
            ───────────────────────────────────────────────────────────────────────────── */}
        <div className="flex-1 overflow-y-auto p-5 sm:p-6 space-y-6">
          {/* 4 TOP KPI METRIC TILES */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {/* Block Time */}
            <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/90 p-3.5 flex flex-col justify-between">
              <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
                Block Time
              </div>
              <div className="mt-1 text-lg sm:text-xl font-bold font-mono text-white tabular-nums flex items-baseline gap-1.5">
                <span>{block.baselineMs} ms</span>
                {savedMs > 0 && (
                  <span className="text-xs text-red-400 font-semibold">
                    → {remainingMs} ms
                  </span>
                )}
              </div>
              <div className="mt-1 text-[11px] text-slate-500 font-mono">
                {savedMs > 0
                  ? `-${savedMs} ms removed`
                  : block.throughputImpact.selectionSaving}
              </div>
            </div>

            {/* Share of Die Time */}
            <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/90 p-3.5 flex flex-col justify-between">
              <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
                Share of Die Time
              </div>
              <div className="mt-1 text-lg sm:text-xl font-bold font-mono text-[var(--cyan,#6bc1f2)] tabular-nums">
                {dieSharePct}%
              </div>
              <div className="mt-1 text-[11px] text-slate-500 font-mono">
                of {NET_MS.toLocaleString("en-US")} ms per die
              </div>
            </div>

            {/* Fails Caught */}
            <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/90 p-3.5 flex flex-col justify-between">
              <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
                Fails Caught
              </div>
              <div className="mt-1 text-lg sm:text-xl font-bold font-mono text-white tabular-nums">
                {block.failsCaught12M.toLocaleString()}
              </div>
              <div className="mt-1 text-[11px] text-slate-500 font-mono">
                {block.failsCaughtPct}
              </div>
            </div>

            {/* Caught Only Here */}
            <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/90 p-3.5 flex flex-col justify-between">
              <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
                Caught Only Here
              </div>
              <div className="mt-1 text-lg sm:text-xl font-bold font-mono text-emerald-400 tabular-nums">
                {block.caughtOnlyHere.toLocaleString()}
              </div>
              <div className="mt-1 text-[11px] text-slate-500 font-mono">
                {block.caughtOnlyHerePct}
              </div>
            </div>
          </div>

          {/* ─────────────────────────────────────────────────────────────────────────────
              SECTION 1: PASS/FAIL ON LOT P72439 & TESTER SITE DISTRIBUTION
              ───────────────────────────────────────────────────────────────────────────── */}
          <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/50 p-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-[var(--line,#1a2433)] pb-2.5 mb-3">
              <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-slate-300">
                Pass/fail on lot P72439
              </h3>
              <div className="flex items-center gap-2">
                {block.status === "pass" && (
                  <span className="inline-flex items-center gap-1.5 text-xs font-mono font-medium text-[var(--green,#6ee7a8)]">
                    <span className="h-2 w-2 rounded-full bg-emerald-400" />
                    Pass {block.lotPass.toLocaleString()} pass · {block.lotFail} fail of{" "}
                    {block.lotTested.toLocaleString()}
                  </span>
                )}
                {block.status === "fail" && (
                  <span className="inline-flex items-center gap-1.5 text-xs font-mono font-bold text-red-400">
                    <span className="h-2 w-2 rounded-full bg-red-500 animate-pulse" />
                    Fail {block.lotPass.toLocaleString()} pass · {block.lotFail} fail of{" "}
                    {block.lotTested.toLocaleString()}
                  </span>
                )}
                {block.status === "not_run" && (
                  <span className="inline-flex items-center gap-1.5 text-xs font-mono font-medium text-slate-400">
                    <span className="h-2 w-2 rounded-full bg-slate-500" />
                    Not run · Removed by selection
                  </span>
                )}
              </div>
            </div>

            {/* Sub-test Table */}
            {block.subTestsLot.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-[var(--line,#1a2433)] text-slate-500 font-mono text-[10px] uppercase tracking-wider">
                      <th className="py-2 px-2.5">Sub-Test</th>
                      <th className="py-2 px-2.5 text-right">Tested</th>
                      <th className="py-2 px-2.5 text-right">Pass</th>
                      <th className="py-2 px-2.5 text-right">Fail</th>
                      <th className="py-2 px-2.5 text-right">Expected</th>
                      <th className="py-2 px-2.5 text-right">Limit</th>
                      <th className="py-2 px-2.5 text-center">Result</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--line,#1a2433)] font-mono text-xs">
                    {block.subTestsLot.map((st, i) => (
                      <tr key={i} className="hover:bg-white/[0.02]">
                        <td className="py-2 px-2.5 text-slate-200 font-sans font-medium">
                          {st.name}
                        </td>
                        <td className="py-2 px-2.5 text-right text-slate-400">
                          {st.tested.toLocaleString()}
                        </td>
                        <td className="py-2 px-2.5 text-right text-slate-300">
                          {st.pass.toLocaleString()}
                        </td>
                        <td
                          className={`py-2 px-2.5 text-right font-bold ${
                            st.fail > st.limit ? "text-red-400" : "text-slate-300"
                          }`}
                        >
                          {st.fail}
                        </td>
                        <td className="py-2 px-2.5 text-right text-slate-400">
                          {st.expected.toFixed(1)}
                        </td>
                        <td className="py-2 px-2.5 text-right text-slate-500">
                          ≤ {st.limit}
                        </td>
                        <td className="py-2 px-2.5 text-center">
                          {st.result === "Pass" ? (
                            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[var(--green,#6ee7a8)]">
                              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                              Pass
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-[11px] font-bold text-red-400">
                              <span className="h-1.5 w-1.5 rounded-full bg-red-500" />
                              Fail
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="py-4 text-center text-xs text-slate-500 italic">
                Block bypassed under current selection; zero sub-tests run for this lot.
              </div>
            )}

            {/* Tester Site Fail Distribution */}
            <div className="mt-4 pt-3 border-t border-[var(--line,#1a2433)]">
              <div className="text-[11px] text-slate-400 mb-2">
                Continue on fail: every die runs every sub-test. Fails by tester site:
              </div>
              <div className="grid grid-cols-4 sm:grid-cols-8 gap-2">
                {!block.failsBySite.length && <span className="col-span-full text-xs text-slate-400">Site totals unavailable. The source counts do not reconcile.</span>}
                {block.failsBySite.map((count, idx) => {
                  const siteNum = idx + 1;
                  const isOutlier = siteNum === 6 && block.id === "continuity" && count > 50;
                  return (
                    <div
                      key={siteNum}
                      className={`rounded-lg p-2 text-center border font-mono transition-colors ${
                        isOutlier
                          ? "bg-red-950/40 border-red-500/60 text-red-300 shadow-sm"
                          : "bg-black/40 border-[var(--line,#1a2433)] text-slate-300"
                      }`}
                    >
                      <div className="text-[10px] text-slate-500 uppercase">
                        Site {siteNum}
                      </div>
                      <div
                        className={`text-sm font-bold mt-0.5 tabular-nums ${
                          isOutlier ? "text-red-400 font-extrabold" : "text-white"
                        }`}
                      >
                        {count}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* ─────────────────────────────────────────────────────────────────────────────
              SECTION 2: POSITION IN THE FLOW
              ───────────────────────────────────────────────────────────────────────────── */}
          <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/50 p-4">
            <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-slate-300 mb-2.5">
              Position in the flow
            </h3>

            {/* Visual Timeline Bar */}
            <div className="h-3 w-full rounded-md bg-slate-900 border border-[var(--line,#1a2433)] p-0.5 relative overflow-hidden flex items-center">
              <div
                className="h-full rounded bg-[var(--cyan,#6bc1f2)] transition-all duration-300 shadow-sm"
                style={{
                  marginLeft: `${posStartPct}%`,
                  width: `${posWidthPct}%`,
                }}
              />
            </div>

            <p className="mt-2 text-xs text-slate-400 font-mono">
              Starts at <strong className="text-white">{block.flowPosition.startMs} ms</strong> and
              ends at <strong className="text-white">{block.flowPosition.endMs} ms</strong> of {NET_MS.toLocaleString("en-US")} ms.
              Runs after <span className="text-[var(--cyan,#6bc1f2)]">{block.flowPosition.runsAfter}</span>,
              before <span className="text-[var(--cyan,#6bc1f2)]">{block.flowPosition.runsBefore}</span>.
            </p>
          </div>

          {/* ─────────────────────────────────────────────────────────────────────────────
              SECTION 3: WHERE THE TIME GOES IN THE CURRENT PROGRAM
              ───────────────────────────────────────────────────────────────────────────── */}
          <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/50 p-4">
            <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-slate-300 mb-2.5">
              Where the time goes in the current program
            </h3>

            {/* Segmented Time Bar */}
            <div className="h-3.5 w-full rounded-md bg-slate-900 border border-[var(--line,#1a2433)] p-0.5 flex overflow-hidden">
              <div
                title={`Setup: ${block.timeBreakdown.setupMs} ms (${block.timeBreakdown.setupPct}%)`}
                className="h-full bg-sky-400 transition-all"
                style={{ width: `${block.timeBreakdown.setupPct}%` }}
              />
              <div
                title={`Settle: ${block.timeBreakdown.settleMs} ms (${block.timeBreakdown.settlePct}%)`}
                className="h-full bg-emerald-400 transition-all"
                style={{ width: `${block.timeBreakdown.settlePct}%` }}
              />
              <div
                title={`Measure: ${block.timeBreakdown.measureMs} ms (${block.timeBreakdown.measurePct}%)`}
                className="h-full bg-teal-400 transition-all"
                style={{ width: `${block.timeBreakdown.measurePct}%` }}
              />
              <div
                title={`Transfer: ${block.timeBreakdown.transferMs} ms (${block.timeBreakdown.transferPct}%)`}
                className="h-full bg-indigo-400 transition-all"
                style={{ width: `${block.timeBreakdown.transferPct}%` }}
              />
              <div
                title={`Compute: ${block.timeBreakdown.computeMs} ms (${block.timeBreakdown.computePct}%)`}
                className="h-full bg-purple-400 transition-all"
                style={{ width: `${block.timeBreakdown.computePct}%` }}
              />
            </div>

            {/* Segment Legend */}
            <div className="mt-2.5 flex items-center gap-3.5 flex-wrap font-mono text-[11px]">
              <div className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-xs bg-sky-400" />
                <span className="text-slate-300">
                  Setup {block.timeBreakdown.setupMs} ms ({block.timeBreakdown.setupPct}%)
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-xs bg-emerald-400" />
                <span className="text-slate-300">
                  Settle {block.timeBreakdown.settleMs} ms ({block.timeBreakdown.settlePct}%)
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-xs bg-teal-400" />
                <span className="text-slate-300">
                  Measure {block.timeBreakdown.measureMs} ms ({block.timeBreakdown.measurePct}%)
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-xs bg-indigo-400" />
                <span className="text-slate-300">
                  Transfer {block.timeBreakdown.transferMs} ms ({block.timeBreakdown.transferPct}%)
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-xs bg-purple-400" />
                <span className="text-slate-300">
                  Compute {block.timeBreakdown.computeMs} ms ({block.timeBreakdown.computePct}%)
                </span>
              </div>
            </div>
          </div>

          {/* ─────────────────────────────────────────────────────────────────────────────
              SECTION 4: SUB-TESTS CONFIGURATION TABLE
              ───────────────────────────────────────────────────────────────────────────── */}
          <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/50 p-4">
            <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-slate-300 mb-2.5">
              Sub-tests
            </h3>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-[var(--line,#1a2433)] text-slate-500 font-mono text-[10px] uppercase tracking-wider">
                    <th className="py-2 px-2.5">#</th>
                    <th className="py-2 px-2.5">Sub-Test</th>
                    <th className="py-2 px-2.5">Conditions</th>
                    <th className="py-2 px-2.5 text-right">Time</th>
                    <th className="py-2 px-2.5 text-right">After</th>
                    <th className="py-2 px-2.5 text-right">Fails / 1.2M</th>
                    <th className="py-2 px-2.5 text-right">Only Here</th>
                    <th className="py-2 px-2.5 text-center">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--line,#1a2433)] font-mono text-xs">
                  {block.subTestsConfig.map((item) => (
                    <tr key={item.subId} className="hover:bg-white/[0.02]">
                      <td className="py-2 px-2.5 text-slate-500">{item.subId}</td>
                      <td className="py-2 px-2.5 text-slate-200 font-sans font-medium">
                        {item.name}
                      </td>
                      <td className="py-2 px-2.5 text-slate-400 font-sans text-[11px]">
                        {item.conditions}
                      </td>
                      <td className="py-2 px-2.5 text-right text-slate-300 font-semibold">
                        {item.timeMs} ms
                      </td>
                      <td className="py-2 px-2.5 text-right text-slate-500">
                        {item.afterMs !== "-" ? `${item.afterMs} ms` : "-"}
                      </td>
                      <td className="py-2 px-2.5 text-right text-slate-300">
                        {item.fails12M.toLocaleString()}
                      </td>
                      <td className="py-2 px-2.5 text-right text-emerald-400 font-semibold">
                        {item.onlyHere.toLocaleString()}
                      </td>
                      <td className="py-2 px-2.5 text-center">
                        {item.status === "Keep" && (
                          <span className="rounded bg-emerald-950/60 border border-emerald-700/40 text-[var(--green,#6ee7a8)] px-2 py-0.5 text-[10px] font-bold">
                            Keep
                          </span>
                        )}
                        {item.status === "Candidate" && (
                          <span className="rounded bg-sky-950/60 border border-sky-700/40 text-[var(--cyan,#6bc1f2)] px-2 py-0.5 text-[10px] font-bold">
                            Candidate
                          </span>
                        )}
                        {item.status === "Optimized" && (
                          <span className="rounded bg-amber-950/60 border border-amber-700/40 text-amber-300 px-2 py-0.5 text-[10px] font-bold">
                            Optimized
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="mt-3 text-[11px] text-slate-500 italic">
              * &quot;Only here&quot; counts fails that no other sub-test in the flow catches. A sub-test with fails but none only here is redundant coverage.
            </p>
          </div>

          {/* ─────────────────────────────────────────────────────────────────────────────
              SECTION 5: OPTIMIZER RECOMMENDATION
              ───────────────────────────────────────────────────────────────────────────── */}
          <div className="rounded-xl border border-sky-900/40 bg-gradient-to-r from-sky-950/20 via-[#0a1628] to-sky-950/20 p-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-sky-900/30 pb-2.5 mb-2.5">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-[var(--cyan,#6bc1f2)]" />
                <h4 className="text-xs font-bold font-mono uppercase tracking-wider text-sky-200">
                  {block.optimizerRecommendation.title}
                </h4>
              </div>
              <div className="flex items-center gap-2 font-mono text-xs font-bold">
                <span className="text-[var(--green,#6ee7a8)]">
                  {block.optimizerRecommendation.timeDelta}
                </span>
                <span className="text-slate-500">·</span>
                <span className="text-amber-300">
                  {block.optimizerRecommendation.riskDelta}
                </span>
              </div>
            </div>

            <p className="text-xs text-slate-300 leading-relaxed font-sans">
              {block.optimizerRecommendation.description}
            </p>
          </div>

          {/* ─────────────────────────────────────────────────────────────────────────────
              SECTION 6: HARDWARE SETUP & THROUGHPUT IMPACT
              ───────────────────────────────────────────────────────────────────────────── */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-sans">
            {/* Setup */}
            <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/60 p-4">
              <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-slate-400 font-bold mb-2">
                <Wrench className="h-3.5 w-3.5 text-slate-400" />
                <span>Setup</span>
              </div>
              <ul className="space-y-1.5 text-slate-300 text-xs">
                <li>
                  <strong className="text-slate-400">Instrument:</strong>{" "}
                  {block.setupDetails.instrument}
                </li>
                <li>
                  <strong className="text-slate-400">Limits:</strong>{" "}
                  {block.setupDetails.limits}
                </li>
                <li>
                  <strong className="text-slate-400">On fail:</strong>{" "}
                  {block.setupDetails.onFail}
                </li>
                <li>
                  <strong className="text-slate-400">Parallel sites:</strong>{" "}
                  {block.setupDetails.parallelSites} sites tested in parallel
                </li>
              </ul>
            </div>

            {/* Throughput Impact */}
            <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/60 p-4">
              <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-slate-400 font-bold mb-2">
                <Gauge className="h-3.5 w-3.5 text-[var(--cyan,#6bc1f2)]" />
                <span>Throughput Impact</span>
              </div>
              <ul className="space-y-1.5 text-slate-300 text-xs">
                <li>
                  • {block.throughputImpact.annualTesterHours}
                </li>
                <li>
                  • {block.throughputImpact.selectionSaving}
                </li>
                <li>
                  • {block.throughputImpact.measureRatio}
                </li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
