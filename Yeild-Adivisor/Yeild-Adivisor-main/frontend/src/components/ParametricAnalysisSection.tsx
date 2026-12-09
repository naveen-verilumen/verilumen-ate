import React, { useState } from 'react';
import type {
  ParametricAnalysisReport,
  ParametricAnalysisResult,
} from '../types/api';

interface ParametricAnalysisSectionProps {
  report?: ParametricAnalysisReport | null;
  loading?: boolean;
  error?: string | null;
  selectedLotId?: string | null;
}

export const ParametricAnalysisSection: React.FC<ParametricAnalysisSectionProps> = ({
  report,
  loading = false,
  error = null,
  selectedLotId,
}) => {
  const [selectedParam, setSelectedParam] = useState<string | null>(null);

  if (loading) {
    return (
      <div className="vl-card p-6 my-6 animate-pulse" data-testid="parametric-loading">
        <div className="h-6 bg-white/10 rounded w-1/3 mb-4"></div>
        <div className="h-4 bg-white/5 rounded w-2/3 mb-6"></div>
        <div className="h-32 bg-white/5 rounded"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="vl-card border-[var(--red)]/40 p-6 my-6" data-testid="parametric-error">
        <div className="flex items-center space-x-2 text-[var(--red)] mb-2">
          <span className="font-semibold text-lg">Parametric Analysis Unavailable</span>
        </div>
        <p className="text-sm text-[var(--red)]/90">{error}</p>
      </div>
    );
  }

  if (!report || !report.results || report.results.length === 0) {
    return (
      <div className="vl-card p-6 my-6 text-center text-[var(--muted)]" data-testid="parametric-empty">
        No parametric analysis data available for this dataset.
      </div>
    );
  }

  const activeParamName =
    selectedParam ||
    report.results.find((r) => r.candidate_threshold?.status === 'INVESTIGATION_CANDIDATE_ONLY')
      ?.parameter_name ||
    report.results[0]?.parameter_name;

  const activeResult: ParametricAnalysisResult | undefined = report.results.find(
    (r) => r.parameter_name === activeParamName
  );

  const formatNum = (val: number | null | undefined, decimals = 4): string => {
    if (val === null || val === undefined) return '—';
    return Number(val).toLocaleString(undefined, {
      minimumFractionDigits: 0,
      maximumFractionDigits: decimals,
    });
  };

  const formatDirection = (direction: string | null | undefined): string => {
    if (direction === 'UPPER_BOUND') return '> ';
    if (direction === 'LOWER_BOUND') return '< ';
    if (direction === 'BAND') return '± ';
    return '';
  };

  const getBoundaryComparison = (result: ParametricAnalysisResult): string => {
    if (!result.candidate_threshold || result.candidate_threshold.candidate_value == null) {
      return 'No candidate boundary identified to compare against passing distribution.';
    }
    if (!result.pass_distribution || !result.pass_distribution.available) {
      return 'Passing-die distribution data is unavailable for comparison.';
    }

    const val = result.candidate_threshold.candidate_value;
    const pMin = result.pass_distribution.min;
    const pMax = result.pass_distribution.max;

    if (pMax != null && val > pMax) {
      return 'The candidate boundary is above all observed passing measurements.';
    }
    if (pMin != null && val < pMin) {
      return 'The candidate boundary is below all observed passing measurements.';
    }
    return 'The candidate boundary falls within the observed passing-die range.';
  };

  return (
    <div className="vl-card p-6 my-6" data-testid="parametric-analysis-section">
      <h2 className="vl-section-title mb-4">
        Parametric Threshold &amp; Distribution Analysis
      </h2>

      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm text-[var(--text-soft)] border border-[var(--line)] rounded-lg overflow-hidden" data-testid="parameters-table">
          <thead className="bg-[var(--panel-2)] vl-label border-b border-[var(--line)]">
            <tr>
              <th className="py-3 px-4">Parameter</th>
              <th className="py-3 px-4">Target Failure</th>
              <th className="py-3 px-4 text-right">Target Dies</th>
              <th className="py-3 px-4">Candidate Boundary</th>
              <th className="py-3 px-4 text-center">Status</th>
              <th className="py-3 px-4 text-center">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--line)]">
            {report.results.map((res) => {
              const isSelected = res.parameter_name === activeParamName;
              const hasCandidate =
                res.candidate_threshold?.status === 'INVESTIGATION_CANDIDATE_ONLY' &&
                res.candidate_threshold?.candidate_value != null;
              return (
                <tr
                  key={res.parameter_name}
                  onClick={() => setSelectedParam(res.parameter_name)}
                  className={`cursor-pointer transition-colors ${
                    isSelected ? 'bg-[var(--cyan-dim)] font-medium' : 'hover:bg-white/[0.03]'
                  }`}
                  data-testid={`param-row-${res.parameter_name}`}
                >
                  <td className="py-3 px-4 font-mono font-bold text-[var(--text-bright)]">
                    {res.parameter_name} ({res.unit})
                  </td>
                  <td className="py-3 px-4 font-mono text-xs text-[var(--text-soft)]">
                    {res.target_failure_code || '—'}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-xs text-[var(--text-soft)]">
                    {res.data_quality.target_failure_code_count > 0 ? (
                      `${res.data_quality.target_failure_code_count.toLocaleString()} dies`
                    ) : (
                      '0 dies'
                    )}
                  </td>
                  <td className="py-3 px-4 font-mono text-xs">
                    {hasCandidate && res.candidate_threshold ? (
                      <span className="text-[var(--cyan)] font-semibold" data-testid={`candidate-boundary-${res.parameter_name}`}>
                        {formatDirection(res.candidate_threshold.direction)}
                        {formatNum(res.candidate_threshold.candidate_value)} {res.unit}
                      </span>
                    ) : (
                      <span className="text-[var(--muted-2)]">No reliable candidate boundary identified.</span>
                    )}
                  </td>
                  <td className="py-3 px-4 text-center">
                    {hasCandidate ? (
                      <span
                        className="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold bg-[var(--amber-dim)] text-[var(--amber)] border border-[var(--amber)]/35"
                        data-testid="status-investigate"
                      >
                        Investigate
                      </span>
                    ) : (
                      <span
                        className="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium bg-white/[0.04] text-[var(--muted)] border border-[var(--line)]"
                        data-testid="status-more-evidence"
                      >
                        More evidence needed
                      </span>
                    )}
                  </td>
                  <td className="py-3 px-4 text-center text-xs">
                    <button
                      className={isSelected ? 'vl-btn-primary px-3 py-1 text-xs' : 'vl-btn-secondary px-3 py-1 text-xs'}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedParam(res.parameter_name);
                      }}
                    >
                      {isSelected ? 'Viewing' : 'Inspect'}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {activeResult && (
        <div className="mt-6 pt-5 border-t border-[var(--line)] space-y-4" data-testid="param-detail-section">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <span className="vl-label text-[var(--cyan)] block">
                Parameter Detail
              </span>
              <h3 className="text-lg font-bold text-[var(--text-bright)] font-mono" data-testid="selected-param-title">
                {activeResult.parameter_name} ({activeResult.unit})
              </h3>
            </div>
            {selectedLotId ? (
              <span className="self-start sm:self-auto px-2.5 py-0.5 rounded text-xs font-mono font-medium bg-[var(--cyan-dim)] text-[var(--cyan)] border border-[var(--cyan)]/30">
                Scope: Lot {selectedLotId}
              </span>
            ) : (
              <span className="self-start sm:self-auto px-2.5 py-0.5 rounded text-xs font-mono font-medium bg-white/[0.04] text-[var(--muted)] border border-[var(--line)]">
                Scope: All Lots
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="vl-surface-deep p-4 rounded-lg" data-testid="candidate-boundary-card">
              <span className="vl-label block mb-1">
                Candidate Boundary
              </span>
              {activeResult.candidate_threshold && activeResult.candidate_threshold.candidate_value != null ? (
                <div className="text-lg font-bold font-mono text-[var(--cyan)]" data-testid="detail-candidate-callout">
                  {formatDirection(activeResult.candidate_threshold.direction)}
                  {formatNum(activeResult.candidate_threshold.candidate_value)} {activeResult.unit}
                </div>
              ) : (
                <div className="text-sm text-[var(--muted)] italic">
                  No reliable candidate boundary identified.
                </div>
              )}
              <p className="text-xs text-[var(--muted)] mt-2" data-testid="boundary-comparison-text">
                {getBoundaryComparison(activeResult)}
              </p>
            </div>

            <div className="vl-surface-deep p-4 rounded-lg" data-testid="passing-stats-card">
              <div className="flex items-center justify-between mb-2">
                <span className="vl-label">
                  Passing-Die Statistics
                </span>
                {activeResult.pass_distribution?.available && (
                  <span className="text-[11px] font-mono text-[var(--muted)]">
                    n = {activeResult.pass_distribution.count.toLocaleString()}
                  </span>
                )}
              </div>
              {activeResult.pass_distribution && activeResult.pass_distribution.available ? (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs font-mono">
                  <div className="bg-[var(--panel)] p-2 rounded border border-[var(--line)]">
                    <span className="vl-label block">Mean</span>
                    <span className="font-semibold text-[var(--text-bright)]" data-testid="pass-mean">
                      {formatNum(activeResult.pass_distribution.mean)} {activeResult.unit}
                    </span>
                  </div>
                  <div className="bg-[var(--panel)] p-2 rounded border border-[var(--line)]">
                    <span className="vl-label block">Median</span>
                    <span className="font-semibold text-[var(--text-bright)]" data-testid="pass-median">
                      {formatNum(activeResult.pass_distribution.median)} {activeResult.unit}
                    </span>
                  </div>
                  <div className="bg-[var(--panel)] p-2 rounded border border-[var(--line)]">
                    <span className="vl-label block">Min</span>
                    <span className="font-semibold text-[var(--text-bright)]" data-testid="pass-min">
                      {formatNum(activeResult.pass_distribution.min)} {activeResult.unit}
                    </span>
                  </div>
                  <div className="bg-[var(--panel)] p-2 rounded border border-[var(--line)]">
                    <span className="vl-label block">Max</span>
                    <span className="font-semibold text-[var(--text-bright)]" data-testid="pass-max">
                      {formatNum(activeResult.pass_distribution.max)} {activeResult.unit}
                    </span>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-[var(--muted)] italic py-2">
                  Passing-die statistics unavailable.
                </div>
              )}
            </div>
          </div>

          <div className="vl-surface-deep p-4 rounded-lg" data-testid="recommended-steps-card">
            <span className="vl-label block mb-2">
              Recommended Next Steps
            </span>
            <ul className="text-xs text-[var(--text-soft)] space-y-1.5 list-disc list-inside">
              <li>Verify test setup, probe card contact integrity, and measurement repeatability.</li>
              <li>Investigate physical root causes, including defect density, process layer shifts, and tool variation.</li>
              <li>Compare the candidate boundary against original product specifications before evaluating test limits.</li>
            </ul>
          </div>
        </div>
      )}
    </div>
  );
};

export default ParametricAnalysisSection;
