// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(cleanup);

const metrics = { target_ms: 49.1, calculated_ms: 54.5, dies: 2800, parts_ms: [3.1, 30.8, 20.6], kept_pct: 95.7, hours: 342, target_hours: 352, vec_source: "your file", curve_source: "your file", settle_range_ms: 7.4, settle_plain_ms: 5.3, rows: [{ name: "Time per die", target: "49.1 ms", value: "54.5 ms", status: "Not met", source: "your file" }] };
vi.stubGlobal("fetch", vi.fn(async (url: string) => ({ ok: true, json: async () => (url.includes("source") ? { file: null } : metrics) })));

test("overview shows the savings and upload is reachable", async () => {
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: /Overview/ }));
  expect((await screen.findAllByText("54.5 ms")).length).toBeGreaterThan(0);
  expect(screen.getAllByText("49.1 ms").length).toBeGreaterThan(0);
  expect(screen.getByText("342 h")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Upload dataset/ }));
  expect(screen.getByLabelText("Choose data file")).toBeTruthy();
});
