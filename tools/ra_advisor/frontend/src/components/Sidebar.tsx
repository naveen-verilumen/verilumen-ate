import React from 'react';
import { LayoutDashboard, Grid3X3, BrainCircuit, Clock, BarChart3, Settings } from 'lucide-react';

interface SidebarProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ activeTab, setActiveTab }) => {
  const navItems = [
    { id: 'overview', label: 'Overview & KPIs', icon: LayoutDashboard },
    { id: 'bitmap', label: 'Fail Bitmap Analysis', icon: Grid3X3 },
    { id: 'inference', label: 'AI & Feasibility Engine', icon: BrainCircuit },
    { id: 'timing', label: 'Timing Breakdown', icon: Clock },
    { id: 'benchmark', label: 'Batch Session Benchmark', icon: BarChart3 },
  ];

  return (
    <aside className="w-60 border-r border-[#1a2433] bg-[#08101a] text-[#eef3f8] flex flex-col justify-between p-4 min-h-[calc(100vh-3.5rem)] select-none">
      <div className="space-y-6">
        <div>
          <span className="vl-label px-2">
            Navigation
          </span>
          <nav className="mt-2 space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`w-full flex items-center space-x-3 px-3 py-2 rounded-lg text-xs font-medium transition-all ${
                    isActive
                      ? 'bg-[rgba(107,193,242,0.12)] text-[#f2f7fc] border border-[rgba(107,193,242,0.3)] font-semibold'
                      : 'text-[#8b9bb0] hover:text-[#eef3f8] hover:bg-white/[0.04] border border-transparent'
                  }`}
                >
                  <Icon className={`w-4 h-4 ${isActive ? 'text-[#6bc1f2]' : 'text-[#5a6a82]'}`} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div>
          <span className="vl-label px-2">
            System Config
          </span>
          <div className="vl-surface-deep mt-2 px-3 py-3 rounded-md text-[11px] font-mono space-y-2 text-[#8b9bb0]">
            <div className="flex justify-between">
              <span>Array Size:</span>
              <span className="text-[#eef3f8] font-bold">16 x 32</span>
            </div>
            <div className="flex justify-between">
              <span>Spare Budget:</span>
              <span className="text-[#eef3f8] font-bold">4r / 4c / 1b</span>
            </div>
            <div className="flex justify-between">
              <span>ECC Limit:</span>
              <span className="text-[#eef3f8] font-bold">≤ 2 bits</span>
            </div>
          </div>
        </div>
      </div>

      <div className="pt-4 border-t border-[#1a2433]">
        <div className="flex items-center space-x-2 text-[11px] font-mono text-[#8b9bb0] px-2">
          <Settings className="w-3.5 h-3.5 text-[#6bc1f2]" />
          <span>DFT / ATE Environment</span>
        </div>
      </div>
    </aside>
  );
};
