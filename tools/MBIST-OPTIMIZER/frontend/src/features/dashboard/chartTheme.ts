import { VL_CHART_SERIES, VL_COLORS, VL_RECHARTS_AXIS, VL_RECHARTS_TOOLTIP } from "@verilumen/ui/chartTheme";

export const CHART = {
  primary: VL_COLORS.cyan,
  adaptive: VL_COLORS.navy,
  pass: VL_COLORS.green,
  fail: VL_COLORS.red,
  warning: VL_COLORS.amber,
  current: VL_COLORS.violet,
  axis: VL_RECHARTS_AXIS.stroke,
  label: VL_COLORS.muted,
  grid: VL_COLORS.line,
  text: VL_COLORS.text,
  panel: VL_COLORS.panel,
  muted: VL_COLORS.muted2,
};

export const CHART_SERIES: readonly string[] = [
  ...VL_CHART_SERIES,
  VL_COLORS.textSoft,
  VL_COLORS.muted,
];

export const tooltipStyle = { ...VL_RECHARTS_TOOLTIP.contentStyle };

export const tooltipTheme = {
  contentStyle: tooltipStyle,
  labelStyle: { ...VL_RECHARTS_TOOLTIP.labelStyle },
  itemStyle: { ...VL_RECHARTS_TOOLTIP.itemStyle },
};

export const tick = { ...VL_RECHARTS_AXIS.tick };
