import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "../App";
import { analysis, defaults, jobDone } from "./fixtures";

const calls: { url: string; init?: RequestInit }[] = [];
let reply: Record<string, unknown> = {};
beforeEach(() => {
  calls.length = 0; reply = { ...analysis };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const body = url.startsWith("/api/config") ? defaults : url.startsWith("/api/analyze") ? reply : url.startsWith("/api/jobs") ? jobDone
      : url.startsWith("/api/pinmap") ? { total: 0, page: 1, page_size: 50, rows: [] } : {};
    return { ok: true, status: 200, json: async () => body };
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const go = (name: RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const run = async () => { go(/4 Results/); fireEvent.click(screen.getByRole("button", { name: "Run configurator" })); await screen.findByText("FEASIBLE"); };
const sent = () => JSON.parse(String(calls.find((c) => c.url === "/api/analyze")!.init!.body));

it("sends no strategy by default, so the server default (capacity_first) applies", async () => {
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  await run();
  expect(sent().strategy).toBeUndefined();
});

it("sends site_affinity when chosen and shows which strategy was used and why", async () => {
  reply = { ...analysis, strategy: "site_affinity", strategy_used: "capacity_first", strategy_note: "site_affinity needs 27 slots vs 26" };
  render(<App />); await screen.findByText("FCBGA-210", { selector: "td" });
  go(/4 Results/);
  fireEvent.change(screen.getByLabelText("Packing strategy"), { target: { value: "site_affinity" } });
  fireEvent.click(screen.getByRole("button", { name: "Run configurator" })); await screen.findByText("FEASIBLE");
  expect(sent().strategy).toBe("site_affinity");
  expect(screen.getByTestId("strategy-note").textContent).toContain("capacity_first");
  expect(screen.getByTestId("strategy-note").textContent).toContain("27 slots");
});
