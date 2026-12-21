"use client";

import { useState } from "react";
import {
  FLOW_ORDER_BLOCKS,
  type TestBlockDefinition,
} from "@/lib/testTimeData";
import {
  AlertTriangle,
  ChevronDown,
  Layers,
  CheckCircle2,
  MinusCircle,
} from "lucide-react";

import { blockInteractions } from "./blockInteractions";

interface BlockPassFailTableProps {
  onOpenBlock: (blockId: string) => void;
  onSelectBlock: (blockId: string) => void;
  selectedBlockId?: string | null;
}

export function BlockPassFailTable({
  onOpenBlock,
  onSelectBlock,
  selectedBlockId,
}: BlockPassFailTableProps) {
  const [selectedLot, setSelectedLot] = useState("P72439");

  // Summary counts across 12 blocks
  const passCount = FLOW_ORDER_BLOCKS.filter((b) => b.status === "pass").length;
  const failCount = FLOW_ORDER_BLOCKS.filter((b) => b.status === "fail").length;
  const notRunCount = FLOW_ORDER_BLOCKS.filter((b) => b.status === "not_run").length;

  return (
    <div className="vl-surface-deep rounded-2xl border border-[var(--line,#1a2433)] p-5 sm:p-6 bg-[var(--panel,#0c121b)] shadow-xl">
      {/* ─────────────────────────────────────────────────────────────────────────────
          HEADER WITH TITLE, LOT SUBTITLE, STATUS PILLS & LOT SELECTOR
          ───────────────────────────────────────────────────────────────────────────── */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-[var(--line,#1a2433)] pb-4 mb-4">
        <div>
          <h3 className="text-base font-bold text-white tracking-wide flex items-center gap-2">
            <span>Block pass/fail status</span>
          </h3>
          <p className="text-xs text-slate-400 mt-0.5 leading-relaxed">
            Lot P72439 · 16,000 dies probed at WS1 · 15,587 pass every block (97.4%). Fail counts are checked against each block&apos;s expected count from 1.2M units.
          </p>
        </div>

        {/* Top Right: Status Count Pills & Lot Selector */}
        <div className="flex items-center gap-3 flex-wrap">
          <div className="flex items-center gap-3 font-mono text-xs">
            <span className="inline-flex items-center gap-1.5 text-[var(--green,#6ee7a8)] font-semibold">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              {passCount} pass
            </span>
            <span className="inline-flex items-center gap-1.5 text-red-400 font-semibold">
              <span className="h-2 w-2 rounded-full bg-red-500" />
              {failCount} fail
            </span>
            <span className="inline-flex items-center gap-1.5 text-slate-400 font-medium">
              <span className="h-2 w-2 rounded-full bg-slate-500" />
              {notRunCount} not run
            </span>
          </div>

          <div className="relative">
            <select
              value={selectedLot}
              onChange={(e) => setSelectedLot(e.target.value)}
              className="appearance-none rounded-lg border border-[var(--line-bright,#2c3a50)] bg-[#05080e] px-3 py-1.5 pr-8 font-mono text-xs text-slate-200 focus:outline-none focus:border-[var(--cyan,#6bc1f2)] cursor-pointer"
            >
              <option value="P72439">Lot P72439 - latest</option>
              <option value="P72438">Lot P72438 (97.8% pass)</option>
              <option value="P72437">Lot P72437 (96.9% pass)</option>
            </select>
            <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          </div>
        </div>
      </div>

      {/* ─────────────────────────────────────────────────────────────────────────────
          12-ROW FLOW ORDER TABLE
          ───────────────────────────────────────────────────────────────────────────── */}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs border-collapse">
          <thead>
            <tr className="border-b border-[var(--line,#1a2433)] text-slate-500 font-mono text-[10px] uppercase tracking-wider">
              <th className="py-2.5 px-3">#</th>
              <th className="py-2.5 px-3">Block</th>
              <th className="py-2.5 px-3">Status</th>
              <th className="py-2.5 px-3 text-right">Tested</th>
              <th className="py-2.5 px-3 text-right">Pass</th>
              <th className="py-2.5 px-3 text-right">Fail</th>
              <th className="py-2.5 px-3 text-right">Fail Rate</th>
              <th className="py-2.5 px-3 text-right">Expected</th>
              <th className="py-2.5 px-3 text-right">Limit</th>
              <th className="py-2.5 px-3 text-left w-36 sm:w-48">Pass / Fail</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--line,#1a2433)] font-mono text-xs">
            {FLOW_ORDER_BLOCKS.map((block) => {
              const isSelected = selectedBlockId === block.id;
              const isNotRun = block.status === "not_run";
              const isFail = block.status === "fail";

              // Pass / Fail Bar calculation
              const passPct = block.lotTested > 0 ? (block.lotPass / block.lotTested) * 100 : 0;
              const failPct = block.lotTested > 0 ? (block.lotFail / block.lotTested) * 100 : 0;

              return (
                <tr
                  key={block.id}
                  {...blockInteractions(block.id, onSelectBlock, onOpenBlock)}
                  className={`group cursor-pointer transition-colors ${
                    isSelected
                      ? "bg-sky-500/10 border-l-2 border-l-[var(--cyan,#6bc1f2)]"
                      : "hover:bg-white/[0.03]"
                  }`}
                >
                  {/* Flow Code */}
                  <td className="py-2.5 px-3 text-slate-500 font-medium">
                    {block.flowCode}
                  </td>

                  {/* Block Label */}
                  <td className="py-2.5 px-3 font-sans font-semibold text-slate-200 group-hover:text-white transition-colors">
                    {block.label}
                  </td>

                  {/* Status Badge */}
                  <td className="py-2.5 px-3">
                    {isFail && (
                      <span className="inline-flex items-center gap-1.5 text-red-400 font-bold">
                        <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />
                        Fail
                      </span>
                    )}
                    {block.status === "pass" && (
                      <span className="inline-flex items-center gap-1.5 text-[var(--green,#6ee7a8)] font-semibold">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                        Pass
                      </span>
                    )}
                    {isNotRun && (
                      <span className="inline-flex items-center gap-1.5 text-slate-400">
                        <span className="h-1.5 w-1.5 rounded-full bg-slate-500" />
                        Not run
                      </span>
                    )}
                  </td>

                  {/* Tested */}
                  <td className="py-2.5 px-3 text-right text-slate-400">
                    {isNotRun ? "-" : block.lotTested.toLocaleString()}
                  </td>

                  {/* Pass */}
                  <td className="py-2.5 px-3 text-right text-slate-300">
                    {isNotRun ? "-" : block.lotPass.toLocaleString()}
                  </td>

                  {/* Fail */}
                  <td
                    className={`py-2.5 px-3 text-right font-bold ${
                      isFail ? "text-red-400" : isNotRun ? "text-slate-500" : "text-slate-300"
                    }`}
                  >
                    {isNotRun ? "-" : block.lotFail}
                  </td>

                  {/* Fail Rate */}
                  <td className="py-2.5 px-3 text-right text-slate-400">
                    {isNotRun ? "-" : block.lotFailRate}
                  </td>

                  {/* Expected */}
                  <td className="py-2.5 px-3 text-right text-slate-400">
                    {isNotRun ? "-" : block.lotExpectedFail}
                  </td>

                  {/* Limit */}
                  <td className="py-2.5 px-3 text-right text-slate-500">
                    {isNotRun ? (
                      <span className="text-slate-500 font-sans italic text-[11px]">
                        Removed by selection
                      </span>
                    ) : (
                      `≤ ${block.lotFailLimit}`
                    )}
                  </td>

                  {/* Pass / Fail Progress Bar */}
                  <td className="py-2.5 px-3">
                    {isNotRun ? (
                      <div className="h-2 w-full rounded-full bg-slate-900 border border-slate-800" />
                    ) : (
                      <div className="h-2 w-full rounded-full bg-slate-900 border border-[var(--line,#1a2433)] p-0.5 overflow-hidden flex items-center">
                        {/* Green Pass segment */}
                        <div
                          className="h-full rounded-l-full bg-emerald-400"
                          style={{
                            width: `${Math.min(99.5, passPct)}%`,
                            borderRadius: isFail ? "9999px 0 0 9999px" : "9999px",
                          }}
                        />
                        {/* Red Fail segment */}
                        {isFail && (
                          <div
                            className="h-full rounded-r-full bg-red-500 flex-1 min-w-[4px]"
                            title={`${block.lotFail} fails (${block.lotFailRate})`}
                          />
                        )}
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* ─────────────────────────────────────────────────────────────────────────────
          TABLE FOOTNOTE EXPLANATION
          ───────────────────────────────────────────────────────────────────────────── */}
      <p className="mt-3 text-[11px] text-slate-500 leading-relaxed">
        Pass: fail count within the block&apos;s normal range. Marginal: above 2σ of the expected count. Fail: above the 3σ upper control limit, so hold the lot for review. Not run: the current selection removes it. Double-click a row for the block&apos;s details.
      </p>

      {/* ─────────────────────────────────────────────────────────────────────────────
          CALLOUT ALERT BANNER (CONTINUITY PROBE CARD ISSUE)
          ───────────────────────────────────────────────────────────────────────────── */}
      <div className="mt-4 rounded-xl border-l-4 border-l-red-500 border border-[var(--line,#1a2433)] bg-gradient-to-r from-red-950/30 via-[#0a121d] to-[#0c121b] p-3.5 text-xs">
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="h-4 w-4 text-red-400 shrink-0 mt-0.5" />
          <div className="text-slate-300 leading-relaxed font-sans">
            <strong className="text-red-400 font-semibold font-mono">
              Continuity: fail.
            </strong>{" "}
            Opens, VSS diode had 133 fails against 51 expected (limit 71). 68% of the block&apos;s fails are on site 6. This matches the probe-card contact issue flagged in Retest reduction: clean or replace PC-118 before the next lot.
          </div>
        </div>
      </div>
    </div>
  );
}
