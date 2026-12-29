// Run with: node --test tests/cycle-power-analysis.test.mjs
import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import puppeteer, { createServer } from "./ui-harness/harness.mjs";

const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function buildCompletedSchedule(overrides = {}) {
  return {
    algorithm: "cpsat",
    algorithm_type: "exact_optimizer",
    scenario_id: "custom_11.00mw_total",
    scenario_label: "User Total Power Limit (11.00 mW)",
    feasibility_status: "OPTIMAL",
    solver_status: "OPTIMAL",
    optimality_claim: "Proven optimal.",
    rejection_reason: null,
    session_count: 2,
    total_makespan_ms: 0.1,
    total_makespan_us: 100.0,
    peak_power_mw: 9.8,
    power_limit_mode: "total",
    peak_total_power_mw: 10.4,
    sessions: [
      {
        session_index: 0,
        memory_ids: ["MEM_SRAM_B0"],
        controller_ids: ["CTRL_0"],
        power_domains: ["VDD_CORE"],
        memory_powers_mw: [5.0],
        memory_durations_us: [50.0],
        duration_ms: 0.05,
        duration_us: 50.0,
        total_power_mw: 5.0,
        global_headroom_mw: 6.0,
        domain_power_mw: { VDD_CORE: 5.0 },
        domain_headroom_mw: { VDD_CORE: 45.0 },
      },
      {
        session_index: 1,
        memory_ids: ["MEM_SRAM_B4"],
        controller_ids: ["CTRL_1"],
        power_domains: ["VDD_CORE"],
        memory_powers_mw: [9.8],
        memory_durations_us: [50.0],
        duration_ms: 0.05,
        duration_us: 50.0,
        total_power_mw: 9.8,
        global_headroom_mw: 1.2,
        domain_power_mw: { VDD_CORE: 9.8 },
        domain_headroom_mw: { VDD_CORE: 40.2 },
      },
    ],
    validation: {
      is_valid: true,
      complete_coverage: true,
      zero_omissions: true,
      zero_duplicates: true,
      controller_exclusivity_satisfied: true,
      global_power_satisfied: true,
      domain_power_satisfied: true,
      violations: [],
    },
    optimization_runtime_s: 0.05,
    theoretical_asynch_lower_bound_ms: 14.41792,
    theoretical_serial_baseline_ms: 46.85824,
    time_savings_vs_serial_pct: 50.0,
    power_headroom_mw: 0.6,
    controller_allocation_summary: { CTRL_0: 1, CTRL_1: 1 },
    silicon_disclaimer: "Synthetic model values only; not silicon-measured.",
    ...overrides,
  };
}

