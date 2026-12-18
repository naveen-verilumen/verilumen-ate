export type Cell = string | number | boolean | null;
export type Row = Record<string, Cell>;
export interface Issue { level: string; pin: string; issue: string }
export interface PinSummary { total: number; by_type: Record<string, number>; by_group: Record<string, number>; diff_pairs: number; max_rate_mbps: number | null }
export interface Validate { pinlist_id: string; source: string; summary: PinSummary | null; issues: Issue[]; errors: number; warnings: number; can_analyze: boolean; rails_source: string }
export interface Defaults { agent: string; cards: Row[]; system: Record<string, Cell>; board: Row[]; package: Row[]; installed_inventory: Record<string, number> | null; data_categories: Record<string, string>; card_override_fields: string[]; max_sites: number; note: string }
export interface Risk { Severity: string; Risk: string; Value: Cell; Limit: Cell; Reason: string; Mitigation: string }
export interface Analysis {
  run_id: string; source: string; cached: boolean; device: string; scenario: string; status: string; target_sites: number;
  max_resource_sites: number | null; max_sites: number | null; recommended: number | null; socket_array_limit: number; explanation: string;
  issues: Issue[]; util: Row[] | null; sweep: Row[] | null; power: Row[] | null; risks: Risk[]; violations: string[];
  cards: Row[] | null; railmap: Row[] | null; advisor_job_id: string | null; advisor_status: string | null; data_note: string;
}
export interface Brief { layers: number; hs_laminate: string; socket: string; recs: Row[]; risks: { severity: string; risk: string; detail: string; mitigation: string }[]; n_history: number; ml: Record<string, Record<string, number>> }
export type JobStatus = "queued" | "running" | "done" | "failed";
export interface Job { job_id: string; status: JobStatus; cached: boolean; result: Brief | null; error: string | null }
export interface PinmapPage { total: number; page: number; page_size: number; rows: Row[] }
export interface AnalyzeBody {
  device: string; target_sites: number; scenario: "target" | "installed"; pinlist_id?: string; inventory?: Record<string, number>;
  card_overrides?: Record<string, Record<string, number>>; total_slots?: number; utility_lines?: number; use_advisor?: boolean;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, msg: string) { super(msg); this.status = status; }
}

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try { r = await fetch(url, init); } catch { throw new ApiError(0, "Cannot reach the Load Board Configurator service"); }
  if (!r.ok) {
    let msg = `Request failed (${r.status})`;
    try {
      const d = (await r.json()).detail;
      msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x: { loc?: unknown[]; msg?: string }) => `${(x.loc ?? []).slice(1).join(".")}: ${x.msg}`).join("; ") : msg;
    } catch { /* keep generic message */ }
    throw new ApiError(r.status, msg);
  }
  return (await r.json()) as T;
}

export const getDefaults = () => call<Defaults>("/api/config/defaults");
export const validatePins = (file: File) => { const f = new FormData(); f.append("file", file); return call<Validate>("/api/pinlist/validate", { method: "POST", body: f }); };
export const analyze = (b: AnalyzeBody) => call<Analysis>("/api/analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });
export const getJob = (id: string) => call<Job>(`/api/jobs/${id}`);
export const getPinmap = (run: string, o: { site?: string; page: number; pageSize: number }) => {
  const q = new URLSearchParams({ page: String(o.page), page_size: String(o.pageSize) });
  if (o.site) q.set("site", o.site);
  return call<PinmapPage>(`/api/pinmap/${run}?${q}`);
};
export const reportUrl = (run: string) => `/api/report/${run}`;
