// Run with: node --test tests/experimental-mbist-profile.test.mjs
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import puppeteer, { createServer } from "./ui-harness/harness.mjs";

const ENDPOINT = "/api/memory-profiles/PMIC-7A-SYNTH-V1.2/1.0.0-generated-v1.2/memories";
const METADATA = '[aria-label="Synthetic PMIC catalog metadata"]';
const ROW = 'table tbody tr[role="button"]';
const IDS = ["MEM_SRAM_B0", "NONE_FAULT_FREE", "SRAM_SP", "mem_sram_b0", "MEM_UNMAPPED", "MEM_AMBIGUOUS", ""];
const events = IDS.map((memoryId, index) => ({
  event_id: `EVENT-${index}`,
  die_id: `DIE-${index}`,
  lot_id: "LOT-A",
  wafer_id: 1,
  memory_id: memoryId,
  memory_type: "SRAM_SP",
  words: 128,
  word_width: 8,
  fault_class: index === 0 ? "STUCK_AT" : "OTHER",
  march_algorithm_name: "March C-",
  failure_address: 81,
  failing_bit: 2,
  bit_location: "word bit",
  injected_aggressor_address: null,
  march_operation: "r0",
  march_element_index: 1,
  expected_state: 0,
  observed_state: 1,
  event_status: "INJECTED",
  detection_claim: "NONE",
  provenance: "SYNTHETIC",
  physical_silicon_qualification: "NOT_QUALIFIED",
}));

const known = (value, unit = null) => ({ value, unit, availability: "KNOWN", provenance: "SYNTHETIC", reason: null });
const catalogMemory = (id, wordWidth = 32) => ({
  memory_id: known(id),
  memory_type: known("SRAM_SP"),
  word_width: known(wordWidth, "bit/word"),
  words: known(2048, "word"),
  capacity_bits: {
    value: null, unit: "bit", availability: "UNKNOWN", provenance: "UNKNOWN", reason: "Capacity not declared.",
  },
});

const harness = `
  import React from "react";
  import { createRoot } from "react-dom/client";
  import "/src/index.css";
  import { ExperimentalMbistSection } from "/src/features/fault_risk/ExperimentalMbistSection.tsx";
  window.requests = [];
  window.fetch = (url, { signal }) => new Promise((resolve, reject) => {
    window.requests.push({ url, signal, resolve, reject });
  });
  const allEvents = ${JSON.stringify(events)};
  const events = location.search ? allEvents.slice(1, 4) : allEvents;
  events.forEach(Object.freeze);
  Object.freeze(events);
  const report = { events, summary: { injected_events: events.length } };
  createRoot(document.getElementById("root")).render(
    React.createElement(ExperimentalMbistSection, { report, loading: false, error: null })
  );
`;

