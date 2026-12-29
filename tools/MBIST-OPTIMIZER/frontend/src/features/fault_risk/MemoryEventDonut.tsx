import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { CHART, CHART_SERIES, tooltipStyle } from "../dashboard/chartTheme";

function dim(color: string): string {
  const channels = [1, 3, 5].map((offset) => Math.round(parseInt(color.slice(offset, offset + 2), 16) * 0.62));
  return `#${channels.map((value) => value.toString(16).padStart(2, "0")).join("")}`;
}

const SEGMENT_COLORS = [...CHART_SERIES, ...CHART_SERIES.slice(0, 4).map(dim)];

export function MemoryEventDonut({
  memories,
  total,
  selectedMemoryId,
  paletteIds,
  onSelect,
  onClear,
}: {
  memories: { memory_id: string; injected_event_count: number }[];
  total: number;
  selectedMemoryId: string | null;
  paletteIds: string[];
  onSelect: (memoryId: string) => void;
  onClear: () => void;
}) {
  const colorFor = new Map(paletteIds.map((memoryId, index) => [memoryId, SEGMENT_COLORS[index % SEGMENT_COLORS.length]]));
  const rows = memories.map((memory) => ({
    name: memory.memory_id,
    value: memory.injected_event_count,
    fill: colorFor.get(memory.memory_id) ?? CHART.primary,
  }));

  return (
    <section className="card" data-testid="memory-event-donut">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-100">Synthetic Injected Events by Memory</h2>
        {selectedMemoryId ? (
          <button
            type="button"
            onClick={onClear}
            className="rounded border border-line px-2 py-0.5 text-[11px] text-slate-300 hover:text-slate-100 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-accent"
          >
            Clear selection
          </button>
        ) : null}
      </div>
      {total === 0 ? (
        <p className="mt-3 text-xs text-slate-400">No injected events match the current filters.</p>
      ) : (
        <div className="mt-2 flex flex-col items-center gap-3 lg:flex-row lg:items-center">
          <div className="relative h-44 w-44 shrink-0">
            <div className="h-full w-full" aria-hidden="true">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart key={rows.map((row) => `${row.name}:${row.value}`).join("|")} accessibilityLayer={false}>
                  <Pie
                    data={rows}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={52}
                    outerRadius={74}
                    paddingAngle={1}
                    stroke={CHART.panel}
                    rootTabIndex={-1}
                    isAnimationActive={false}
                    onClick={(entry) => {
                      const memoryId = typeof entry?.name === "string" ? entry.name : null;
                      if (memoryId) onSelect(memoryId);
                    }}
                  >
                    {rows.map((row) => (
                      <Cell key={row.name} fill={row.fill} className="cursor-pointer" stroke={selectedMemoryId === row.name ? CHART.text : CHART.panel} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={tooltipStyle}
                    formatter={(value, name) => {
                      const count = Number(value);
                      const share = total > 0 ? (count / total) * 100 : 0;
                      return [`${count.toLocaleString("en-US")} (${share.toFixed(1)}%)`, String(name)];
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
              <span className="font-mono text-xl text-slate-100">{total.toLocaleString("en-US")}</span>
              <span className="text-[10px] uppercase tracking-wide text-slate-500">events</span>
            </div>
          </div>
          <ul className="grid max-h-44 w-full min-w-0 flex-1 grid-cols-2 items-start gap-x-3 gap-y-0.5 overflow-y-auto" aria-label="Synthetic injected events by memory">
            {rows.map((row) => {
              const share = total > 0 ? (row.value / total) * 100 : 0;
              const selected = selectedMemoryId === row.name;
              const count = row.value.toLocaleString("en-US");
              return (
                <li key={row.name} className="min-w-0">
                  <button
                    type="button"
                    aria-pressed={selected}
                    onClick={() => onSelect(row.name)}
                    className={`inline-flex max-w-full min-w-0 items-center gap-1.5 rounded-sm px-1 py-0.5 text-left text-xs focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-accent ${selected ? "bg-highlight text-slate-100" : "text-slate-300 hover:bg-highlight/70"}`}
                  >
                    <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ backgroundColor: row.fill }} aria-hidden="true" />
                    <span className="truncate">{row.name}</span>
                    <span className="shrink-0 font-mono text-slate-100">({count})</span>
                    <span className="sr-only">{` (${share.toFixed(1)}%)`}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </section>
  );
}
