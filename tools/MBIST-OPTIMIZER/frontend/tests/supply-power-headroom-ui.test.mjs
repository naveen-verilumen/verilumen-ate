// Run with: node --test tests/supply-power-headroom-ui.test.mjs
import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import puppeteer, { createServer } from "./ui-harness/harness.mjs";

const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

const dynamicMemoriesPayload = [
  { memory_id: { value: "MEM_X0" }, controller_id: { value: "CTRL_X0" }, power_domain_id: { value: "PD_X" } },
  { memory_id: { value: "MEM_X1" }, controller_id: { value: "CTRL_X1" }, power_domain_id: { value: "PD_X" } },
  { memory_id: { value: "MEM_Y0" }, controller_id: { value: "CTRL_Y" }, power_domain_id: { value: "PD_Y" } },
  { memory_id: { value: "MEM_Z0" }, controller_id: { value: "CTRL_Z" }, power_domain_id: { value: "PD_Z" } },
];

const harnessModule = `
  import React from "react";
  import { createRoot } from "react-dom/client";
  import "/src/index.css";
  import { PMICAnalytics } from "/src/features/scheduling/analytics/PMICAnalytics.tsx";

  window.__postRequests = [];
  window.__profileRequests = [];
  window.__mode = "active_ok";

  const memories = ${JSON.stringify(dynamicMemoriesPayload)};
  const altMemories = [
    { controller_id: { value: "CTRL_NEW_0" }, power_domain_id: { value: "PD_N0" } },
    { controller_id: { value: "CTRL_NEW_1" }, power_domain_id: { value: "PD_N1" } },
  ];
  const pmicMemories = [
    { memory_id: { value: "PMIC_AON_0" }, controller_id: { value: "CTRL_SEQ_0" }, power_domain_id: { value: "VDD_AON" } },
    { memory_id: { value: "PMIC_AON_1" }, controller_id: { value: "CTRL_SEQ_0" }, power_domain_id: { value: "VDD_AON" } },
    { memory_id: { value: "PMIC_CORE_0" }, controller_id: { value: "CTRL_SRAM_0" }, power_domain_id: { value: "VDD_CORE" } },
    { memory_id: { value: "PMIC_CORE_1" }, controller_id: { value: "CTRL_SRAM_1" }, power_domain_id: { value: "VDD_CORE" } },
    { memory_id: { value: "PMIC_CORE_2" }, controller_id: { value: "CTRL_SRAM_0" }, power_domain_id: { value: "VDD_CORE" } },
    { memory_id: { value: "PMIC_CORE_3" }, controller_id: { value: "CTRL_SRAM_1" }, power_domain_id: { value: "VDD_CORE" } },
    { memory_id: { value: "PMIC_IO_0" }, controller_id: { value: "CTRL_ANA_0" }, power_domain_id: { value: "VDD_IO_ANA" } },
    { memory_id: { value: "PMIC_IO_1" }, controller_id: { value: "CTRL_ANA_0" }, power_domain_id: { value: "VDD_IO_ANA" } },
  ];

  window.fetch = async (url, init) => {
    const u = String(url);
    if (u.includes("/api/memory-profiles/") && u.includes("/memories/")) {
      if (u.includes("PMIC_AON_0")) {
        return new Response(JSON.stringify({
          power_profiles: [{ active_power: { value: 1.8 }, leakage_power: { value: 0.05 } }],
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (u.includes("PMIC_AON_1")) {
        return new Response(JSON.stringify({
          power_profiles: [{ active_power: { value: 0.9 }, leakage_power: { value: 0.19 } }],
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (u.includes("PMIC_CORE_0") || u.includes("PMIC_CORE_1")) {
        return new Response(JSON.stringify({
          power_profiles: [{ active_power: { value: 4.5 }, leakage_power: { value: 0.15 } }],
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (u.includes("PMIC_CORE_2") || u.includes("PMIC_CORE_3")) {
        return new Response(JSON.stringify({
          power_profiles: [{ active_power: { value: 3.0 }, leakage_power: { value: 0.15 } }],
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (u.includes("PMIC_IO_0")) {
        return new Response(JSON.stringify({
          power_profiles: [{ active_power: { value: 2.2 }, leakage_power: { value: 0.04 } }],
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (u.includes("PMIC_IO_1")) {
        return new Response(JSON.stringify({
          power_profiles: [{ active_power: { value: 1.5 }, leakage_power: { value: 0.14 } }],
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      return new Response(JSON.stringify({
        power_profiles: [{ active_power: { value: u.includes("MEM_X") ? 4.5 : 1.5 }, leakage_power: { value: 0.05 } }],
      }), { status: 200, headers: { "Content-Type": "application/json" } });
    }
    if (u.includes("/api/memory-profiles/") && u.endsWith("/memories")) {
      window.__profileRequests.push(u);
      const payload = u.includes("PMIC-7A-SYNTH-V1.2")
        ? pmicMemories
        : u.includes("SOC-NEW-V3")
        ? altMemories
        : memories;
      return new Response(JSON.stringify(payload), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (u.endsWith("/api/scheduling/pmic/scenarios")) {
      return new Response(JSON.stringify([{ scenario_id: "sensitivity_moderate", global_power_cap_mw: 11.0 }]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    const body = init?.body ? JSON.parse(init.body) : null;
    if ((init?.method ?? "GET").toUpperCase() === "POST") {
      window.__postRequests.push({ url: u, body });
    }

    if (window.__mode === "infeasible") {
      return new Response(JSON.stringify({
        algorithm: "cpsat",
        algorithm_type: "exact_optimizer",
        scenario_id: "custom_11.00mw_supply",
        scenario_label: "User Power Limit",
        feasibility_status: "INFEASIBLE",
        solver_status: "INFEASIBLE",
        optimality_claim: "Mathematically proven infeasible.",
        rejection_reason: "Memory MEM_X0 on power supply 'PD_X' requires 4.50 mW active power, exceeding power supply 'PD_X' cap of 3.00 mW.",
        session_count: 0,
        total_makespan_ms: 0,
        total_makespan_us: 0,
        peak_power_mw: 0,
        power_limit_mode: "active",
        sessions: [],
        validation: {
          is_valid: false, complete_coverage: false, zero_omissions: false, zero_duplicates: true,
          controller_exclusivity_satisfied: true, global_power_satisfied: false,
          domain_power_satisfied: true, supply_power_satisfied: false, violations: ["Infeasible"],
        },
        optimization_runtime_s: 0.01,
        theoretical_asynch_lower_bound_ms: 1.0,
        theoretical_serial_baseline_ms: 4.0,
        time_savings_vs_serial_pct: 0,
        supply_power_headroom_mw: {},
        silicon_disclaimer: "Synthetic.",
      }), { status: 200, headers: { "Content-Type": "application/json" } });
    }

    const isTotal = body?.power_limit_mode === "total";
    return new Response(JSON.stringify({
      algorithm: "cpsat",
      algorithm_type: "exact_optimizer",
      scenario_id: isTotal ? "custom_11.00mw_supply_total" : "custom_11.00mw_supply",
      scenario_label: "User Power Limit",
      feasibility_status: "OPTIMAL",
      solver_status: "OPTIMAL",
      optimality_claim: "Proven optimal.",
      rejection_reason: null,
      session_count: 2,
      total_makespan_ms: 3.0,
      total_makespan_us: 3000.0,
      peak_power_mw: 6.5,
      power_limit_mode: isTotal ? "total" : "active",
      peak_total_power_mw: isTotal ? 7.1 : null,
      power_headroom_mw: isTotal ? 3.9 : 4.5,
      supply_power_headroom_mw: isTotal ? { PD_X: 1.4 } : { PD_X: 1.5 },
      supply_peak_active_power_mw: { PD_X: 4.5, PD_Y: 1.2, PD_Z: 0.8 },
      supply_peak_total_power_mw: { PD_X: 4.6, PD_Y: 1.25, PD_Z: 0.85 },
      controller_allocation_summary: { CTRL_X0: 1, CTRL_X1: 1, CTRL_Y: 1, CTRL_Z: 1 },
      sessions: [{
        session_index: 1,
        memory_ids: ["MEM_X0", "MEM_Y0", "MEM_Z0"],
        controller_ids: ["CTRL_X0", "CTRL_Y", "CTRL_Z"],
        power_domains: ["PD_X", "PD_Y", "PD_Z"],
        memory_powers_mw: [4.5, 1.2, 0.8],
        memory_durations_us: [2000, 1000, 500],
        duration_ms: 2.0,
        duration_us: 2000.0,
        total_power_mw: 6.5,
        global_headroom_mw: 4.5,
        domain_power_mw: { PD_X: 4.5, PD_Y: 1.2, PD_Z: 0.8 },
        domain_headroom_mw: {},
      }, {
        session_index: 2,
        memory_ids: ["MEM_X1"],
        controller_ids: ["CTRL_X1"],
        power_domains: ["PD_X"],
        memory_powers_mw: [4.5],
        memory_durations_us: [1000],
        duration_ms: 1.0,
        duration_us: 1000.0,
        total_power_mw: 4.5,
        global_headroom_mw: 6.5,
        domain_power_mw: { PD_X: 4.5 },
        domain_headroom_mw: {},
      }],
      validation: {
        is_valid: true, complete_coverage: true, zero_omissions: true, zero_duplicates: true,
        controller_exclusivity_satisfied: true, global_power_satisfied: true,
        domain_power_satisfied: true, supply_power_satisfied: true, violations: [],
      },
      optimization_runtime_s: 0.02,
      theoretical_asynch_lower_bound_ms: 2.0,
      theoretical_serial_baseline_ms: 4.5,
      time_savings_vs_serial_pct: 33.33,
      silicon_disclaimer: "Synthetic.",
    }), { status: 200, headers: { "Content-Type": "application/json" } });
  };

  const root = createRoot(document.getElementById("root"));
  window.__renderDataset = (architectureVersion, datasetVersion) => {
    root.render(React.createElement(PMICAnalytics, { architectureVersion, datasetVersion }));
  };
  const params = new URLSearchParams(window.location.search);
  window.__renderDataset(
    params.get("arch") || "SOC-ALT-V2",
    params.get("ds") || "2.0.0",
  );
`;

