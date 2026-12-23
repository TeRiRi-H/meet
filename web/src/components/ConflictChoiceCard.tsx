"use client";

import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { formatTimeHHMM } from "@/lib/format";
import type { ConflictOption, VoteCountSummary, VoteStance } from "@/lib/types";
import { VoteBar } from "./VoteBar";

interface ConflictChoiceCardProps {
  summary: string;
  options: ConflictOption[];
  fallbacks?: string[];
  selectedOptionKey?: string | null;
  votesByKey?: Record<string, VoteCountSummary>;
  onSelect: (option: ConflictOption) => void;
  onVote?: (optionKey: string, stance: VoteStance) => void;
}

export function ConflictChoiceCard({
  summary,
  options,
  fallbacks = [],
  selectedOptionKey,
  votesByKey = {},
  onSelect,
  onVote,
}: ConflictChoiceCardProps) {
  return (
    <div className="space-y-3 rounded-2xl border border-rose-200 bg-rose-50/60 p-4">
      <div className="flex items-start gap-2">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
        <div>
          <h3 className="text-sm font-bold text-rose-900">需要大家一起选一个折中方案</h3>
          <p className="mt-0.5 text-xs text-rose-800">{summary}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {options.map((opt) => {
          const isSelected = selectedOptionKey === opt.option_key;
          return (
            <div
              key={opt.option_key}
              className={`flex flex-col justify-between rounded-2xl border bg-white p-4 shadow-sm transition ${
                isSelected ? "border-accent ring-2 ring-accent/20" : "border-line"
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-semibold text-accent">
                    {opt.title}
                  </span>
                  <span className="text-xs font-semibold text-ink tabular-nums">
                    {opt.avg_cost_est !== null ? `¥${opt.avg_cost_est}/人(估)` : "待确认"}
                  </span>
                </div>
                <h4 className="mt-2 text-base font-bold text-ink">{opt.restaurant_name}</h4>
                <p className="mt-0.5 text-xs text-muted">
                  {opt.near_station ? `${opt.near_station}附近 · ` : ""}
                  最晚预计 {formatTimeHHMM(opt.latest_eta)} 到达
                </p>
                <p className="mt-2 rounded-lg bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink">
                  {opt.tradeoff_text}
                </p>
                {opt.large_delay_warning && (
                  <p className="mt-1 text-[11px] text-amber-700">延后超过 45 分钟，建议考虑换商圈</p>
                )}
                {onVote && (
                  <VoteBar
                    optionKey={opt.option_key}
                    summary={votesByKey[opt.option_key]}
                    onVote={onVote}
                  />
                )}
              </div>

              <button
                type="button"
                onClick={() => onSelect(opt)}
                className="mt-3 inline-flex min-h-[40px] w-full items-center justify-center gap-1.5 rounded-xl bg-accent px-3 py-2 text-xs font-semibold text-white hover:bg-accent-hover"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {isSelected ? "已选此取舍 · 生成群消息" : "采用这个方案并生成群消息"}
              </button>
            </div>
          );
        })}
      </div>

      {fallbacks.length > 0 && (
        <div className="rounded-xl bg-white/80 px-3 py-2 text-xs text-muted">
          <div className="font-medium text-ink">其他可选思路：</div>
          <ul className="mt-1 list-inside list-disc space-y-0.5">
            {fallbacks.map((tip) => (
              <li key={tip}>{tip}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
