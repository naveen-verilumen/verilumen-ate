import clsx from "clsx";
import type { ReactNode } from "react";
import type { Cell, Row } from "./api";

export const Panel = ({ title, children, right }: { title?: string; children: ReactNode; right?: ReactNode }) => (
  <section className="rounded-lg border border-line bg-panel p-4 mb-4">
    {(title || right) && <div className="flex items-center justify-between mb-3"><h2 className="text-sm font-semibold text-cyan">{title}</h2>{right}</div>}
    {children}
  </section>
);
export const Metric = ({ label, value }: { label: string; value: ReactNode }) => (
  <div className="rounded-lg border border-line bg-panel2 p-3"><div className="text-xs text-slate-400">{label}</div><div className="text-2xl font-semibold">{value ?? "-"}</div></div>
);
const tone = { pass: "text-pass border-pass/40", warn: "text-warn border-warn/40", fail: "text-fail border-fail/40", cyan: "text-cyan border-cyan/40" };
export const Badge = ({ kind, children }: { kind: keyof typeof tone; children: ReactNode }) => (
  <span className={clsx("inline-block rounded border px-2 py-0.5 text-xs", tone[kind])}>{children}</span>
);
export const statusKind = (s: string): keyof typeof tone => (s === "FEASIBLE" ? "pass" : s === "INVALID_INPUT" || s === "INFEASIBLE" ? "fail" : "warn");
export const sevKind = (s: string): keyof typeof tone => (s === "High" || s === "ERROR" ? "fail" : s === "Medium" || s === "WARNING" ? "warn" : "cyan");
export const Assumption = () => <Badge kind="warn">assumption</Badge>;
export const Err = ({ msg }: { msg: string | null }) => (msg ? <div role="alert" className="mb-3 rounded border border-fail/50 bg-fail/10 p-2 text-sm text-fail">{msg}</div> : null);

const fmt = (v: Cell) => (v === null || v === undefined ? "" : typeof v === "number" ? (Number.isInteger(v) ? String(v) : String(Math.round(v * 1000) / 1000)) : String(v));
export function Table({ rows, sev, height }: { rows: Row[] | null | undefined; sev?: string; height?: number }) {
  if (!rows || rows.length === 0) return <div className="text-sm text-slate-400">No rows.</div>;
  const cols = Object.keys(rows[0]);
  return (
    <div className="overflow-auto" style={height ? { maxHeight: height } : undefined}>
      <table className="w-full text-left text-xs">
        <thead className="sticky top-0 bg-panel2 text-slate-400"><tr>{cols.map((c) => <th key={c} className="px-2 py-1 font-medium">{c}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-line">
              {cols.map((c) => <td key={c} className="px-2 py-1 align-top">{c === sev ? <Badge kind={sevKind(String(r[c]))}>{fmt(r[c])}</Badge> : fmt(r[c])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export const inputCls = "rounded border border-line bg-panel2 px-2 py-1 text-sm text-slate-100 w-full";
export const btnCls = "rounded border border-cyan/50 bg-cyan/10 px-3 py-1.5 text-sm text-cyan hover:bg-cyan/20 disabled:opacity-50";
