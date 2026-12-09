import { DashboardView } from "../components/DashboardView";
import { Header } from "../components/Header";
import { useDashboard } from "../hooks/useDashboard";
import { toDashboardViewModel } from "../services/yieldImprovementViewModel";

export function DashboardPage() {
  const {
    datasets,
    selectedLotId,
    lots,
    payload,
    waferMap,
    parametricAnalysis,
    parametricLoading,
    parametricError,
    loading,
    error,
    selectLot,
    refreshAnalysis,
    retry,
  } = useDashboard();

  let body;
  if (loading) {
    body = <p className="font-mono text-sm text-[var(--muted)]">Loading analysis…</p>;
  } else if (error) {
    body = (
      <div className="vl-surface rounded-lg border-[var(--red)]/40 bg-[var(--red-dim)] px-4 py-3 text-sm text-[var(--red)]">
        <p>API unavailable. {error}</p>
        <button type="button" className="vl-btn-secondary mt-2 px-2.5 py-1 text-xs" onClick={retry}>
          Retry
        </button>
      </div>
    );
  } else if (datasets.length === 0) {
    body = <p className="text-sm text-[var(--muted)]">No datasets are available.</p>;
  } else if (!payload) {
    body = <p className="text-sm text-[var(--muted)]">Analysis results are not available yet.</p>;
  } else if (payload.report.fpy_summary.fpy === null) {
    body = (
      <div className="space-y-4">
        <p className="rounded-lg border border-[var(--amber)]/40 bg-[var(--amber-dim)] px-4 py-3 text-sm text-[var(--amber)]">
          Insufficient data for a reliable first-pass yield analysis.
        </p>
        <DashboardView
          model={toDashboardViewModel(payload)}
          waferMap={waferMap}
          selectedLotId={selectedLotId}
          parametricAnalysis={parametricAnalysis}
          parametricLoading={parametricLoading}
          parametricError={parametricError}
        />
      </div>
    );
  } else {
    body = (
      <DashboardView
        model={toDashboardViewModel(payload)}
        waferMap={waferMap}
        selectedLotId={selectedLotId}
        parametricAnalysis={parametricAnalysis}
        parametricLoading={parametricLoading}
        parametricError={parametricError}
      />
    );
  }

  const model = payload ? toDashboardViewModel(payload) : null;

  return (
    <div className="flex min-h-screen flex-col">
      <Header
        selectedLotId={selectedLotId}
        lots={lots}
        generatedAt={model?.generatedAt ?? null}
        onSelectLot={selectLot}
        onRefresh={refreshAnalysis}
        refreshing={loading}
      />
      <main className="mx-auto w-full max-w-7xl flex-1 px-6 py-6">{body}</main>
    </div>
  );
}
