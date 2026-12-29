// Run with: node --test tests/session-consistency-ui.test.mjs
import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import puppeteer, { createServer } from "./ui-harness/harness.mjs";

const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

const harnessModule = `
  import React from "react";
  import { createRoot } from "react-dom/client";
  import "/src/index.css";
  import { PMICAnalytics } from "/src/features/scheduling/analytics/PMICAnalytics.tsx";

  window.__sessionCountMode = 9;
  window.__zeroBasedIndices = false;

  function buildSessions(count, zeroBased) {
    const controllers = ["CTRL_SRAM_0", "CTRL_SEQ_0"];
    const domains = ["VDD_CORE", "VDD_AON"];
    return Array.from({ length: count }, (_, idx) => {
      const memA = "MEM_" + (idx * 2 + 1);
      const memB = "MEM_" + (idx * 2 + 2);
      return {
        session_index: zeroBased ? idx : idx + 1,
        memory_ids: [memA, memB],
        controller_ids: controllers,
        power_domains: domains,
        memory_powers_mw: [4.5, 1.8],
        memory_durations_us: [2000, 1500],
        duration_ms: 2.0,
        duration_us: 2000,
        total_power_mw: 6.3,
        global_headroom_mw: 4.7,
        domain_power_mw: { VDD_CORE: 4.5, VDD_AON: 1.8 },
        domain_headroom_mw: { VDD_CORE: 45.5, VDD_AON: 23.2 },
      };
    });
  }

  window.fetch = async (url, init) => {
    const u = String(url);
    if (u.includes("/api/memory-profiles/") && u.includes("/memories")) {
      return new Response(JSON.stringify([
        { controller_id: { value: "CTRL_SRAM_0" }, power_domain_id: { value: "VDD_CORE" } },
        { controller_id: { value: "CTRL_SEQ_0" }, power_domain_id: { value: "VDD_AON" } },
      ]), { status: 200, headers: { "Content-Type": "application/json" } });
    }
    if (u.endsWith("/api/scheduling/pmic/scenarios")) {
      return new Response(JSON.stringify([{ scenario_id: "sensitivity_moderate", global_power_cap_mw: 11.0 }]), {
        status: 200, headers: { "Content-Type": "application/json" },
      });
    }
    if (u.endsWith("/api/scheduling/pmic/recommend") && (init?.method ?? "GET").toUpperCase() === "POST") {
      const count = window.__sessionCountMode;
      const sessions = buildSessions(count, window.__zeroBasedIndices);
      const makespanMs = Number((count * 2.0).toFixed(5));
      const schedule = {
        algorithm: "cpsat",
        algorithm_type: "exact_optimizer",
        scenario_id: "custom_11.00mw",
        scenario_label: "User Power Limit",
        feasibility_status: "OPTIMAL",
        solver_status: "OPTIMAL",
        optimality_claim: "Proven optimal.",
        rejection_reason: null,
        session_count: count,
        total_makespan_ms: makespanMs,
        total_makespan_us: makespanMs * 1000,
        peak_power_mw: 6.3,
        power_limit_mode: "active",
        power_headroom_mw: 4.7,
        supply_power_headroom_mw: { VDD_CORE: 5.5, VDD_AON: 0.2 },
        supply_peak_active_power_mw: { VDD_CORE: 4.5, VDD_AON: 1.8 },
        supply_peak_total_power_mw: { VDD_CORE: 4.8, VDD_AON: 1.99 },
        controller_allocation_summary: { CTRL_SRAM_0: count, CTRL_SEQ_0: count },
        sessions,
        validation: {
          is_valid: true, complete_coverage: true, zero_omissions: true, zero_duplicates: true,
          controller_exclusivity_satisfied: true, global_power_satisfied: true,
          domain_power_satisfied: true, supply_power_satisfied: true, violations: [],
        },
        optimization_runtime_s: 0.02,
        theoretical_asynch_lower_bound_ms: 2.0,
        theoretical_serial_baseline_ms: 46.858,
        time_savings_vs_serial_pct: 48.1,
        silicon_disclaimer: "Synthetic.",
      };
      return new Response(JSON.stringify({
        power_limit_mw: 11.0,
        power_limit_mode: "active",
        is_feasible: true,
        feasibility_status: "OPTIMAL",
        solver_status: "OPTIMAL",
        winning_algorithm: "cpsat",
        winning_algorithm_code: "CP-SAT",
        winning_algorithm_type: "exact_optimizer",
        optimality_claim: "Proven optimal.",
        rejection_reason: null,
        total_makespan_ms: makespanMs,
        time_savings_vs_serial_pct: 48.1,
        session_count: count,
        peak_power_mw: 6.3,
        power_headroom_mw: 4.7,
        supply_power_headroom_mw: { VDD_CORE: 5.5, VDD_AON: 0.2 },
        controller_allocation_summary: { CTRL_SRAM_0: count, CTRL_SEQ_0: count },
        recommended_schedule: schedule,
        comparison: {
          scenario: {
            scenario_id: "custom_11.00mw",
            scenario_label: "User Power Limit",
            description: "Custom",
            global_power_cap_mw: 11.0,
            domain_power_caps_mw: { VDD_CORE: 50, VDD_AON: 25, VDD_IO_ANA: 35 },
            controller_exclusivity: true,
            max_sessions: 24,
            is_modeled_scenario: false,
          },
          best_feasible_algorithm: "cpsat",
          best_feasible_algorithm_code: "CP-SAT",
          best_feasible_makespan_ms: makespanMs,
          serial_baseline_ms: 46.858,
          algorithms: [{
            algorithm: "cpsat",
            algorithm_code: "CP-SAT",
            algorithm_type: "exact_optimizer",
            makespan_ms: makespanMs,
            makespan_us: makespanMs * 1000,
            session_count: count,
            peak_power_mw: 6.3,
            time_savings_vs_serial_pct: 48.1,
            feasibility_status: "OPTIMAL",
            solver_status: "OPTIMAL",
            rejection_reason: null,
            is_valid: true,
            complete_coverage: true,
            controller_exclusivity_satisfied: true,
            global_power_satisfied: true,
            domain_power_satisfied: true,
            violations: [],
            optimization_runtime_s: 0.02,
            sessions,
          }],
        },
        recommendation_reason: "CP-SAT optimal.",
        tied_best_algorithms: ["cpsat"],
      }), { status: 200, headers: { "Content-Type": "application/json" } });
    }
    return new Response(JSON.stringify({}), { status: 404 });
  };

  createRoot(document.getElementById("root")).render(React.createElement(PMICAnalytics));
`;

