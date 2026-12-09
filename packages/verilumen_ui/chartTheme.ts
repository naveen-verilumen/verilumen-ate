/**
 * Canonical Verilumen Chart Theme (Recharts & Plotly)
 * Keeps every graph visually aligned with tools/ate_frontend (#05080e Deep Silicon Dark).
 */

export const VL_COLORS = {
  bg: "#05080e",
  panel: "#0c121b",
  panelDeep: "#08101a",
  panelElevated: "#101826",
  line: "#1a2433",
  lineBright: "#2c3a50",
  text: "#eef3f8",
  textBright: "#f2f7fc",
  textSoft: "#9eb6d0",
  muted: "#8b9bb0",
  muted2: "#5a6a82",
  cyan: "#6bc1f2",
  green: "#6ee7a8",
  amber: "#f2b155",
  red: "#f0667a",
  violet: "#c4b5fd",
  navy: "#3b6ea8",
} as const;

export const VL_CHART_SERIES = [
  VL_COLORS.cyan,
  VL_COLORS.green,
  VL_COLORS.amber,
  VL_COLORS.red,
  VL_COLORS.violet,
  VL_COLORS.navy,
] as const;

export const VL_RECHARTS_TOOLTIP = {
  contentStyle: {
    backgroundColor: VL_COLORS.panel,
    border: `1px solid ${VL_COLORS.lineBright}`,
    borderRadius: "8px",
    color: VL_COLORS.text,
    fontFamily: '"JetBrains Mono", ui-monospace, monospace',
    fontSize: "12px",
    boxShadow: "0 16px 40px rgba(0, 0, 0, 0.55)",
  },
  labelStyle: {
    color: VL_COLORS.textSoft,
    fontWeight: 600,
    marginBottom: "4px",
  },
  itemStyle: {
    color: VL_COLORS.textBright,
  },
} as const;

export const VL_RECHARTS_AXIS = {
  stroke: VL_COLORS.lineBright,
  tick: {
    fill: VL_COLORS.muted,
    fontFamily: '"JetBrains Mono", ui-monospace, monospace',
    fontSize: 11,
  },
} as const;

export const VL_PLOTLY_LAYOUT = {
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(8,16,26,0.7)",
  font: {
    family: '"IBM Plex Sans", "Segoe UI", sans-serif',
    color: VL_COLORS.text,
    size: 12,
  },
  colorway: [...VL_CHART_SERIES],
  xaxis: {
    gridcolor: VL_COLORS.line,
    zerolinecolor: VL_COLORS.lineBright,
    linecolor: VL_COLORS.lineBright,
    tickfont: {
      family: '"JetBrains Mono", ui-monospace, monospace',
      color: VL_COLORS.muted,
      size: 11,
    },
  },
  yaxis: {
    gridcolor: VL_COLORS.line,
    zerolinecolor: VL_COLORS.lineBright,
    linecolor: VL_COLORS.lineBright,
    tickfont: {
      family: '"JetBrains Mono", ui-monospace, monospace',
      color: VL_COLORS.muted,
      size: 11,
    },
  },
  hoverlabel: {
    bgcolor: VL_COLORS.panel,
    bordercolor: VL_COLORS.lineBright,
    font: {
      family: '"JetBrains Mono", ui-monospace, monospace',
      color: VL_COLORS.text,
      size: 12,
    },
  },
} as const;
