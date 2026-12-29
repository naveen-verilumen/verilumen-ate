import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  FileSpreadsheet,
  Gauge,
  Play,
  RefreshCw,
  ShieldCheck,
  Sliders,
  Upload,
  Zap,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  VL_COLORS,
  VL_RECHARTS_AXIS,
  VL_RECHARTS_TOOLTIP,
} from "@verilumen/ui/chartTheme";
import type {
  BatchAnalyzeResult,
  MetricsPayload,
  TestType,
  ThresholdAnalyzeResult,
  TtoSummary,
  WaveformAnalyzeResult,
} from "./types";

const METRICS_POLL_INTERVAL_MS = 5000;

const WAVEFORM_SAMPLE_TIMES_MS: Record<"PIN" | "LDO", number[]> = {
  PIN: [
    0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7,
    0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.6, 1.8, 2.0,
  ],
  LDO: [
    0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 3.5,
    4.0, 4.5, 5.0, 5.5, 6.0, 6.5, 7.0, 8.0, 9.0, 10.0,
  ],
};

const WAVEFORM_PRESETS: Record<
  string,
  {
    label: string;
    test_type: TestType;
    points: number[];
    load_ma: number;
    contact_res_ohm: number;
    r_norm: number;
  }
> = {
  voh_fast: {
    label: "VOH Normal Settle (Fast)",
    test_type: "VOH",
    points: [1.3154, 1.817, 2.1032, 2.2681, 2.3606, 2.414, 2.4611, 2.4774, 2.4828, 2.4839, 2.4834],
    load_ma: 8.0,
    contact_res_ohm: 0.42,
    r_norm: 0.35,
  },
  vol_fast: {
    label: "VOL Normal Settle (Fast)",
    test_type: "VOL",
    points: [0.34, 0.285, 0.248, 0.226, 0.214, 0.207, 0.203, 0.201, 0.2, 0.1995],
    load_ma: 8.0,
    contact_res_ohm: 0.45,
    r_norm: 0.4,
  },
  ldo_fast: {
    label: "LDO Normal Settle (Fast)",
    test_type: "LDO",
    points: [1.72, 1.758, 1.779, 1.791, 1.797, 1.8, 1.802, 1.803, 1.8035, 1.8038, 1.804, 1.8041],
    load_ma: 100.0,
    contact_res_ohm: 0.4,
    r_norm: 0.3,
  },
};

const SHORT_COVERAGE_COPY: Record<
  string,
  { whatItCatches: string; statusLabel: string; timeImpact: string }
> = {
  D7: {
    whatItCatches: "Noisy input switching (rising/falling gap too small).",
    statusLabel: "Deferred",
    timeImpact: "Adds extra pin checks. Excluded until real-silicon data confirms need.",
  },
  D8: {
    whatItCatches: "Floating pins from bad internal pull resistors.",
    statusLabel: "Included in WS1",
    timeImpact: "3.6 ms raw, 0.0 ms net (hidden inside LDO wait).",
  },
  D9: {
    whatItCatches: "Weak output levels in extra drive-strength modes.",
    statusLabel: "Deferred",
    timeImpact: "Repeats VOH/VOL per mode. Waiting on FT coverage check.",
  },
  D10: {
    whatItCatches: "LDO drift when input supply voltage changes.",
    statusLabel: "Deferred",
    timeImpact: "Needs extra supply step & settle wait. Waiting on FT check.",
  },
  D11: {
    whatItCatches: "LDO failures at high temperature.",
    statusLabel: "Hot Test (WS2)",
    timeImpact: "0.0 ms in WS1 — runs during hot wafer sort instead.",
  },
};

const MIN_WAVEFORM_POINTS: Record<TestType, number> = {
  VOL: 10,
  VOH: 11,
  LDO: 12,
};

const UNIQUE_CATCH_SHORT_DESC: Record<string, string> = {
  VOL: "Low output fails > 0.400 V",
  VOH: "High output fails < 2.400 V",
  LDO: "Rail droops at 100 mA load",
  Thresholds: "Input switching out of spec",
};

interface ProofTableRow {
  test: string;
  exampleChip: string;
  pinLoad: string;
  measured: string;
  limit: string;
  margin: string;
  marginBad: boolean;
  sampleText: string;
}

function buildProofRow(item: {
  test: string;
  example_ecid?: string | null;
  example_detail?: string | null;
  dataset_unique_catches?: number | null;
  dataset_total_fails?: number | null;
}): ProofTableRow {
  const detail = item.example_detail ?? "";
  const ecidMatch = detail.match(/(SYN\d+-W\d+-X\d+Y\d+)/);
  const exampleChip = item.example_ecid ?? (ecidMatch ? ecidMatch[1] : "—");
  const pinLoadMatch = detail.match(/\(([^)]+)\)/);
  const measuredMatch = detail.match(/measured\s+(-?\d+\.\d+)\s*V/i);

  let pinLoad = pinLoadMatch ? pinLoadMatch[1] : "—";
  let measured = measuredMatch ? `${Number(measuredMatch[1]).toFixed(4)} V` : "—";
  let limit = "—";
  let margin = "—";
  let marginBad = false;

  const measNum = measuredMatch ? Number(measuredMatch[1]) : null;
  if (item.test === "VOL") {
    limit = "≤ 0.4000 V";
    if (measNum !== null) {
      const diffMv = (measNum - 0.4) * 1000;
      margin = `${diffMv >= 0 ? "+" : "−"}${Math.abs(diffMv).toFixed(1)} mV`;
      marginBad = diffMv > 0;
    }
  } else if (item.test === "VOH") {
    limit = "≥ 2.4000 V";
    if (measNum !== null) {
      const diffMv = (measNum - 2.4) * 1000;
      margin = `${diffMv >= 0 ? "+" : "−"}${Math.abs(diffMv).toFixed(1)} mV`;
      marginBad = diffMv < 0;
    }
  } else if (item.test === "LDO") {
    limit = "1.7640–1.8360 V";
    if (measNum !== null) {
      const diffMv = measNum < 1.764 ? (measNum - 1.764) * 1000 : (measNum - 1.836) * 1000;
      margin = `${diffMv >= 0 ? "+" : "−"}${Math.abs(diffMv).toFixed(1)} mV`;
      marginBad = measNum < 1.764 || measNum > 1.836;
    }
  } else if (item.test === "Thresholds") {
    pinLoad = "VIL / VIH";
    measured = "Dual-pt fail";
    limit = "0.99 / 2.31 V";
    margin = "—";
  }

  const sampleText =
    isFiniteNum(item.dataset_unique_catches) && isFiniteNum(item.dataset_total_fails)
      ? `${item.dataset_unique_catches}/${item.dataset_total_fails} unique`
      : "—";

  return { test: item.test, exampleChip, pinLoad, measured, limit, margin, marginBad, sampleText };
}

