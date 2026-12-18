import { afterEach, describe, expect, it, vi } from "vitest";
import { analyze, ApiError, getPinmap, reportUrl, validatePins } from "../api";

const reply = (status: number, body: unknown) => vi.fn().mockResolvedValue({ ok: status < 400, status, json: async () => body });
afterEach(() => vi.unstubAllGlobals());

describe("api", () => {
  it("turns a pydantic 422 into one readable message", async () => {
    vi.stubGlobal("fetch", reply(422, { detail: [{ loc: ["body", "target_sites"], msg: "Input should be less than or equal to 32" }] }));
    await expect(analyze({ device: "x", target_sites: 99, scenario: "target" })).rejects.toThrow("target_sites: Input should be less than or equal to 32");
  });
  it("passes a string detail through and keeps the status", async () => {
    vi.stubGlobal("fetch", reply(415, { detail: "Only .xlsx and .csv files are accepted" }));
    const e = await validatePins(new File(["x"], "a.txt")).catch((x) => x);
    expect(e).toBeInstanceOf(ApiError); expect(e.status).toBe(415); expect(e.message).toContain(".xlsx");
  });
  it("reports an unreachable service", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("x")));
    await expect(getPinmap("r", { page: 1, pageSize: 50 })).rejects.toThrow("Cannot reach");
  });
  it("builds the pin map query and report url", async () => {
    const f = reply(200, { total: 0, page: 2, page_size: 50, rows: [] }); vi.stubGlobal("fetch", f);
    await getPinmap("abc", { site: "S3", page: 2, pageSize: 50 });
    expect(f.mock.calls[0][0]).toBe("/api/pinmap/abc?page=2&page_size=50&site=S3");
    expect(reportUrl("abc")).toBe("/api/report/abc");
  });
});
