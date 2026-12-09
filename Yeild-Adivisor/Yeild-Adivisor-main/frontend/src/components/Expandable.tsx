import type { ReactNode } from "react";

interface Props {
  title?: string;
  children: ReactNode;
  defaultOpen?: boolean;
}

export function Expandable({ title = "Details", children, defaultOpen = false }: Props) {
  return (
    <details className="mt-3 rounded-md border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2 text-sm" open={defaultOpen}>
      <summary className="cursor-pointer select-none text-[var(--text-soft)] hover:text-[var(--text-bright)]">{title}</summary>
      <div className="mt-2 text-[var(--text)]">{children}</div>
    </details>
  );
}
