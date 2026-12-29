import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "../App";
import { analysis, catalog, defaults, invalidPins, jobDone } from "./fixtures";

const calls: { url: string; init?: RequestInit }[] = [];
function mock(over: Record<string, () => unknown> = {}) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const key = Object.keys(over).find((k) => url.startsWith(k));
    const body = key ? over[key]() : url.startsWith("/api/config") ? defaults : url.startsWith("/api/analyze") ? analysis
      : url.startsWith("/api/jobs") ? jobDone : url.startsWith("/api/pinlist") ? invalidPins
      : url.startsWith("/api/pinmap") ? { total: 1, page: 1, page_size: 50, rows: [{ Site: "S1", Pin_Name: "DAC_OUT0", Card: "AWG8_1" }] } : {};
    return { ok: true, status: 200, json: async () => body };
  }));
}
const go = (name: RegExp) => fireEvent.click(screen.getByRole("button", { name }));
beforeEach(() => { calls.length = 0; mock(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("loads defaults and shows the project page with board requirements", async () => {
  render(<App />);
  expect(await screen.findByText("FCBGA-210", { selector: "td" })).toBeTruthy();
  expect(screen.getByText(/Board requirements/)).toBeTruthy();
  expect(calls[0].url).toBe("/api/config/defaults");
});

it("shows pin-list errors in the error colour after an upload", async () => {
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/2 Pin-list upload/);
  fireEvent.change(screen.getByLabelText("Pin list file"), { target: { files: [new File(["x"], "bad.csv")] } });
  expect(await screen.findByText(/Duplicate pin definition/)).toBeTruthy();
  expect(screen.getAllByText("ERROR")[0].className).toContain("text-fail");
  expect(screen.getByText("source: live")).toBeTruthy();
});

it("edits a card capacity and sends only the changed value as an override", async () => {
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/3 Tester resources/);
  fireEvent.change(screen.getByLabelText("DIG200 Channels_per_Card"), { target: { value: "64" } });
  expect(screen.getAllByText("assumption").length).toBeGreaterThan(0);
  go(/4 Results/); fireEvent.click(screen.getByRole("button", { name: "Run configurator" }));
  await screen.findByText("FEASIBLE");
  const body = JSON.parse(String(calls.find((c) => c.url === "/api/analyze")!.init!.body));
  expect(body.card_overrides).toEqual({ DIG200: { Channels_per_Card: 64 } });
  expect(body.target_sites).toBe(8); expect(body.scenario).toBe("target"); expect(body.inventory).toBeUndefined();
});

it("runs the configurator, shows counts, then the advisor result and merged risks", async () => {
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/4 Results/); fireEvent.click(screen.getByRole("button", { name: "Run configurator" }));
  expect(await screen.findByText("FEASIBLE")).toBeTruthy();
  expect(screen.getByText("Recommended sites").nextSibling?.textContent).toBe("8");
  expect(screen.getByText(/Independent verifier/)).toBeTruthy();
  fireEvent.click(screen.getByRole("tab", { name: "Risk flags" }));
  expect(await screen.findByText("[advisor] Socket life")).toBeTruthy();
  const sev = screen.getAllByText(/^(High|Medium|Low)$/).map((e) => e.textContent);
  expect(sev).toEqual(["High", "Medium", "Low"]);                                 // sorted High, Medium, Low
  fireEvent.click(screen.getByRole("tab", { name: "Advisor recommendations" }));
  expect(await screen.findByText("layers 24")).toBeTruthy();
});

it("shows an indeterminate progress bar while the advisor job runs", async () => {
  mock({ "/api/jobs": () => ({ job_id: "b", status: "running", cached: false, result: null, error: null }) });
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/4 Results/); fireEvent.click(screen.getByRole("button", { name: "Run configurator" })); await screen.findByText("FEASIBLE");
  fireEvent.click(screen.getByRole("tab", { name: "Advisor recommendations" }));
  expect(await screen.findByRole("progressbar")).toBeTruthy();
});

it("shows a failed advisor job and an API error message", async () => {
  mock({ "/api/jobs": () => ({ job_id: "b", status: "failed", cached: false, result: null, error: "ValueError: boom" }) });
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/4 Results/); fireEvent.click(screen.getByRole("button", { name: "Run configurator" })); await screen.findByText("FEASIBLE");
  fireEvent.click(screen.getByRole("tab", { name: "Advisor recommendations" }));
  expect(await screen.findByText(/Advisor failed: ValueError: boom/)).toBeTruthy();
});

