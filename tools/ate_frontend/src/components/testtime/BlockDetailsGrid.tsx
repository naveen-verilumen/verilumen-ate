"use client";

import { useMemo } from "react";
import {
  FLOW_ORDER_BLOCKS,
  type TestBlockDefinition,
} from "@/lib/testTimeData";
import { CheckCircle2, AlertTriangle, MinusCircle, Layers } from "lucide-react";

import { blockInteractions } from "./blockInteractions";

interface BlockDetailsGridProps {
  onOpenBlock: (blockId: string) => void;
  onSelectBlock: (blockId: string) => void;
  selectedBlockId?: string | null;
  escapeRiskBudget?: number;
}

export function BlockDetailsGrid({
  onOpenBlock,
  onSelectBlock,
  selectedBlockId,
  escapeRiskBudget = 0.05,
}: BlockDetailsGridProps) {
  return (
    <div className="vl-surface-deep rounded-2xl border border-[var(--line,#1a2433)] p-5 sm:p-6 bg-[var(--panel,#0c121b)] shadow-xl">
      {/* ─────────────────────────────────────────────────────────────────────────────
          HEADER & LEGEND
          ───────────────────────────────────────────────────────────────────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[var(--line,#1a2433)] pb-4 mb-4">
        <div>
          <h3 className="text-base font-bold text-white tracking-wide flex items-center gap-2">
            <span>Block details</span>
          </h3>
          <p className="text-xs text-slate-400 mt-0.5 leading-relaxed">
            12 blocks in flow order. 2,660 ms per die with the current selection. Double-click a block to see its sub-tests, where its time goes and what the optimizer would change.
          </p>
        </div>

        {/* Legend */}
        <div className="flex items-center gap-4 text-xs font-mono shrink-0">
          <div className="flex items-center gap-1.5">
            <div className="h-3 w-4 rounded-xs bg-[var(--cyan,#6bc1f2)]" />
            <span className="text-slate-300">Sub-test time</span>
          </div>
          <div className="flex items-center gap-1.5">
            <div
              className="h-3 w-4 rounded-xs border border-red-500/50"
              style={{
                background:
                  "repeating-linear-gradient(45deg, rgba(239, 68, 68, 0.45), rgba(239, 68, 68, 0.45) 2.5px, rgba(220, 38, 38, 0.15) 2.5px, rgba(220, 38, 38, 0.15) 5px)",
              }}
            />
            <span className="text-red-400">Removed by selection</span>
          </div>
        </div>
      </div>

      {/* ─────────────────────────────────────────────────────────────────────────────
          12-BLOCK INTERACTIVE CARD GRID (FLOW ORDER B01 TO B12)
          ───────────────────────────────────────────────────────────────────────────── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-3">
        {FLOW_ORDER_BLOCKS.map((block) => {
          const isSelected = selectedBlockId === block.id;
          const isFail = block.status === "fail";
          const isNotRun = block.status === "not_run";

          // Dynamic calculation based on current budget
          const savedMs = block.calcSavedMs(escapeRiskBudget);
          const remainingMs = Math.max(0, block.baselineMs - savedMs);
          const dieSharePct = isNotRun
            ? "0.0"
            : ((remainingMs / 2660) * 100).toFixed(1);

          // Bar segments: remaining active % and removed % relative to baseline
          const remainingPct =
            block.baselineMs > 0 ? (remainingMs / block.baselineMs) * 100 : 0;
          const savedPct =
            block.baselineMs > 0 ? (savedMs / block.baselineMs) * 100 : 0;

          return (
            <div
              key={block.id}
              {...blockInteractions(block.id, onSelectBlock, onOpenBlock)}
              className={`group flex flex-col justify-between rounded-xl p-3.5 transition-all duration-200 cursor-pointer border ${
                isSelected
                  ? "bg-white/[0.06] border-[var(--cyan,#6bc1f2)] ring-1 ring-[var(--cyan,#6bc1f2)]/40 shadow-lg"
                  : isFail
                  ? "bg-red-950/20 border-red-500/40 hover:border-red-400 hover:bg-red-950/30"
                  : "bg-[#060a12]/80 border-[var(--line,#1a2433)] hover:border-[var(--line-bright,#2c3a50)] hover:bg-white/[0.03]"
              }`}
            >
              <div>
                {/* Header: Instrument Tag */}
                <div className="text-[10px] font-mono text-slate-400 truncate tracking-tight" title={block.instrumentHeader}>
                  {block.flowCode} · {block.instrumentHeader}
                </div>

                {/* Block Name */}
                <h4 className="mt-1 text-sm font-bold text-white group-hover:text-[var(--cyan,#6bc1f2)] transition-colors">
                  {block.label}
                </h4>

                {/* Timing & Die Share Line */}
                <div className="mt-1 text-xs font-mono font-medium text-slate-300">
                  {savedMs > 0 ? (
                    <span>
                      {block.baselineMs} → <strong className="text-white">{remainingMs} ms</strong> · {dieSharePct}% of die
                    </span>
                  ) : (
                    <span>
                      <strong className="text-white">{block.baselineMs} ms</strong> · {dieSharePct}% of die
                    </span>
                  )}
                </div>

                {/* Horizontal Progress Bar */}
                <div className="mt-2 h-2 w-full rounded-xs bg-slate-900 border border-[var(--line,#1a2433)] p-0.5 overflow-hidden flex items-center">
                  {/* Solid Cyan (Active) */}
                  {remainingPct > 0 && (
                    <div
                      className="h-full bg-[var(--cyan,#6bc1f2)] transition-all duration-300"
                      style={{
                        width: `${remainingPct}%`,
                        borderRadius: savedPct > 0 ? "1px 0 0 1px" : "1px",
                      }}
                    />
                  )}

                  {/* Hatched Red (Removed) */}
                  {savedPct > 0 && (
                    <div
                      className="h-full border-l border-red-500/40 transition-all duration-300"
                      style={{
                        width: `${savedPct}%`,
                        background:
                          "repeating-linear-gradient(45deg, rgba(239, 68, 68, 0.6), rgba(239, 68, 68, 0.6) 3px, rgba(220, 38, 38, 0.2) 3px, rgba(220, 38, 38, 0.2) 6px)",
                        borderRadius: remainingPct > 0 ? "0 1px 1px 0" : "1px",
                      }}
                    />
                  )}
                </div>

                {/* Pass / Fail Status Line */}
                <div className="mt-2.5 flex items-center gap-1.5 text-xs font-mono">
                  {isFail ? (
                    <span className="inline-flex items-center gap-1 text-red-400 font-bold">
                      <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />
                      Fail
                    </span>
                  ) : block.status === "pass" ? (
                    <span className="inline-flex items-center gap-1 text-[var(--green,#6ee7a8)] font-semibold">
                      <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                      Pass
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-slate-400">
                      <span className="h-1.5 w-1.5 rounded-full bg-slate-500" />
                      Not run
                    </span>
                  )}

                  <span className="text-[11px] text-slate-400">
                    {isNotRun ? "Not in flow" : `${block.lotFail} fail / ${block.lotTested.toLocaleString()}`}
                  </span>
                </div>

                {/* Sub-tests Count & Population Fails */}
                <div className="mt-1 text-[11px] text-slate-400 font-mono">
                  {block.subTestsLot.length} sub-tests · {block.failsCaught12M.toLocaleString()} fails / 1.2M
                </div>
              </div>

              {/* Bottom Action Badge */}
              <div className="mt-3 pt-2 border-t border-[var(--line,#1a2433)] flex items-center justify-between">
                {block.candidateAction === "Keep" && (
                  <span className="rounded bg-emerald-950/60 border border-emerald-700/40 text-[var(--green,#6ee7a8)] px-2 py-0.5 text-[10px] font-bold">
                    Keep
                  </span>
                )}
                {block.candidateAction === "Candidate" && (
                  <span className="rounded bg-sky-950/60 border border-sky-700/40 text-[var(--cyan,#6bc1f2)] px-2 py-0.5 text-[10px] font-bold">
                    Candidate
                  </span>
                )}
                {block.candidateAction === "Optimized" && (
                  <span className="rounded bg-amber-950/60 border border-amber-700/40 text-amber-300 px-2 py-0.5 text-[10px] font-bold">
                    Optimized
                  </span>
                )}

                <span className="text-[10px] font-mono text-slate-500 group-hover:text-slate-300 transition-colors">
                  Details →
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
