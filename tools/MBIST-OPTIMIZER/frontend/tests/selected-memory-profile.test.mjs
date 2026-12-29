// Run with: node --test tests/selected-memory-profile.test.mjs
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import puppeteer, { createServer } from "./ui-harness/harness.mjs";

const PROFILE = "dialog[open]";
const SCHEDULE_DETAILS = '[aria-label="Scheduled task details"]';
const CLOSE = 'button[aria-label="Close memory profile"]';
const ARCH = "PMIC-7A-SYNTH-V1.2";
const DATASET = "1.0.0-generated-v1.2";
const ENDPOINT = `/api/memory-profiles/${ARCH}/${DATASET}/memories`;
const IDs = ["MEM_SRAM_B0", "MEM_TRIM_RF0__P01", "MEM_SRAM_B4", "UNMAPPED__P01"];

function field(value, unit = null) {
  return { value, unit, availability: "KNOWN", provenance: "SYNTHETIC", reason: null };
}

function profile(memoryId, memoryType = "SRAM_SP", words = field(2048, "word")) {
  return {
    memory: {
      memory_id: field(memoryId),
      memory_type: field(memoryType),
      word_width: field(32, "bit/word"),
      words,
      capacity_bits: field(65536, "bit"),
      functional_ports: field(2, "port"),
      test_ports: field(1, "port"),
      test_clock: field(25, "MHz"),
      power_domain_id: field("VDD_CATALOG"),
      controller_id: field("CTRL_CATALOG_ONLY"),
      bitcell: field("6T"),
    },
    architecture: {
      architecture_version: field(ARCH),
      dataset_version: field(DATASET),
      chip_family: field("PMIC-7A"),
    },
    // These are catalog values, deliberately different from the schedule.
    controller: {
      controller_id: field("CTRL_CATALOG_ONLY"),
      supported_algorithm_ids: field(["MARCH_C_MINUS", "MARCH_SS", "MATS_PLUS"]),
      provisional_algorithm_ids: field(["MARCH_LR"]),
      bira_supported: field(false),
    },
    algorithms: Object.fromEntries(["MARCH_C_MINUS", "MARCH_SS", "MATS_PLUS", "MARCH_LR"].map((id) => [id, {
      algorithm_id: field(id),
      catalog_qualification: field(id === "MARCH_LR" ? "PROVISIONAL_UNQUALIFIED" : "QUALIFIED_BASELINE"),
      sequence: field("{w0}; {r0, w1}"),
    }])),
    timing: [
      { algorithm_id: field("MARCH_C_MINUS"), total_cycles: field(999, "cycle"), duration: field(999, "us") },
      {
        algorithm_id: field("MARCH_SS"),
        total_cycles: field(90112, "cycle"),
        duration: field(3604.48, "us"),
        background_count: field(2, "background"),
      },
    ],
    power_profiles: [{
      active_power: {
        ...field(4.5, "mW"),
        sources: [{ path: "catalog/power.csv", locator: "mode=mbist", source_unit: "mW" }],
      },
      leakage_power: field(0.1, "mW"),
      nominal_voltage: { ...field(1.2, "V"), provenance: "ENGINEERING_SPECIFIED" },
      peak_current: field(4.09, "mA"),
      power_density: field(22.5, "mW/mm2"),
      test_mode: field("MARCH_SS_NOMINAL"),
    }],
  };
}

const sessions = IDs.map((memoryId, index) => ({
  session_index: index + 1,
  memory_ids: [memoryId],
  controller_ids: ["CTRL_SCHEDULE"],
  power_domains: ["VDD_TEST"],
  memory_powers_mw: [3.2],
  memory_durations_us: [1250],
  duration_ms: 1.25,
  total_power_mw: 3.2,
  global_headroom_mw: 4.8,
}));

