import React from 'react';
import { Target, Zap, Clock, ShieldAlert, Cpu } from 'lucide-react';
import { SessionSummary } from '../types';

interface KpiCardsProps {
  summary: SessionSummary;
}

export const KpiCards: React.FC<KpiCardsProps> = ({ summary }) => {
  const cards = [
    {
      title: 'DIES PROCESSED',
      value: summary.dies_processed.toString(),
      unit: 'dies',
      subtitle: 'Session Total',
      icon: Cpu,
      color: 'text-sky-600 dark:text-[#6bc1f2]',
      bgColor: 'bg-sky-100 dark:bg-[rgba(107,193,242,0.12)]'
    },
    {
      title: 'TOP-1 ACCURACY',
      value: summary.top1_accuracy_percent,
      subtitle: 'Matches Optimal Ground-Truth',
      icon: Target,
      color: 'text-emerald-600 dark:text-[#6ee7a8]',
      bgColor: 'bg-emerald-100 dark:bg-[rgba(110,231,168,0.12)]'
    },
    {
      title: 'RETEST CYCLES AVOIDED',
      value: summary.retest_cycles_avoided.toString(),
      unit: 'passes',
      subtitle: 'Versus Fixed Sequential Try-Order',
      icon: Zap,
      color: 'text-amber-600 dark:text-[#f2b155]',
      bgColor: 'bg-amber-100 dark:bg-[rgba(242,177,85,0.12)]'
    },
    {
      title: 'CUMULATIVE TIME SAVED',
      value: `${summary.cumulative_time_saved_ms.toFixed(1)}`,
      unit: 'ms',
      subtitle: 'Compute & Test Time Saved',
      icon: Clock,
      color: 'text-cyan-600 dark:text-[#6bc1f2]',
      bgColor: 'bg-cyan-100 dark:bg-[rgba(107,193,242,0.12)]'
    },
    {
      title: 'FEASIBILITY MISS RATE',
      value: `${(summary.feasibility_miss_rate * 100).toFixed(1)}%`,
      subtitle: summary.fallback_count === 0 ? '0 Fallbacks Triggered' : `${summary.fallback_count} Fallbacks Triggered`,
      icon: ShieldAlert,
      color: summary.fallback_count === 0 ? 'text-emerald-600 dark:text-[#6ee7a8]' : 'text-rose-600 dark:text-[#f0667a]',
      bgColor: summary.fallback_count === 0 ? 'bg-emerald-100 dark:bg-[rgba(110,231,168,0.12)]' : 'bg-rose-100 dark:bg-[rgba(240,102,122,0.12)]'
    }
  ];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
      {cards.map((card, idx) => {
        const Icon = card.icon;
        return (
          <div
            key={idx}
            className="vl-card bg-white dark:bg-[#0c121b] border border-slate-200 dark:border-[#1a2433] rounded-lg p-4 flex flex-col justify-between transition-colors shadow-sm dark:shadow-none"
          >
            <div className="flex items-center justify-between">
              <span className="vl-label">
                {card.title}
              </span>
              <div className={`p-1.5 rounded-md ${card.bgColor} ${card.color}`}>
                <Icon className="w-4 h-4" />
              </div>
            </div>

            <div className="mt-3 flex items-baseline space-x-1 font-mono">
              <span className="font-display text-2xl font-bold text-slate-900 dark:text-white tracking-tight tabular-nums">
                {card.value}
              </span>
              {card.unit && <span className="text-xs text-slate-500 dark:text-[#8b9bb0] font-normal">{card.unit}</span>}
            </div>

            <p className="mt-2 text-[11px] text-slate-500 dark:text-[#8b9bb0] flex items-center space-x-1">
              <span>{card.subtitle}</span>
            </p>
          </div>
        );
      })}
    </div>
  );
};
