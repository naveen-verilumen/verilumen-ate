"use client";

import { useEffect, useState } from "react";
import { DisconnectedBanner } from "@/components/common/DisconnectedBanner";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { VerilumenBrand } from "@/components/branding/VerilumenBrand";
import { AICopilotDrawer } from "@/components/mcp/AICopilotDrawer";
import { MultiAgentTelemetryCockpit } from "@/components/dashboard/MultiAgentTelemetryCockpit";
import { TestTimeAnalyticsView } from "@/components/testtime/TestTimeAnalyticsView";
import { AGENT_EMBED_URLS, type AgentEmbedKey } from "@/lib/agentEmbedUrls";
import { suiteTools, toolKeys, isTool } from "@/lib/suiteTools";
import { SettingsPage, type Appearance } from "./SettingsPage";
import type { ModelConfig } from "@/lib/copilot";
import { Sparkles, Menu, X, ArrowLeft, Timer, Sun, Moon, Settings } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useDashboardData } from "@/hooks/useDashboardData";
import { useWaferRealtime } from "@/hooks/useWaferRealtime";
import { fetchWafer } from "@/services/api";
import { useOpsStore } from "@/stores/opsStore";
import versionData from "@/version.json";

type TabType = "test_time_window" | "settings" | AgentEmbedKey;

function readTab(): TabType {
  const id = location.hash.slice(1);
  return isTool(id) || id === "settings" ? id : "test_time_window";
}

