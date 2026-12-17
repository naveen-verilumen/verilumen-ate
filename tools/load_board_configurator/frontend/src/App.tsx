import { useEffect, useState } from "react";
import { Activity, Cpu, FileText, Settings, Upload } from "lucide-react";
import { getDefaults } from "./api";
import { StoreProvider, useStore } from "./store";
import { Err } from "./ui";
import PinList from "./pages/PinList";
import Project from "./pages/Project";
import Report from "./pages/Report";
import Resources from "./pages/Resources";
import Results from "./pages/Results";

const PAGES = [
  { id: "project", name: "1 Project configuration", icon: Settings, C: Project },
  { id: "pins", name: "2 Pin-list upload", icon: Upload, C: PinList },
  { id: "resources", name: "3 Tester resources", icon: Cpu, C: Resources },
  { id: "results", name: "4 Results", icon: Activity, C: Results },
  { id: "report", name: "5 Engineering report", icon: FileText, C: Report },
] as const;

function Shell() {
  const { s, set } = useStore();
  const [page, setPage] = useState<(typeof PAGES)[number]["id"]>("project");
  const [err, setErr] = useState<string | null>(null);
  const embed = new URLSearchParams(window.location.search).get("embed") === "1";
  useEffect(() => { if (embed) { document.documentElement.classList.add("dark"); document.documentElement.dataset.theme = "dark"; } }, [embed]);
  useEffect(() => { getDefaults().then((defaults) => set({ defaults })).catch((e: Error) => setErr(e.message)); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, []);
  const Cur = PAGES.find((p) => p.id === page)!.C;
  return (
    <div className="flex min-h-full">
      <nav aria-label="Pages" className="w-56 shrink-0 border-r border-line bg-panel2 p-3">
        {!embed && <div className="mb-4 text-sm font-semibold text-cyan">Load Board Configurator</div>}
        {PAGES.map(({ id, name, icon: I }) => (
          <button key={id} onClick={() => setPage(id)} aria-current={page === id ? "page" : undefined}
            className={"mb-1 flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-sm " + (page === id ? "bg-cyan/15 text-cyan" : "text-slate-300 hover:bg-white/5")}><I size={14} />{name}</button>
        ))}
        <p className="mt-4 text-xs text-slate-500">Card capacities are engineering assumptions, not V93000 specifications. Past-board history is synthetic.</p>
      </nav>
      <main className="min-w-0 flex-1 p-5"><Err msg={err} />{s.defaults || page === "project" ? <Cur /> : null}</main>
    </div>
  );
}
export default function App() { return <StoreProvider><Shell /></StoreProvider>; }
