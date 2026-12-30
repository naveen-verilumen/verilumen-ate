/**
 * Unified frontend embed targets.
 *
 * In suite mode, agent UIs are served by the same Python companions that host
 * the APIs (Vite dist / templates mounted on FastAPI) — not by separate Vite
 * :517x processes.
 */

const useProxy = process.env.NEXT_PUBLIC_EMBED_MODE === "proxy";
const proxyBase = (process.env.NEXT_PUBLIC_AGENT_BASE_PATH || "/agents").replace(/\/$/, "");

const target = (key: string, port: number, path = "") => {
  const clean = path.startsWith("/") || path === "" ? path : `/${path}`;
  if (useProxy) {
    return `${proxyBase}/${key}${clean || "/"}`;
  }
  return `http://127.0.0.1:${port}${clean}`;
};

export const AGENT_EMBED_URLS = {
  dtl: target("dtl", 8001, "/three-month"),
  log_analyzer: target("log_analyzer", 8004),
  shmoo: target("shmoo", 8006),
  ra_advisor: target("ra_advisor", 8005),
  retest: target("retest", 8002),
  stil: target("stil", 8007),
  stil_prioritization: target("stil_prioritization", 8009),
  load_board: target("load_board", 8010),
  dc_parametric: target("dc_parametric", 8011),
  mbist_optimizer: target("mbist_optimizer", 8012),
  scan_chain_diagnosis: target("scan_chain_diagnosis", 8013),
  iddq_opt: target("iddq_opt", 8014),
  /** FastAPI serves the built client (and /api) on 8008 */
  test_time: target("test_time", 8008),
  yield: target("yield", 8003),
} as const;

export type AgentEmbedKey = keyof typeof AGENT_EMBED_URLS;

export function agentEmbedUrl(key: AgentEmbedKey): string {
  return AGENT_EMBED_URLS[key];
}
