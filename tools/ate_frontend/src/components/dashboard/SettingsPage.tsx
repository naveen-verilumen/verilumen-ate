import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Monitor, Moon, Sun, Settings, Cpu, Palette, Database } from "lucide-react";
import { askCopilot, type ModelConfig } from "@/lib/copilot";
import type { AgentEmbedKey } from "@/lib/agentEmbedUrls";
import { RecordedRuns } from "@/components/testtime/RecordedRuns";

export type Appearance = "light" | "dark" | "system";
type Props = {
  appearance: Appearance;
  onAppearance: (next: Appearance) => void;
  model: ModelConfig;
  onModel: (config: ModelConfig) => void;
  onNavigate?: (id: AgentEmbedKey) => void;
};

const pages = [
  ["General", Settings],
  ["Appearance", Palette],
  ["MCP Config", Cpu],
  ["Database & Runs", Database],
] as const;

const modes = [
  ["light", Sun, "Light"],
  ["dark", Moon, "Dark"],
  ["system", Monitor, "System"],
] as const;

export function SettingsPage({ appearance, onAppearance, model, onModel, onNavigate }: Props) {
  const [page, setPage] = useState<typeof pages[number][0]>("General");
  return (
    <div className="h-full overflow-auto">
      <div className="settings-page">
        <h1 className="mb-6 text-2xl font-semibold">Settings</h1>
        <div className="settings-layout">
          <nav aria-label="Settings sections">
            {pages.map(([name, Icon]) => (
              <button key={name} className="suite-action" aria-pressed={page === name} onClick={() => setPage(name)}>
                <Icon size={16} /> {name}
              </button>
            ))}
          </nav>
          <section className="settings-panel space-y-5">
            <h2 className="text-lg font-semibold">{page}</h2>
            {page === "General" && (
              <p className="text-sm text-[var(--muted)]">
                Verilumen ATE unified suite configuration. Use Appearance, MCP Config (automatic local Ollama discovery or OpenAI), or Database &amp; Runs to inspect recorded evidence.
              </p>
            )}
            {page === "Appearance" && (
              <div className="flex flex-wrap gap-3">
                {modes.map(([id, Icon, label]) => (
                  <button className="suite-action" key={id} aria-pressed={appearance === id} onClick={() => onAppearance(id)}>
                    <Icon size={18} /> {label}
                  </button>
                ))}
              </div>
            )}
            {page === "MCP Config" && <ModelSettings model={model} onModel={onModel} />}
            {page === "Database & Runs" && (
              <RecordedRuns onNavigate={onNavigate ?? ((id) => { location.hash = id; })} />
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

function ModelSettings({ model, onModel }: Pick<Props, "model" | "onModel">) {
  const [provider, setProvider] = useState(model.provider);
  const [localModelChoice, setLocalModelChoice] = useState(
    model.provider === "local" ? (model.model ?? "") : ""
  );
  const [name, setName] = useState(model.provider === "openai" ? model.model : "gpt-4.1-mini");
  const [key, setKey] = useState("");
  const [message, setMessage] = useState("");
  const [checking, setChecking] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  const local = useQuery({
    queryKey: ["mcp", "local-model", localModelChoice],
    queryFn: async ({ signal }) => {
      const qs = localModelChoice ? "?model=" + encodeURIComponent(localModelChoice) : "";
      const res = await fetch("/api/mcp/local-model" + qs, { cache: "no-store", signal });
      if (!res.ok) throw new Error("MCP unavailable");
      return await res.json() as {
        model: string;
        models?: string[];
        online: boolean;
        installed: boolean;
        ready: boolean;
      };
    },
    refetchInterval: 30000,
    retry: false,
  });

  async function test(config: ModelConfig) {
    const controller = new AbortController();
    request.current = controller;
    setChecking(true);
    setMessage("Testing inference through MCP…");
    try {
      const response = await askCopilot("What does DTL mean in ATE?", config, controller.signal);
      if (controller.signal.aborted) return;
      if (response.mode === "llm" && response.engine_used) {
        onModel(config);
        setKey("");
        setMessage("Test passed. Copilot is using " + response.engine_used + ".");
      } else {
        setMessage("Test failed. " + response.reply);
      }
    } catch {
      if (!controller.signal.aborted) setMessage("Unable to reach the MCP backend. Check the suite and retry.");
    } finally {
      if (!controller.signal.aborted) {
        setChecking(false);
        if (config.provider === "local") void local.refetch();
      }
    }
  }

  const discoveredModels = local.data?.models ?? [];

  return (
    <>
      <p>
        Copilot is using{" "}
        {model.provider === "local"
          ? `local Ollama${model.model ? " (" + model.model + ")" : local.data?.model ? " (" + local.data.model + ")" : ""}`
          : "OpenAI · " + model.model}.
      </p>
      <div className="flex flex-wrap gap-2">
        <button className="suite-action" aria-pressed={provider === "local"} disabled={checking}
          onClick={() => {
            setProvider("local");
            setKey("");
            setMessage("");
            onModel({ provider: "local", model: localModelChoice || undefined });
          }}>Local LLM</button>
        <button className="suite-action" aria-pressed={provider === "openai"} disabled={checking}
          onClick={() => { setProvider("openai"); setMessage(""); }}>Online API</button>
      </div>
      {provider === "local" ? (
        <>
          <p role="status">
            {local.isPending ? "Starting / checking Ollama…" : local.isError ? "MCP backend unavailable."
              : !local.data.online ? "Ollama is offline. Automatic startup will retry."
              : !local.data.installed ? "No Ollama model found. Install one with `ollama pull " + local.data.model + "`"
              : `Ollama is online and ready (${local.data.model}${discoveredModels.length > 1 ? `, ${discoveredModels.length} models discovered` : ""}).`}
          </p>
          {discoveredModels.length > 0 && (
            <label className="grid gap-1.5 text-sm">
              Discovered local models
              <select
                className="vl-field max-w-xs"
                value={localModelChoice}
                disabled={checking}
                onChange={(e) => {
                  const chosen = e.target.value;
                  setLocalModelChoice(chosen);
                  onModel({ provider: "local", model: chosen || undefined });
                }}
              >
                <option value="">Auto ({local.data?.model})</option>
                {discoveredModels.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </label>
          )}
          <div className="flex flex-wrap gap-2">
            <button className="suite-action" disabled={local.isFetching || checking} onClick={() => void local.refetch()}>Refresh &amp; discover</button>
            <button className="suite-action accent" disabled={checking} onClick={() => void test({ provider: "local", model: localModelChoice || undefined })}>Test local model</button>
          </div>
        </>
      ) : (
        <form className="space-y-4" onSubmit={(event) => {
          event.preventDefault();
          if (key.trim() && name.trim()) void test({ provider: "openai", key: key.trim(), model: name.trim() });
        }}>
          <label className="grid gap-2">OpenAI model
            <input className="vl-field" value={name} required maxLength={80} disabled={checking}
              pattern="[a-zA-Z0-9._\-]+" onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="grid gap-2">API key
            <input className="vl-field" type="password" autoComplete="off" value={key} required maxLength={512}
              disabled={checking} onChange={(e) => setKey(e.target.value)} />
          </label>
          <p>Testing sends a sample DTL question to OpenAI and may incur API charges. Once enabled, OpenAI receives your questions and relevant ATE evidence, including any requested wafer metrics.</p>
          <p>The key stays in this tab’s memory. Switching to local or reloading clears it and selects Ollama.</p>
          <button className="suite-action accent" disabled={checking || !key.trim() || !name.trim()}>Test and use OpenAI</button>
        </form>
      )}
      {message && <p role="status">{message}</p>}
    </>
  );
}
