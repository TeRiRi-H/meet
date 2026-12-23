"use client";

import { STRATEGY_LABEL } from "@/lib/format";
import type { SortStrategy } from "@/lib/types";

interface StrategyTabsProps {
  value: SortStrategy;
  members?: Array<{ id: string; display_name: string }>;
  prioritizeMemberId?: string | null;
  onChange: (strategy: SortStrategy, prioritizeMemberId?: string) => void;
}

export function StrategyTabs({
  value,
  members = [],
  prioritizeMemberId,
  onChange,
}: StrategyTabsProps) {
  const tabs: SortStrategy[] = ["minimax", "min_total", "prioritize_member"];
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {tabs.map((strategy) => {
          const active = value === strategy;
          return (
            <button
              key={strategy}
              type="button"
              onClick={() =>
                onChange(
                  strategy,
                  strategy === "prioritize_member"
                    ? prioritizeMemberId || members[0]?.id
                    : undefined,
                )
              }
              className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
                active
                  ? "bg-ink text-white"
                  : "border border-line bg-white text-muted hover:text-ink"
              }`}
            >
              {STRATEGY_LABEL[strategy]}
            </button>
          );
        })}
      </div>
      {value === "prioritize_member" && members.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-muted">优先照顾：</span>
          {members.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => onChange("prioritize_member", m.id)}
              className={`rounded-full px-2.5 py-1 ${
                prioritizeMemberId === m.id
                  ? "bg-accent text-white"
                  : "bg-stone-100 text-ink hover:bg-accent-soft"
              }`}
            >
              {m.display_name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
