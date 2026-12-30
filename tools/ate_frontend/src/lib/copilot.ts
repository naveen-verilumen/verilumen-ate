let comparisonId: string | undefined;
let costInputs: { rate_usd_hr: number; dies_per_yr: number } | undefined;
let blockId: string | undefined;
let datasetId: string | undefined;

export function setComparison(id: string | undefined) {
  comparisonId = id;
}

export function setBlockId(id: string | undefined, rate = 100, volume = 5000000) {
  costInputs = id ? { rate_usd_hr: rate, dies_per_yr: volume } : undefined;
  blockId = id;
}

export function setDatasetId(id: string | undefined) {
  datasetId = id;
}

export type ModelConfig =
  | { provider: "local"; model?: string }
  | { provider: "openai"; key: string; model: string };

export interface CopilotHistoryTurn {
  sender: "user" | "assistant";
  text: string;
}

export async function uploadCopilotFile(file: File, kind = "auto") {
  const form = new FormData();
  form.set("file", file);
  form.set("kind", kind);
  const response = await fetch("/api/uploads", {
    method: "POST",
    body: form,
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "File upload failed.");
  }
  return data as {
    status: string;
    kind: string;
    dataset_id: string;
    filename: string;
    size_bytes: number;
    profile: Record<string, unknown>;
  };
}

export async function askCopilot(
  query: string,
  config: ModelConfig,
  signal?: AbortSignal,
  history?: CopilotHistoryTurn[],
) {
  const headers = new Headers({ "Content-Type": "application/json" });
  if (config.provider === "openai") headers.set("x-ate-model-key", config.key);
  const ctx: Record<string, unknown> = {};
  if (comparisonId) ctx.comparison_id = comparisonId;
  if (blockId) Object.assign(ctx, costInputs, { block_id: blockId });
  if (datasetId) ctx.dataset_id = datasetId;
  if (history && history.length > 0) {
    ctx.history = history.slice(-6).map((h) => ({
      sender: h.sender,
      text: h.text.slice(0, 1500),
    }));
  }

  const response = await fetch("/api/mcp/copilot", {
    method: "POST",
    cache: "no-store",
    redirect: "error",
    headers,
    signal,
    body: JSON.stringify({
      query,
      context: Object.keys(ctx).length > 0 ? ctx : undefined,
      provider: config.provider,
      model: config.model || undefined,
    }),
  });
  const data = await response.json();
  if (typeof data.reply !== "string" || !data.reply.trim()) {
    throw new Error("Copilot did not return an answer.");
  }
  return data as { mode: string; reply: string; tools_called?: string[]; sources?: string[]; engine_used?: string };
}