export function DashboardShell() {
  const { summary, isLoading, isError, refetch } = useDashboardData();
  const selectedWaferId = useOpsStore((s) => s.waferId);
  const hydrateFromSummary = useOpsStore((s) => s.hydrateFromSummary);
  const [activeTab, setActiveTab] = useState<TabType>("test_time_window");
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [overlay, setOverlay] = useState<"copilot" | null>(null);
  const [prompt, setPrompt] = useState<{ query: string } | null>(null);
  const [appearance, setAppearance] = useState<Appearance>("dark");
  const [systemLight, setSystemLight] = useState(false);
  const [model, setModel] = useState<ModelConfig>({ provider: "local" });
  const theme = appearance === "system" ? (systemLight ? "light" : "dark") : appearance;
  const tool = isTool(activeTab) ? suiteTools[activeTab] : null;

  function closePanels() {
    setOverlay(null);
    setIsSidebarOpen(false);
    setPrompt(null);
  }

  function navigate(tab: TabType) {
    closePanels();
    if (tab !== activeTab) location.hash = tab;
  }

  function triggerCopilot(query?: string) {
    setIsSidebarOpen(false);
    setPrompt(query ? { query } : null);
    setOverlay("copilot");
  }

  useEffect(() => {
    const light = window.matchMedia("(prefers-color-scheme: light)");
    const sync = () => setSystemLight(light.matches);
    sync();
    light.addEventListener("change", sync);
    const saved = localStorage.getItem("verilumen-theme");
    if (saved === "light" || saved === "system") setAppearance(saved);
    return () => light.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  function chooseAppearance(next: Appearance) {
    setAppearance(next);
    localStorage.setItem("verilumen-theme", next);
  }

  const [displayVersion, setDisplayVersion] = useState(versionData.version);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const desktopVer = (window as unknown as { verilumenDesktop?: { appVersion?: string } }).verilumenDesktop?.appVersion;
      if (desktopVer) {
        setDisplayVersion(desktopVer);
      }
    }
  }, []);

  useEffect(() => {
    function syncTab() {
      closePanels();
      setActiveTab(readTab());
    }
    function switchTab(event: Event) {
      const tab = (event as CustomEvent).detail?.tab;
      if (tab === "cockpit") triggerCopilot();
      else if (isTool(tab) || tab === "test_time_window" || tab === "settings") location.hash = tab;
    }
    function openChat(event: Event) {
      triggerCopilot((event as CustomEvent).detail?.query);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") closePanels();
    }
    syncTab();
    window.addEventListener("hashchange", syncTab);
    window.addEventListener("switchSuiteTab", switchTab);
    window.addEventListener("openCopilot", openChat);
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("hashchange", syncTab);
      window.removeEventListener("switchSuiteTab", switchTab);
      window.removeEventListener("openCopilot", openChat);
      window.removeEventListener("keydown", escape);
    };
  }, []);

  useEffect(() => {
    if (!summary?.active_wafer) return;
    hydrateFromSummary({
      lotId: summary.active_wafer.lot_id,
      waferId: summary.active_wafer.wafer_id,
      testerId: null,
      siteId: null,
    });
  }, [summary, hydrateFromSummary]);

  const waferId = selectedWaferId || summary?.active_wafer?.wafer_id || null;
  useWaferRealtime(waferId, true);

  const waferQuery = useQuery({
    queryKey: ["wafer", waferId, "detail"],
    queryFn: () => fetchWafer(waferId!),
    enabled: Boolean(waferId),
    staleTime: 8_000,
  });

  if (isLoading && !summary) {
    return (
      <div className="mx-auto max-w-[1400px] px-7 pb-[90px] pt-[30px]">
        <LoadingState />
      </div>
    );
  }

  if (isError && !summary) {
    return (
      <div className="mx-auto max-w-[1400px] px-7 pb-[90px] pt-[30px]">
        <ErrorState
          message="Unable to load dashboard summary from the API."
          onRetry={() => void refetch()}
        />
      </div>
    );
  }

  const wafer = waferQuery.data ?? summary?.active_wafer ?? null;

  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <DisconnectedBanner />
      <header className="suite-header">
        <button className="suite-action" aria-label="Open navigation" onClick={() => setIsSidebarOpen(true)}>
          <Menu size={21} />
        </button>
        {activeTab === "settings" && (
          <button className="suite-action" onClick={() => navigate("test_time_window")}>
            <ArrowLeft size={15} /> Dashboard
          </button>
        )}
        {tool && (
          <div className="suite-toolbar">
            <button className="suite-action" onClick={() => navigate("test_time_window")}>
              <ArrowLeft size={15} /> Dashboard
            </button>
            <h1 className="text-sm font-semibold">{tool.name}</h1>
            <button className="suite-action accent" onClick={() => triggerCopilot(tool.query)}>
              <Sparkles size={15} /> Explain {activeTab === "dtl" ? "DTL" : tool.name}
            </button>
            {tool.secondary && (
              <button className="suite-action" onClick={() => triggerCopilot(tool.secondary?.query)}>
                {tool.secondary.label}
              </button>
            )}
          </div>
        )}
        <div className="suite-brand">
          <VerilumenBrand />
          <span className="font-mono text-xs text-[var(--cyan)]">v{displayVersion}</span>
        </div>
      </header>

      <main className="min-h-0 flex-1">
        <div hidden={activeTab !== "test_time_window"} className="h-full overflow-auto">
          <div className="mx-auto max-w-[1440px] px-3 py-4 sm:px-7">
            <TestTimeAnalyticsView onNavigate={navigate} />
          </div>
        </div>
        {activeTab === "settings" && (
          <SettingsPage appearance={appearance} onAppearance={chooseAppearance} model={model} onModel={setModel} />
        )}
        {isTool(activeTab) && (
          <iframe
            key={activeTab}
            title={suiteTools[activeTab].name}
            src={AGENT_EMBED_URLS[activeTab]}
            style={{ colorScheme: theme }}
            className="block h-full w-full border-0"
          />
        )}
      </main>
      <footer className="flex shrink-0 items-center justify-between border-t border-[var(--line)] px-4 py-1 text-xs">
        <span className="text-[var(--muted)]">Verilumen - ATE v{displayVersion}</span>
        <button className="suite-action accent" onClick={() => triggerCopilot()}>
          <Sparkles size={15} /> AI Copilot
        </button>
      </footer>

      {isSidebarOpen && (
        <div className="fixed inset-0 z-50 flex bg-black/50" onClick={closePanels}>
          <nav aria-label="Suite navigation" className="suite-nav" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between border-b border-[var(--line)] p-4">
              <VerilumenBrand />
              <button className="suite-action" onClick={closePanels} aria-label="Close navigation"><X size={16} /></button>
            </div>
            <div className="min-h-0 flex-1 space-y-1 overflow-y-auto p-3">
              <button aria-current={activeTab === "test_time_window" ? "page" : undefined} onClick={() => navigate("test_time_window")}>
                <Timer size={17} /> Test Time Optimization
              </button>
              {toolKeys.map((key) => {
                const { icon: Icon, name } = suiteTools[key];
                return (
                  <button key={key} aria-current={key === activeTab ? "page" : undefined} onClick={() => navigate(key)}>
                    <Icon size={17} /> {name}
                  </button>
                );
              })}
            </div>
            <div className="shrink-0 border-t border-[var(--line)] p-3">
              <button onClick={() => triggerCopilot()}><Sparkles size={17} /> Launch AI Copilot</button>
              <button onClick={() => chooseAppearance(theme === "dark" ? "light" : "dark")}>
                {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
                {theme === "dark" ? "Light mode" : "Dark mode"}
              </button>
              <button aria-current={activeTab === "settings" ? "page" : undefined} onClick={() => navigate("settings")}>
                <Settings size={17} /> Settings
              </button>
            </div>
          </nav>
        </div>
      )}

      {overlay === "copilot" && (
        <section role="dialog" aria-label="AI Copilot" className="suite-cockpit">
          <aside className="min-h-0 overflow-auto">
            <MultiAgentTelemetryCockpit
              activeWaferId={wafer?.wafer_id ?? "WFR-9082"}
              onInvestigate={triggerCopilot}
              onNavigate={navigate}
            />
          </aside>
          <AICopilotDrawer mode="docked" model={model} prompt={prompt} onClose={closePanels} />
        </section>
      )}
    </div>
  );
}
