export type ModelConfig =
  | { provider: "local" }
  | { provider: "openai"; key: string; model: string };

export async function askCopilot(query: string, config: ModelConfig, signal?: AbortSignal) {
  const headers = new Headers({ "Content-Type": "application/json" });
  if (config.provider === "openai") headers.set("x-ate-model-key", config.key);
  const response = await fetch("/api/mcp/copilot", {
    method: "POST",
    cache: "no-store",
    redirect: "error",
    headers,
    signal,
    body: JSON.stringify({
      query,
      provider: config.provider,
      model: config.provider === "openai" ? config.model : undefined,
    }),
  });
  const data = await response.json();
  if (typeof data.reply !== "string" || !data.reply.trim()) {
    throw new Error("Copilot did not return an answer.");
  }
  return data as { mode: string; reply: string; tools_called?: string[]; engine_used?: string };
}
