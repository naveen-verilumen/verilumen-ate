import "@testing-library/jest-dom/vitest";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "./App";

globalThis.ResizeObserver = class ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
};

const MOCK_METRICS = {
  dataset: "PMIC_B04_ML_Dataset_v3.xlsx",
  total_dice: 2800,
  artifact_size_mb: 3.354,
  tto_summary: {
    block_id: "dc_parametric",
    baseline_ms: 300.0,
    optimized_ms: 60.0,
    d8_enabled: true,
    serialized_d8_ms: 63.6,
    accuracy_budget_mv: 4.0,
    ground_bounce_limit_mv: 2.0,
    tester_hours_saved_per_year: 400,
    annual_volume_units: 48000000,
    sites: 8,
    phase_progression_ms: {
      phase0_baseline: 300.0,
      phase1_settle_samples: 120.0,
      phase2_endpoint_loads: 80.0,
      phase3_concurrent: 60.0,
    },
    escape_risk_ppm: 0.0,
    test_escapes: 0,
    test_dies_count: 561,
  },
  stage1_slow_settle_gate: {
    algorithm: "XGBClassifier",
    threshold: 0.05,
    test_roc_auc: 1.0,
    test_pr_auc: 1.0,
    test_f1: 1.0,
    test_recall: 1.0,
    test_precision: 1.0,
  },
  stage2_settle_residual: {
    algorithm: "RandomForestRegressor",
    test_mae_mv: 0.7539,
    test_rmse_mv: 3.1082,
    non_slow_settle_max_mv: 1.3041,
    slow_settle_mae_mv: 10.5355,
    slow_settle_max_mv: 34.4973,
    within_4mv_pct: 97.57,
    test_r2: 0.9958,
  },
  stage3_ground_bounce: {
    risk_algorithm: "LogisticRegression",
    shift_algorithm: "Ridge",
    threshold: 0.95,
    test_roc_auc: 0.9989,
    test_pr_auc: 0.6114,
    test_f1: 0.5455,
    shift_test_mae_mv: 0.1465,
    shift_test_mean_mv: 1.0323,
    shift_test_max_mv: 2.11,
    shift_test_exceedances: 6,
    shift_test_rows: 4810,
  },
  settle_verification: [
    {
      test_type: "VOH",
      baseline_ms: 2.0,
      optimized_ms: 0.8,
      earlier_ms: 0.7,
      non_slow_total: 750,
      earlier_gt_4mv: 2,
      optimized_gt_4mv: 0,
    },
  ],
  midpoint_proof: [
    { test_type: "VOH", midpoint_ma: 4.0, fail_alone_count: 0, total_die_pin_pairs: 7934 },
  ],
  coverage_d7_d11: [
    {
      id: "D8",
      name: "Pull-Up / Pull-Down Current",
      status: "Included in WS1",
      insertion: "WS1 (25 °C)",
      limit_text: "25.0–100.0 µA",
      total_fails: 14,
      unique_catches: 14,
      dataset_dice: 2800,
      example_ecid: "SYN01-W02-X10Y28",
      example_value: "118.31 µA",
      purpose: "Floating I/O pins from missing/bad internal pull resistors.",
      time_impact: "3.6 ms raw — 0.0 ms net (overlapped inside LDO's 9.0 ms settle wait).",
    },
  ],
  unique_catches_dataset: [
    {
      test: "VOL",
      total_fails: 16,
      unique_catches: 16,
      shared_fails: 0,
      example_ecid: "SYN01-W01-X16Y20",
      example_detail: "SYN01-W01-X16Y20 (DOUT0 @ 8 mA) measured 0.4553 V",
    },
  ],
};

function mockFetchOk() {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.includes("/api/metrics")) {
      return { ok: true, status: 200, json: async () => MOCK_METRICS } as Response;
    }
    if (url.includes("/health")) {
      return { ok: true, status: 200, json: async () => ({ status: "ok", model_source: "live" }) } as Response;
    }
    if (url.includes("/api/tto/optimization")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          status: "ok",
          source: "live",
          block_id: "dc_parametric",
          b04_block_code: "B04",
          baseline_ms: 300,
          optimized_ms: 60,
          saved_ms: 240,
          reduction_pct: 80,
          escape_risk_ppm: 0,
          d8_enabled: true,
          accuracy_budget_mv: 4,
          ground_bounce_limit_mv: 2,
          unique_catches: [
            {
              test: "VOL",
              unique_catches: 22,
              total_fails: 520,
              trimmable: false,
              dataset_unique_catches: 16,
              dataset_total_fails: 16,
              example_detail: "SYN01-W01-X16Y20 (DOUT0 @ 8 mA) measured 0.4553 V",
              why_example: "22 bad dice fail only VOL.",
              note: "22 unique of 520 fails",
            },
          ],
          coverage_gaps: MOCK_METRICS.coverage_d7_d11,
        }),
      } as Response;
    }
    if (url.includes("/api/analyze")) {
      const parsedBody = init?.body ? JSON.parse(String(init.body)) : {};
      if (parsedBody.mode === "ground_bounce") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            status: "ok",
            source: "live",
            predicted_gb_shift_mv: 0.912,
            gb_risk_prob: 0.04,
            concurrent_allowed: true,
            ground_bounce_limit_mv: 2.0,
          }),
        } as Response;
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          status: "ok",
          source: "live",
          test_type: "VOH",
          w_last_v: 2.9308,
          measured_eval_v: 2.9308,
          predicted_residual_mv: 0.45,
          predicted_settled_v: 2.93125,
          slow_settle_prob: 0.01,
          extend_settle_wait: false,
          spec_pass: true,
          result: "PASS",
        }),
      } as Response;
    }
    return { ok: false, status: 404, json: async () => ({ detail: "Not found" }) } as Response;
  });
}

