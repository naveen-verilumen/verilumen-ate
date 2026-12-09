import { useState, type ReactNode } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";

interface AdvancedEvidenceProps {
  children: ReactNode;
}

/** Collapsible container for engineering investigation panels. Closed content is unmounted. */
export function AdvancedEvidence({ children }: AdvancedEvidenceProps) {
  const [open, setOpen] = useState(false);

  return (
    <section
      className="vl-surface rounded-lg"
      data-testid="advanced-evidence"
    >
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between p-4 text-left hover:bg-white/[0.03] transition-colors"
      >
        <div>
          <h2 className="vl-section-title">Advanced Evidence</h2>
          <p className="mt-0.5 text-xs text-[var(--muted)]">
            Simulation evidence, safety gate, model and audit provenance.
          </p>
        </div>
        <span className="inline-flex items-center gap-1 text-[var(--muted)] text-xs font-mono shrink-0 ml-4">
          {open ? "Hide" : "Show"}
          {open ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </span>
      </button>
      {open ? (
        <div
          className="border-t border-[var(--line)] p-4 space-y-6"
          data-testid="advanced-evidence-body"
        >
          {children}
        </div>
      ) : null}
    </section>
  );
}