const harness = `
  import React from "react";
  import { createRoot } from "react-dom/client";
  import "/src/index.css";
  import { ScheduleVisualizationPanel } from "/src/features/scheduling/analytics/ScheduleVisualizationPanel.tsx";
  window.requests = [];
  window.fetch = (url, { signal }) => new Promise((resolve, reject) => window.requests.push({ url, signal, resolve, reject }));
  createRoot(document.getElementById("root")).render(React.createElement(ScheduleVisualizationPanel, {
    executionMode: "single",
    resultKey: "test",
    algorithmCode: "FF",
    powerLimitMw: 8,
    comparison: null,
    tasks: [{ task_id: "${IDs[1]}", parent_memory_id: "MEM_TRIM_RF0" }],
    schedule: {
      algorithm: "first_fit",
      algorithm_type: "heuristic",
      total_makespan_ms: 5,
      session_count: 4,
      peak_power_mw: 3.2,
      feasibility_status: "FEASIBLE",
      validation: { is_valid: true, violations: [] },
      sessions: ${JSON.stringify(sessions)}
    }
  }));
`;

test("selected scheduling memory uses catalog metadata without replacing schedule data", { timeout: 60000 }, async (t) => {
  const cacheDir = await mkdtemp(path.join(os.tmpdir(), "mbist-profile-ui-"));
  let server;
  let browser;
  t.after(async () => {
    try {
      await browser?.close();
    } finally {
      try {
        await server?.close();
      } finally {
        await rm(cacheDir, { recursive: true, force: true });
      }
    }
  });
  server = await createServer({
    root: fileURLToPath(new URL("../", import.meta.url)),
    configFile: false,
    cacheDir,
    logLevel: "error",
    server: { host: "localhost", port: 0 },
    optimizeDeps: { include: ["react", "react-dom", "react-dom/client", "react/jsx-runtime", "recharts"] },
    plugins: [{
      name: "test-selected-memory-profile",
      configureServer({ middlewares }) {
        middlewares.use("/__memory_profile_test.html", (_req, res) => {
          res.setHeader("Content-Type", "text/html");
          res.end('<!doctype html><div id="root"></div><script type="module" src="/@id/virtual:memory-profile-test"></script>');
        });
      },
      resolveId(id) {
        if (id === "virtual:memory-profile-test") return `\0${id}`;
      },
      load(id) {
        if (id === "\0virtual:memory-profile-test") return harness;
      },
    }],
  });
  await server.listen();
  const url = `http://localhost:${server.httpServer.address().port}/__memory_profile_test.html`;
  const installedChrome = await puppeteer.executablePath("chrome").catch(() => undefined);
  const executablePath = process.env.PUPPETEER_EXECUTABLE_PATH ??
    (installedChrome && existsSync(installedChrome) ? installedChrome : undefined);
  browser = await puppeteer.launch({ executablePath, defaultViewport: { width: 1200, height: 800 } });
  const page = await browser.newPage();
  const loadErrors = [];
  page.on("pageerror", (error) => loadErrors.push(error.message));
  page.on("response", (response) => {
    if (response.status() >= 400) loadErrors.push(`${response.status()} ${response.url()}`);
  });

  const button = (index) => `button[aria-label="${IDs[index]} on CTRL_SCHEDULE, session ${index + 1}"]`;
  async function setup() {
    loadErrors.length = 0;
    assert.equal((await page.goto(url))?.status(), 200);
    try {
      await page.waitForSelector(button(0), { timeout: 10000 });
    } catch (error) {
      throw new Error(`The scheduling fixture did not render: ${loadErrors.join("; ")}`, { cause: error });
    }
    assert.equal(await page.evaluate(() => window.requests.length), 0);
    assert.equal(await page.$(PROFILE), null);
  }
  async function select(index, requestIndex, memoryId) {
    await page.click(button(index));
    await page.waitForSelector(PROFILE);
    await page.waitForFunction((i) => Boolean(window.requests[i]), {}, requestIndex);
    const url = await page.evaluate((i) => window.requests[i].url, requestIndex);
    assert.equal(url, `${ENDPOINT}/${encodeURIComponent(memoryId)}?include_catalog=true`);
  }
  async function respond(index, body, status = 200) {
    await page.evaluate((i, json, statusCode) => {
      window.requests[i].resolve(new Response(JSON.stringify(json), { status: statusCode }));
    }, index, body, status);
  }
  async function profileText(text) {
    await page.waitForFunction((selector, value) => document.querySelector(selector)?.textContent.includes(value),
      {}, PROFILE, text);
    return page.$eval(PROFILE, (node) => node.textContent);
  }
  async function chartText() {
    return page.evaluate(() => Array.from(document.querySelectorAll("section"))
      .filter((section) => ["Algorithm comparison", "Controller utilization"].includes(section.querySelector("h2")?.textContent))
      .map((section) => section.textContent));
  }
  async function close() {
    await page.click(`${PROFILE} ${CLOSE}`);
    await page.waitForSelector(PROFILE, { hidden: true });
  }

  await t.test("task click shows three full-width sections without algorithm declarations or schedule changes", async () => {
    await setup();
    const chartsBefore = await chartText();
    await select(0, 0, IDs[0]);
    await profileText("Loading catalog metadata");
    await respond(0, profile(IDs[0]));
    const text = await profileText("65536 bits");
    const sections = await page.$$eval(`${PROFILE} section`, (nodes) =>
      nodes.map((node) => [node.querySelector("h4").textContent, node.textContent]));
    assert.deepEqual(sections.map(([heading]) => heading),
      ["Memory Overview", "Architecture", "Timing & Power"]);
    for (const [index, values] of [
      [0, ["Memory typeSRAM_SP", "Width32 bits/word", "Depth2048 words", "Capacity65536 bits", "Test clock25 MHz"]],
      [1, [ARCH, DATASET, "Controller IDCTRL_CATALOG_ONLY", "Power domainVDD_CATALOG", "Bitcell6T", "Functional ports2 ports", "Test ports1 port"]],
      [2, ["March SS timing", "Duration3604.48 µs", "Cycles90112 cycles", "Backgrounds2 backgrounds", "Active power4.5 mW",
        "Leakage0.1 mW", "Voltage1.2 V", "Peak current4.09 mA", "Power density22.5 mW/mm2", "MARCH_SS_NOMINAL"]],
    ]) values.forEach((value) => assert.ok(sections[index][1].includes(value), value));
    assert.match(text, /Synthetic catalog.*not hardware measurements/s);
    assert.doesNotMatch(text, /MBIST Capabilities|March C[−-]|March SS(?! timing)|MATS\+|March LR|Qualified baseline|Provisional/);
    assert.doesNotMatch(text, /999 cycles|999 µs|Data Quality|Provenance|Sources|catalog\/power\.csv|Engineering-specified|\{r0, w1\}/);
    assert.equal(await page.$(`${PROFILE} details`), null);
    const layout = await page.$eval(PROFILE, (dialog) => {
      const sections = [...dialog.querySelectorAll("section")];
      const cards = [...sections[0].querySelectorAll(":scope > dl > div")];
      const architecture = [...sections[1].querySelectorAll(":scope > dl > div")];
      return {
        width: dialog.offsetWidth,
        verticalOverflow: dialog.scrollHeight - dialog.clientHeight,
        sectionWidths: sections.map((section) => section.offsetWidth),
        overviewRows: new Set(cards.map((card) => card.offsetTop)).size,
        architectureRows: new Set(architecture.map((field) => field.offsetTop)).size,
        cardCount: cards.length,
      };
    });
    assert.ok(layout.width > 768);
    assert.ok(layout.verticalOverflow <= 1, "full desktop profile fits without scrolling");
    assert.equal(layout.cardCount, 5);
    assert.equal(layout.overviewRows, 1, "wide modal shows all five metrics in one row");
    assert.equal(layout.architectureRows, 1, "architecture uses the freed space");
    assert.deepEqual(layout.sectionWidths, Array(3).fill(layout.sectionWidths[0]));
    const scheduleText = await page.$eval(SCHEDULE_DETAILS, (node) => node.textContent);
    assert.match(scheduleText, /CTRL_SCHEDULE.*Duration1\.25 ms.*Memory power3\.2 mW/s);
    assert.doesNotMatch(scheduleText, /CTRL_CATALOG_ONLY|3604\.48|4\.5 mW/);
    await close();
    assert.equal(await page.$eval(button(0), (node) => node === document.activeElement), true);
    assert.deepEqual(await chartText(), chartsBefore);
  });

  await t.test("Escape cancels a pending request; a partition uses only its explicit parent ID", async () => {
    await setup();
    await select(0, 0, IDs[0]);
    await page.keyboard.press("Escape");
    await page.waitForSelector(PROFILE, { hidden: true });
    await select(1, 1, "MEM_TRIM_RF0");
    assert.equal(await page.evaluate(() => window.requests[0].signal.aborted), true);
    const parent = profile("MEM_TRIM_RF0", "RF_2P", {
      value: null, unit: "word", availability: "UNKNOWN", provenance: "UNKNOWN", reason: "Depth is missing.",
    });
    parent.power_profiles[0].peak_current = {
      value: null, unit: "mA", availability: "UNKNOWN", provenance: "UNKNOWN", reason: "Peak current not recorded.",
    };
    await respond(1, parent);
    await respond(0, profile(IDs[0]));
    const text = await profileText("RF_2P");
    assert.match(text, /Parent memory profile: MEM_TRIM_RF0/);
    assert.ok(text.includes(`Scheduled task: ${IDs[1]}`));
    assert.doesNotMatch(text, /SRAM_SP|Depth|Peak current|Unknown|2048 words/);
    assert.match(await page.$eval(SCHEDULE_DETAILS, (node) => node.textContent),
      /MEM_TRIM_RF0__P01.*CTRL_SCHEDULE/s);
  });

  await t.test("uses subdued empty states when timing and power are unavailable and fits a narrow viewport", async () => {
    const originalViewport = page.viewport();
    try {
      await page.setViewport({ width: 390, height: 720 });
      await setup();
      await select(0, 0, IDs[0]);
      const sparse = profile(IDs[0]);
      sparse.timing = sparse.timing.slice(0, 1); // A different March record is not a timing fallback.
      sparse.power_profiles = [];
      await respond(0, sparse);
      const text = await profileText("No March SS timing available.");
      assert.match(text, /No power characteristics available/);
      assert.doesNotMatch(text, /999 cycles|999 µs|Active power/);
      const { width, height, scrollWidth, clientWidth } = await page.$eval(PROFILE, (dialog) => ({
        width: dialog.offsetWidth, height: dialog.offsetHeight, scrollWidth: dialog.scrollWidth, clientWidth: dialog.clientWidth,
      }));
      assert.ok(width < 390 && height <= 648, `dialog size: ${width}×${height}`);
      assert.ok(scrollWidth <= clientWidth, "dialog does not scroll horizontally");
      await close();
    } finally {
      await page.setViewport(originalViewport);
    }
  });

  await t.test("keeps schedule details on API failures and never guesses a missing parent ID", async () => {
    await setup();
    await select(2, 0, IDs[2]);
    await respond(0, { detail: "Offline" }, 503);
    await profileText("Catalog metadata unavailable");
    await close();
    await select(3, 1, IDs[3]);
    await respond(1, { detail: "Not found" }, 404);
    await profileText("Catalog metadata unavailable");
    assert.match(await page.$eval(SCHEDULE_DETAILS, (node) => node.textContent),
      /UNMAPPED__P01.*CTRL_SCHEDULE.*Duration1\.25 ms/s);
    await close();
    await select(2, 2, IDs[2]);
    await page.evaluate(() => window.requests[2].reject(new TypeError("fetch failed")));
    await profileText("Catalog metadata unavailable");
    await close();
    assert.equal(await page.evaluate(() => window.requests.length), 3);
    assert.deepEqual(loadErrors, []);
  });

  await t.test("rejects a response for a different memory or snapshot", async () => {
    await setup();
    await select(0, 0, IDs[0]);
    await respond(0, profile(IDs[2]));
    await profileText("Catalog metadata unavailable");
    await close();
    await select(0, 1, IDs[0]);
    const wrongVersion = profile(IDs[0]);
    wrongVersion.architecture.dataset_version = field("different-snapshot");
    await respond(1, wrongVersion);
    await profileText("Catalog metadata unavailable");
  });
});
