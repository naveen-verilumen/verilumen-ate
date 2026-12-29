"use client";

import { useEffect, useMemo, useState } from "react";
import { setBlockId } from "@/lib/copilot";
import {
  TEST_BLOCKS,
  type TestBlockDefinition,
} from "@/lib/testTimeData";
import { BlockDetailModal } from "./BlockDetailModal";
import { BlockPassFailTable } from "./BlockPassFailTable";
import { BlockDetailsGrid } from "./BlockDetailsGrid";
import {
  Clock,
  Zap,
  ShieldCheck,
  Cpu,
  Layers,
  ChevronRight,
  TrendingDown,
  Info,
  DollarSign,
  FileCode,
  RotateCcw,
  Search,
  Sparkles,
} from "lucide-react";

import type { AgentEmbedKey } from "@/lib/agentEmbedUrls";
import { blockInteractions } from "./blockInteractions";

export function TestTimeAnalyticsView({ onNavigate }: { onNavigate: (id: AgentEmbedKey) => void }) {
  const [selectedBlockId, setSelectedBlockId] = useState<string>("fmax_search");
  const [activeModalBlockId, setActiveModalBlockId] = useState<string | null>(null);
  const [burdenRate, setBurdenRate] = useState<number>(100); // $100 / hour ATE tester rate
  const [diesPerYear, setDiesPerYear] = useState<number>(5_000_000); // 5M dies/year

  useEffect(() => {
    setBlockId(selectedBlockId, burdenRate, diesPerYear);
    return () => setBlockId(undefined);
  }, [selectedBlockId, burdenRate, diesPerYear]);

  // Compute test times for all 12 blocks at nominal 50 ppm operating point
  const evaluatedBlocks = useMemo(() => {
    return TEST_BLOCKS.map((block) => {
      const savedMs = block.nominalSavedMs;
      const remainingMs = Math.max(0, block.baselineMs - savedMs);
      const savedPct = block.baselineMs > 0 ? (savedMs / block.baselineMs) * 100 : 0;
      return {
        ...block,
        currentSavedMs: savedMs,
        currentRemainingMs: remainingMs,
        currentSavedPct: savedPct,
      };
    });
  }, []);

  // Aggregate suite totals
  const totalBaselineMs = useMemo(
    () => evaluatedBlocks.reduce((acc, b) => acc + b.baselineMs, 0),
    [evaluatedBlocks]
  );
  const totalSavedMs = useMemo(
    () => evaluatedBlocks.reduce((acc, b) => acc + b.currentSavedMs, 0),
    [evaluatedBlocks]
  );
  const totalRemainingMs = totalBaselineMs - totalSavedMs;
  const totalSavedPct = totalBaselineMs > 0 ? (totalSavedMs / totalBaselineMs) * 100 : 0;

  // Maximum baseline for proportional bar widths (e.g. 640 ms for MBIST)
  const maxBlockBaseline = useMemo(
    () => Math.max(...evaluatedBlocks.map((b) => b.baselineMs), 640),
    [evaluatedBlocks]
  );

  // Financial calculations
  const annualHoursSaved = useMemo(() => {
    const hoursSavedPerDie = totalSavedMs / 3_600_000;
    return hoursSavedPerDie * diesPerYear;
  }, [totalSavedMs, diesPerYear]);

  const annualDollarsSaved = useMemo(() => {
    return annualHoursSaved * burdenRate;
  }, [annualHoursSaved, burdenRate]);

  const selectedBlock = useMemo(
    () => evaluatedBlocks.find((b) => b.id === selectedBlockId) ?? evaluatedBlocks[0],
    [evaluatedBlocks, selectedBlockId]
  );

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      {/* ─────────────────────────────────────────────────────────────────────────────
          3. MAIN SECTION: TEST TIME BY BLOCK (MATCHING REFERENCE ARTIFACT CHART)
          ───────────────────────────────────────────────────────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left / Center 8 cols: Horizontal Stacked Hatched Bar Chart */}
        <div className="lg:col-span-8 vl-surface-deep rounded-2xl border border-[var(--line,#1a2433)] p-6 bg-[var(--panel,#0c121b)] shadow-xl flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between border-b border-[var(--line,#1a2433)] pb-3 mb-4">
              <div>
                <h3 className="text-base font-bold text-white tracking-wide">Test time by block <span className="ml-2 text-xs font-medium text-sky-300">Demo · P72439</span></h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Hatched segment is time the current selection removes. Click to inspect a block. Double-click to open details.
                </p>
              </div>

              {/* Legend */}
              <div className="flex items-center gap-4 text-xs font-mono">
                <div className="flex items-center gap-1.5">
                  <div className="h-3 w-5 rounded-xs bg-[var(--cyan,#6bc1f2)]" />
                  <span className="text-slate-300">Active</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <div
                    className="h-3 w-5 rounded-xs border border-red-500/40"
                    style={{
                      background:
                        "repeating-linear-gradient(45deg, rgba(239, 68, 68, 0.45), rgba(239, 68, 68, 0.45) 3px, rgba(220, 38, 38, 0.15) 3px, rgba(220, 38, 38, 0.15) 6px)",
                    }}
                  />
                  <span className="text-red-400">Removed</span>
                </div>
              </div>
            </div>

            {/* List of 12 Test Blocks */}
            <div className="space-y-2.5">
              {evaluatedBlocks.map((block) => {
                const isSelected = selectedBlockId === block.id;
                const isModalActive = activeModalBlockId === block.id;
                const totalPct = (block.baselineMs / maxBlockBaseline) * 100;
                const remainingWidthPct =
                  block.baselineMs > 0 ? (block.currentRemainingMs / block.baselineMs) * 100 : 100;
                const savedWidthPct =
                  block.baselineMs > 0 ? (block.currentSavedMs / block.baselineMs) * 100 : 0;

                return (
                  <div
                    key={block.id}
                    {...blockInteractions(block.id, setSelectedBlockId, setActiveModalBlockId)}
                    className={`group relative flex items-center gap-3 p-2 rounded-xl transition-all cursor-pointer border ${
                      isModalActive || isSelected
                        ? "bg-white/[0.04] border-[var(--cyan,#6bc1f2)]/50 shadow-sm"
                        : "hover:bg-white/[0.02] border-transparent"
                    }`}
                  >
                    {/* Status Dot (matching reference screenshot left rail) */}
                    <div className="w-4 shrink-0 flex items-center justify-center">
                      {block.status === "fail" ? (
                        <span className="h-2.5 w-2.5 rounded-full bg-red-500 shadow-sm shadow-red-500/50 animate-pulse" title="Fail" />
                      ) : block.status === "pass" ? (
                        <span className="h-2.5 w-2.5 rounded-full bg-emerald-400 shadow-sm shadow-emerald-400/40" title="Pass" />
                      ) : (
                        <span className="h-2.5 w-2.5 rounded-full bg-slate-500" title="Not run" />
                      )}
                    </div>

                    {/* Block Label (Right-aligned, fixed width matching screenshot) */}
                    <div className="w-24 sm:w-28 shrink-0 text-right pr-2">
                      <span className="text-xs font-bold text-slate-200 group-hover:text-white transition-colors">
                        {block.label}
                      </span>
                    </div>

                    {/* Bar Track Container */}
                    <div className="flex-1 h-6 sm:h-7 rounded-sm bg-[#060a10] border border-[var(--line,#1a2433)] p-0.5 overflow-hidden flex items-center">
                      <div
                        className="h-full flex items-center transition-all duration-300"
                        style={{ width: `${totalPct}%` }}
                      >
                        {/* Solid Cyan (Remaining active time) */}
                        <div
                          className="h-full bg-[var(--cyan,#6bc1f2)] rounded-l-xs transition-all duration-300"
                          style={{
                            width: `${remainingWidthPct}%`,
                            borderRadius: savedWidthPct > 0 ? "2px 0 0 2px" : "2px",
                          }}
                        />

                        {/* Hatched Segment (Time removed by current selection) */}
                        {savedWidthPct > 0 && (
                          <div
                            className="h-full border-l border-red-500/50 rounded-r-xs transition-all duration-300 relative overflow-hidden"
                            style={{
                              width: `${savedWidthPct}%`,
                              background:
                                "repeating-linear-gradient(45deg, rgba(239, 68, 68, 0.55), rgba(239, 68, 68, 0.55) 5px, rgba(220, 38, 38, 0.15) 5px, rgba(220, 38, 38, 0.15) 10px)",
                            }}
                          />
                        )}
                      </div>
                    </div>

                    {/* Numeric Timing Label (Right Side, exactly matching screenshot format) */}
                    <div className="w-28 shrink-0 text-left pl-1 font-mono text-xs tabular-nums">
                      <span className="font-semibold text-slate-200">
                        {block.baselineMs} ms
                      </span>
                      {block.currentSavedMs > 0 && (
                        <span className="text-red-400 font-bold ml-1.5">
                          (-{block.currentSavedMs})
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Bottom Summary Bar */}
          <div className="mt-4 pt-4 border-t border-[var(--line,#1a2433)] flex items-center justify-between text-xs text-slate-400 font-mono">
            <span>12 Test Program Blocks Analyzed</span>
            <span>
              Net Execution: <strong className="text-white">{totalRemainingMs} ms</strong> / {totalBaselineMs} ms
            </span>
          </div>
        </div>

        {/* Right 4 cols: Interactive Parameter Inspector & Correlated Agent Breakdown */}
        <div className="lg:col-span-4 flex flex-col space-y-6">
          {/* Selected Block Details Card */}
          <div className="vl-surface-deep rounded-2xl border border-[var(--line,#1a2433)] p-5 bg-[var(--panel,#0c121b)] shadow-xl">
            <div className="flex items-center justify-between border-b border-[var(--line,#1a2433)] pb-3">
              <div className="flex items-center gap-2">
                <Info className="h-4 w-4 text-[var(--cyan,#6bc1f2)]" />
                <h4 className="text-sm font-bold text-white">Parameter Inspector</h4>
              </div>
              <span className="rounded bg-sky-950/70 px-2 py-0.5 font-mono text-[11px] font-bold text-sky-300 border border-sky-800/40">
                {selectedBlock.label}
              </span>
            </div>

            <div className="mt-4 space-y-3.5 text-xs">
              <div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-slate-500">
                  Primary Parameter
                </div>
                <div className="font-semibold text-slate-200 mt-0.5">
                  {selectedBlock.primaryParameter}
                </div>
              </div>

              <div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-slate-500">
                  Parameter Definition & Purpose
                </div>
                <p className="text-slate-300 leading-relaxed mt-0.5 bg-black/30 p-2.5 rounded-lg border border-[var(--line,#1a2433)]">
                  {selectedBlock.parameterDefinition}
                </p>
              </div>

              {/* Correlated Agents for this Block */}
              <div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-slate-500 mb-1.5">
                  Correlated Agent(s)
                </div>
                {selectedBlock.correlatedAgents.length > 0 ? (
                  <div className="space-y-2">
                    {selectedBlock.correlatedAgents.map((ag) => (
                      <button
                        key={ag.id}
                        onClick={() => onNavigate(ag.id)}
                        className="flex w-full items-center gap-3 rounded-lg border border-[var(--line-bright)] bg-[var(--panel)] p-3 text-left hover:border-[var(--cyan)]"
                      >
                        <Cpu className="size-5 shrink-0 text-[var(--cyan)]" />
                        <span className="flex-1">
                          <span className="block text-sm font-semibold">{ag.name}</span>
                          <span className="mt-1 block text-xs text-[var(--muted)]">{ag.parameter}</span>
                        </span>
                        <ChevronRight className="size-4 text-[var(--cyan)]" />
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="rounded-lg border border-[var(--line,#1a2433)] bg-black/20 px-3 py-2 text-slate-400 italic">
                    Hardware / Reference Parameter (Zero Agent Pruning)
                  </div>
                )}
              </div>

            </div>
          </div>

          {/* Tester Cost Savings Card */}
          <div className="vl-surface-deep rounded-2xl border border-[var(--line,#1a2433)] p-5 bg-[var(--panel,#0c121b)] shadow-xl">
            <div className="flex items-center gap-2 border-b border-[var(--line,#1a2433)] pb-3">
              <DollarSign className="h-4 w-4 text-[var(--green,#6ee7a8)]" />
              <h4 className="text-sm font-bold text-white">ATE Cost Recovery</h4>
            </div>

            <div className="mt-4 space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-[10px] font-mono text-slate-400 block mb-1">
                    ATE Rate ($/hr)
                  </label>
                  <input
                    type="number"
                    value={burdenRate}
                    onChange={(e) => setBurdenRate(Math.min(1e7, Math.max(0, Number(e.target.value))))}
                    className="w-full rounded border border-[var(--line,#1a2433)] bg-black/40 px-2.5 py-1.5 font-mono text-white text-xs"
                  />
                </div>
                <div>
                  <label className="text-[10px] font-mono text-slate-400 block mb-1">
                    Volume (Dies/Yr)
                  </label>
                  <input
                    type="number"
                    step="500000"
                    value={diesPerYear}
                    onChange={(e) => setDiesPerYear(Math.min(1e12, Math.max(0, Math.floor(Number(e.target.value)))))}
                    className="w-full rounded border border-[var(--line,#1a2433)] bg-black/40 px-2.5 py-1.5 font-mono text-white text-xs"
                  />
                </div>
              </div>

              <div className="rounded-xl border border-emerald-900/40 bg-emerald-950/20 p-3 space-y-1">
                <div className="text-[10px] uppercase font-mono text-emerald-400 tracking-wider">
                  Projected Annual Savings
                </div>
                <div className="text-lg font-bold font-mono text-[var(--green,#6ee7a8)] tabular-nums">
                  ${Math.round(annualDollarsSaved).toLocaleString()}
                </div>
                <div className="text-[11px] text-slate-400 font-mono">
                  Recovers {annualHoursSaved.toFixed(1)} tester operating hours/yr
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ─────────────────────────────────────────────────────────────────────────────
          4. BLOCK PASS/FAIL STATUS TABLE (MATCHING REFERENCE ARTIFACT TOP KPI CARD)
          ───────────────────────────────────────────────────────────────────────────── */}
      <BlockPassFailTable
        onSelectBlock={setSelectedBlockId}
        onOpenBlock={setActiveModalBlockId}
        selectedBlockId={selectedBlockId}
      />

      {/* ─────────────────────────────────────────────────────────────────────────────
          5. BLOCK DETAILS 12-CARD GRID (MATCHING REFERENCE ARTIFACT BOTTOM KPI CARD)
          ───────────────────────────────────────────────────────────────────────────── */}
      <BlockDetailsGrid
        onSelectBlock={setSelectedBlockId}
        onOpenBlock={setActiveModalBlockId}
        selectedBlockId={selectedBlockId}
      />

      <BlockDetailModal
        blockId={activeModalBlockId}
        onClose={() => setActiveModalBlockId(null)}
        onSelectBlock={(id) => {
          setSelectedBlockId(id);
          setActiveModalBlockId(id);
        }}
      />
    </div>
  );
}
