import { NavLink, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  Menu,
  ShieldAlert,
  Timer,
  X,
} from "lucide-react";
import clsx from "clsx";
import { useState, type ReactNode } from "react";
import { isSchedulingNavActive } from "../features/scheduling/tabs";
import { isEmbedMode } from "../utils/embed";

const NAV_ITEM =
  "flex items-center gap-2.5 rounded px-2.5 py-2 text-[0.78rem] font-medium leading-snug transition-colors";

function navItemClass(active: boolean) {
  return clsx(NAV_ITEM, active ? "bg-highlight text-live" : "text-slate-300 hover:bg-field hover:text-slate-100");
}

function SectionLabel({ children }: { children: string }) {
  return (
    <p className="px-2.5 text-[0.72rem] font-normal uppercase tracking-[0.08em] text-muted">
      {children}
    </p>
  );
}

export function AppLayout({ children }: { children: ReactNode }) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [embed] = useState(() => isEmbedMode());
  const { pathname } = useLocation();
  const closeMobileMenu = () => setMobileMenuOpen(false);

  return (
    <div className="min-h-screen text-slate-100 md:grid md:grid-cols-[240px_1fr]" data-embed={embed ? "1" : undefined}>
      {/* Sidebar Navigation */}
      <aside
        className={`${
          mobileMenuOpen ? "block" : "hidden"
        } border-b border-line bg-panel md:sticky md:top-0 md:flex md:h-screen md:flex-col md:overflow-hidden md:border-b-0 md:border-r`}
      >
        {/* Brand Header */}
        <div className={clsx("flex shrink-0 items-start justify-between border-b border-line px-4 py-4", embed && "md:hidden")}>
          <div>
            <p className="font-mono text-[0.72rem] uppercase tracking-[0.08em] text-accent">MBIST</p>
            <p className="mt-0.5 text-[0.95rem] font-bold text-slate-100">Optimizer</p>
            <p className="text-[0.72rem] text-muted">Optimization & Risk Platform</p>
          </div>
          <button
            className="md:hidden text-slate-400 hover:text-slate-200"
            onClick={() => setMobileMenuOpen(false)}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        {/* Navigation Sections */}
        <nav className="flex flex-col gap-6 px-3 py-4 text-sm md:min-h-0 md:flex-1 md:overflow-y-auto">
          <section className="flex flex-col gap-1">
            <SectionLabel>General</SectionLabel>
            <NavLink to="/" end onClick={closeMobileMenu} className={({ isActive }) => navItemClass(isActive)}>
              <LayoutDashboard size={15} className="shrink-0" />
              Overview
            </NavLink>
          </section>

          <section className="flex flex-col gap-1">
            <SectionLabel>Optimization</SectionLabel>
            <NavLink
              to="/scheduling"
              onClick={closeMobileMenu}
              className={({ isActive }) => navItemClass(isSchedulingNavActive(pathname) || isActive)}
            >
              <Timer size={15} className="shrink-0" />
              Power-Aware Scheduling
            </NavLink>
            <NavLink
              to="/fault-risk"
              end
              onClick={closeMobileMenu}
              className={({ isActive }) => navItemClass(isActive)}
            >
              <ShieldAlert size={15} className="shrink-0" />
              Fault Analysis
            </NavLink>
          </section>
        </nav>
      </aside>

      {/* Main Content Area */}
      <div className="min-w-0 flex flex-col justify-between">
        <div>
          <header className="flex items-center border-b border-line px-4 py-3 md:hidden bg-panel">
            <button
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation"
              className="text-slate-300 hover:text-slate-100"
            >
              <Menu size={20} />
            </button>
            <span className="ml-3 font-semibold text-sm text-slate-200">MBIST Optimizer</span>
          </header>
          <main className="mx-auto w-full max-w-[1240px] px-4 pb-[1.1rem] pt-3">{children}</main>
        </div>
        {pathname !== "/fault-risk" && (
          <footer className="border-t border-line bg-panel/40 px-4 py-3 text-center text-[0.75rem] text-muted">
            This application currently uses generated datasets and simulation-based engineering models. Results should be validated against actual hardware measurements before production use.
          </footer>
        )}
      </div>
    </div>
  );
}