test("PMICAnalytics dynamic supplies, validation, Active/Total modes, headroom table, and dataset switching", async () => {
  const tempDir = await mkdtemp(path.join(os.tmpdir(), "supply-headroom-ui-"));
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
        name: "supply-headroom-harness",
        configureServer(viteServer) {
          viteServer.middlewares.use("/__supply-headroom.html", (_req, res) => {
            res.statusCode = 200;
            res.setHeader("Content-Type", "text/html");
            res.end('<!doctype html><div id="root"></div><script type="module" src="/@id/virtual:supply-headroom-test"></script>');
          });
        },
        resolveId(id) {
          if (id === "virtual:supply-headroom-test") return `\0${id}`;
        },
        load(id) {
          if (id === "\0virtual:supply-headroom-test") return harnessModule;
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
    await page.setViewport({ width: 1280, height: 900 });
    await page.goto(`${baseUrl}/__supply-headroom.html`, { waitUntil: "networkidle0" });

    // 1. Dynamic supplies rendered (PD_X, PD_Y, PD_Z) and no preset auto-selected
    await page.waitForSelector('[data-testid="supply-limit-input-PD_X"]');
    await page.waitForSelector('[data-testid="supply-limit-input-PD_Y"]');
    await page.waitForSelector('[data-testid="supply-limit-input-PD_Z"]');
    assert.equal(await page.$eval("#global-power-limit", (el) => el.value), "");
    assert.equal(await page.$eval('[data-testid="global-preset-11"]', (el) => el.getAttribute("aria-pressed")), "false");

    // Verify exactly ONE global preset and ONE preset per supply
    const globalPresetCount = await page.$$eval('[data-testid^="global-preset-"]', (els) => els.length);
    assert.equal(globalPresetCount, 1);
    await page.waitForSelector('[data-testid="supply-preset-PD_X-9"]');
    for (const s of ["PD_X", "PD_Y", "PD_Z"]) {
      const cnt = await page.$$eval(`[data-testid^="supply-preset-${s}-"]`, (els) => els.length);
      assert.equal(cnt, 1);
    }
    await page.click('[data-testid="global-preset-11"]');
    assert.equal(await page.$eval("#global-power-limit", (el) => el.value), "11");
    assert.equal(await page.$eval('[data-testid="global-preset-11"]', (el) => el.getAttribute("aria-pressed")), "true");
    await page.click('[data-testid="supply-preset-PD_X-9"]');
    assert.equal(await page.$eval('[data-testid="supply-limit-input-PD_X"]', (el) => el.value), "9");
    assert.equal(await page.$eval('[data-testid="supply-preset-PD_X-9"]', (el) => el.getAttribute("aria-pressed")), "true");

    // Clear inputs for validation test
    await page.click('[data-testid="supply-limit-input-PD_X"]', { clickCount: 3 });
    await page.keyboard.press("Backspace");

    // 2. Select CP-SAT single algorithm and test invalid supply limit (-2)
    await page.click('div[role="radio"]:nth-of-type(2)');
    await page.type('[data-testid="supply-limit-input-PD_X"]', "-2");
    await page.evaluate(() => {
      const btn = [...document.querySelectorAll("button")].find((b) => b.textContent?.includes("Optimize Schedule"));
      btn?.click();
    });
    await page.waitForFunction(() => document.body.innerText.includes("Must be a positive number (mW)."));
    assert.equal(await page.evaluate(() => window.__postRequests.length), 0);

    // 3. Valid Active mode request with PD_X=6.0
    await page.focus('[data-testid="supply-limit-input-PD_X"]');
    await page.keyboard.down("Control");
    await page.keyboard.press("a");
    await page.keyboard.up("Control");
    await page.keyboard.press("Backspace");
    await page.type('[data-testid="supply-limit-input-PD_X"]', "6");
    await page.evaluate(() => {
      const btn = [...document.querySelectorAll("button")].find((b) => b.textContent?.includes("Optimize Schedule"));
      btn?.click();
    });
    await page.waitForSelector('[data-testid="supply-headroom-table"]');

    const activeReq = await page.evaluate(() => window.__postRequests[0]);
    assert.equal(activeReq.url, "/api/scheduling/pmic/optimize");
    assert.equal(activeReq.body.power_limit_mw, 11);
    assert.equal(activeReq.body.power_limit_mode, "active");
    assert.deepEqual(activeReq.body.supply_power_caps_mw, { PD_X: 6 });
    assert.equal(activeReq.body.controller_power_caps_mw, undefined);

    const activeText = await page.$eval('[data-testid="supply-headroom-table"]', (el) => el.textContent ?? "");
    assert.match(activeText, /PD_X/);
    assert.match(activeText, /CTRL_X0, CTRL_X1/);
    assert.match(activeText, /6\.00 mW \(Active\)/);
    assert.match(activeText, /4\.500 mW/);
    assert.match(activeText, /\+1\.500 mW/);

    // 4. Switch to Total Power Limit mode and verify Total Power & Headroom display
    await page.evaluate(() => {
      const btn = [...document.querySelectorAll("button")].find((b) => b.textContent?.includes("Total Power Limit"));
      btn?.click();
    });
    await page.evaluate(() => {
      const btn = [...document.querySelectorAll("button")].find((b) => b.textContent?.includes("Optimize Schedule"));
      btn?.click();
    });
    await page.waitForFunction(() => document.body.innerText.includes("4.600 mW"));
    const totalReq = await page.evaluate(() => window.__postRequests[1]);
    assert.equal(totalReq.body.power_limit_mode, "total");
    const totalText = await page.$eval('[data-testid="supply-headroom-table"]', (el) => el.textContent ?? "");
    assert.match(totalText, /6\.00 mW \(Total\)/);
    assert.match(totalText, /4\.600 mW/);
    assert.match(totalText, /\+1\.400 mW/);

    // 5. Infeasible schedule shows supply-specific rejection reason
    await page.evaluate(() => { window.__mode = "infeasible"; });
    await page.evaluate(() => {
      const btn = [...document.querySelectorAll("button")].find((b) => b.textContent?.includes("Optimize Schedule"));
      btn?.click();
    });
    await page.waitForFunction(() => document.body.innerText.includes("exceeding power supply 'PD_X' cap of 3.00 mW"));

    // 6. Verify initial profile request used SOC-ALT-V2/2.0.0 and switching datasets clears stale results
    const firstProfReq = await page.evaluate(() => window.__profileRequests[0]);
    assert.equal(firstProfReq, "/api/memory-profiles/SOC-ALT-V2/2.0.0/memories");

    await page.evaluate(() => { window.__renderDataset("SOC-NEW-V3", "3.0.0"); });
    await page.waitForSelector('[data-testid="supply-limit-input-PD_N0"]');
    await page.waitForSelector('[data-testid="supply-limit-input-PD_N1"]');
    assert.equal(await page.$('[data-testid="supply-limit-input-PD_X"]'), null);
    assert.equal(await page.$('[data-testid="supply-headroom-table"]'), null);
    const bodyAfterSwitch = await page.evaluate(() => document.body.innerText);
    assert.doesNotMatch(bodyAfterSwitch, /exceeding power supply 'PD_X'/);
    const secondProfReq = await page.evaluate(() => window.__profileRequests[1]);
    assert.equal(secondProfReq, "/api/memory-profiles/SOC-NEW-V3/3.0.0/memories");
    assert.equal(await page.$eval('[data-testid="supply-limit-input-PD_N0"]', (el) => el.value), "");

    // 7. Switching to PMIC-7A-SYNTH-V1.2 prepopulates default supply limits, displays modeled demand separately, and handles page reload cleanly
    await page.goto(`${baseUrl}/__supply-headroom.html?arch=PMIC-7A-SYNTH-V1.2&ds=1.0.0-generated-v1.2`, {
      waitUntil: "networkidle0",
    });
    await page.waitForSelector('[data-testid="supply-limit-input-VDD_AON"]');
    await page.waitForSelector('[data-testid="supply-preset-VDD_AON-1.99"]');
    await page.waitForSelector('[data-testid="supply-preset-VDD_CORE-9.3"]');
    await page.waitForSelector('[data-testid="supply-preset-VDD_IO_ANA-2.34"]');

    const supplySectionText = await page.$eval('[data-testid="supply-power-limits-section"]', (el) => el.textContent ?? "");
    assert.match(supplySectionText, /Configured Limit/);
    assert.match(supplySectionText, /Modeled Peak Demand \(Total\):/);
    assert.match(supplySectionText, /1\.99 mW/);
    assert.match(supplySectionText, /9\.3 mW/);
    assert.match(supplySectionText, /2\.34 mW/);

    assert.equal(await page.$eval('[data-testid="supply-limit-input-VDD_AON"]', (el) => el.value), "2.0");
    assert.equal(await page.$eval('[data-testid="supply-limit-input-VDD_CORE"]', (el) => el.value), "10.0");
    assert.equal(await page.$eval('[data-testid="supply-limit-input-VDD_IO_ANA"]', (el) => el.value), "2.5");
    assert.equal(await page.$eval('[data-testid="supply-preset-VDD_CORE-9.3"]', (el) => el.getAttribute("aria-pressed")), "false");

    await page.focus('[data-testid="supply-limit-input-VDD_CORE"]');
    await page.keyboard.down("Control");
    await page.keyboard.press("a");
    await page.keyboard.up("Control");
    await page.keyboard.press("Backspace");
    await page.type('[data-testid="supply-limit-input-VDD_CORE"]', "6.5");
    assert.equal(await page.$eval('[data-testid="supply-limit-input-VDD_CORE"]', (el) => el.value), "6.5");
    // Modeled demand remains unchanged and unhighlighted after editing configured limit
    assert.equal(await page.$eval('[data-testid="supply-preset-VDD_CORE-9.3"]', (el) => el.textContent?.trim()), "9.3 mW");
    assert.equal(await page.$eval('[data-testid="supply-preset-VDD_CORE-9.3"]', (el) => el.getAttribute("aria-pressed")), "false");

    // Clicking modeled peak demand chip populates the configured limit cleanly
    await page.click('[data-testid="supply-preset-VDD_CORE-9.3"]');
    assert.equal(await page.$eval('[data-testid="supply-limit-input-VDD_CORE"]', (el) => el.value), "9.3");
    assert.equal(await page.$eval('[data-testid="supply-preset-VDD_CORE-9.3"]', (el) => el.getAttribute("aria-pressed")), "true");

    // Full page reload re-hydrates defaults cleanly from API without stale values
    await page.reload({ waitUntil: "networkidle0" });
    await page.waitForSelector('[data-testid="supply-preset-VDD_CORE-9.3"]');
    assert.equal(await page.$eval('[data-testid="supply-limit-input-VDD_AON"]', (el) => el.value), "2.0");
    assert.equal(await page.$eval('[data-testid="supply-limit-input-VDD_CORE"]', (el) => el.value), "10.0");
    assert.equal(await page.$eval('[data-testid="supply-limit-input-VDD_IO_ANA"]', (el) => el.value), "2.5");
    assert.equal(await page.$eval('[data-testid="supply-preset-VDD_CORE-9.3"]', (el) => el.getAttribute("aria-pressed")), "false");
  } finally {
    if (browser) await browser.close();
    if (server) await server.close();
    await rm(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }).catch(() => {});
  }
});