test("experimental MBIST profile enrichment is display-only", { timeout: 60000 }, async (t) => {
  const cacheDir = await mkdtemp(path.join(os.tmpdir(), "mbist-event-profile-ui-"));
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
      name: "test-experimental-mbist-profile",
      configureServer({ middlewares }) {
        middlewares.use("/__event_profile_test.html", (_req, res) => {
          res.setHeader("Content-Type", "text/html");
          res.end('<!doctype html><div id="root"></div><script type="module" src="/@id/virtual:event-profile-test"></script>');
        });
      },
      resolveId(id) {
        if (id === "virtual:event-profile-test") return `\0${id}`;
      },
      load(id) {
        if (id === "\0virtual:event-profile-test") return harness;
      },
    }],
  });
  await server.listen();
  const url = `http://localhost:${server.httpServer.address().port}/__event_profile_test.html`;
  const installedChrome = await puppeteer.executablePath("chrome").catch(() => undefined);
  const executablePath = process.env.PUPPETEER_EXECUTABLE_PATH ??
    (installedChrome && existsSync(installedChrome) ? installedChrome : undefined);
  browser = await puppeteer.launch({ executablePath });
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));

  async function setup(query = "") {
    errors.length = 0;
    assert.equal((await page.goto(url + query))?.status(), 200);
    await page.waitForSelector(ROW, { timeout: 10000 });
    if (!query) {
      await page.waitForFunction(() => window.requests.length > 0);
      assert.deepEqual(await page.evaluate(() => window.requests.map(({ url }) => url)), [ENDPOINT]);
    }
  }
  function cells() {
    return page.$$eval(ROW, (rows) => rows.map((row) => [...row.cells].map((cell) => cell.textContent.trim())));
  }
  function respond(body, status = 200) {
    return page.evaluate(async (json, code) => {
      window.requests[0].resolve(new Response(JSON.stringify(json), { status: code }));
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    }, body, status);
  }
  async function checkEventDetail() {
    await page.$eval(ROW, (node) => node.click());
    await page.waitForFunction(() => document.body.textContent.includes("EVENT-0"));
    const text = await page.$eval("body", (node) => node.textContent);
    assert.match(text, /March scenario label: March C-\. This label is not a detection result\./);
    assert.match(text, /Address81.*Bit2.*Expected0.*Observed1/);
  }

  await t.test("adds all four fields only to an exact, unambiguous ID match", async () => {
    await setup();
    const before = await cells();
    assert.deepEqual(before.map((row) => row[2]), IDS);
    const donutBefore = await page.$eval("[data-testid=memory-event-donut]", (node) => node.textContent);
    await respond([
      catalogMemory(IDS[0]),
      catalogMemory(IDS[1]),
      catalogMemory(IDS[2]),
      catalogMemory(IDS[3]),
      catalogMemory(IDS[5]),
      catalogMemory(IDS[5], 64),
      catalogMemory(IDS[6]),
    ]);
    await page.waitForSelector(METADATA);
    assert.equal((await page.$$(METADATA)).length, 1);
    const text = await page.$eval(METADATA, (node) => node.textContent);
    assert.match(text, /Synthetic PMIC catalog · no hardware measurements/);
    assert.match(text, /Memory typeSRAM_SPKnown · Synthetic model/);
    assert.match(text, /Width32 bits\/wordKnown · Synthetic model/);
    assert.match(text, /Depth2048 wordsKnown · Synthetic model/);
    assert.match(text, /Capacity—Unknown · Unknown provenanceCapacity not declared\./);

    const after = await cells();
    assert.ok(after[0][2].startsWith(IDS[0]));
    assert.deepEqual(after[0].filter((_, column) => column !== 2), before[0].filter((_, column) => column !== 2));
    assert.deepEqual(after.slice(1), before.slice(1));
    assert.equal(await page.$eval("[data-testid=memory-event-donut]", (node) => node.textContent), donutBefore);
    assert.match(await page.$eval("body", (node) => node.textContent), /7 of 7 injected events/);
    await checkEventDetail();

    const memoryFilter = await page.evaluateHandle(() => [...document.querySelectorAll("label")]
      .find((label) => label.firstChild?.textContent === "Memory").querySelector("select"));
    await memoryFilter.asElement().select(IDS[4]);
    await page.waitForFunction(() => document.body.textContent.includes("1 of 7 injected events"));
    assert.deepEqual(await cells(), [before[4]]);
    assert.equal(await page.$(METADATA), null);
    assert.equal(await page.evaluate(() => window.requests.length), 1);
    assert.deepEqual(errors, []);
  });

  await t.test("keeps event data and interactions when the service returns 503 or rejects", async () => {
    for (const fail of [
      () => respond({ detail: "Offline" }, 503),
      () => page.evaluate(() => window.requests[0].reject(new TypeError("fetch failed"))),
    ]) {
      await setup();
      const before = await cells();
      await fail();
      await checkEventDetail();
      assert.deepEqual(await cells(), before);
      assert.equal(await page.$(METADATA), null);
      assert.match(await page.$eval("body", (node) => node.textContent), /7 of 7 injected events/);
      assert.deepEqual(errors, []);
    }
  });

  await t.test("does not fetch profiles for sentinel, type-label or wrong-case-only reports", async () => {
    await setup("?noCandidates");
    assert.deepEqual((await cells()).map((row) => row[2]), IDS.slice(1, 4));
    assert.equal(await page.evaluate(() => window.requests.length), 0);
    assert.equal(await page.$(METADATA), null);
    assert.deepEqual(errors, []);
  });
});
