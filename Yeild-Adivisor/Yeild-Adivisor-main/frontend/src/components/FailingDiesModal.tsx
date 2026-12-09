import React, { useEffect, useMemo, useState } from "react";
import type {
  EngineeringRecommendation,
  FailingDieRecord,
  RecommendationFailingDiesResponse,
} from "../types/api";
import { fetchRecommendationFailingDies } from "../services/yieldImprovementApi";

interface Props {
  isOpen: boolean;
  onClose: () => void;
  datasetId: string;
  recommendation: EngineeringRecommendation | null;
  lotId?: string | null;
}

const PAGE_SIZE = 25;

export function FailingDiesModal({
  isOpen,
  onClose,
  datasetId,
  recommendation,
  lotId,
}: Props) {
  const [data, setData] = useState<RecommendationFailingDiesResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState<string>("");
  const [failureCodeFilter, setFailureCodeFilter] = useState<string>("ALL");
  const [page, setPage] = useState<number>(1);

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && isOpen) {
        onClose();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  useEffect(() => {
    if (!isOpen || !recommendation) {
      setData(null);
      setError(null);
      setSearch("");
      setFailureCodeFilter("ALL");
      setPage(1);
      return;
    }

    let isMounted = true;
    setLoading(true);
    setError(null);
    setSearch("");
    setFailureCodeFilter("ALL");
    setPage(1);

    fetchRecommendationFailingDies(
      datasetId,
      recommendation.recommendation_id,
      lotId || recommendation.lot_id || undefined,
    )
      .then((res) => {
        if (isMounted) {
          setData(res);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (isMounted) {
          setError(err.message || "Failed to load failing dies for this recommendation.");
          setLoading(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [isOpen, datasetId, recommendation, lotId]);

  const failureCodes = useMemo(() => {
    if (!data?.failing_dies) return [];
    const set = new Set<string>();
    for (const d of data.failing_dies) {
      if (d.primary_failure_code) {
        set.add(d.primary_failure_code);
      }
    }
    return Array.from(set).sort();
  }, [data]);

  const filteredDies = useMemo(() => {
    if (!data?.failing_dies) return [];
    let list = data.failing_dies;

    if (failureCodeFilter !== "ALL") {
      list = list.filter((d) => d.primary_failure_code === failureCodeFilter);
    }

    if (search.trim()) {
      const q = search.trim().toLowerCase();
      list = list.filter((d) => {
        const dieIdMatch = d.die_id.toLowerCase().includes(q);
        const waferIdMatch = d.wafer_id.toLowerCase().includes(q);
        const lotIdMatch = d.lot_id.toLowerCase().includes(q);
        const codeMatch = d.primary_failure_code.toLowerCase().includes(q);
        const testMatch = d.failed_test_ids.some((t) => t.toLowerCase().includes(q));
        return dieIdMatch || waferIdMatch || lotIdMatch || codeMatch || testMatch;
      });
    }

    return list;
  }, [data, search, failureCodeFilter]);

  const totalPages = Math.ceil(filteredDies.length / PAGE_SIZE) || 1;
  const paginatedDies = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE;
    return filteredDies.slice(start, start + PAGE_SIZE);
  }, [filteredDies, page]);

  if (!isOpen || !recommendation) {
    return null;
  }

  const counts = data?.counts;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-3 sm:p-5 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="failing-dies-title"
      onClick={onClose}
    >
      <div
        className="vl-popup flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex flex-wrap items-center justify-between border-b border-[var(--line)] bg-[var(--panel-2)] px-5 py-3.5 gap-2">
          <div>
            <div className="flex items-center gap-2">
              <span className="flex h-6 w-6 items-center justify-center rounded-full border border-[var(--cyan)]/35 bg-[var(--cyan-dim)] font-mono text-xs font-bold text-[var(--cyan)]">
                #{recommendation.priority_rank}
              </span>
              <h2 id="failing-dies-title" className="font-display text-base font-bold text-[var(--text-bright)]">
                Failing Dies Drill-Down
              </h2>
              <span className="rounded border border-[var(--line)] bg-[var(--panel)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--text-soft)]">
                {recommendation.recommendation_category}
              </span>
            </div>
            <p className="mt-1 text-xs text-[var(--muted)] font-medium">{recommendation.title}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[var(--muted)] hover:bg-white/10 hover:text-[var(--text-bright)] transition-colors"
            aria-label="Close failing dies dialog"
          >
            <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {counts && (
          <div className="border-b border-[var(--line)] bg-[var(--panel-2)]/70 p-4">
            <div className="vl-label mb-2">
              Explicit Denominator Breakdown
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="vl-popup-tile p-3">
                <span className="vl-popup-tile-label">
                  1. Recommendation Subgroup
                </span>
                <p className="mt-1 font-mono text-lg font-extrabold text-[var(--violet)]">
                  {counts.subgroup_failing_dies.toLocaleString()}{" "}
                  <span className="text-xs font-normal text-[var(--text-soft)]">
                    / {counts.subgroup_eligible_dies.toLocaleString()} dies
                  </span>
                </p>
                <div className="mt-1 flex items-center justify-between text-xs">
                  <span className="font-mono font-semibold text-[var(--text-bright)]">
                    {(counts.subgroup_failure_rate * 100).toFixed(1)}% Failure Rate
                  </span>
                  {counts.subgroup_failing_measurements && counts.subgroup_eligible_measurements ? (
                    <span className="text-[11px] font-mono text-[var(--muted)]">
                      ({counts.subgroup_failing_measurements} / {counts.subgroup_eligible_measurements} meas.)
                    </span>
                  ) : null}
                </div>
                <p className="mt-1.5 text-[11px] text-[var(--muted)] line-clamp-1" title={data?.subgroup_definition}>
                  {data?.subgroup_definition}
                </p>
              </div>

              <div className="vl-popup-tile p-3">
                <span className="vl-popup-tile-label">
                  2. Selected Lot ({counts.lot_display || counts.lot_id || "All Lots"})
                </span>
                <p className="mt-1 font-mono text-lg font-extrabold text-[var(--cyan)]">
                  {counts.lot_failing_dies !== null ? counts.lot_failing_dies.toLocaleString() : "—"}{" "}
                  <span className="text-xs font-normal text-[var(--text-soft)]">
                    {counts.lot_eligible_dies !== null ? `/ ${counts.lot_eligible_dies.toLocaleString()} dies` : ""}
                  </span>
                </p>
                <div className="mt-1 font-mono text-xs font-semibold text-[var(--text-bright)]">
                  {counts.lot_failure_rate !== null ? `${(counts.lot_failure_rate * 100).toFixed(1)}% Lot Failure Rate` : "Global Scope"}
                </div>
                <p className="mt-1.5 text-[11px] text-[var(--muted)]">
                  {counts.lot_id ? `First-pass fallout restricted to ${counts.lot_id}` : "Product-wide global recommendation"}
                </p>
              </div>

              <div className="vl-surface-deep rounded-lg p-3">
                <span className="vl-label">
                  3. Overall Dataset Baseline
                </span>
                <p className="mt-1 font-mono text-lg font-extrabold text-[var(--text-bright)]">
                  {counts.dataset_failing_dies.toLocaleString()}{" "}
                  <span className="text-xs font-normal text-[var(--muted)]">
                    / {counts.dataset_eligible_dies.toLocaleString()} dies
                  </span>
                </p>
                <div className="mt-1 font-mono text-xs font-semibold text-[var(--text-soft)]">
                  {(counts.dataset_failure_rate * 100).toFixed(1)}% Dataset Failure Rate
                </div>
                <p className="mt-1.5 text-[11px] text-[var(--muted)]">
                  All first-pass dies across entire product run
                </p>
              </div>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--line)] bg-[var(--panel)] px-5 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <input
                type="text"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search die, wafer, or failure..."
                className="vl-field w-56 py-1.5 pl-8 pr-3 text-xs"
              />
              <svg className="absolute left-2.5 top-2 h-3.5 w-3.5 text-[var(--muted)]" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
              </svg>
            </div>

            {failureCodes.length > 1 && (
              <select
                value={failureCodeFilter}
                onChange={(e) => {
                  setFailureCodeFilter(e.target.value);
                  setPage(1);
                }}
                className="vl-field py-1.5 px-2.5 text-xs"
                aria-label="Filter by primary failure code"
              >
                <option value="ALL">All Failure Modes ({data?.failing_dies.length || 0})</option>
                {failureCodes.map((code) => {
                  const count = data?.failing_dies.filter((d) => d.primary_failure_code === code).length || 0;
                  return (
                    <option key={code} value={code}>
                      {code} ({count})
                    </option>
                  );
                })}
              </select>
            )}
          </div>

          <div className="text-xs text-[var(--muted)] font-medium">
            Showing <span className="font-mono font-bold text-[var(--text-bright)]">{filteredDies.length}</span> first-pass failing dies
          </div>
        </div>

        <div className="flex-1 overflow-auto p-5">
          {loading ? (
            <div className="flex h-64 flex-col items-center justify-center gap-2 text-sm text-[var(--muted)]">
              <svg className="h-6 w-6 animate-spin text-[var(--cyan)]" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z"></path>
              </svg>
              <span>Loading canonical failing dies...</span>
            </div>
          ) : error ? (
            <div className="rounded-lg border border-[var(--red)]/40 bg-[var(--red-dim)] p-4 text-xs text-[var(--red)]">
              <span className="font-bold">Error:</span> {error}
            </div>
          ) : paginatedDies.length === 0 ? (
            <div className="flex h-48 flex-col items-center justify-center text-xs text-[var(--muted)]">
              <p>No first-pass failing dies match the current search or filter criteria.</p>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-lg border border-[var(--line)]">
              <table className="w-full text-left text-xs text-[var(--text-soft)]">
                <thead className="border-b border-[var(--line)] bg-[var(--panel-2)] vl-label">
                  <tr>
                    <th className="py-2.5 px-3">Physical Die Identity (Lot / Wafer / Die)</th>
                    <th className="py-2.5 px-3">Coordinates (X, Y)</th>
                    <th className="py-2.5 px-3">Outcome</th>
                    <th className="py-2.5 px-3">Primary Failure Code</th>
                    <th className="py-2.5 px-3">Failed Tests</th>
                    <th className="py-2.5 px-3">Relevant Parametric Measurements</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--line)]">
                  {paginatedDies.map((die: FailingDieRecord) => {
                    const key = `${die.lot_id}-${die.wafer_id}-${die.die_id}`;
                    return (
                      <tr key={key} className="hover:bg-white/[0.03] transition-colors">
                        <td className="py-2 px-3 font-mono font-semibold text-[var(--text-bright)]">
                          {die.lot_id} / {die.wafer_id} / {die.die_id}
                        </td>
                        <td className="py-2 px-3 text-[var(--muted)] font-mono">
                          {die.x !== null && die.y !== null ? `(${die.x}, ${die.y})` : "—"}
                        </td>
                        <td className="py-2 px-3">
                          <span className="inline-flex items-center rounded bg-[var(--red-dim)] px-1.5 py-0.5 font-mono text-[11px] font-bold text-[var(--red)]">
                            FAIL
                          </span>
                        </td>
                        <td className="py-2 px-3 font-mono font-semibold text-[var(--red)]">
                          {die.primary_failure_code}
                        </td>
                        <td className="py-2 px-3 text-[var(--muted)]">
                          {die.failed_test_ids && die.failed_test_ids.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {die.failed_test_ids.map((tid) => (
                                <span
                                  key={tid}
                                  className="rounded bg-[var(--panel-2)] px-1.5 py-0.5 text-[10px] font-mono font-medium text-[var(--text-soft)] border border-[var(--line)]"
                                >
                                  {tid}
                                </span>
                              ))}
                            </div>
                          ) : (
                            <span className="text-[var(--muted-2)]">—</span>
                          )}
                        </td>
                        <td className="py-2 px-3 text-[var(--text-soft)]">
                          {die.relevant_measurements && die.relevant_measurements.length > 0 ? (
                            <div className="space-y-1">
                              {die.relevant_measurements
                                .filter((m) => m.near_limit || die.relevant_measurements.length <= 3)
                                .slice(0, 3)
                                .map((m) => (
                                  <div key={m.parameter_name} className="flex items-center gap-1.5 text-[11px]">
                                    <span className="font-semibold text-[var(--text-bright)]">{m.parameter_name}:</span>
                                    <span className="font-mono">{m.value} {m.unit}</span>
                                    {m.near_limit ? (
                                      <span className="rounded bg-[var(--amber-dim)] px-1 py-0.2 text-[9px] font-bold text-[var(--amber)] border border-[var(--amber)]/35">
                                        Near Limit
                                      </span>
                                    ) : null}
                                  </div>
                                ))}
                              {die.relevant_measurements.length > 3 && (
                                <span className="text-[10px] text-[var(--muted-2)] italic">
                                  +{die.relevant_measurements.length - 3} more measurements
                                </span>
                              )}
                            </div>
                          ) : (
                            <span className="text-[var(--muted-2)]">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between border-t border-[var(--line)] bg-[var(--panel-2)] px-5 py-3 text-xs text-[var(--muted)]">
          <div>
            Showing Page <span className="font-mono font-bold text-[var(--text-bright)]">{page}</span> of{" "}
            <span className="font-mono font-bold text-[var(--text-bright)]">{totalPages}</span> ({filteredDies.length} dies)
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="vl-btn-secondary px-2.5 py-1 text-xs"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="vl-btn-secondary px-2.5 py-1 text-xs"
            >
              Next
            </button>
            <button
              type="button"
              onClick={onClose}
              className="vl-btn-primary ml-2 px-3.5 py-1 text-xs"
            >
              Done
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
