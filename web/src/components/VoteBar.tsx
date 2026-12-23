"use client";

import { Check, HelpCircle, ThumbsDown } from "lucide-react";
import type { VoteCountSummary, VoteStance } from "@/lib/types";

interface VoteBarProps {
  optionKey: string;
  summary?: VoteCountSummary;
  onVote: (optionKey: string, stance: VoteStance) => void;
  disabled?: boolean;
}

export function VoteBar({ optionKey, summary, onVote, disabled }: VoteBarProps) {
  const buttons: Array<{ stance: VoteStance; label: string; count: number; icon: typeof Check }> = [
    { stance: "approve", label: "赞成", count: summary?.approve ?? 0, icon: Check },
    { stance: "acceptable", label: "勉强可以", count: summary?.acceptable ?? 0, icon: HelpCircle },
    { stance: "reject", label: "不行", count: summary?.reject ?? 0, icon: ThumbsDown },
  ];

  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      {buttons.map(({ stance, label, count, icon: Icon }) => {
        const active = summary?.my_stance === stance;
        return (
          <button
            key={stance}
            type="button"
            disabled={disabled}
            onClick={() => onVote(optionKey, stance)}
            className={`inline-flex items-center gap-1 rounded-full border px-3 py-1.5 text-xs font-medium transition ${
              active
                ? "border-accent bg-accent text-white"
                : summary?.is_stale
                  ? "border-line bg-stone-50 text-muted opacity-70"
                  : "border-line bg-white text-ink hover:border-accent hover:text-accent"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span>{label}</span>
            <span className="ml-0.5 tabular-nums opacity-80">{count}</span>
          </button>
        );
      })}
      {summary?.is_stale && (
        <span className="text-[11px] text-amber-700">条件已更新，旧票待重新确认</span>
      )}
    </div>
  );
}
