import React from 'react';
import { Cpu } from 'lucide-react';

export const Header: React.FC = () => {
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
            </div>
            <p className="text-[11px] text-slate-500 dark:text-[#8b9bb0] tracking-wide">
              MBIST / BISR Redundancy Analysis AI Decision Support
            </p>
          </div>
        </div>

      </div>
    </header>
  );
};
