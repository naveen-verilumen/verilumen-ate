import type { ReactNode } from "react";

export function QueryState({
  loading,
  error,
}: {
  loading: boolean;
  error: string | null;
}) {
  if (loading) {
    return <p className="text-sm text-slate-400">Loading calculated values from the dataset…</p>;
  }
  if (error) {
    return (
      <div className="rounded-lg border border-red-400/40 bg-red-400/10 p-4 text-sm text-red-200">
        <p className="font-medium">The API did not return data.</p>
        <p className="mt-1">{error}</p>
        <p className="mt-2 text-red-100/80">Start the backend on port 8000, then reload this page.</p>
      </div>
    );
  }
  return null;
}

export function Section({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-xl border border-line bg-panel p-4">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-300">{title}</h2>
      <div className="mt-3 text-sm leading-6 text-slate-200">{children}</div>
    </section>
  );
}

export function StatusPill({ status }: { status: string }) {
  const tone =
    status === "pass" || status === "ok"
      ? "border-emerald-400/40 text-emerald-300"
      : status === "fail"
        ? "border-red-400/40 text-red-300"
        : "border-warn/40 text-warn";
  return <span className={`rounded-full border px-2 py-0.5 text-xs uppercase ${tone}`}>{status}</span>;
}
