import React, { useEffect, useState } from "react";
import type {
  EngineeringRecommendation,
  RecommendationBundle,
} from "../types/api";
import {
  fetchRecommendations,
} from "../services/yieldImprovementApi";
import { FailingDiesModal } from "./FailingDiesModal";

export type ScopeFilter = "ALL" | "GLOBAL" | "LOT_SPECIFIC";

interface Props {
  bundle?: RecommendationBundle | null;
  datasetId: string;
  selectedLotId?: string | null;
  initialScope?: ScopeFilter;
  onScopeChange?: (scope: ScopeFilter) => void;
}

function isGlobalRecommendation(rec: EngineeringRecommendation): boolean {
  if (rec.scope === "GLOBAL") return true;
  if (rec.scope === "LOT_SPECIFIC") return false;
  if (rec.lot_id && rec.lot_id.trim()) return false;
  const target = (rec.target_population || "").toUpperCase();
  const title = (rec.title || "").toUpperCase();
  if (/\b(?:LOT|PROCESS)\s+[A-Z0-9_-]+/.test(target) || /\b(?:LOT)\s+[A-Z0-9_-]+/.test(title)) {
    return false;
  }
  return true;
}

function isLotLevelRecommendation(rec: EngineeringRecommendation): boolean {
  return !isGlobalRecommendation(rec);
}

function isRecommendationForLot(rec: EngineeringRecommendation, lotId: string): boolean {
  const targetLot = lotId.trim().toUpperCase();

  if (rec.lot_id && rec.lot_id.trim()) {
    return rec.lot_id.trim().toUpperCase() === targetLot;
  }

  if (rec.scope === "LOT_SPECIFIC") {
    const target = (rec.target_population || "").toUpperCase();
    const title = (rec.title || "").toUpperCase();
    return target.includes(targetLot) || title.includes(targetLot);
  }

  const target = (rec.target_population || "").toUpperCase();
  const title = (rec.title || "").toUpperCase();

  const targetLotMatch = target.match(/\b(?:LOT|PROCESS)\s+([A-Z0-9_-]+)/);
  if (targetLotMatch && targetLotMatch[1] && targetLotMatch[1] !== targetLot) {
    return false;
  }

  const titleLotMatch = title.match(/\b(?:LOT)\s+([A-Z0-9_-]+)/);
  if (titleLotMatch && titleLotMatch[1] && titleLotMatch[1] !== targetLot) {
    return false;
  }

  return true;
}