function isFiniteNum(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

function fmtNum(v: unknown, digits: number, suffix = ""): string {
  if (!isFiniteNum(v)) return "Unavailable";
  return `${v.toFixed(digits)}${suffix}`;
}

function csvCell(val: string | number | null | undefined): string {
  if (val === null || val === undefined) return "";
  const s = String(val);
  if (/[",\r\n]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function extractApiError(body: unknown, fallback: string): string {
  if (body && typeof body === "object") {
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string; loc?: (string | number)[] };
      if (first?.msg) {
        return first.loc ? `${first.loc.slice(1).join(".")}: ${first.msg}` : first.msg;
      }
    }
    if (detail && typeof detail === "object") {
      const errs = (detail as { errors?: unknown }).errors;
      if (Array.isArray(errs) && errs.length > 0) return String(errs[0]);
    }
  }
  return fallback;
}

export default function App() {
  // Live metrics strictly from GET /api/metrics (polled every 5s)
  const [metricsState, setMetricsState] = useState<"loading" | "ready" | "error">("loading");
  const [metrics, setMetrics] = useState<MetricsPayload | null>(null);
  const [tto, setTto] = useState<TtoSummary | null>(null);
  const [healthOnline, setHealthOnline] = useState<boolean | null>(null);
  const [modelSource, setModelSource] = useState<"live" | "demo" | null>(null);

  const [mainTab, setMainTab] = useState<"overview" | "workbench" | "coverage">("overview");
  const [activeTab, setActiveTab] = useState<"waveform" | "threshold" | "batch">("waveform");
  const [showProofTable, setShowProofTable] = useState<boolean>(false);
  const [zoomToBand, setZoomToBand] = useState<boolean>(false);

  // Settle & accuracy state
  const [waveformPreset, setWaveformPreset] = useState<string>("voh_fast");
  const [testType, setTestType] = useState<TestType>("VOH");
  const [waveformText, setWaveformText] = useState<string>(
    WAVEFORM_PRESETS.voh_fast.points.join(", ")
  );
  const [measuredSettledText, setMeasuredSettledText] = useState<string>("");
  const [loadMa, setLoadMa] = useState<number>(WAVEFORM_PRESETS.voh_fast.load_ma);
  const [contactRes, setContactRes] = useState<number>(
    WAVEFORM_PRESETS.voh_fast.contact_res_ohm
  );
  const [rNorm, setRNorm] = useState<number>(WAVEFORM_PRESETS.voh_fast.r_norm);
  const [waveformResult, setWaveformResult] = useState<WaveformAnalyzeResult | null>(null);
  const [waveformError, setWaveformError] = useState<string | null>(null);
  const [waveformLoading, setWaveformLoading] = useState(false);

  // Threshold pass/fail state (0.99 V VIL / 2.31 V VIH)
  const [thPin, setThPin] = useState<string>("DOUT0");
  const [thVtFall, setThVtFall] = useState<number>(1.12);
  const [thVtRise, setThVtRise] = useState<number>(1.52);
  const [thResult, setThResult] = useState<ThresholdAnalyzeResult | null>(null);
  const [thError, setThError] = useState<string | null>(null);
  const [thLoading, setThLoading] = useState(false);

  // Batch upload state
  const [batchFile, setBatchFile] = useState<File | null>(null);
  const [batchLoading, setBatchLoading] = useState(false);
  const [batchErrors, setBatchErrors] = useState<string[]>([]);
  const [batchResult, setBatchResult] = useState<BatchAnalyzeResult | null>(null);

  // Poll /api/metrics on load and every 5 seconds
  const fetchMetrics = useCallback(async (isInitial = false) => {
    try {
      const res = await fetch("/api/metrics", { cache: "no-store" });
      if (!res.ok) throw new Error(`metrics HTTP ${res.status}`);
      const data: MetricsPayload = await res.json();
      setMetrics(data);
      setMetricsState("ready");
    } catch {
      if (isInitial || true) {
        setMetrics(null);
        setMetricsState("error");
      }
    }
  }, []);

  useEffect(() => {
    fetchMetrics(true);
    const id = window.setInterval(() => {
      void fetchMetrics(false);
    }, METRICS_POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, [fetchMetrics]);

  // Health & TTO summary on mount
  useEffect(() => {
    let cancelled = false;
    fetch("/health", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("health"))))
      .then((data: { status?: string; model_source?: "live" | "demo" }) => {
        if (!cancelled) {
          setHealthOnline(true);
          if (data.model_source) setModelSource(data.model_source);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setHealthOnline(false);
          setModelSource(null);
        }
      });

    fetch("/api/tto/optimization", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("tto"))))
      .then((data: TtoSummary) => {
        if (!cancelled && data && typeof data.optimized_ms === "number") {
          setTto(data);
          setModelSource(data.source);
        }
      })
      .catch(() => {
        if (!cancelled) setTto(null);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const parsedWaveform = useMemo(() => {
    return waveformText
      .split(",")
      .map((s) => Number.parseFloat(s.trim()))
      .filter((n) => Number.isFinite(n));
  }, [waveformText]);

  const parsedMeasuredSettled = useMemo(() => {
    const t = measuredSettledText.trim();
    if (!t) return null;
    const v = Number.parseFloat(t);
    return Number.isFinite(v) ? v : null;
  }, [measuredSettledText]);

  // API callers (no silent fake fallbacks — errors surface directly)
  const executeWaveformAnalysis = useCallback(
    async (opts: {
      test_type: TestType;
      points: number[];
      load_ma: number;
      contact_res_ohm: number;
      r_norm: number;
      measured_settled_v: number | null;
    }) => {
      const minPts = MIN_WAVEFORM_POINTS[opts.test_type];
      if (opts.points.length < minPts) {
        setWaveformError(`${opts.test_type} needs at least ${minPts} waveform readings (got ${opts.points.length}).`);
        return;
      }
      setWaveformLoading(true);
      setWaveformError(null);
      try {
        const res = await fetch("/api/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            mode: "waveform",
            waveform: {
              test_type: opts.test_type,
              waveform_points_v: opts.points,
              load_setpoint_ma: opts.load_ma,
              contact_res_ohm: opts.contact_res_ohm,
              r_norm: opts.r_norm,
              measured_settled_v: opts.measured_settled_v,
            },
          }),
        });
        const body = await res.json().catch(() => null);
        if (!res.ok) {
          setWaveformResult(null);
          setWaveformError(extractApiError(body, `Request failed (HTTP ${res.status})`));
          return;
        }
        setWaveformResult(body as WaveformAnalyzeResult);
      } catch (err) {
        setWaveformResult(null);
        setWaveformError(err instanceof Error ? err.message : "Unable to reach agent backend.");
      } finally {
        setWaveformLoading(false);
      }
    },
    []
  );

  const executeThresholdAnalysis = useCallback(
    async (opts: { pin_id: string; vt_fall_v: number; vt_rise_v: number }) => {
      setThLoading(true);
      setThError(null);
      try {
        const res = await fetch("/api/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            mode: "threshold",
            threshold: {
              pin_id: opts.pin_id,
              vt_fall_v: opts.vt_fall_v,
              vt_rise_v: opts.vt_rise_v,
            },
          }),
        });
        const body = await res.json().catch(() => null);
        if (!res.ok) {
          setThResult(null);
          setThError(extractApiError(body, `Request failed (HTTP ${res.status})`));
          return;
        }
        setThResult(body as ThresholdAnalyzeResult);
      } catch (err) {
        setThResult(null);
        setThError(err instanceof Error ? err.message : "Unable to reach agent backend.");
      } finally {
        setThLoading(false);
      }
    },
    []
  );

  // Trigger initial live checks once when entering the workbench tab
  useEffect(() => {
    if (mainTab !== "workbench") return;
    if (activeTab === "waveform" && !waveformResult && !waveformError && !waveformLoading) {
      void executeWaveformAnalysis({
        test_type: testType,
        points: parsedWaveform,
        load_ma: loadMa,
        contact_res_ohm: contactRes,
        r_norm: rNorm,
        measured_settled_v: parsedMeasuredSettled,
      });
    } else if (activeTab === "threshold" && !thResult && !thError && !thLoading) {
      void executeThresholdAnalysis({
        pin_id: thPin,
        vt_fall_v: thVtFall,
        vt_rise_v: thVtRise,
      });
    }
  }, [
    mainTab,
    activeTab,
    waveformResult,
    waveformError,
    waveformLoading,
    thResult,
    thError,
    thLoading,
    testType,
    parsedWaveform,
    loadMa,
    contactRes,
    rNorm,
    parsedMeasuredSettled,
    thPin,
    thVtFall,
    thVtRise,
    executeWaveformAnalysis,
    executeThresholdAnalysis,
  ]);

  function applyWaveformPreset(key: string) {
    const preset = WAVEFORM_PRESETS[key];
    if (!preset) return;
    setWaveformPreset(key);
    setTestType(preset.test_type);
    setWaveformText(preset.points.join(", "));
    setLoadMa(preset.load_ma);
    setContactRes(preset.contact_res_ohm);
    setRNorm(preset.r_norm);
    setMeasuredSettledText("");
    setWaveformError(null);
    void executeWaveformAnalysis({
      test_type: preset.test_type,
      points: preset.points,
      load_ma: preset.load_ma,
      contact_res_ohm: preset.contact_res_ohm,
      r_norm: preset.r_norm,
      measured_settled_v: null,
    });
  }

  async function runBatchAnalysis() {
    if (!batchFile) return;
    setBatchLoading(true);
    setBatchErrors([]);
    try {
      const formData = new FormData();
      formData.append("file", batchFile);
      const res = await fetch("/api/batch/analyze", {
        method: "POST",
        body: formData,
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => null);
        const errs = errBody?.detail?.errors;
        if (Array.isArray(errs) && errs.length > 0) {
          setBatchErrors(errs);
        } else {
          setBatchErrors([extractApiError(errBody, `Upload failed (HTTP ${res.status})`)]);
        }
        setBatchResult(null);
        return;
      }
      const data: BatchAnalyzeResult = await res.json();
      setBatchResult(data);
    } catch (err) {
      setBatchErrors([err instanceof Error ? err.message : "Batch upload failed"]);
      setBatchResult(null);
    } finally {
      setBatchLoading(false);
    }
  }

  function downloadCsvBlob(filename: string, content: string) {
    const blob = new Blob([content], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  async function handleDownloadTemplate() {
    try {
      const res = await fetch("/api/batch/template");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const text = await res.text();
      downloadCsvBlob("b04_batch_template.csv", text);
    } catch (err) {
      setBatchErrors([
        err instanceof Error ? `Could not download template: ${err.message}` : "Template download failed.",
      ]);
    }
  }

  function handleDownloadResults() {
    if (!batchResult) return;
    const header = [
      "row_num",
      "die",
      "wafer",
      "test",
      "pin",
      "measured_eval_v",
      "cutoff_reading_v",
      "vt_fall_v",
      "vt_rise_v",
      "slow_settle_prob",
      "ground_bounce_flag",
      "predicted_gb_shift_mv",
      "predicted_settled_v_info_only",
      "result",
    ].join(",");
    const lines = batchResult.rows.map((r) =>
      [
        csvCell(r.row_num),
        csvCell(r.die),
        csvCell(r.wafer),
        csvCell(r.test),
        csvCell(r.pin),
        csvCell(isFiniteNum(r.measured_eval_v) ? r.measured_eval_v.toFixed(6) : ""),
        csvCell(
          r.test !== "THRESHOLD" && isFiniteNum(r.measured_v) ? r.measured_v.toFixed(6) : ""
        ),
        csvCell(isFiniteNum(r.vt_fall_v) ? r.vt_fall_v.toFixed(4) : ""),
        csvCell(isFiniteNum(r.vt_rise_v) ? r.vt_rise_v.toFixed(4) : ""),
        csvCell(r.slow_settle_prob.toFixed(4)),
        csvCell(r.ground_bounce_flag),
        csvCell(isFiniteNum(r.predicted_gb_shift_mv) ? r.predicted_gb_shift_mv.toFixed(4) : ""),
        csvCell(isFiniteNum(r.predicted_settled_v) ? r.predicted_settled_v.toFixed(6) : ""),
        csvCell(r.result),
      ].join(",")
    );
    downloadCsvBlob("b04_batch_results.csv", [header, ...lines].join("\n") + "\n");
  }

  // Derived KPI metrics computed strictly from fetched /api/metrics (no hardcoded numbers)
  const kpiDerived = useMemo(() => {
    const t = metrics?.tto_summary;
    if (!t || !isFiniteNum(t.baseline_ms) || !isFiniteNum(t.optimized_ms) || t.baseline_ms <= 0) {
      return null;
    }
    const savedMs = t.baseline_ms - t.optimized_ms;
    const reductionPct = (savedMs / t.baseline_ms) * 100;
    return { savedMs, reductionPct };
  }, [metrics]);

  // Helper for KPI card placeholders ("..." while loading, "Unavailable" on error)
  const kpiText = (value: string | null): string => {
    if (metricsState === "loading") return "...";
    if (metricsState === "error" || value === null) return "Unavailable";
    return value;
  };

  // Tab 1 chart + clean 3-phase table strictly from fetched metrics
  const phaseChartData = useMemo(() => {
    const p = metrics?.tto_summary?.phase_progression_ms;
    if (!p) return [];
    return [
      { phase: `Baseline (${p.phase0_baseline.toFixed(0)} ms)`, ms: p.phase0_baseline, fill: VL_COLORS.muted2 },
      { phase: `Phase 1 (${p.phase1_settle_samples.toFixed(0)} ms)`, ms: p.phase1_settle_samples, fill: VL_COLORS.navy },
      { phase: `Phase 2 (${p.phase2_endpoint_loads.toFixed(0)} ms)`, ms: p.phase2_endpoint_loads, fill: VL_COLORS.amber },
      { phase: `Phase 3 (${p.phase3_concurrent.toFixed(0)} ms)`, ms: p.phase3_concurrent, fill: VL_COLORS.cyan },
    ];
  }, [metrics]);

  const phaseTableRows = useMemo(() => {
    const p = metrics?.tto_summary?.phase_progression_ms;
    if (!p) return [];
    return [
      {
        stage: "Baseline",
        change: "Worst-case waits, 16 samples, 3 load points, 10 mV sweep, sequential VOH/VOL.",
        time: `${p.phase0_baseline.toFixed(1)} ms`,
        saved: "—",
      },
      {
        stage: "Phase 1",
        change: "Measured settle waits, 4 samples, slow-settle check, 2-point threshold test.",
        time: `${p.phase1_settle_samples.toFixed(1)} ms`,
        saved: `-${(p.phase0_baseline - p.phase1_settle_samples).toFixed(1)} ms`,
      },
      {
        stage: "Phase 2",
        change: "Drop middle loads (4 mA & LDO 50 mA); test end-point loads only.",
        time: `${p.phase2_endpoint_loads.toFixed(1)} ms`,
        saved: `-${(p.phase1_settle_samples - p.phase2_endpoint_loads).toFixed(1)} ms`,
      },
      {
        stage: "Phase 3",
        change: "Run VOH & VOL together (<2 mV bounce) and overlap D8 inside LDO wait.",
        time: `${p.phase3_concurrent.toFixed(1)} ms`,
        saved: `-${(p.phase2_endpoint_loads - p.phase3_concurrent).toFixed(1)} ms`,
      },
    ];
  }, [metrics]);

  // Tab 2 settle comparison table (from live /api/metrics settle_verification, fallback to /api/tto/optimization)
  const settleTableRows = useMemo(() => {
    const sv = metrics?.settle_verification;
    if (sv && sv.length > 0) {
      return [
        ...sv.map((r) => ({
          parameter: `${r.test_type} Settle Wait`,
          baseline: `${r.baseline_ms.toFixed(1)} ms`,
          optimized: `${r.optimized_ms.toFixed(1)} ms`,
          note: `${r.earlier_gt_4mv}/${r.non_slow_total} > 4 mV at ${r.earlier_ms.toFixed(1)} ms; ${r.optimized_gt_4mv}/${r.non_slow_total} at ${r.optimized_ms.toFixed(1)} ms`,
        })),
        {
          parameter: "Sample Averaging",
          baseline: "16 samples",
          optimized: "4 samples",
          note: "0.25 mV noise (160× below 40 mV margin)",
        },
      ];
    }
    return tto?.settle_comparison ?? [];
  }, [metrics, tto]);

  // Waveform chart data
  const sampleTimesMs = useMemo(
    () => (testType === "LDO" ? WAVEFORM_SAMPLE_TIMES_MS.LDO : WAVEFORM_SAMPLE_TIMES_MS.PIN),
    [testType]
  );
  const hasExactIntervals = parsedWaveform.length <= sampleTimesMs.length;

  const waveformChartData = useMemo(
    () =>
      parsedWaveform.map((v, idx) => ({
        sample: hasExactIntervals ? `${sampleTimesMs[idx]}` : `W${String(idx + 1).padStart(2, "0")}`,
        timeMs: hasExactIntervals ? sampleTimesMs[idx] : idx + 1,
        voltage: v,
      })),
    [parsedWaveform, hasExactIntervals, sampleTimesMs]
  );

  const finalChartValue = useMemo(() => {
    if (parsedMeasuredSettled !== null) {
      return { value: parsedMeasuredSettled, isMeasured: true };
    }
    const lastPt = parsedWaveform[parsedWaveform.length - 1];
    if (
      waveformResult &&
      waveformResult.test_type === testType &&
      parsedWaveform.length >= 3 &&
      Math.abs(waveformResult.w_last_v - lastPt) < 1e-6
    ) {
      return { value: waveformResult.predicted_settled_v, isMeasured: false };
    }
    return { value: isFiniteNum(lastPt) ? lastPt : 0, isMeasured: true };
  }, [parsedMeasuredSettled, waveformResult, testType, parsedWaveform]);

  const accuracyBudgetV = (metrics?.tto_summary?.accuracy_budget_mv ?? 4.0) / 1000.0;

  const yDomain = useMemo<[number, number]>(() => {
    const target = finalChartValue.value;
    if (zoomToBand && Number.isFinite(target)) {
      const bandPad = Math.max(accuracyBudgetV * 2.5, 0.01);
      return [Number((target - bandPad).toFixed(4)), Number((target + bandPad).toFixed(4))];
    }
    const vals = waveformChartData.map((d) => d.voltage);
    if (Number.isFinite(target)) {
      vals.push(target - accuracyBudgetV, target + accuracyBudgetV);
    }
    if (vals.length === 0) return [0, 3];
    const minVal = Math.min(...vals);
    const maxVal = Math.max(...vals);
    const pad = Math.max((maxVal - minVal) * 0.14, 0.008);
    return [Number((minVal - pad).toFixed(4)), Number((maxVal + pad).toFixed(4))];
  }, [waveformChartData, finalChartValue.value, zoomToBand, accuracyBudgetV]);

  const settleBandEntry = useMemo(() => {
    const target = finalChartValue.value;
    for (let i = 0; i < waveformChartData.length; i++) {
      if (Math.abs(waveformChartData[i].voltage - target) <= accuracyBudgetV) {
        return waveformChartData[i];
      }
    }
    return null;
  }, [waveformChartData, finalChartValue.value, accuracyBudgetV]);

  // Tab 3 coverage & unique catch rows from /api/tto/optimization + live /api/metrics
  const coverageRows = useMemo(() => {
    return metrics?.coverage_d7_d11 ?? tto?.coverage_gaps ?? [];
  }, [metrics, tto]);

  const midpointProofRows = useMemo(() => {
    return metrics?.midpoint_proof ?? tto?.midpoint_proof ?? [];
  }, [metrics, tto]);

  const uniqueCatchCards = useMemo(() => {
    if (tto?.unique_catches && tto.unique_catches.length > 0) return tto.unique_catches;
    return (metrics?.unique_catches_dataset ?? []).map((d) => ({
      test: d.test,
      unique_catches: d.unique_catches,
      total_fails: d.total_fails,
      shared_fails: d.shared_fails,
      dataset_unique_catches: d.unique_catches,
      dataset_total_fails: d.total_fails,
      example_ecid: d.example_ecid,
      example_detail: d.example_detail,
      trimmable: false,
      why_example: "",
      note: `${d.unique_catches} unique of ${d.total_fails} fails`,
    }));
  }, [tto, metrics]);

  const budgetMv = metrics?.tto_summary?.accuracy_budget_mv;
  const gbLimitMv = metrics?.tto_summary?.ground_bounce_limit_mv;

  return (
    <div className="min-h-screen bg-dark-bg text-dark-text p-4 md:p-6">
      <div className="mx-auto max-w-7xl space-y-5">
        {/* Clean Product Header */}
        <header className="flex flex-col gap-2 rounded-lg border border-dark-border bg-dark-card p-4">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex items-center rounded border border-brand-cyan/30 bg-brand-cyan/10 px-2 py-0.5 font-mono text-xs font-semibold text-brand-cyan">
              B04 · dc_parametric
            </span>
            <span className="inline-flex items-center gap-1.5 rounded border border-dark-border bg-dark-bg px-2 py-0.5 font-mono text-xs text-dark-muted">
              <span
                className={`h-2 w-2 rounded-full ${
                  healthOnline === true
                    ? "bg-status-pass"
                    : healthOnline === false
                    ? "bg-status-fail"
                    : "bg-dark-muted"
                }`}
              />
              {healthOnline === null
                ? "CHECKING..."
                : healthOnline === false
                ? "BACKEND OFFLINE"
                : modelSource === "live"
                ? "LIVE MODEL"
                : "DEMO FALLBACK"}
            </span>
          </div>
          <h1 className="font-display text-xl font-semibold tracking-tight text-dark-text">
            DC Parametric (B04) Test Time Optimization Agent
          </h1>
        </header>

        {/* Live KPI Strip — plain, high-level numbers fetched from GET /api/metrics every 5s */}
        <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-dark-border bg-dark-card p-4">
            <div className="flex items-center justify-between text-xs text-dark-muted">
              <span>Test Time per Chip</span>
              <Zap className="h-4 w-4 text-brand-cyan" />
            </div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="font-mono text-2xl font-semibold tabular-nums text-brand-cyan">
                {kpiText(metrics ? fmtNum(metrics.tto_summary.optimized_ms, 1, " ms") : null)}
              </span>
              <span className="font-mono text-xs text-dark-muted line-through">
                {metricsState === "ready" && metrics
                  ? fmtNum(metrics.tto_summary.baseline_ms, 1, " ms")
                  : ""}
              </span>
            </div>
            <div className="mt-1 text-xs text-status-pass">
              {metricsState === "loading"
                ? "..."
                : metricsState === "error" || !metrics || !kpiDerived
                ? "Unavailable"
                : `${kpiDerived.reductionPct.toFixed(1)}% faster`}
            </div>
          </div>

          <div className="rounded-lg border border-dark-border bg-dark-card p-4">
            <div className="flex items-center justify-between text-xs text-dark-muted">
              <span>Prediction Accuracy</span>
              <Gauge className="h-4 w-4 text-status-pass" />
            </div>
            <div className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-status-pass">
              {kpiText(metrics ? fmtNum(metrics.stage2_settle_residual.test_mae_mv, 4, " mV") : null)}
            </div>
            <div className="mt-1 text-xs text-dark-muted">
              {metricsState === "loading"
                ? "..."
                : metricsState === "error" || !metrics
                ? "Unavailable"
                : "Average error (±4 mV accuracy budget)"}
            </div>
          </div>

          <div className="rounded-lg border border-dark-border bg-dark-card p-4">
            <div className="flex items-center justify-between text-xs text-dark-muted">
              <span>Parallel Test Safety</span>
              <ShieldCheck className="h-4 w-4 text-brand-cyan" />
            </div>
            <div className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-dark-text">
              {kpiText(metrics ? fmtNum(metrics.stage3_ground_bounce.shift_test_mean_mv, 4, " mV") : null)}
            </div>
            <div className="mt-1 text-xs text-dark-muted">
              {metricsState === "loading"
                ? "..."
                : metricsState === "error" || !metrics
                ? "Unavailable"
                : `Typical shift (limit ${fmtNum(gbLimitMv, 1, " mV")})`}
            </div>
          </div>

          <div className="rounded-lg border border-dark-border bg-dark-card p-4">
            <div className="flex items-center justify-between text-xs text-dark-muted">
              <span>Bad Chips Missed</span>
              <Activity className="h-4 w-4 text-status-pass" />
            </div>
            <div className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-status-pass">
              {metricsState === "loading"
                ? "..."
                : metricsState === "error" || !metrics
                ? "Unavailable"
                : `${metrics.tto_summary.test_escapes} escapes`}
            </div>
            <div className="mt-1 text-xs text-dark-muted">
              {metricsState === "loading"
                ? "..."
                : metricsState === "error" || !metrics
                ? "Unavailable"
                : `Out of ${metrics.tto_summary.test_dies_count} tested chips`}
            </div>
          </div>
        </section>

        {/* Top-Level Navigation Tabs */}
        <nav className="flex flex-wrap gap-2 rounded-lg border border-dark-border bg-dark-card p-2">
          <button
            type="button"
            onClick={() => setMainTab("overview")}
            className={`rounded-md px-4 py-2 text-xs font-semibold transition ${
              mainTab === "overview"
                ? "bg-brand-cyan text-[#05080e]"
                : "text-dark-muted hover:bg-dark-bg hover:text-dark-text"
            }`}
          >
            1. Agent Overview &amp; Savings
          </button>
          <button
            type="button"
            onClick={() => setMainTab("workbench")}
            className={`rounded-md px-4 py-2 text-xs font-semibold transition ${
              mainTab === "workbench"
                ? "bg-brand-cyan text-[#05080e]"
                : "text-dark-muted hover:bg-dark-bg hover:text-dark-text"
            }`}
          >
            2. B04 Screening &amp; CSV Workbench
          </button>
          <button
            type="button"
            onClick={() => setMainTab("coverage")}
            className={`rounded-md px-4 py-2 text-xs font-semibold transition ${
              mainTab === "coverage"
                ? "bg-brand-cyan text-[#05080e]"
                : "text-dark-muted hover:bg-dark-bg hover:text-dark-text"
            }`}
          >
            3. Coverage &amp; Catch Analysis
          </button>
        </nav>

        {/* TAB 1: Clean, Focused Overview (Chart + Neat 3-Phase Table ONLY) */}
        {mainTab === "overview" && (
          <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-dark-border bg-dark-card p-4">
              <h2 className="font-display text-sm font-semibold text-dark-text">
                B04 Test-Time Reduction Steps (ms)
              </h2>
              <p className="mb-3 text-xs text-dark-muted">
                {metricsState === "ready" && metrics
                  ? `From ${metrics.tto_summary.baseline_ms.toFixed(1)} ms baseline down to ${metrics.tto_summary.optimized_ms.toFixed(1)} ms per die`
                  : metricsState === "loading"
                  ? "Loading live metrics..."
                  : "Metrics unavailable"}
              </p>
              <div className="h-72 w-full">
                {phaseChartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={phaseChartData} layout="vertical" margin={{ left: 12, right: 24 }}>
                      <CartesianGrid stroke={VL_COLORS.line} strokeDasharray="3 3" horizontal={false} />
                      <XAxis
                        type="number"
                        domain={[0, 320]}
                        stroke={VL_RECHARTS_AXIS.stroke}
                        tick={VL_RECHARTS_AXIS.tick}
                        unit=" ms"
                      />
                      <YAxis
                        type="category"
                        dataKey="phase"
                        width={140}
                        stroke={VL_RECHARTS_AXIS.stroke}
                        tick={VL_RECHARTS_AXIS.tick}
                      />
                      <Tooltip {...VL_RECHARTS_TOOLTIP} />
                      <Bar dataKey="ms" radius={[0, 4, 4, 0]}>
                        {phaseChartData.map((entry) => (
                          <Cell key={entry.phase} fill={entry.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center rounded border border-dark-border bg-dark-bg font-mono text-xs text-dark-muted">
                    {metricsState === "loading" ? "..." : "Unavailable"}
                  </div>
                )}
              </div>
            </div>

            <div className="flex flex-col justify-between rounded-lg border border-dark-border bg-dark-card p-4 space-y-3">
              <div>
                <h2 className="font-display text-sm font-semibold text-dark-text">
                  How the Three Phases Reduce Test Time
                </h2>
                <p className="text-xs text-dark-muted">
                  Each phase removes wasted tester time while keeping defect coverage intact.
                </p>
              </div>

              <div className="overflow-x-auto rounded border border-dark-border bg-dark-bg">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-dark-border text-dark-muted">
                    <tr>
                      <th className="px-3 py-2.5 font-medium">Phase</th>
                      <th className="px-3 py-2.5 font-medium">What Changes</th>
                      <th className="px-3 py-2.5 font-medium text-right">Time</th>
                      <th className="px-3 py-2.5 font-medium text-right">Saved</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-dark-border">
                    {phaseTableRows.length > 0 ? (
                      phaseTableRows.map((row) => (
                        <tr key={row.stage}>
                          <td className="px-3 py-3 font-mono font-semibold text-dark-text whitespace-nowrap">
                            {row.stage}
                          </td>
                          <td className="px-3 py-3 text-dark-muted">{row.change}</td>
                          <td className="px-3 py-3 font-mono tabular-nums text-right text-brand-cyan whitespace-nowrap">
                            {row.time}
                          </td>
                          <td className="px-3 py-3 font-mono tabular-nums text-right text-status-pass whitespace-nowrap">
                            {row.saved}
                          </td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={4} className="px-3 py-6 text-center font-mono text-dark-muted">
                          {metricsState === "loading" ? "..." : "Unavailable"}
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              {metrics && kpiDerived && (
                <div className="rounded border border-dark-border bg-dark-bg px-3 py-2 font-mono text-xs text-dark-muted">
                  Total saved:{" "}
                  <span className="text-status-pass font-semibold">
                    {kpiDerived.savedMs.toFixed(1)} ms/die ({kpiDerived.reductionPct.toFixed(1)}%)
                  </span>
                  {isFiniteNum(metrics.tto_summary.tester_hours_saved_per_year) &&
                    ` · ~${metrics.tto_summary.tester_hours_saved_per_year} tester hrs/yr (${(
                      (metrics.tto_summary.annual_volume_units ?? 48000000) / 1000000
                    ).toFixed(0)}M units, ${metrics.tto_summary.sites ?? 8} sites)`}
                </div>
              )}
            </div>
          </section>
        )}

        {/* TAB 2: Workbench (Top Row = Waveform Graph + Settle Reduction Table) */}
        {mainTab === "workbench" && (
          <section className="rounded-lg border border-dark-border bg-dark-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-dark-border pb-3">
              <div className="flex items-center gap-2">
                <Sliders className="h-4 w-4 text-brand-cyan" />
                <h2 className="font-display text-sm font-semibold text-dark-text">
                  B04 Verification &amp; Screening Workbench
                </h2>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setActiveTab("waveform")}
                  className={`rounded px-3 py-1.5 text-xs font-medium transition ${
                    activeTab === "waveform"
                      ? "bg-brand-cyan/20 text-brand-cyan border border-brand-cyan/40"
                      : "bg-dark-bg text-dark-muted border border-dark-border hover:text-dark-text"
                  }`}
                >
                  Settle Time &amp; Accuracy Check
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab("threshold")}
                  className={`rounded px-3 py-1.5 text-xs font-medium transition ${
                    activeTab === "threshold"
                      ? "bg-brand-cyan/20 text-brand-cyan border border-brand-cyan/40"
                      : "bg-dark-bg text-dark-muted border border-dark-border hover:text-dark-text"
                  }`}
                >
                  Threshold Pass/Fail (0.99V / 2.31V)
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab("batch")}
                  className={`rounded px-3 py-1.5 text-xs font-medium transition ${
                    activeTab === "batch"
                      ? "bg-brand-cyan/20 text-brand-cyan border border-brand-cyan/40"
                      : "bg-dark-bg text-dark-muted border border-dark-border hover:text-dark-text"
                  }`}
                >
                  Lot / Wafer CSV Screening
                </button>
              </div>
            </div>

            {activeTab === "waveform" ? (
              <div className="mt-4 space-y-4">
                {/* TOP ROW: Early-Settle Waveform Graph (Left) + Settle Wait & Sample Averaging Reduction (Right) */}
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="rounded-lg border border-dark-border bg-dark-bg p-4">
                    <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <h3 className="text-xs font-semibold text-dark-text">
                          Early-Settle Waveform ({testType})
                        </h3>
                        <p className="text-[11px] text-dark-muted">
                          ±{(accuracyBudgetV * 1000).toFixed(0)} mV accuracy budget:{" "}
                          <span className="font-mono text-status-pass">
                            {(finalChartValue.value - accuracyBudgetV).toFixed(3)}–
                            {(finalChartValue.value + accuracyBudgetV).toFixed(3)} V
                          </span>
                          {" · "}
                          {finalChartValue.isMeasured ? "Measured final" : "Estimated final"}:{" "}
                          <span className="font-mono text-dark-text">
                            {finalChartValue.value.toFixed(4)} V
                          </span>
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => setZoomToBand((z) => !z)}
                        className={`rounded border px-2 py-1 text-[10px] font-medium transition ${
                          zoomToBand
                            ? "border-brand-cyan/50 bg-brand-cyan/15 text-brand-cyan"
                            : "border-dark-border bg-dark-card text-dark-muted hover:text-dark-text"
                        }`}
                      >
                        {zoomToBand ? "Show full curve" : "Zoom to ±4 mV band"}
                      </button>
                    </div>
                    <div className="h-56 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={waveformChartData} margin={{ left: 4, right: 20, top: 12, bottom: 4 }}>
                          <CartesianGrid stroke={VL_COLORS.line} strokeDasharray="3 3" />
                          <XAxis
                            dataKey="sample"
                            stroke={VL_RECHARTS_AXIS.stroke}
                            tick={VL_RECHARTS_AXIS.tick}
                            unit={hasExactIntervals ? " ms" : ""}
                          />
                          <YAxis
                            domain={yDomain}
                            allowDataOverflow
                            tickFormatter={(v) => Number(v).toFixed(3)}
                            stroke={VL_RECHARTS_AXIS.stroke}
                            tick={VL_RECHARTS_AXIS.tick}
                            unit=" V"
                            width={66}
                          />
                          <Tooltip
                            {...VL_RECHARTS_TOOLTIP}
                            formatter={(val: unknown) => [
                              `${Number(val).toFixed(4)} V`,
                              "Voltage",
                            ]}
                          />
                          <ReferenceArea
                            y1={finalChartValue.value - accuracyBudgetV}
                            y2={finalChartValue.value + accuracyBudgetV}
                            ifOverflow="extendDomain"
                            fill={VL_COLORS.green}
                            fillOpacity={0.16}
                          />
                          <ReferenceLine
                            y={finalChartValue.value}
                            ifOverflow="extendDomain"
                            stroke={VL_COLORS.green}
                            strokeWidth={1.5}
                            strokeDasharray="4 4"
                            label={{
                              value: finalChartValue.isMeasured ? "Measured final" : "Estimated final",
                              position: "insideTopRight",
                              fill: VL_COLORS.green,
                              fontSize: 10,
                            }}
                          />
                          <Line
                            type="monotone"
                            dataKey="voltage"
                            stroke={VL_COLORS.cyan}
                            strokeWidth={2}
                            dot={{ r: 2.5, fill: VL_COLORS.cyan }}
                          />
                          {settleBandEntry && (
                            <ReferenceDot
                              x={settleBandEntry.sample}
                              y={settleBandEntry.voltage}
                              r={5.5}
                              fill={VL_COLORS.amber}
                              stroke={VL_COLORS.bg}
                              strokeWidth={2}
                              label={{
                                value: `±${(accuracyBudgetV * 1000).toFixed(0)} mV`,
                                position: "top",
                                fill: VL_COLORS.amber,
                                fontSize: 10,
                              }}
                            />
                          )}
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  <div className="rounded-lg border border-dark-border bg-dark-bg p-4 space-y-2.5">
                    <div>
                      <h3 className="text-xs font-semibold text-dark-text">
                        Settle Wait &amp; Sample Averaging Reduction
                      </h3>
                      <p className="text-[11px] text-dark-muted">
                        Before vs. after wait times backed directly by the measured settle curves.
                      </p>
                    </div>
                    <div className="overflow-x-auto rounded border border-dark-border bg-dark-card">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-dark-border text-dark-muted">
                          <tr>
                            <th className="px-3 py-2 font-medium">Parameter</th>
                            <th className="px-3 py-2 font-medium">Before</th>
                            <th className="px-3 py-2 font-medium">After</th>
                            <th className="px-3 py-2 font-medium">Why It&apos;s Safe</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-dark-border">
                          {settleTableRows.map((row) => (
                            <tr key={row.parameter}>
                              <td className="px-3 py-2.5 font-medium text-dark-text whitespace-nowrap">
                                {row.parameter}
                              </td>
                              <td className="px-3 py-2.5 font-mono text-dark-muted whitespace-nowrap">
                                {row.baseline}
                              </td>
                              <td className="px-3 py-2.5 font-mono text-status-pass whitespace-nowrap">
                                {row.optimized}
                              </td>
                              <td className="px-3 py-2.5 text-[11px] text-dark-muted">{row.note}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>

                {/* BOTTOM ROW: Inputs (Left) + Plain-English Decision Box (Right) */}
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                  <div className="space-y-3 rounded-lg border border-dark-border bg-dark-bg p-4 lg:col-span-2">
                    <div className="flex flex-wrap gap-2">
                      {Object.entries(WAVEFORM_PRESETS).map(([key, p]) => (
                        <button
                          key={key}
                          type="button"
                          onClick={() => applyWaveformPreset(key)}
                          className={`rounded border px-2.5 py-1 text-xs ${
                            waveformPreset === key
                              ? "border-brand-cyan/50 bg-brand-cyan/15 text-brand-cyan"
                              : "border-dark-border bg-dark-card text-dark-muted hover:text-dark-text"
                          }`}
                        >
                          {p.label}
                        </button>
                      ))}
                    </div>

                    <div>
                      <label htmlFor="wf-points" className="block text-xs text-dark-muted mb-1">
                        Early Settle Readings ({testType} needs at least {MIN_WAVEFORM_POINTS[testType]} comma-separated Volts)
                      </label>
                      <input
                        id="wf-points"
                        type="text"
                        value={waveformText}
                        onChange={(e) => setWaveformText(e.target.value)}
                        className="w-full rounded border border-dark-border bg-dark-card px-3 py-2 font-mono text-xs text-dark-text focus:border-brand-cyan focus:outline-none"
                      />
                    </div>

                    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                      <div>
                        <label htmlFor="wf-load" className="block text-xs text-dark-muted mb-1">
                          Load (mA)
                        </label>
                        <input
                          id="wf-load"
                          type="number"
                          step="0.5"
                          value={loadMa}
                          onChange={(e) => setLoadMa(Number(e.target.value))}
                          className="w-full rounded border border-dark-border bg-dark-card px-3 py-1.5 font-mono text-xs text-dark-text"
                        />
                      </div>
                      <div>
                        <label htmlFor="wf-rc" className="block text-xs text-dark-muted mb-1">
                          Contact R (Ω)
                        </label>
                        <input
                          id="wf-rc"
                          type="number"
                          step="0.05"
                          value={contactRes}
                          onChange={(e) => setContactRes(Number(e.target.value))}
                          className="w-full rounded border border-dark-border bg-dark-card px-3 py-1.5 font-mono text-xs text-dark-text"
                        />
                      </div>
                      <div>
                        <label htmlFor="wf-rnorm" className="block text-xs text-dark-muted mb-1">
                          Wafer Edge Position (0–1)
                        </label>
                        <input
                          id="wf-rnorm"
                          type="number"
                          step="0.05"
                          min="0"
                          max="1"
                          value={rNorm}
                          onChange={(e) => setRNorm(Number(e.target.value))}
                          className="w-full rounded border border-dark-border bg-dark-card px-3 py-1.5 font-mono text-xs text-dark-text"
                        />
                      </div>
                      <div>
                        <label htmlFor="wf-settled" className="block text-xs text-dark-muted mb-1">
                          Full-Wait Voltage (opt.)
                        </label>
                        <input
                          id="wf-settled"
                          type="text"
                          placeholder="For slow-settle dice"
                          value={measuredSettledText}
                          onChange={(e) => setMeasuredSettledText(e.target.value)}
                          className="w-full rounded border border-dark-border bg-dark-card px-3 py-1.5 font-mono text-xs text-dark-text"
                        />
                      </div>
                    </div>

                    {waveformError && (
                      <div
                        role="alert"
                        className="rounded border border-status-fail/40 bg-status-fail/10 px-3 py-2 text-xs text-status-fail"
                      >
                        {waveformError}
                      </div>
                    )}

                    <button
                      type="button"
                      onClick={() =>
                        void executeWaveformAnalysis({
                          test_type: testType,
                          points: parsedWaveform,
                          load_ma: loadMa,
                          contact_res_ohm: contactRes,
                          r_norm: rNorm,
                          measured_settled_v: parsedMeasuredSettled,
                        })
                      }
                      disabled={waveformLoading || parsedWaveform.length < MIN_WAVEFORM_POINTS[testType]}
                      className="inline-flex items-center gap-2 rounded bg-brand-cyan px-4 py-2 text-xs font-semibold text-[#05080e] hover:opacity-90 disabled:opacity-50"
                    >
                      {waveformLoading ? (
                        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Play className="h-3.5 w-3.5" />
                      )}
                      Run Settle &amp; Accuracy Check
                    </button>
                  </div>

                  {/* Plain-English Decision Box */}
                  <div className="rounded-lg border border-dark-border bg-dark-bg p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-dark-border pb-2">
                      <span className="text-xs font-semibold text-dark-text">Decision Summary</span>
                      {waveformResult && (
                        <div className="flex items-center gap-1.5">
                          <span className="rounded border border-dark-border px-1.5 py-0.5 font-mono text-[10px] text-dark-muted uppercase">
                            {waveformResult.source}
                          </span>
                          {waveformResult.extend_settle_wait ? (
                            <span className="inline-flex items-center gap-1 rounded bg-status-warning/15 px-2 py-0.5 font-mono text-[11px] text-status-warning">
                              <AlertTriangle className="h-3 w-3" />
                              WAIT LONGER
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 rounded bg-status-pass/15 px-2 py-0.5 font-mono text-[11px] text-status-pass">
                              <CheckCircle2 className="h-3 w-3" />
                              FAST SETTLE
                            </span>
                          )}
                        </div>
                      )}
                    </div>

                    {!waveformResult ? (
                      <div className="py-6 text-center text-xs text-dark-muted">
                        {waveformLoading ? "Checking waveform..." : "Run a check to see the decision."}
                      </div>
                    ) : (
                      <div className="space-y-2.5 text-xs">
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="text-dark-text">Slow-settle risk</div>
                            <div className="text-[11px] text-dark-muted">
                              {waveformResult.extend_settle_wait
                                ? "Still drifting — hold for full wait"
                                : "Settled cleanly at cut-off time"}
                            </div>
                          </div>
                          <span className="font-mono font-semibold tabular-nums text-dark-text">
                            {(waveformResult.slow_settle_prob * 100).toFixed(1)}%
                          </span>
                        </div>

                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="text-dark-text">Voltage read at cut-off</div>
                            <div className="text-[11px] text-dark-muted">
                              Actual reading taken by the tester
                            </div>
                          </div>
                          <span className="font-mono tabular-nums text-dark-text">
                            {waveformResult.w_last_v.toFixed(4)} V
                          </span>
                        </div>

                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="text-dark-text">Expected extra drift</div>
                            <div className="text-[11px] text-dark-muted">
                              Tiny shift expected after cut-off (info)
                            </div>
                          </div>
                          <span className="font-mono tabular-nums text-brand-cyan">
                            {waveformResult.predicted_residual_mv >= 0 ? "+" : ""}
                            {waveformResult.predicted_residual_mv.toFixed(2)} mV
                          </span>
                        </div>

                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="text-dark-text">Estimated final voltage</div>
                            <div className="text-[11px] text-dark-muted">
                              Preview only — never decides Pass/Fail
                            </div>
                          </div>
                          <span className="font-mono tabular-nums text-dark-muted">
                            {waveformResult.predicted_settled_v.toFixed(4)} V
                          </span>
                        </div>

                        <div className="flex items-center justify-between gap-2 rounded border border-dark-border bg-dark-card px-3 py-2">
                          <div>
                            <div className="font-semibold text-dark-text">Final Verdict</div>
                            <div className="text-[11px] text-dark-muted">
                              From measured voltage only
                            </div>
                          </div>
                          <span
                            className={`font-mono text-sm font-semibold ${
                              waveformResult.result === "PASS"
                                ? "text-status-pass"
                                : waveformResult.result === "NEEDS FULL WAIT"
                                ? "text-status-warning"
                                : "text-status-fail"
                            }`}
                          >
                            {waveformResult.result}
                          </span>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ) : activeTab === "threshold" ? (
              <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
                <div className="space-y-3 lg:col-span-2">
                  <p className="text-xs text-dark-muted">
                    Replaces the per-pin 10 mV sweep with a 2-point check at{" "}
                    <span className="font-mono text-dark-text">0.99 V (VIL)</span> and{" "}
                    <span className="font-mono text-dark-text">2.31 V (VIH)</span> (25.0 ms across 8 pins).
                  </p>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                      <label htmlFor="th-pin" className="block text-xs text-dark-muted mb-1">
                        Pin ID
                      </label>
                      <input
                        id="th-pin"
                        type="text"
                        value={thPin}
                        onChange={(e) => setThPin(e.target.value)}
                        className="w-full rounded border border-dark-border bg-dark-bg px-3 py-1.5 font-mono text-xs text-dark-text"
                      />
                    </div>
                    <div>
                      <label htmlFor="th-fall" className="block text-xs text-dark-muted mb-1">
                        Falling Threshold V (≥ 0.99 V)
                      </label>
                      <input
                        id="th-fall"
                        type="number"
                        step="0.01"
                        value={thVtFall}
                        onChange={(e) => setThVtFall(Number(e.target.value))}
                        className="w-full rounded border border-dark-border bg-dark-bg px-3 py-1.5 font-mono text-xs text-dark-text"
                      />
                    </div>
                    <div>
                      <label htmlFor="th-rise" className="block text-xs text-dark-muted mb-1">
                        Rising Threshold V (≤ 2.31 V)
                      </label>
                      <input
                        id="th-rise"
                        type="number"
                        step="0.01"
                        value={thVtRise}
                        onChange={(e) => setThVtRise(Number(e.target.value))}
                        className="w-full rounded border border-dark-border bg-dark-bg px-3 py-1.5 font-mono text-xs text-dark-text"
                      />
                    </div>
                  </div>
                  {thError && (
                    <div
                      role="alert"
                      className="rounded border border-status-fail/40 bg-status-fail/10 px-3 py-2 text-xs text-status-fail"
                    >
                      {thError}
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      void executeThresholdAnalysis({
                        pin_id: thPin,
                        vt_fall_v: thVtFall,
                        vt_rise_v: thVtRise,
                      })
                    }
                    disabled={thLoading}
                    className="inline-flex items-center gap-2 rounded bg-brand-cyan px-4 py-2 text-xs font-semibold text-[#05080e] hover:opacity-90 disabled:opacity-50"
                  >
                    {thLoading ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                    Run Threshold Pass/Fail Check
                  </button>
                </div>

                <div className="rounded-lg border border-dark-border bg-dark-bg p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-dark-muted">
                      Threshold Result ({thResult?.pin_id ?? thPin})
                    </span>
                    {thResult && (
                      <span
                        className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-xs font-semibold ${
                          thResult.overall_pass
                            ? "bg-status-pass/15 text-status-pass"
                            : "bg-status-fail/15 text-status-fail"
                        }`}
                      >
                        {thResult.result}
                      </span>
                    )}
                  </div>
                  {!thResult ? (
                    <div className="py-4 text-center text-xs text-dark-muted">
                      {thLoading ? "Checking threshold..." : "Run a check to see the result."}
                    </div>
                  ) : (
                    <>
                      <div className="flex justify-between text-xs">
                        <span className="text-dark-muted">0.99 V VIL Check</span>
                        <span
                          className={`font-mono ${thResult.vil_pass_0v99 ? "text-status-pass" : "text-status-fail"}`}
                        >
                          {thResult.vil_pass_0v99 ? "PASS" : "FAIL"}
                          {thResult.vil_margin_mv !== null ? ` (${thResult.vil_margin_mv.toFixed(1)} mV)` : ""}
                        </span>
                      </div>
                      <div className="flex justify-between text-xs">
                        <span className="text-dark-muted">2.31 V VIH Check</span>
                        <span
                          className={`font-mono ${thResult.vih_pass_2v31 ? "text-status-pass" : "text-status-fail"}`}
                        >
                          {thResult.vih_pass_2v31 ? "PASS" : "FAIL"}
                          {thResult.vih_margin_mv !== null ? ` (${thResult.vih_margin_mv.toFixed(1)} mV)` : ""}
                        </span>
                      </div>
                      <div className="flex justify-between text-xs">
                        <span className="text-dark-muted">Test Mode</span>
                        <span className="font-mono text-dark-muted">2-pt pass/fail (25.0 ms)</span>
                      </div>
                    </>
                  )}
                </div>
              </div>
            ) : (
              <div className="mt-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-dark-border bg-dark-bg p-4">
                  <div className="flex flex-wrap items-center gap-3">
                    <label className="inline-flex cursor-pointer items-center gap-2 rounded border border-dark-border bg-dark-card px-3 py-1.5 text-xs text-dark-text hover:border-brand-cyan/50">
                      <Upload className="h-3.5 w-3.5 text-brand-cyan" />
                      <span>{batchFile ? batchFile.name : "Choose CSV file..."}</span>
                      <input
                        type="file"
                        accept=".csv,text/csv"
                        onChange={(e) => {
                          setBatchFile(e.target.files?.[0] ?? null);
                          setBatchErrors([]);
                        }}
                        className="sr-only"
                      />
                    </label>
                    <button
                      type="button"
                      onClick={() => void runBatchAnalysis()}
                      disabled={!batchFile || batchLoading}
                      className="inline-flex items-center gap-2 rounded bg-brand-cyan px-4 py-1.5 text-xs font-semibold text-[#05080e] hover:opacity-90 disabled:opacity-50"
                    >
                      {batchLoading ? (
                        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Play className="h-3.5 w-3.5" />
                      )}
                      Run Batch Inference
                    </button>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleDownloadTemplate()}
                      className="inline-flex items-center gap-1.5 rounded border border-dark-border bg-dark-card px-3 py-1.5 text-xs text-dark-text hover:border-brand-cyan/50"
                    >
                      <FileSpreadsheet className="h-3.5 w-3.5 text-brand-cyan" />
                      Download CSV template
                    </button>
                    {batchResult && (
                      <button
                        type="button"
                        onClick={handleDownloadResults}
                        className="inline-flex items-center gap-1.5 rounded border border-brand-cyan/40 bg-brand-cyan/15 px-3 py-1.5 text-xs font-medium text-brand-cyan hover:bg-brand-cyan/25"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Download results
                      </button>
                    )}
                  </div>
                </div>

                {batchErrors.length > 0 && (
                  <div
                    role="alert"
                    className="rounded-lg border border-status-fail/40 bg-status-fail/10 p-3 text-xs text-status-fail"
                  >
                    <div className="font-semibold mb-1">CSV Validation Errors</div>
                    <p className="mb-1.5 text-dark-muted">
                      Tip: Click &quot;Download CSV template&quot; above to compare expected column headers.
                    </p>
                    <ul className="list-disc pl-5 space-y-0.5 font-mono">
                      {batchErrors.map((err, idx) => (
                        <li key={idx}>{err}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {batchResult && (
                  <>
                    {batchResult.warnings && batchResult.warnings.length > 0 && (
                      <div className="rounded-lg border border-status-warning/40 bg-status-warning/10 p-3 text-xs text-status-warning">
                        <div className="font-semibold mb-1">Warnings</div>
                        <ul className="list-disc pl-5 space-y-0.5 font-mono">
                          {batchResult.warnings.map((w, idx) => (
                            <li key={idx}>{w}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
                      <div className="rounded-lg border border-dark-border bg-dark-bg p-3">
                        <div className="text-xs text-dark-muted">Total Rows</div>
                        <div className="mt-1 font-mono text-lg font-semibold tabular-nums text-dark-text">
                          {batchResult.summary.total_rows}
                        </div>
                      </div>
                      <div className="rounded-lg border border-dark-border bg-dark-bg p-3">
                        <div className="text-xs text-dark-muted">PASS</div>
                        <div className="mt-1 font-mono text-lg font-semibold tabular-nums text-status-pass">
                          {batchResult.summary.pass_count}
                        </div>
                      </div>
                      <div className="rounded-lg border border-dark-border bg-dark-bg p-3">
                        <div className="text-xs text-dark-muted">FAIL</div>
                        <div className="mt-1 font-mono text-lg font-semibold tabular-nums text-status-fail">
                          {batchResult.summary.fail_count}
                        </div>
                      </div>
                      <div className="rounded-lg border border-dark-border bg-dark-bg p-3">
                        <div className="text-xs text-dark-muted">NEEDS FULL WAIT</div>
                        <div className="mt-1 font-mono text-lg font-semibold tabular-nums text-status-warning">
                          {batchResult.summary.needs_full_wait_count}
                        </div>
                      </div>
                      <div className="rounded-lg border border-dark-border bg-dark-bg p-3">
                        <div className="text-xs text-dark-muted">Reference Validation</div>
                        {batchResult.validation.has_reference_data ? (
                          <div className="mt-1 font-mono text-xs text-dark-text space-y-0.5">
                            <div>
                              Max err:{" "}
                              <span
                                className={
                                  batchResult.validation.within_4mv_budget
                                    ? "text-status-pass"
                                    : "text-status-fail"
                                }
                              >
                                {batchResult.validation.max_error_mv !== null
                                  ? `${batchResult.validation.max_error_mv.toFixed(2)} mV`
                                  : "N/A"}
                              </span>{" "}
                              / ±{batchResult.validation.accuracy_budget_mv.toFixed(0)} mV
                            </div>
                            <div>
                              {batchResult.validation.escapes_count} escapes in{" "}
                              {batchResult.validation.reference_dies_count} dies
                            </div>
                          </div>
                        ) : (
                          <div className="mt-1 font-mono text-xs text-dark-muted">
                            No reference data
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="overflow-x-auto rounded-lg border border-dark-border bg-dark-bg">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-dark-border text-dark-muted">
                          <tr>
                            <th className="px-3 py-2 font-medium">Die</th>
                            <th className="px-3 py-2 font-medium">Wafer</th>
                            <th className="px-3 py-2 font-medium">Test</th>
                            <th className="px-3 py-2 font-medium">Pin</th>
                            <th className="px-3 py-2 font-medium">Reading</th>
                            <th className="px-3 py-2 font-medium">Slow-Settle Risk</th>
                            <th className="px-3 py-2 font-medium">Ground-Bounce Flag</th>
                            <th className="px-3 py-2 font-medium">Result</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-dark-border font-mono">
                          {batchResult.rows.map((r) => (
                            <tr key={`${r.row_num}-${r.die}-${r.pin}`} className="hover:bg-dark-hover">
                              <td className="px-3 py-2 text-dark-text">{r.die}</td>
                              <td className="px-3 py-2 text-dark-muted">{r.wafer}</td>
                              <td className="px-3 py-2 text-dark-text">{r.test}</td>
                              <td className="px-3 py-2 text-dark-muted">{r.pin}</td>
                              <td className="px-3 py-2 tabular-nums text-dark-text">
                                {r.test === "THRESHOLD"
                                  ? `VIL ${fmtNum(r.vt_fall_v, 2)} / VIH ${fmtNum(r.vt_rise_v, 2)} V`
                                  : isFiniteNum(r.measured_eval_v)
                                  ? `${r.measured_eval_v.toFixed(4)} V`
                                  : isFiniteNum(r.measured_v)
                                  ? `${r.measured_v.toFixed(4)} V (unsettled)`
                                  : "—"}
                              </td>
                              <td className="px-3 py-2 tabular-nums text-dark-text">
                                {(r.slow_settle_prob * 100).toFixed(1)}%
                              </td>
                              <td className="px-3 py-2 text-dark-muted">{r.ground_bounce_flag}</td>
                              <td
                                className={`px-3 py-2 font-semibold ${
                                  r.result === "PASS"
                                    ? "text-status-pass"
                                    : r.result === "NEEDS FULL WAIT"
                                    ? "text-status-warning"
                                    : "text-status-fail"
                                }`}
                              >
                                {r.result}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
              </div>
            )}
          </section>
        )}

        {/* TAB 3: Coverage & Catch Analysis */}
        {mainTab === "coverage" && (
          <div className="space-y-4">
            {/* D7-D11 Sub-Test Coverage Table (short, scannable) */}
            <section className="rounded-lg border border-dark-border bg-dark-card p-4 space-y-3">
              <div>
                <h2 className="font-display text-sm font-semibold text-dark-text">
                  Additional Sub-Tests (D7–D11) &amp; Test-Time Impact
                </h2>
                <p className="text-xs text-dark-muted">
                  Quick summary of extra checks and whether they are included in WS1.
                </p>
              </div>
              <div className="overflow-x-auto rounded border border-dark-border bg-dark-bg">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-dark-border text-dark-muted">
                    <tr>
                      <th className="px-3.5 py-2.5 font-medium whitespace-nowrap">ID</th>
                      <th className="px-3.5 py-2.5 font-medium whitespace-nowrap">Name</th>
                      <th className="px-3.5 py-2.5 font-medium">What It Catches</th>
                      <th className="px-3.5 py-2.5 font-medium whitespace-nowrap">Status</th>
                      <th className="px-3.5 py-2.5 font-medium">Time Impact</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-dark-border">
                    {coverageRows.map((gap) => {
                      const shortCopy = SHORT_COVERAGE_COPY[gap.id];
                      const statusStyle =
                        gap.id === "D8"
                          ? "bg-status-pass/15 text-status-pass border border-status-pass/30"
                          : gap.id === "D11"
                          ? "bg-dark-card text-dark-muted border border-dark-border"
                          : "bg-status-warning/15 text-status-warning border border-status-warning/30";
                      return (
                        <tr key={gap.id} className="align-middle">
                          <td className="px-3.5 py-3 font-mono font-semibold text-dark-text whitespace-nowrap">
                            {gap.id}
                          </td>
                          <td className="px-3.5 py-3 font-medium text-dark-text whitespace-nowrap">
                            {gap.name}
                          </td>
                          <td className="px-3.5 py-3 text-dark-muted">
                            {shortCopy ? shortCopy.whatItCatches : gap.purpose}
                          </td>
                          <td className="px-3.5 py-3 whitespace-nowrap">
                            <span className={`rounded px-2 py-0.5 font-mono text-[10px] font-medium ${statusStyle}`}>
                              {shortCopy ? shortCopy.statusLabel : gap.status}
                            </span>
                          </td>
                          <td className="px-3.5 py-3 text-dark-muted">
                            {shortCopy ? shortCopy.timeImpact : gap.time_impact}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Unique Catches — Executive Compact 4-Card Layout + Collapsible Proof Table */}
            <section className="rounded-lg border border-dark-border bg-dark-card p-4 space-y-4">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="font-display text-sm font-semibold text-dark-text">
                    Unique Catches
                  </h2>
                  <p className="text-xs text-dark-muted">
                    Why we can&apos;t delete these 4 tests — each catches bad chips no other test sees.
                  </p>
                </div>
                <span className="inline-flex w-fit items-center rounded border border-status-pass/30 bg-status-pass/10 px-2.5 py-1 font-mono text-[11px] font-medium text-status-pass whitespace-nowrap">
                  Mid-loads safe: 0 fail-alone (4 mA / 50 mA)
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {uniqueCatchCards.map((item) => {
                  const total = Math.max(1, item.total_fails);
                  const uniquePct = Math.round((item.unique_catches / total) * 100);
                  const shared = Math.max(0, item.shared_fails ?? item.total_fails - item.unique_catches);
                  const shortLine = UNIQUE_CATCH_SHORT_DESC[item.test] ?? item.note;
                  return (
                    <div
                      key={item.test}
                      className="flex flex-col justify-between rounded-lg border border-dark-border bg-dark-bg p-4 space-y-3"
                    >
                      <div className="space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-sm font-bold text-dark-text">{item.test}</span>
                          <span className="rounded border border-status-pass/30 bg-status-pass/15 px-2 py-0.5 font-mono text-[10px] font-medium text-status-pass">
                            Keep
                          </span>
                        </div>

                        <div className="flex items-baseline gap-1.5">
                          <span className="font-mono text-2xl font-semibold tabular-nums text-brand-cyan">
                            {item.unique_catches.toLocaleString()}
                          </span>
                          <span className="font-mono text-[11px] text-dark-muted">
                            of {item.total_fails.toLocaleString()} fails
                          </span>
                        </div>

                        <div className="space-y-1">
                          <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-dark-card">
                            <div
                              className="h-full bg-brand-cyan"
                              style={{ width: `${Math.min(100, Math.max(0, uniquePct))}%` }}
                            />
                            {shared > 0 && (
                              <div
                                className="h-full bg-dark-muted/40"
                                style={{ width: `${Math.max(0, 100 - uniquePct)}%` }}
                              />
                            )}
                          </div>
                          <div className="flex items-center justify-between text-[10px] font-mono text-dark-muted">
                            <span>{uniquePct}% unique</span>
                            {shared > 0 && <span>{shared.toLocaleString()} shared</span>}
                          </div>
                        </div>
                      </div>

                      <p className="text-[11px] text-dark-muted">{shortLine}</p>
                    </div>
                  );
                })}
              </div>

              <div className="flex justify-center pt-1">
                <button
                  type="button"
                  aria-expanded={showProofTable}
                  onClick={() => setShowProofTable((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 rounded border border-dark-border bg-dark-bg px-3.5 py-1.5 text-xs font-medium text-dark-text hover:border-brand-cyan/50 hover:text-brand-cyan transition"
                >
                  {showProofTable ? (
                    <>
                      <ChevronUp className="h-3.5 w-3.5" />
                      Hide explanation &amp; example dice
                    </>
                  ) : (
                    <>
                      <ChevronDown className="h-3.5 w-3.5" />
                      Show explanation &amp; example dice
                    </>
                  )}
                </button>
              </div>

              {showProofTable && (
                <div className="rounded-lg border border-dark-border bg-dark-bg p-4 space-y-4">
                  {/* How the percentages are calculated */}
                  <div className="rounded-lg border border-brand-cyan/30 bg-brand-cyan/5 p-3.5 space-y-2 text-xs">
                    <div className="font-semibold text-brand-cyan">
                      How these numbers are calculated (unique % formula)
                    </div>
                    <p className="text-[11px] text-dark-muted leading-relaxed">
                      <span className="font-mono text-dark-text">
                        Unique % = (Chips that failed ONLY this test ÷ Total chips that failed this test) × 100
                      </span>
                    </p>
                    <ul className="list-disc pl-5 space-y-1 text-[11px] text-dark-muted leading-relaxed">
                      <li>
                        <span className="font-mono font-semibold text-dark-text">VOL — 4% unique (22 / 520):</span>{" "}
                        Out of 520 chips that failed VOL, <span className="text-dark-text">498 also failed another test</span> (shared fails).
                        Only <span className="text-dark-text">22 failed VOL alone</span> — still, dropping VOL would let those 22 bad chips escape.
                      </li>
                      <li>
                        <span className="font-mono font-semibold text-dark-text">VOH (450 / 450), LDO (1,750 / 1,750), Thresholds (190 / 190) — 100% unique:</span>{" "}
                        Every chip that failed these tests passed all other tests, so <span className="text-dark-text">0 fails are shared</span>.
                        Removing any one of them would miss 100% of its bad chips.
                      </li>
                    </ul>
                    <p className="text-[11px] text-dark-muted">
                      Source: full production lot numbers from the PMIC-7A B04 problem summary.
                    </p>
                  </div>

                  {/* Example chip proof table */}
                  <div className="space-y-2">
                    <div className="text-xs text-dark-muted">
                      Example chip caught only by each test (all other tests passed)
                    </div>

                    <div className="overflow-x-auto rounded border border-dark-border bg-dark-card">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-dark-border text-dark-muted">
                          <tr>
                            <th className="px-3 py-2 font-medium whitespace-nowrap">Test</th>
                            <th className="px-3 py-2 font-medium whitespace-nowrap">Example Chip</th>
                            <th className="px-3 py-2 font-medium whitespace-nowrap">Pin / Load</th>
                            <th className="px-3 py-2 font-medium whitespace-nowrap">Measured</th>
                            <th className="px-3 py-2 font-medium whitespace-nowrap">Limit</th>
                            <th className="px-3 py-2 font-medium whitespace-nowrap">Margin</th>
                            <th className="px-3 py-2 font-medium whitespace-nowrap">2,800-Die Sample</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-dark-border font-mono">
                          {uniqueCatchCards.map((item) => {
                            const p = buildProofRow(item);
                            return (
                              <tr key={item.test}>
                                <td className="px-3 py-2 font-semibold text-dark-text whitespace-nowrap">
                                  {p.test}
                                </td>
                                <td className="px-3 py-2 text-dark-text whitespace-nowrap">
                                  {p.exampleChip}
                                </td>
                                <td className="px-3 py-2 text-dark-muted whitespace-nowrap">
                                  {p.pinLoad}
                                </td>
                                <td className="px-3 py-2 text-dark-text tabular-nums whitespace-nowrap">
                                  {p.measured}
                                </td>
                                <td className="px-3 py-2 text-dark-muted whitespace-nowrap">
                                  {p.limit}
                                </td>
                                <td className="px-3 py-2 whitespace-nowrap">
                                  {p.margin === "—" ? (
                                    <span className="text-dark-muted">—</span>
                                  ) : (
                                    <span
                                      className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                                        p.marginBad
                                          ? "bg-status-fail/15 text-status-fail"
                                          : "bg-status-pass/15 text-status-pass"
                                      }`}
                                    >
                                      {p.margin}
                                    </span>
                                  )}
                                </td>
                                <td className="px-3 py-2 text-dark-muted whitespace-nowrap">
                                  {p.sampleText}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>

                    {midpointProofRows.length > 0 && (
                      <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                        <span className="text-dark-muted font-sans">Mid-load proof:</span>
                        {midpointProofRows.map((m) => (
                          <span
                            key={`${m.test_type}-${m.midpoint_ma}`}
                            className="rounded border border-dark-border bg-dark-card px-2 py-0.5 text-dark-text"
                          >
                            {m.test_type} @ {m.midpoint_ma} mA:{" "}
                            <span className="text-status-pass font-semibold">
                              {m.fail_alone_count} / {m.total_die_pin_pairs.toLocaleString()}
                            </span>
                          </span>
                        ))}
                        <span className="text-status-pass">→ 0 unique fails (safe to drop)</span>
                      </div>
                    )}

                    <div className="text-[11px] text-dark-muted">
                      Card totals = full production lot · Proof table = 2,800-die ML dataset sample
                    </div>
                  </div>
                </div>
              )}
            </section>
          </div>
        )}
      </div>
    </div>
  );
}