test("PMICAnalytics renders all sessions Session 1..N across Recommended Schedule Sessions and Execution Timeline", async () => {
  const tempDir = await mkdtemp(path.join(os.tmpdir(), "session-consistency-ui-"));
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
      plugins: [{
        name: "session-consistency-harness",
        configureServer(viteServer) {
          viteServer.middlewares.use("/__session-consistency.html", (_req, res) => {
            res.statusCode = 200;
            res.setHeader("Content-Type", "text/html");
            res.end('<!doctype html><div id="root"></div><script type="module" src="/@id/virtual:session-consistency-test"></script>');
          });
        },
        resolveId(id) {
          if (id === "virtual:session-consistency-test") return `\0${id}`;
        },
        load(id) {
          if (id === "\0virtual:session-consistency-test") return harnessModule;
        },
      }],
    });
    await server.listen();
    const baseUrl = `http://127.0.0.1:${server.httpServer.address().port}`;
    browser = await puppeteer.launch({
      headless: true,
      userDataDir: tempDir,
      args: ["--no-sandbox", "--disable-setuid-sandbox"],
    });
    const page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 960 });
    await page.goto(`${baseUrl}/__session-consistency.html`, { waitUntil: "networkidle0" });
    await page.waitForSelector("#global-power-limit");
    await page.type("#global-power-limit", "11");

    async function runAndVerify(count, zeroBased) {
      await page.evaluate((c, z) => {
        window.__sessionCountMode = c;
        window.__zeroBasedIndices = z;
        const btn = [...document.querySelectorAll("button")].find((b) => b.textContent?.includes("Optimize Schedule"));
        btn?.click();
      }, count, zeroBased);
      await page.waitForSelector(`[data-testid="session-card-${count}"]`);

      const cardTitles = await page.$$eval('[data-testid^="session-card-"]', (els) =>
        els.map((el) => el.querySelector("span")?.textContent?.trim()),
      );
      const expectedTitles = Array.from({ length: count }, (_, i) => `Session ${i + 1}`);
      assert.deepEqual(cardTitles, expectedTitles);
      assert.equal(await page.$(`[data-testid="session-card-${count + 1}"]`), null);

      const timelineSessions = await page.$$eval('[data-testid="gantt-session-legend"] > span', (els) =>
        els.map((el) => el.textContent?.trim()),
      );
      assert.deepEqual(timelineSessions, expectedTitles);

      const barCount = await page.$$eval('[data-testid^="gantt-bar-"]', (els) => els.length);
      assert.equal(barCount, count * 2);

      // Verify drilldown numbering for Session 1 and Session N
      await page.click('[data-testid="session-card-1"]');
      await page.waitForSelector('[data-testid="session-drilldown"]');
      const firstHeading = await page.$eval('[data-testid="session-drilldown"] h3', (el) => el.textContent?.trim());
      assert.equal(firstHeading, "Session 1 Detailed Resource Breakdown");

      await page.click(`[data-testid="session-card-${count}"]`);
      const lastHeading = await page.$eval('[data-testid="session-drilldown"] h3', (el) => el.textContent?.trim());
      assert.equal(lastHeading, `Session ${count} Detailed Resource Breakdown`);
    }

    // 1. 9-session CP-SAT schedule (1-based)
    await runAndVerify(9, false);
    // 2. 8-session schedule (1-based)
    await runAndVerify(8, false);
    // 3. 3-session schedule with 0-based backend indices
    await runAndVerify(3, true);
  } finally {
    if (browser) await browser.close();
    if (server) await server.close();
    await rm(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }).catch(() => {});
  }
});