export function RankedRecommendations({
  bundle,
  datasetId,
  selectedLotId,
  initialScope,
  onScopeChange,
}: Props) {
  const currentLotId = selectedLotId?.trim() || null;

  const [scopeFilter, setScopeFilter] = useState<ScopeFilter>(
    initialScope || (currentLotId ? "ALL" : "GLOBAL")
  );

  const [activeBundle, setActiveBundle] = useState<RecommendationBundle | null>(bundle ?? null);
  const [loading, setLoading] = useState<boolean>(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [drillDownRec, setDrillDownRec] = useState<EngineeringRecommendation | null>(null);

  useEffect(() => {
    if (initialScope) {
      setScopeFilter(initialScope);
    } else if (!currentLotId) {
      setScopeFilter("GLOBAL");
    } else {
      setScopeFilter("ALL");
    }
  }, [currentLotId, initialScope]);

  useEffect(() => {
    if (bundle !== undefined) {
      setActiveBundle(bundle);
      setLoadError(null);
    } else {
      let isMounted = true;
      setLoading(true);
      setLoadError(null);
      fetchRecommendations(datasetId, currentLotId || undefined)
        .then((res) => {
          if (isMounted) {
            setActiveBundle(res);
            setLoading(false);
          }
        })
        .catch((err) => {
          if (isMounted) {
            setLoadError(err.message || "Failed to load recommendations.");
            setLoading(false);
          }
        });
      return () => {
        isMounted = false;
      };
    }
  }, [bundle, datasetId, currentLotId]);

  const reloadRecommendations = async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await fetchRecommendations(datasetId, currentLotId || undefined);
      setActiveBundle(res);
    } catch (err: any) {
      setLoadError(err.message || "Failed to load recommendations.");
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <section className="vl-card p-5" aria-label="Engineering Recommendations">
        <h2 className="vl-section-title">Engineering Recommendations</h2>
        <div className="mt-3 flex items-center gap-2 text-sm text-[var(--muted)]">
          <svg className="h-4 w-4 animate-spin text-[var(--cyan)]" fill="none" viewBox="0 0 24 24">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z"></path>
          </svg>
          Loading engineering recommendations...
        </div>
      </section>
    );
  }

  if (loadError) {
    return (
      <section className="vl-card border-[var(--red)]/40 bg-[var(--red-dim)] p-5" aria-label="Engineering Recommendations">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-[var(--red)]">Engineering Recommendations Error</h2>
          <button
            type="button"
            onClick={reloadRecommendations}
            className="vl-btn-secondary px-3 py-1 text-xs"
          >
            Retry
          </button>
        </div>
        <p className="mt-2 text-sm text-[var(--red)]">{loadError}</p>
      </section>
    );
  }

  if (!activeBundle || activeBundle.recommendation_count === 0) {
    return (
      <section className="vl-card p-5" aria-label="Engineering Recommendations">
        <h2 className="vl-section-title">Engineering Recommendations</h2>
        <p className="mt-2 text-sm text-[var(--muted)]">
          No actionable recommendations generated for the current view.
        </p>
      </section>
    );
  }

  const currentBundle = activeBundle;
  const allRaw = currentBundle.recommendations;

  const applicableRecs = currentLotId
    ? allRaw.filter((rec) => isGlobalRecommendation(rec) || isRecommendationForLot(rec, currentLotId))
    : allRaw;

  const globalRecs = applicableRecs.filter(isGlobalRecommendation);
  const lotRecs = applicableRecs.filter(isLotLevelRecommendation);

  const allCount = applicableRecs.length;
  const globalCount = globalRecs.length;
  const lotCount = lotRecs.length;

  const displayRecommendations =
    scopeFilter === "GLOBAL"
      ? globalRecs
      : scopeFilter === "LOT_SPECIFIC"
      ? lotRecs
      : applicableRecs;

  return (
    <section className="space-y-4" aria-label="Engineering Recommendations">
      <div className="vl-surface flex flex-wrap items-center justify-between gap-3 rounded-lg p-4">
        <h2 className="vl-section-title">Engineering Recommendations</h2>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg border border-[var(--line)] bg-[var(--panel-2)] p-1" role="tablist" aria-label="Recommendation scope selector">
            <button
              type="button"
              role="tab"
              aria-selected={scopeFilter === "ALL"}
              onClick={() => {
                setScopeFilter("ALL");
                onScopeChange?.("ALL");
              }}
              className={`rounded-md px-3 py-1 text-xs font-semibold transition-all ${
                scopeFilter === "ALL"
                  ? "bg-[var(--cyan-dim)] text-[var(--cyan)] border border-[var(--cyan)]/35"
                  : "text-[var(--muted)] hover:text-[var(--text-bright)]"
              }`}
            >
              All ({allCount})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={scopeFilter === "GLOBAL"}
              onClick={() => {
                setScopeFilter("GLOBAL");
                onScopeChange?.("GLOBAL");
              }}
              className={`rounded-md px-3 py-1 text-xs font-semibold transition-all ${
                scopeFilter === "GLOBAL"
                  ? "bg-[var(--cyan-dim)] text-[var(--cyan)] border border-[var(--cyan)]/35"
                  : "text-[var(--muted)] hover:text-[var(--text-bright)]"
              }`}
            >
              Global ({globalCount})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={scopeFilter === "LOT_SPECIFIC"}
              onClick={() => {
                setScopeFilter("LOT_SPECIFIC");
                onScopeChange?.("LOT_SPECIFIC");
              }}
              className={`rounded-md px-3 py-1 text-xs font-semibold transition-all ${
                scopeFilter === "LOT_SPECIFIC"
                  ? "bg-[var(--violet-dim)] text-[var(--violet)] border border-[var(--violet)]/35"
                  : "text-[var(--muted)] hover:text-[var(--text-bright)]"
              }`}
            >
              Lot-Level ({lotCount})
            </button>
          </div>
        </div>
      </div>

      {displayRecommendations.length === 0 ? (
        <div className="vl-surface-deep rounded-lg p-6 text-center text-xs text-[var(--muted)]">
          {scopeFilter === "GLOBAL"
            ? "No product-wide global recommendations identified. Check lot-specific excursion signals."
            : scopeFilter === "LOT_SPECIFIC"
            ? currentLotId
              ? `No lot-specific recommendations identified for lot ${currentLotId}.`
              : "No lot-level recommendations found. Select a specific lot from the Lot dropdown above to analyze lot-specific loss patterns."
            : "No actionable recommendations found."}
        </div>
      ) : (
        <div className="space-y-3">
          {displayRecommendations.map((rec) => {
            const subgroupTotal =
              rec.subgroup_die_count ??
              (rec.observed_failure_rate > 0
                ? Math.round(rec.affected_die_count / rec.observed_failure_rate)
                : rec.eligible_die_count);
            const subgroupFailed = rec.subgroup_failed_die_count ?? rec.affected_die_count;

            return (
              <div
                key={rec.recommendation_id}
                className="vl-card p-4"
              >
                <div className="flex flex-wrap items-center gap-2 border-b border-[var(--line)] pb-2.5">
                  <span className="flex h-6 w-6 items-center justify-center rounded-full border border-[var(--cyan)]/35 bg-[var(--cyan-dim)] font-mono text-xs font-bold text-[var(--cyan)]">
                    #{rec.priority_rank}
                  </span>
                  <span
                    className={`rounded px-2 py-0.5 font-mono text-xs font-bold ${
                      rec.priority_tier === "HIGH"
                        ? "bg-[var(--red-dim)] text-[var(--red)]"
                        : rec.priority_tier === "MEDIUM"
                        ? "bg-[var(--amber-dim)] text-[var(--amber)]"
                        : "bg-white/[0.06] text-[var(--muted)]"
                    }`}
                  >
                    Priority: {rec.priority_tier}
                  </span>
                  <span
                    className={`rounded px-2 py-0.5 font-mono text-xs font-semibold ${
                      rec.confidence_tier === "HIGH"
                        ? "bg-[var(--green-dim)] text-[var(--green)]"
                        : rec.confidence_tier === "MODERATE"
                        ? "bg-[var(--cyan-dim)] text-[var(--cyan)]"
                        : "bg-[var(--amber-dim)] text-[var(--amber)]"
                    }`}
                  >
                    Confidence: {rec.confidence_tier}
                  </span>
                  {rec.evidence_strength && (
                    <span
                      className={`rounded px-2 py-0.5 font-mono text-xs font-semibold border ${
                        rec.evidence_strength === "STRONG"
                          ? "bg-[var(--green-dim)] text-[var(--green)] border-[var(--green)]/30"
                          : rec.evidence_strength === "MODERATE"
                          ? "bg-[var(--cyan-dim)] text-[var(--cyan)] border-[var(--cyan)]/30"
                          : rec.evidence_strength === "WEAK"
                          ? "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30"
                          : "bg-white/[0.05] text-[var(--muted)] border-[var(--line)]"
                      }`}
                    >
                      Strength: {rec.evidence_strength}
                    </span>
                  )}
                  {isGlobalRecommendation(rec) ? (
                    <span className="rounded bg-[var(--cyan-dim)] px-2 py-0.5 text-xs font-semibold text-[var(--cyan)] border border-[var(--cyan)]/30">
                      Global
                    </span>
                  ) : (
                    <span className="rounded bg-[var(--violet-dim)] px-2 py-0.5 text-xs font-semibold text-[var(--violet)] border border-[var(--violet)]/30">
                      Lot-Level {rec.lot_id ? `(${rec.lot_id})` : ""}
                    </span>
                  )}
                  <span className="rounded border border-[var(--line)] bg-[var(--panel-2)] px-2 py-0.5 font-mono text-xs font-medium text-[var(--text-soft)]">
                    {rec.target_population}
                  </span>
                </div>

                <div className="mt-2.5">
                  <h3 className="font-display text-base font-bold text-[var(--text-bright)]">{rec.title}</h3>
                  {rec.summary && (
                    <p className="mt-1 text-xs text-[var(--text-soft)] leading-relaxed">{rec.summary}</p>
                  )}
                </div>

                <div className="mt-2.5 grid grid-cols-1 sm:grid-cols-2 gap-2 rounded-md border border-[var(--line)] bg-[var(--panel-2)] p-2.5 text-xs">
                  <div>
                    <span className="vl-label">Affected Dies (Overall):</span>
                    <p className="font-mono font-semibold text-[var(--text-bright)]">
                      {rec.affected_die_count.toLocaleString()} / {rec.eligible_die_count.toLocaleString()} dies
                    </p>
                  </div>
                  <div>
                    <span className="vl-label">
                      {subgroupTotal < rec.eligible_die_count ? "Subgroup Failure Rate:" : "Failure Rate:"}
                    </span>
                    <p className="font-mono font-semibold text-[var(--text-bright)]">
                      {(rec.observed_failure_rate * 100).toFixed(1)}%{" "}
                      <span className="font-normal text-[var(--muted)]">
                        ({subgroupFailed.toLocaleString()} / {subgroupTotal.toLocaleString()} dies)
                      </span>
                    </p>
                  </div>
                </div>

                {rec.observed_facts && rec.observed_facts.length > 0 && (
                  <div className="mt-2 text-xs text-[var(--text-soft)] space-y-1 bg-[var(--panel-2)] p-2.5 rounded border border-[var(--line)]">
                    <span className="vl-label block">Key Observed Facts:</span>
                    <ul className="list-disc list-inside space-y-0.5 text-[var(--muted)] text-[11px]">
                      {rec.observed_facts.map((fact, idx) => (
                        <li key={idx}>{fact}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <details className="mt-2.5 rounded-md border border-[var(--line)] bg-[var(--panel-2)] text-xs">
                  <summary className="cursor-pointer font-semibold text-[var(--text-soft)] p-2 hover:bg-white/[0.04] flex items-center justify-between transition-colors">
                    <span className="flex items-center gap-1.5">
                      <svg className="h-3.5 w-3.5 text-[var(--cyan)]" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                      Evidence Quality &amp; Traceability
                    </span>
                    <span className="text-[11px] font-mono text-[var(--muted)]">
                      Validation: <strong className="font-medium text-[var(--text-bright)]">{rec.validation_status || "NOT_EVALUATED"}</strong>
                    </span>
                  </summary>
                  <div className="p-2.5 pt-1.5 space-y-2 border-t border-[var(--line)]">
                    {rec.supporting_evidence && rec.supporting_evidence.length > 0 && (
                      <div>
                        <span className="vl-label block">Supporting Evidence Traceability:</span>
                        <div className="mt-1 space-y-1">
                          {rec.supporting_evidence.map((item, idx) => (
                            <div key={idx} className="rounded bg-[var(--panel)] p-2 border border-[var(--line)] text-[11px]">
                              <div className="flex flex-wrap items-center justify-between gap-1">
                                <span className="font-medium text-[var(--text-bright)]">{item.entity_scope}</span>
                                <span className={`rounded px-1.5 py-0.2 font-mono text-[10px] font-semibold ${
                                  item.evidence_classification === "OBSERVED_FACT"
                                    ? "bg-[var(--green-dim)] text-[var(--green)] border border-[var(--green)]/30"
                                    : item.evidence_classification === "STATISTICAL_ASSOCIATION"
                                    ? "bg-[var(--cyan-dim)] text-[var(--cyan)] border border-[var(--cyan)]/30"
                                    : item.evidence_classification === "UNCONFIRMED_HYPOTHESIS"
                                    ? "bg-[var(--amber-dim)] text-[var(--amber)] border border-[var(--amber)]/30"
                                    : "bg-white/[0.05] text-[var(--muted)]"
                                }`}>
                                  {item.evidence_classification}
                                </span>
                              </div>
                              <div className="text-[var(--muted)] mt-0.5">
                                Source: <span className="font-mono text-[10px]">{item.source_artifact}</span>
                                {item.numerator !== null && item.numerator !== undefined && item.denominator && (
                                  <span> | Rate: {item.numerator} / {item.denominator}</span>
                                )}
                                {item.comparison_baseline && (
                                  <span> | Baseline: {item.comparison_baseline}</span>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {((rec.uncertainties && rec.uncertainties.length > 0) || (rec.data_gaps && rec.data_gaps.length > 0)) && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                        {rec.uncertainties && rec.uncertainties.length > 0 && (
                          <div className="rounded bg-[var(--amber-dim)] p-2 border border-[var(--amber)]/30">
                            <span className="font-semibold text-[var(--amber)] block text-[11px]">Uncertainties:</span>
                            <ul className="mt-0.5 list-disc list-inside space-y-0.5 text-[11px] text-[var(--text-soft)]">
                              {rec.uncertainties.map((u, idx) => (
                                <li key={idx}>{u}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        {rec.data_gaps && rec.data_gaps.length > 0 && (
                          <div className="rounded bg-[var(--panel)] p-2 border border-[var(--line)]">
                            <span className="font-semibold text-[var(--text-bright)] block text-[11px]">Data Gaps:</span>
                            <ul className="mt-0.5 list-disc list-inside space-y-0.5 text-[11px] text-[var(--muted)]">
                              {rec.data_gaps.map((g, idx) => (
                                <li key={idx}>{g}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </details>

                <div className="mt-2.5 rounded-md border border-[var(--cyan)]/25 bg-[var(--cyan-dim)] p-2.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-1 font-bold text-[var(--cyan)]">
                    <span className="flex items-center gap-1.5">
                      <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                      </svg>
                      Recommended Next Action
                    </span>
                    <span className="rounded bg-[var(--amber-dim)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--amber)] border border-[var(--amber)]/30">
                      Advisory suggestion — production action forbidden
                    </span>
                  </div>
                  <p className="mt-1 font-medium text-[var(--text-bright)]">{rec.recommended_action}</p>
                </div>

                {subgroupFailed > 0 && (
                  <div className="mt-2.5 flex items-center justify-between border-t border-[var(--line)] pt-2.5">
                    <span className="text-[11px] text-[var(--muted)]">
                      Supporting subgroup: <strong className="font-mono text-[var(--text-bright)]">{subgroupFailed.toLocaleString()}</strong> first-pass failing dies
                    </span>
                    <button
                      type="button"
                      onClick={() => setDrillDownRec(rec)}
                      className="vl-btn-secondary px-2.5 py-1 text-xs"
                      aria-label={`View failing dies for ${rec.title}`}
                    >
                      <svg className="h-3.5 w-3.5 text-[var(--cyan)]" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                      </svg>
                      View failing dies ({subgroupFailed})
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      <FailingDiesModal
        isOpen={drillDownRec !== null}
        onClose={() => setDrillDownRec(null)}
        datasetId={datasetId}
        recommendation={drillDownRec}
        lotId={currentLotId}
      />
    </section>
  );
}