it("pages the pin map by site and offers the report download", async () => {
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/4 Results/); fireEvent.click(screen.getByRole("button", { name: "Run configurator" })); await screen.findByText("FEASIBLE");
  expect(await screen.findByText("DAC_OUT0")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Site filter"), { target: { value: "S3" } });
  await waitFor(() => expect(calls.some((c) => c.url.includes("site=S3"))).toBe(true));
  go(/5 Engineering report/);
  const a = screen.getByText("Download Excel report") as HTMLAnchorElement;
  expect(a.getAttribute("href")).toBe(`/api/report/${analysis.run_id}`);
});

it("sends the installed inventory when the scenario is Installed", async () => {
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  fireEvent.change(screen.getByLabelText("Scenario"), { target: { value: "installed" } });
  go(/4 Results/); fireEvent.click(screen.getByRole("button", { name: "Run configurator" })); await screen.findByText("FEASIBLE");
  const body = JSON.parse(String(calls.find((c) => c.url === "/api/analyze")!.init!.body));
  expect(body.scenario).toBe("installed"); expect(body.inventory).toEqual({ DIG200: 2, DPS_HC: 4 });
});

it("shows a data-confidence badge per card and the card spec catalog with its sources", async () => {
  mock({ "/api/catalog": () => catalog });
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/3 Tester resources/);
  expect(await screen.findByText("B · SRC_DEMO")).toBeTruthy();
  expect(screen.getByText("C").className).toContain("text-cyan");
  expect(await screen.findByText("Card spec catalog")).toBeTruthy();
  expect(screen.getByText("LBC demo dataset")).toBeTruthy();
  expect(calls.some((c) => c.url === "/api/catalog?profile=default")).toBe(true);
});

it("sends the chosen card preference and ganging ranking only when they differ from the defaults", async () => {
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  fireEvent.change(screen.getByLabelText("Digital card preference"), { target: { value: "spare_first" } });
  fireEvent.change(screen.getByLabelText("DPS ganging ranking"), { target: { value: "cost" } });
  go(/4 Results/); fireEvent.click(screen.getByRole("button", { name: "Run configurator" }));
  await screen.findByText("FEASIBLE");
  const body = JSON.parse(String(calls.find((c) => c.url === "/api/analyze")!.init!.body));
  expect(body.card_strategy).toBe("spare_first"); expect(body.gang_rank).toBe("cost"); expect(body.catalog_profile).toBeUndefined();
});

it("reloads the card table when another catalog profile is chosen", async () => {
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  fireEvent.change(screen.getByLabelText("Card catalog profile"), { target: { value: "exa_scale_reference" } });
  await waitFor(() => expect(calls.some((c) => c.url === "/api/config/defaults?profile=exa_scale_reference")).toBe(true));
  go(/4 Results/); fireEvent.click(screen.getByRole("button", { name: "Run configurator" }));
  await screen.findByText("FEASIBLE");
  const body = JSON.parse(String(calls.find((c) => c.url === "/api/analyze")!.init!.body));
  expect(body.catalog_profile).toBe("exa_scale_reference");
});

it("asks for rails when the list has none and saves them", async () => {
  mock({ "/api/pinlist": () => ({ ...invalidPins, rails_source: "missing", errors: 0, can_analyze: true, issues: [] }) });
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/2 Pin-list upload/);
  fireEvent.change(screen.getByLabelText("Pin list file"), { target: { files: [new File(["x"], "mine.csv")] } });
  expect(await screen.findByText("rails not provided")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("rail 1 Rail_Name"), { target: { value: "VDD" } });
  fireEvent.click(screen.getByRole("button", { name: "Save rails" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/rails"))).toBe(true));
});

it("opens a sample from the library and sends the confirmed column mapping", async () => {
  const report = { format: "csv", sheet: "Pins", sheets: ["Pins"], header_row: 1, columns: ["Foo"], notes: [], inferred: [], rows_read: 1, rows_dropped: 0, needs_mapping: true, suggested_rails: [], mapping: [{ field: "Pin_Name", column: null, confidence: 0, confirm: false }] };
  const need = { ...invalidPins, report, preview: [], rails_source: "live" };
  mock({ "/api/samples/s1/load": () => need, "/api/samples": () => [{ id: "s1", name: "SAMPLE-1", device: "SAMPLE-1", device_class: "c", description: "d", tag: "valid", pins: 1, provenance: "synthetic" }], "/api/pinlist": () => need });
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/2 Pin-list upload/);
  fireEvent.click(await screen.findByRole("button", { name: "Open SAMPLE-1" }));
  await screen.findByText("source: live");
  fireEvent.change(screen.getByLabelText("Pin_Name"), { target: { value: "Foo" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm mapping" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/mapping") && String(c.init?.body).includes("Foo"))).toBe(true));
});
