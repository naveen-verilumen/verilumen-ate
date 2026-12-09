import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import type { AuditRecord, LotRecommendationResult } from "@/api/types";

interface AuditPanelProps {
  result: LotRecommendationResult;
}

export function AuditPanel({ result }: AuditPanelProps) {
  const [open, setOpen] = useState(false);
  const audit: AuditRecord = result.audit;

  return (
    <section className="vl-surface rounded-lg">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between p-4 text-left hover:bg-white/[0.03] transition-colors"
      >
        <h2 className="vl-section-title">Audit / Provenance</h2>
        <span className="inline-flex items-center gap-1 text-xs font-mono text-[var(--muted)]">
          {open ? "Hide" : "Expand"}
          {open ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </span>
      </button>
      {open ? (
        <div className="border-t border-[var(--line)] p-4">
          <dl className="grid grid-cols-2 gap-3 text-xs font-mono text-[var(--text)] mb-4">
            <div>
              <dt className="text-[var(--muted-2)]">request_id</dt>
              <dd className="break-all">{audit.request_id ?? result.request_id}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted-2)]">timestamp</dt>
              <dd>{audit.timestamp ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted-2)]">model_version</dt>
              <dd>{audit.model_version ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted-2)]">dataset_version</dt>
              <dd>{audit.dataset_version ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted-2)]">ml_dataset_version</dt>
              <dd>{audit.ml_dataset_version ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted-2)]">policy_config_version</dt>
              <dd>{audit.policy_config_version ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted-2)]">TOP_N</dt>
              <dd>{audit.TOP_N ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted-2)]">joint_enabled</dt>
              <dd>{String(audit.joint_enabled ?? false)}</dd>
            </div>
            <div>
              <dt className="text-[var(--muted-2)]">evidence_origin</dt>
              <dd>{audit.evidence_origin ?? "—"}</dd>
            </div>
          </dl>
          <details className="text-xs">
            <summary className="cursor-pointer text-[var(--muted)] mb-2">Full audit JSON</summary>
            <pre className="overflow-auto rounded border border-[var(--line)] bg-[var(--panel-2)] p-3 text-[var(--text-soft)] max-h-96">
              {JSON.stringify(audit, null, 2)}
            </pre>
          </details>
        </div>
      ) : null}
    </section>
  );
}
