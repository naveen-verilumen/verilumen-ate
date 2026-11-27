/**
 * Unified frontend embed targets.
 *
 * In suite mode, agent UIs are served by the same Python companions that host
 * the APIs (Vite dist mounted on FastAPI / Flask / STIL / Express) — not by
 * separate Vite :517x processes.
 */

const loop = (port: number, path = "") =>
  `http://127.0.0.1:${port}${path.startsWith("/") || path === "" ? path : `/${path}`}`;

export const AGENT_EMBED_URLS = {
  dtl: loop(8001, "/three-month"),
  log_analyzer: loop(8004),
  shmoo: loop(5000),
  ra_advisor: loop(8005),
  retest: loop(8002),
  stil: loop(8765),
  /** Express serves the built client (and /api) on 8787 */
  test_time: loop(8787),
  yield: loop(8003),
} as const;

export type AgentEmbedKey = keyof typeof AGENT_EMBED_URLS;

export function agentEmbedUrl(key: AgentEmbedKey): string {
  return AGENT_EMBED_URLS[key];
}
