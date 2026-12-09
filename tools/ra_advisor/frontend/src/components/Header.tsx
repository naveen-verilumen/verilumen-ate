import React from 'react';
import { Cpu, Terminal, Sun, Moon } from 'lucide-react';

interface HeaderProps {
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  theme,
  onToggleTheme
}) => {
  return (
    <header className="vl-header h-14 border-b border-slate-200 dark:border-[#1a2433] bg-white dark:bg-[#08101a] px-6 flex items-center justify-between sticky top-0 z-50 transition-colors pb-0">
      <div className="flex items-center space-x-4">
        <div className="flex items-center space-x-2.5">
          <div className="w-8 h-8 rounded-md bg-sky-100 dark:bg-[rgba(107,193,242,0.12)] border border-sky-300 dark:border-[rgba(107,193,242,0.3)] flex items-center justify-center text-sky-600 dark:text-[#6bc1f2]">
            <Cpu className="w-4 h-4" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <span className="font-display font-bold text-sm tracking-tight text-slate-900 dark:text-[#f2f7fc]">
                RA ADVISOR
              </span>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-[#0c121b] text-slate-600 dark:text-[#9eb6d0] border border-slate-300 dark:border-[#1a2433]">
                v1.0-PROD
              </span>
            </div>
            <p className="text-[11px] text-slate-500 dark:text-[#8b9bb0] tracking-wide">
              MBIST / BISR Redundancy Analysis AI Decision Support
            </p>
          </div>
        </div>

        <div className="h-4 w-[1px] bg-slate-300 dark:bg-[#1a2433] hidden md:block" />

        <div className="hidden md:flex items-center space-x-2 text-xs font-mono text-slate-600 dark:text-[#8b9bb0]">
          <Terminal className="w-3.5 h-3.5 text-sky-600 dark:text-[#6bc1f2]" />
          <span>ATE Software Layer: Inline Inference Engine</span>
        </div>
      </div>

      <div className="flex items-center space-x-4 text-xs font-mono">
        <button
          onClick={onToggleTheme}
          title={`Switch to ${theme === 'dark' ? 'Light' : 'Dark'} Mode`}
          className="p-1.5 rounded-md border border-slate-300 dark:border-[#2c3a50] bg-slate-100 dark:bg-[#0c121b] text-slate-700 dark:text-[#eef3f8] hover:bg-slate-200 dark:hover:bg-[#101826] transition-all flex items-center space-x-1.5"
        >
          {theme === 'dark' ? (
            <>
              <Sun className="w-4 h-4 text-[#f2b155]" />
              <span className="text-[11px] font-sans font-medium hidden sm:inline">Light</span>
            </>
          ) : (
            <>
              <Moon className="w-4 h-4 text-sky-600" />
              <span className="text-[11px] font-sans font-medium hidden sm:inline">Dark</span>
            </>
          )}
        </button>
      </div>
    </header>
  );
};
