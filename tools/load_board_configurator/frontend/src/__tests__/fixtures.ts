import type { Analysis, Catalog, Defaults, Job, Validate } from "../api";

export const defaults: Defaults = {
  agent: "load_board_configurator", max_sites: 32, note: "n", data_categories: { A: "a", B: "b", C: "c" }, installed_inventory: { DIG200: 2, DPS_HC: 4 },
  card_override_fields: ["Slots_per_Card", "Channels_per_Card", "Max_Rate_Mbps", "Ch_Max_Current_A", "Ch_Max_Voltage_V", "Max_IO_V"],
  catalog: { version: "1.0", profile: "default", profiles: ["default", "exa_scale_reference"], default_profile: "default" },
  card_strategies: ["cheapest_first", "spare_first", "fewest_slots"], gang_ranks: ["legacy", "cost"],
  system: { Tester_Class: "V93000 (class not specified)", Total_Slots: 32, Utility_Lines_Total: 32 },
  board: [{ Parameter: "Socket_Cols", Value: 4, Unit: "", Notes: "" }], package: [{ Parameter: "Package", Value: "FCBGA-210", Unit: "", Notes: "" }],
  cards: [
    { Card_Type: "DIG200", Slots_per_Card: 1, Channels_per_Card: 128, Max_Rate_Mbps: 200, Resource_Class: "DIGITAL", Ch_Max_Current_A: null, Ch_Max_Voltage_V: null, Max_IO_V: 3.6, Confidence: "B", Source_ID: "SRC_DEMO" },
    { Card_Type: "DPS_HC", Slots_per_Card: 1, Channels_per_Card: 4, Max_Rate_Mbps: null, Resource_Class: "DPS", Ch_Max_Current_A: 2, Ch_Max_Voltage_V: 6, Max_IO_V: null, Confidence: "C", Source_ID: null },
  ],
};
export const analysis: Analysis = {
  run_id: "a".repeat(16), source: "demo", cached: false, device: "DEMO-SOC-A", scenario: "target", status: "FEASIBLE", target_sites: 8,
  max_resource_sites: 9, max_sites: 8, recommended: 8, socket_array_limit: 8, explanation: "PASS: 8 site(s) fit the tester configuration.",
  issues: [], util: [{ Resource: "DIG200 channels", Used: 100, Available: 128, Utilisation: 0.78 }, { Resource: "Tester slots", Used: 26, Available: 32, Utilisation: 0.81 }],
  sweep: [{ Sites: 1, Feasible: "YES" }], power: [{ Rail: "VDD_CORE", Min_Headroom: 0.14 }],
  risks: [{ Severity: "Medium", Risk: "VDD_CORE DPS gang headroom", Value: "14%", Limit: ">= 20%", Reason: "r", Mitigation: "m" }, { Severity: "High", Risk: "Package ball current", Value: "1", Limit: "0.5", Reason: "r", Mitigation: "m" }],
  violations: [], cards: [{ Card: "DIG200_1", Slot: 1 }], railmap: [{ Site: "S1", Rail: "VDD_CORE" }], advisor_job_id: "b".repeat(16), advisor_status: "queued", data_note: "Card capacities are engineering assumptions.",
};
export const jobDone: Job = {
  job_id: "b".repeat(16), status: "done", cached: false, error: null,
  result: { layers: 24, hs_laminate: "LOW-LOSS", socket: "SKT-SHORT", n_history: 40, ml: {}, recs: [{ area: "Layer count", recommendation: "24 layers" }],
    risks: [{ severity: "Low", risk: "Socket life", detail: "rated 250,000", mitigation: "plan replacement" }] },
};
export const invalidPins: Validate = {
  pinlist_id: "c".repeat(16), source: "live", rails_source: "demo", errors: 2, warnings: 0, can_analyze: false,
  summary: { total: 3, by_type: { DIG_IN: 2, BANANA: 1 }, by_group: { GPIO: 3 }, diff_pairs: 0, max_rate_mbps: 100 },
  issues: [{ level: "ERROR", pin: "GPIO0", issue: "Duplicate pin definition (2 rows)" }, { level: "ERROR", pin: "GPIO1", issue: "Unknown Pin_Type 'BANANA'" }],
};
export const catalog: Catalog = {
  catalog_version: "1.0", profile: "default", profiles: [], confidence_levels: { A: "cited public Advantest source", B: "engineering assumption", C: "synthetic stand-in" },
  cards: [{ Card_Type: "DIG200", Vendor_Name: "LBC stand-in (not a real card)", Family: "DIGITAL", Confidence: "B", Source_ID: "SRC_DEMO", Notes: "n" }],
  sources: [{ Source_ID: "SRC_DEMO", Title: "LBC demo dataset", URL: "", Date: "2026-12", Licence: "project file" }],
};