function buildSampleSuccessResponse() {
  return {
    algorithm: "cpsat",
    scenario_id: "custom_11.00mw_total",
    scenario_label: "User Total Power Limit (11.00 mW)",
    march_algorithm: "MARCH_SS",
    is_feasible: true,
    feasibility_status: "OPTIMAL",
    solver_status: "OPTIMAL",
    rejection_reason: null,
    total_makespan_ms: 0.1,
    session_count: 2,
    peak_session_power_mw: 9.8,
    is_synthetic: true,
    march_ss_limitation:
      "Cycle-level power analysis currently models MARCH_SS only using existing catalog active/leakage power values.",
    provenance: "SYNTHETIC_OPT_IN_CYCLE_LEVEL_POWER_ANALYSIS",
    silicon_disclaimer: "Synthetic model values only; not silicon-measured.",
    cycle_analysis: {
      algorithm: "cpsat",
      march_algorithm: "MARCH_SS",
      scenario_id: "custom_11.00mw_total",
      scenario_label: "User Total Power Limit (11.00 mW)",
      aligned_grid_mhz: 25.0,
      aligned_tick_us: 0.04,
      total_makespan_us: 100.0,
      total_makespan_ms: 0.1,
      total_aligned_ticks: 2500,
      interval_count: 2,
      peak_active_power_mw: 9.8,
      peak_total_power_mw: 10.4,
      peak_active_current_ma: 8.17,
      peak_total_current_ma: 8.67,
      peak_timestamp_us: 50.0,
      peak_aligned_tick: 1250,
      peak_session_index: 1,
      peak_interval_index: 1,
      peak_active_memories: [
        {
          memory_id: "MEM_SRAM_B4",
          controller_id: "CTRL_1",
          power_domain_id: "VDD_CORE",
          march_algorithm: "MARCH_SS",
          local_cycle_index: 1250,
          operation: "r0",
          active_power_mw: 9.8,
          voltage_nominal_v: 1.2,
          current_ma: 8.17,
        },
      ],
      time_weighted_avg_active_power_mw: 7.4,
      time_weighted_avg_total_power_mw: 8.0,
      total_active_energy_uj: 740.0,
      total_leakage_energy_uj: 60.0,
      total_energy_uj: 800.0,
      per_memory_active_energy_uj: {
        MEM_SRAM_B0: 250.0,
        MEM_SRAM_B4: 490.0,
      },
      per_controller_peak_power_mw: {
        CTRL_0: 5.0,
        CTRL_1: 9.8,
      },
      per_controller_avg_power_mw: {
        CTRL_0: 2.5,
        CTRL_1: 4.9,
      },
      per_domain_peak_power_mw: {
        VDD_CORE: 9.8,
      },
      per_domain_avg_power_mw: {
        VDD_CORE: 7.4,
      },
      timeline_aligned: true,
      intervals: [
        {
          interval_index: 0,
          session_index: 0,
          start_us: 0.0,
          end_us: 50.0,
          duration_us: 50.0,
          aligned_start_tick: 0,
          aligned_end_tick: 1250,
          aligned_tick_count: 1250,
          active_power_mw: 5.0,
          idle_leakage_power_mw: 0.6,
          total_power_mw: 5.6,
          active_current_ma: 4.17,
          total_current_ma: 4.67,
          per_memory_power_mw: { MEM_SRAM_B0: 5.0 },
          per_controller_power_mw: { CTRL_0: 5.0 },
          per_domain_power_mw: { VDD_CORE: 5.0 },
          active_cycle_snapshots: [
            {
              memory_id: "MEM_SRAM_B0",
              controller_id: "CTRL_0",
              power_domain_id: "VDD_CORE",
              march_algorithm: "MARCH_SS",
              local_cycle_index: 0,
              operation: "w0",
              active_power_mw: 5.0,
              voltage_nominal_v: 1.2,
              current_ma: 4.17,
            },
          ],
        },
        {
          interval_index: 1,
          session_index: 1,
          start_us: 50.0,
          end_us: 100.0,
          duration_us: 50.0,
          aligned_start_tick: 1250,
          aligned_end_tick: 2500,
          aligned_tick_count: 1250,
          active_power_mw: 9.8,
          idle_leakage_power_mw: 0.6,
          total_power_mw: 10.4,
          active_current_ma: 8.17,
          total_current_ma: 8.67,
          per_memory_power_mw: { MEM_SRAM_B4: 9.8 },
          per_controller_power_mw: { CTRL_1: 9.8 },
          per_domain_power_mw: { VDD_CORE: 9.8 },
          active_cycle_snapshots: [
            {
              memory_id: "MEM_SRAM_B4",
              controller_id: "CTRL_1",
              power_domain_id: "VDD_CORE",
              march_algorithm: "MARCH_SS",
              local_cycle_index: 500,
              operation: "r0",
              active_power_mw: 9.8,
              voltage_nominal_v: 1.2,
              current_ma: 8.17,
            },
          ],
        },
      ],
      is_synthetic: true,
      provenance: "SYNTHETIC_PHASE4_CYCLE_POWER_AGGREGATION_EXISTING_VALUES_ONLY",
      silicon_disclaimer: "Synthetic model values only; not silicon-measured.",
    },
  };
}

const harnessModule = `
  import React from "react";
  import { createRoot } from "react-dom/client";
  import "/src/index.css";
  import { CyclePowerAnalysisSection } from "/src/features/scheduling/cycle_power/CyclePowerAnalysisSection.tsx";

  window.__requests = [];
  window.fetch = (url, init) => new Promise((resolve, reject) => {
    window.__requests.push({
      url,
      method: init?.method ?? "GET",
      body: init?.body ? JSON.parse(init.body) : null,
      resolve,
      reject,
    });
  });

  const root = createRoot(document.getElementById("root"));
  window.__renderProps = (props) => {
    root.render(React.createElement(CyclePowerAnalysisSection, props));
  };
  window.__renderProps({
    completedSchedule: null,
    completedPowerLimitMw: null,
    completedPowerLimitMode: "active",
    isSchedulingRunning: false,
    hasFeasibleSchedule: false,
    scheduleRunId: 0,
  });
`;

