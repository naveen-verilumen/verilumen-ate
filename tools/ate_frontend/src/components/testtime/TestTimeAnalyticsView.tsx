"use client";

import { useMemo, useState } from "react";
import {
  TEST_BLOCKS,
  ALL_EIGHT_AGENTS_CORRELATION,
  ESCAPE_RISK_PRESETS,
  type TestBlockDefinition,
  type AgentCorrelationSummary,
} from "@/lib/testTimeData";
import { BlockDetailModal } from "./BlockDetailModal";
import { BlockPassFailTable } from "./BlockPassFailTable";
import { BlockDetailsGrid } from "./BlockDetailsGrid";
import {
  Clock,
  Zap,
  Sliders,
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

export function TestTimeAnalyticsView() {
  const [escapeRiskBudget, setEscapeRiskBudget] = useState<number>(0.05); // Default to nominal 0.05% (50 ppm) matching reference
  const [selectedBlockId, setSelectedBlockId] = useState<string>("fmax_search");
  const [activeModalBlockId, setActiveModalBlockId] = useState<string | null>(null);
  const [burdenRate, setBurdenRate] = useState<number>(100); // $100 / hour ATE tester rate
  const [diesPerYear, setDiesPerYear] = useState<number>(5_000_000); // 5M dies/year

  // Compute live test times for all 12 blocks based on current escape-risk budget
  const evaluatedBlocks = useMemo(() => {
    return TEST_BLOCKS.map((block) => {
      const savedMs = block.calcSavedMs(escapeRiskBudget);
      const remainingMs = Math.max(0, block.baselineMs - savedMs);
      const savedPct = block.baselineMs > 0 ? (savedMs / block.baselineMs) * 100 : 0;
      return {
        ...block,
        currentSavedMs: savedMs,
        currentRemainingMs: remainingMs,
        currentSavedPct: savedPct,
      };
    });
  }, [escapeRiskBudget]);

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
          1. HEADER & SYSTEM OVERVIEW BANNER
          ───────────────────────────────────────────────────────────────────────────── */}
      <div className="vl-surface-deep rounded-2xl border border-[var(--line,#1a2433)] p-6 bg-gradient-to-r from-[var(--panel,#0c121b)] via-[#09111c] to-[var(--panel,#0c121b)] shadow-2xl">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-[var(--line,#1a2433)] pb-5">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="rounded-md bg-sky-500/15 px-2 py-0.5 font-mono text-[11px] font-bold text-[var(--cyan,#6bc1f2)] border border-sky-500/25">
                TTO ENGINE
              </span>
              <h2 className="text-xl font-bold tracking-tight text-white flex items-center gap-2">
                <span>Test Time Optimization & Analytics</span>
              </h2>
            </div>
            <p className="mt-1 text-xs text-slate-400 max-w-2xl leading-relaxed">
              Autonomous multi-agent test time pruning, STIL scan vector compression, and condition counterfactuals correlated with all 8 integrated Verilumen agents.
            </p>
          </div>

          {/* Quick Stats Badges */}
          <div className="flex items-center gap-3 flex-wrap font-mono text-xs">
            <div className="rounded-xl border border-[var(--line,#1a2433)] bg-[#05080e]/80 px-3.5 py-2">
              <div className="text-[10px] text-slate-500 uppercase tracking-wider">Total Baseline</div>
              <div className="text-sm font-bold text-white tabular-nums">{totalBaselineMs} ms</div>
            </div>
            <div className="rounded-xl border border-sky-900/40 bg-sky-950/20 px-3.5 py-2">
              <div className="text-[10px] text-sky-400 uppercase tracking-wider">Optimized Time</div>
              <div className="text-sm font-bold text-[var(--cyan,#6bc1f2)] tabular-nums">{totalRemainingMs} ms</div>
            </div>
            <div className="rounded-xl border border-emerald-900/40 bg-emerald-950/20 px-3.5 py-2">
              <div className="text-[10px] text-emerald-400 uppercase tracking-wider">Time Saved</div>
              <div className="text-sm font-bold text-[var(--green,#6ee7a8)] tabular-nums">
                -{totalSavedMs} ms ({totalSavedPct.toFixed(1)}%)
              </div>
            </div>
          </div>
        </div>

        {/* ─────────────────────────────────────────────────────────────────────────────
            2. ESCAPE-RISK BUDGET CONTROLLER (MATCHING REFERENCE ARTIFACT TOP SECTION)
            ───────────────────────────────────────────────────────────────────────────── */}
        <div className="mt-5 space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <Sliders className="h-4 w-4 text-[var(--cyan,#6bc1f2)]" />
                <h3 className="text-sm font-bold text-white tracking-wide">Escape-risk budget</h3>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                The optimizer removes, subsamples or reorders tests until the predicted test escape reaches this budget.
              </p>
            </div>

            <div className="flex items-center gap-2">
              <span className="font-mono text-xs font-semibold text-[var(--cyan,#6bc1f2)] bg-sky-950/50 border border-sky-800/40 px-2.5 py-1 rounded-lg">
                {(escapeRiskBudget * 100).toFixed(2)}% ({Math.round(escapeRiskBudget * 10000)} ppm)
              </span>
            </div>
          </div>

          {/* Interactive Range Slider */}
          <div className="relative pt-1 pb-1">
            <input
              type="range"
              min="0.00"
              max="0.20"
              step="0.005"
              value={escapeRiskBudget}
              onChange={(e) => setEscapeRiskBudget(parseFloat(e.target.value))}
              className="w-full h-2.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-[var(--cyan,#6bc1f2)] focus:outline-none transition-all"
              style={{
                background: `linear-gradient(to right, #6bc1f2 0%, #6bc1f2 ${
                  (escapeRiskBudget / 0.20) * 100
                }%, #1a2433 ${(escapeRiskBudget / 0.20) * 100}%, #1a2433 100%)`,
              }}
            />
          </div>

          {/* Presets Row */}
          <div className="flex items-center justify-between gap-2 flex-wrap pt-1">
            {ESCAPE_RISK_PRESETS.map((preset) => {
              const isSelected = Math.abs(escapeRiskBudget - preset.value) < 0.004;
              return (
                <button
                  key={preset.ppm}
                  onClick={() => setEscapeRiskBudget(preset.value)}
                  className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition-all flex items-center gap-1.5 border ${
                    isSelected
                      ? "bg-sky-500/20 border-[var(--cyan,#6bc1f2)] text-white shadow-sm"
                      : "bg-[#05080e]/50 border-[var(--line,#1a2433)] text-slate-400 hover:text-slate-200 hover:bg-white/[0.03]"
                  }`}
                >
                  <span>{preset.label}</span>
                  <span className={`text-[10px] font-mono ${isSelected ? "text-[var(--cyan,#6bc1f2)]" : "text-slate-500"}`}>
                    ({preset.badge})
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* ─────────────────────────────────────────────────────────────────────────────
          3. MAIN SECTION: TEST TIME BY BLOCK (MATCHING REFERENCE ARTIFACT CHART)
          ───────────────────────────────────────────────────────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left / Center 8 cols: Horizontal Stacked Hatched Bar Chart */}
        <div className="lg:col-span-8 vl-surface-deep rounded-2xl border border-[var(--line,#1a2433)] p-6 bg-[var(--panel,#0c121b)] shadow-xl flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between border-b border-[var(--line,#1a2433)] pb-3 mb-4">
              <div>
                <h3 className="text-base font-bold text-white tracking-wide">Test time by block</h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Hatched segment is time the current selection removes. Click a block to open its details.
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
                    onClick={() => {
                      setSelectedBlockId(block.id);
                      setActiveModalBlockId(block.id);
                    }}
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

              <div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-slate-500">
                  Optimization Mechanism
                </div>
                <p className="text-slate-300 leading-relaxed mt-0.5">
                  {selectedBlock.optimizationMechanism}
                </p>
              </div>

              {/* Correlated Agents for this Block */}
              <div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-slate-500 mb-1.5">
                  Correlated Agent(s)
                </div>
                {selectedBlock.correlatedAgents.length > 0 ? (
                  <div className="space-y-1.5">
                    {selectedBlock.correlatedAgents.map((ag) => (
                      <div
                        key={ag.id}
                        className="flex items-center justify-between rounded-lg border border-[var(--line-bright,#2c3a50)] bg-white/[0.03] px-3 py-1.5"
                      >
                        <div className="flex items-center gap-2">
                          <Cpu className="h-3.5 w-3.5 text-[var(--cyan,#6bc1f2)]" />
                          <span className="font-semibold text-white">{ag.name}</span>
                        </div>
                        <span className="text-[11px] font-mono text-slate-400">{ag.parameter}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="rounded-lg border border-[var(--line,#1a2433)] bg-black/20 px-3 py-2 text-slate-400 italic">
                    Hardware / Reference Parameter (Zero Agent Pruning)
                  </div>
                )}
              </div>

              {/* Verified Evidence Path */}
              <div className="border-t border-[var(--line,#1a2433)] pt-3">
                <div className="text-[10px] font-mono uppercase tracking-wider text-slate-500">
                  Grounded Evidence Source
                </div>
                <div className="mt-1 font-mono text-[10px] text-sky-400/90 break-all bg-sky-950/20 p-2 rounded border border-sky-900/30">
                  {selectedBlock.evidence}
                </div>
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
                    onChange={(e) => setBurdenRate(Math.max(0, Number(e.target.value)))}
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
                    onChange={(e) => setDiesPerYear(Math.max(0, Number(e.target.value)))}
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
        onSelectBlock={(id) => {
          setSelectedBlockId(id);
          setActiveModalBlockId(id);
        }}
        selectedBlockId={activeModalBlockId}
      />

      {/* ─────────────────────────────────────────────────────────────────────────────
          5. BLOCK DETAILS 12-CARD GRID (MATCHING REFERENCE ARTIFACT BOTTOM KPI CARD)
          ───────────────────────────────────────────────────────────────────────────── */}
      <BlockDetailsGrid
        onSelectBlock={(id) => {
          setSelectedBlockId(id);
          setActiveModalBlockId(id);
        }}
        selectedBlockId={activeModalBlockId}
        escapeRiskBudget={escapeRiskBudget}
      />

      {/* ─────────────────────────────────────────────────────────────────────────────
          6. ALL EIGHT AUTONOMOUS ATE AGENTS CORRELATION & ATTRIBUTION MATRIX
          ───────────────────────────────────────────────────────────────────────────── */}
      <div className="vl-surface-deep rounded-2xl border border-[var(--line,#1a2433)] p-6 bg-[var(--panel,#0c121b)] shadow-xl">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[var(--line,#1a2433)] pb-4 mb-4">
          <div>
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-[var(--cyan,#6bc1f2)]" />
              <h3 className="text-base font-bold text-white tracking-wide">
                8-Agent Correlation & Parameter Attribution Matrix
              </h3>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Every integrated Verilumen agent mapped to its primary physical parameters, mathematical models, and verified test time contributions.
            </p>
          </div>

          <span className="font-mono text-xs text-slate-400 bg-[#05080e] px-3 py-1 rounded-lg border border-[var(--line,#1a2433)]">
            8 / 8 Autonomous Agents Active
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-[var(--line,#1a2433)] text-slate-500 font-mono text-[10px] uppercase tracking-wider">
                <th className="py-2.5 px-3">Agent</th>
                <th className="py-2.5 px-3">Primary Parameters</th>
                <th className="py-2.5 px-3">Impacted Test Blocks</th>
                <th className="py-2.5 px-3">Optimization Mechanism</th>
                <th className="py-2.5 px-3 text-right">Nominal Saved</th>
                <th className="py-2.5 px-3">Evidence Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--line,#1a2433)]">
              {ALL_EIGHT_AGENTS_CORRELATION.map((agent) => (
                <tr key={agent.agentId} className="hover:bg-white/[0.02] transition-colors">
                  {/* Agent Name & Badge */}
                  <td className="py-3 px-3 align-top">
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-sky-950/70 border border-sky-800/40 px-1.5 py-0.5 font-mono text-[10px] font-bold text-[var(--cyan,#6bc1f2)]">
                        {agent.acronym}
                      </span>
                      <div>
                        <div className="font-bold text-white">{agent.name}</div>
                        <div className="text-[10px] text-slate-500">{agent.role}</div>
                      </div>
                    </div>
                  </td>

                  {/* Primary Parameters */}
                  <td className="py-3 px-3 align-top font-mono text-[11px] text-slate-300">
                    <div className="flex flex-wrap gap-1">
                      {agent.primaryParameters.map((p, idx) => (
                        <span
                          key={idx}
                          className="rounded bg-white/[0.04] px-1.5 py-0.5 border border-white/[0.08]"
                        >
                          {p}
                        </span>
                      ))}
                    </div>
                  </td>

                  {/* Impacted Test Blocks */}
                  <td className="py-3 px-3 align-top">
                    <div className="flex flex-wrap gap-1">
                      {agent.testBlocksImpacted.map((b, idx) => (
                        <span
                          key={idx}
                          className="rounded bg-sky-950/40 text-sky-300 px-1.5 py-0.5 font-semibold text-[10px] border border-sky-800/30"
                        >
                          {b}
                        </span>
                      ))}
                    </div>
                  </td>

                  {/* Mechanism */}
                  <td className="py-3 px-3 align-top text-slate-400 max-w-xs leading-relaxed">
                    {agent.mechanism}
                  </td>

                  {/* Nominal Saved */}
                  <td className="py-3 px-3 align-top text-right font-mono font-bold text-white">
                    {agent.nominalSavedMs > 0 ? (
                      <span className="text-[var(--green,#6ee7a8)]">-{agent.nominalSavedMs} ms</span>
                    ) : (
                      <span className="text-slate-500">0 ms (Guardband)</span>
                    )}
                  </td>

                  {/* Evidence Source */}
                  <td className="py-3 px-3 align-top font-mono text-[10px] text-slate-400 max-w-[200px] truncate" title={agent.evidenceSource}>
                    {agent.evidenceSource}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ─────────────────────────────────────────────────────────────────────────────
          7. BLOCK DETAIL POPUP MODAL (OPENED BY CLICKING BAR, TABLE ROW, OR GRID CARD)
          ───────────────────────────────────────────────────────────────────────────── */}
      <BlockDetailModal
        blockId={activeModalBlockId}
        onClose={() => setActiveModalBlockId(null)}
        onSelectBlock={(id) => {
          setSelectedBlockId(id);
          setActiveModalBlockId(id);
        }}
        escapeRiskBudget={escapeRiskBudget}
      />
    </div>
  );
}