describe("DC Parametric (B04) TTO Frontend", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it("renders clean header and derives all KPIs from /api/metrics", async () => {
    globalThis.fetch = mockFetchOk() as unknown as typeof fetch;
    render(<App />);

    // Removed subtitle & D8 pill must not be present
    expect(screen.queryByText(/418 Tester Hrs\/Yr Saved/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/D8 Included \(3\.6 ms in LDO wait/i)).not.toBeInTheDocument();

    // Derived from MOCK_METRICS (300 -> 60 ms = 80.0% faster)
    await waitFor(() => {
      expect(screen.getAllByText("60.0 ms").length).toBeGreaterThanOrEqual(2);
    });
    expect(screen.getByText(/80\.0% faster/i)).toBeInTheDocument();
    expect(screen.getByText("0.7539 mV")).toBeInTheDocument();
    expect(screen.getByText("1.0323 mV")).toBeInTheDocument();
    expect(screen.getByText(/Typical shift \(limit 2\.0 mV\)/i)).toBeInTheDocument();
    expect(screen.getByText("0 escapes")).toBeInTheDocument();
    expect(screen.getByText(/Out of 561 tested chips/i)).toBeInTheDocument();
  });

  it("shows Unavailable when /api/metrics fails (no hardcoded fallback numbers)", async () => {
    globalThis.fetch = vi.fn(async () => {
      throw new Error("network down");
    }) as unknown as typeof fetch;

    render(<App />);
    await waitFor(() => {
      expect(screen.getAllByText("Unavailable").length).toBeGreaterThanOrEqual(4);
    });
    expect(screen.queryByText("59.0 ms")).not.toBeInTheDocument();
    expect(screen.queryByText("0.7539 mV")).not.toBeInTheDocument();
  });

  it("shows Settle Wait table beside waveform graph and plain-English decision summary", async () => {
    globalThis.fetch = mockFetchOk() as unknown as typeof fetch;
    render(<App />);

    // Tab 1 has neat 3-phase table and no Settle Wait table
    expect(screen.getByText(/How the Three Phases Reduce Test Time/i)).toBeInTheDocument();
    expect(screen.queryByText(/Settle Wait & Sample Averaging Reduction/i)).not.toBeInTheDocument();

    // Switch to Tab 2
    fireEvent.click(screen.getByText(/2\. B04 Screening & CSV Workbench/i));
    await waitFor(() => {
      expect(screen.getByText(/Settle Wait & Sample Averaging Reduction/i)).toBeInTheDocument();
      expect(screen.getByText(/Slow-settle risk/i)).toBeInTheDocument();
    });
    expect(screen.queryByText(/VOH Slow-Settle Trigger/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Concurrent Ground-Bounce Check/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Voltage read at cut-off/i)).toBeInTheDocument();
    expect(screen.getByText(/Estimated final voltage/i)).toBeInTheDocument();
    expect(screen.getByText(/Final Verdict/i)).toBeInTheDocument();
  });

  it("surfaces API errors visibly instead of silently showing demo fallback", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/metrics")) {
        return { ok: true, status: 200, json: async () => MOCK_METRICS } as Response;
      }
      if (url.includes("/health")) {
        return { ok: true, status: 200, json: async () => ({ status: "ok", model_source: "live" }) } as Response;
      }
      if (url.includes("/api/analyze")) {
        return { ok: false, status: 422, json: async () => ({ detail: "Bad waveform input" }) } as Response;
      }
      return { ok: true, status: 200, json: async () => ({}) } as Response;
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    render(<App />);
    fireEvent.click(screen.getByText(/2\. B04 Screening & CSV Workbench/i));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Bad waveform input/i);
    });
  });

  it("renders Coverage & Catch Analysis tab with 5-col D7-D11 table and collapsible Unique Catches proof", async () => {
    globalThis.fetch = mockFetchOk() as unknown as typeof fetch;
    render(<App />);

    fireEvent.click(screen.getByText(/3\. Coverage & Catch Analysis/i));
    await waitFor(() => {
      expect(screen.getByText(/Included in WS1/i)).toBeInTheDocument();
    });
    expect(screen.queryByText(/Why only D8 is added in WS1 \(for now\)/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Mid-loads safe: 0 fail-alone/i)).toBeInTheDocument();
    expect(screen.getByText("22")).toBeInTheDocument();
    expect(screen.getByText(/of 520 fails/i)).toBeInTheDocument();
    expect(screen.getByText(/498 shared/i)).toBeInTheDocument();

    // Proof table starts collapsed
    const toggleBtn = screen.getByRole("button", { name: /Show explanation & example dice/i });
    expect(toggleBtn).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText(/SYN01-W01-X16Y20/i)).not.toBeInTheDocument();

    // Expanding shows the unique % explanation followed by example chip & mid-load proof strip
    fireEvent.click(toggleBtn);
    expect(screen.getByRole("button", { name: /Hide explanation & example dice/i })).toHaveAttribute(
      "aria-expanded",
      "true"
    );
    expect(screen.getByText(/How these numbers are calculated/i)).toBeInTheDocument();
    expect(screen.getByText(/VOL — 4% unique \(22 \/ 520\)/i)).toBeInTheDocument();
    expect(screen.getByText(/SYN01-W01-X16Y20/i)).toBeInTheDocument();
    expect(screen.getByText(/\+55\.3 mV/i)).toBeInTheDocument();
    expect(screen.getByText(/VOH @ 4 mA:/i)).toBeInTheDocument();

    // Guardrails / Rollout Checklist remain absent
    expect(screen.queryByText(/Quality Guardrails/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Production Rollout Checklist/i)).not.toBeInTheDocument();
  });
});