test("CyclePowerAnalysisSection enforces execution order, schedule reuse, infeasible disablement, stale-result clearing, and error handling", async () => {
  const tempDir = await mkdtemp(path.join(os.tmpdir(), "cycle-power-test-"));
  let server;
  let browser;
  try {
    server = await createServer({
      root: frontendDir,
      configFile: false,
      cacheDir: tempDir,
      server: { host: "127.0.0.1", port: 0, strictPort: false },
      optimizeDeps: { include: ["react", "react-dom", "react-dom/client", "react/jsx-runtime", "recharts", "lucide-react"] },
      logLevel: "silent",
      plugins: [
        {
          name: "harness-html",
          configureServer(viteServer) {
            viteServer.middlewares.use("/__cycle-harness.html", (_req, res) => {
              res.statusCode = 200;
              res.setHeader("Content-Type", "text/html");
              res.end('<!doctype html><div id="root"></div><script type="module" src="/@id/virtual:cycle-power-test"></script>');
            });
          },
          resolveId(id) {
            if (id === "virtual:cycle-power-test") return `\0${id}`;
          },
          load(id) {
            if (id === "\0virtual:cycle-power-test") return harnessModule;
          },
        },
      ],
    });
    await server.listen();
    const address = server.httpServer.address();
    const baseUrl = `http://127.0.0.1:${address.port}`;

    browser = await puppeteer.launch({
      headless: true,
      userDataDir: tempDir,
      args: ["--no-sandbox", "--disable-setuid-sandbox"],
    });
    const page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 900 });
    await page.goto(`${baseUrl}/__cycle-harness.html`, { waitUntil: "networkidle0" });

    // 1. Execution order: disabled until a feasible schedule exists
    const initialDisabled = await page.$eval('[data-testid="run-cycle-power-btn"]', (el) => el.disabled);
    assert.equal(initialDisabled, true);
    const disabledText = await page.evaluate(() => document.body.innerText);
    assert.match(disabledText, /Run a feasible schedule above first/i);
    assert.equal(await page.evaluate(() => window.__requests.length), 0);

    // 2. Infeasible schedule keeps analysis disabled
    const infeasibleSched = buildCompletedSchedule({
      feasibility_status: "INFEASIBLE",
      solver_status: "INFEASIBLE",
      sessions: [],
      validation: {
        is_valid: false,
        complete_coverage: false,
        zero_omissions: false,
        zero_duplicates: true,
        controller_exclusivity_satisfied: true,
        global_power_satisfied: false,
        domain_power_satisfied: true,
        violations: ["Infeasible"],
      },
    });
    await page.evaluate((sched) => {
      window.__renderProps({
        completedSchedule: sched,
        completedPowerLimitMw: 4,
        completedPowerLimitMode: "active",
        isSchedulingRunning: false,
        hasFeasibleSchedule: false,
        scheduleRunId: 1,
      });
    }, infeasibleSched);
    assert.equal(await page.$eval('[data-testid="run-cycle-power-btn"]', (el) => el.disabled), true);

    // 3. Feasible completed schedule enables analysis and reuses exact schedule/algorithm/power_limit/power_limit_mode
    const feasibleSched = buildCompletedSchedule();
    await page.evaluate((sched) => {
      window.__renderProps({
        completedSchedule: sched,
        completedPowerLimitMw: 11,
        completedPowerLimitMode: "total",
        isSchedulingRunning: false,
        hasFeasibleSchedule: true,
        scheduleRunId: 2,
      });
    }, feasibleSched);
    assert.equal(await page.$eval('[data-testid="run-cycle-power-btn"]', (el) => el.disabled), false);

    await page.click('[data-testid="run-cycle-power-btn"]');
    await page.waitForSelector('[role="status"]');
    assert.equal(await page.evaluate(() => window.__requests.length), 1);

    const req0 = await page.evaluate(() => ({
      url: window.__requests[0].url,
      method: window.__requests[0].method,
      body: window.__requests[0].body,
    }));
    assert.equal(req0.url, "/api/scheduling/pmic/cycle-power/analyze");
    assert.equal(req0.method, "POST");
    assert.equal(req0.body.power_limit_mw, 11);
    assert.equal(req0.body.power_limit_mode, "total");
    assert.equal(req0.body.algorithm, "cpsat");
    assert.equal(req0.body.march_algorithm, "MARCH_SS");
    assert.equal(req0.body.include_intervals, true);
    assert.equal(req0.body.schedule.session_count, 2);
    assert.equal(req0.body.schedule.total_makespan_ms, 0.1);

    // 4. Resolve with success payload and verify metrics + timestamp operations
    const sample = buildSampleSuccessResponse();
    await page.evaluate((payload) => {
      window.__requests[0].resolve(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      );
    }, sample);

    await page.waitForFunction(() => document.body.innerText.includes("8.000 mW"));
    const successText = await page.evaluate(() => document.body.innerText);
    assert.match(successText, /8\.000 mW/);
    assert.doesNotMatch(successText, /Total Energy/i);
    assert.doesNotMatch(successText, /MARCH_SS Scope Limitation/i);
    assert.doesNotMatch(successText, /Grid: 25 MHz/);
    assert.match(successText, /10\.400 mW/);
    assert.match(successText, /8\.670 mA/);
    assert.match(successText, /50\.00 µs/);
    assert.match(successText, /Session-Grouped/i);
    assert.match(successText, /2 sessions \(2 sub-intervals\)/i);
    assert.match(successText, /Global Cycle \(25 MHz/i);
    assert.match(successText, /Memory-Local Cycle \(March\)/i);
    assert.match(successText, /Continuous across all sessions/i);
    assert.match(successText, /MEM_SRAM_B4/);
    // Session 2 (peak) shows continuous global tick 1250 and memory-local cycle 500
    assert.match(successText, /\b1250\b/);
    assert.match(successText, /\b500\b/);

    // Verify session selector has 1 option per session and switching selects Session 1 (MEM_SRAM_B0)
    const optionTexts = await page.$$eval('[data-testid="cycle-power-session-select"] option', (opts) =>
      opts.map((o) => o.textContent ?? "")
    );
    assert.equal(optionTexts.length, 2);
    assert.match(optionTexts[0], /^Session 1:/);
    assert.match(optionTexts[1], /^Session 2:/);
    await page.select('[data-testid="cycle-power-session-select"]', "0");
    await page.waitForFunction(() => document.body.innerText.includes("MEM_SRAM_B0"));
    const sess1Text = await page.evaluate(() => document.body.innerText);
    assert.match(sess1Text, /Session 1 of 2/);
    assert.match(sess1Text, /MEM_SRAM_B0/);
    assert.match(sess1Text, /w0/);
    await page.click('button[aria-label="Next scheduling session"]');
    await page.waitForFunction(() => document.body.innerText.includes("Session 2 of 2"));

    // 5. Stale-result clearing when a new scheduling run starts
    await page.evaluate(() => {
      window.__renderProps({
        completedSchedule: null,
        completedPowerLimitMw: null,
        completedPowerLimitMode: "active",
        isSchedulingRunning: true,
        hasFeasibleSchedule: false,
        scheduleRunId: 3,
      });
    });
    await page.waitForFunction(() => !document.body.innerText.includes("8.000 mW"));
    const clearedText = await page.evaluate(() => document.body.innerText);
    assert.doesNotMatch(clearedText, /8\.000 mW/);
    assert.equal(await page.$eval('[data-testid="run-cycle-power-btn"]', (el) => el.disabled), true);

    // 6. Re-enable with new feasible schedule and verify unsupported algorithm (MARCH_C_MINUS -> 422)
    await page.evaluate((sched) => {
      window.__renderProps({
        completedSchedule: sched,
        completedPowerLimitMw: 11,
        completedPowerLimitMode: "active",
        isSchedulingRunning: false,
        hasFeasibleSchedule: true,
        scheduleRunId: 4,
      });
    }, buildCompletedSchedule({ power_limit_mode: "active" }));

    await page.select("#cycle-power-march-select", "MARCH_C_MINUS");
    await page.click('[data-testid="run-cycle-power-btn"]');
    await page.waitForFunction(() => window.__requests.length === 2);
    const req1 = await page.evaluate(() => window.__requests[1].body);
    assert.equal(req1.march_algorithm, "MARCH_C_MINUS");
    assert.equal(req1.power_limit_mode, "active");

    await page.evaluate(() => {
      window.__requests[1].resolve(
        new Response(
          JSON.stringify({
            detail: "Cycle-level power analysis currently supports MARCH_SS only.",
          }),
          { status: 422, headers: { "Content-Type": "application/json" } }
        )
      );
    });
    await page.waitForSelector('[role="alert"]');
    const errText = await page.evaluate(() => document.body.innerText);
    assert.match(errText, /supports MARCH_SS only/i);
  } finally {
    if (browser) await browser.close();
    if (server) await server.close();
    await rm(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }).catch(() => {});
  }
});
