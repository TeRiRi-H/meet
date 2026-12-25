"use client";

import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Lock,
  Navigation,
  Unlock,
} from "lucide-react";
import { formatTimeHHMM } from "@/lib/format";
import type { NavigationLinks, RestaurantEval, VoteCountSummary, VoteStance } from "@/lib/types";
import { VoteBar } from "./VoteBar";

interface CandidateCardProps {
  evaluation: RestaurantEval;
  badge?: string;
  isLocked?: boolean;
  showActions?: boolean;
  navLinks?: NavigationLinks;
  voteSummary?: VoteCountSummary;
  onLockToggle?: (restaurantId: string, lock: boolean) => void;
  onConfirm?: (restaurantId: string) => void;
  onPatchMissing?: (restaurant: RestaurantEval) => void;
  onVote?: (optionKey: string, stance: VoteStance) => void;
  voteOptionKey?: string;
}

export function CandidateCard({
  evaluation,
  badge,
  isLocked = false,
  showActions = true,
  navLinks,
  voteSummary,
  onLockToggle,
  onConfirm,
  onPatchMissing,
  onVote,
  voteOptionKey,
}: CandidateCardProps) {
  const unverifiedChecks = evaluation.checks.filter((c) => c.status === "unverified");
  const violatedChecks = evaluation.checks.filter((c) => c.status === "violated");

  return (
    <div className="rounded-2xl border border-line bg-surface p-4 shadow-card">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            {badge && (
              <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-semibold text-accent">
                {badge}
              </span>
            )}
            <h3 className="text-lg font-bold text-ink">{evaluation.name}</h3>
            {evaluation.source === "host_provided" && (
              <span className="rounded-full bg-sky-50 px-2 py-0.5 text-[11px] font-medium text-sky-700">
                发起人补充
              </span>
            )}
            {isLocked && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                <Lock className="h-3 w-3" /> 已锁定地点
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-muted">
            {evaluation.near_station ? `${evaluation.near_station}附近` : evaluation.address || "位置待补充"}
            {evaluation.metro_distance_m ? ` · 距地铁约 ${evaluation.metro_distance_m}m` : ""}
          </p>
          {evaluation.matched_cuisines && evaluation.matched_cuisines.length > 0 && (
            <div className="mt-1.5 flex flex-wrap gap-1">
              {evaluation.matched_cuisines.slice(0, 4).map((tag) => (
                <span
                  key={tag}
                  className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700"
                >
                  命中想吃 · {tag}
                </span>
              ))}
            </div>
          )}
        </div>
        <div className="text-right">
          <div className="text-base font-bold text-ink tabular-nums">
            {evaluation.avg_cost_est !== null ? `¥${evaluation.avg_cost_est}` : "待确认"}
          </div>
          <div className="text-[11px] text-muted">
            {evaluation.cost_source === "host_provided" ? "发起人补充" : "预计人均(估算)"}
          </div>
        </div>
      </div>

      {evaluation.reason_summary && (
        <p className="mt-3 rounded-xl bg-canvas px-3 py-2 text-xs leading-relaxed text-ink">
          {evaluation.reason_summary}
        </p>
      )}

      <div className="mt-3 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
        {evaluation.member_routes.map((mr) => (
          <div
            key={mr.member_id}
            className={`flex items-center justify-between rounded-xl px-3 py-2 text-xs ${
              mr.late_by_min > 0 || (mr.commute_over_min ?? 0) > 0
                ? "bg-rose-50 text-rose-800"
                : "bg-stone-50 text-ink"
            }`}
          >
            <span className="font-medium">{mr.display_name}</span>
            <span className="tabular-nums">
              {mr.duration_min !== null ? `${mr.duration_min} 分钟` : "待查"}
              {" · "}
              {mr.eta ? `${formatTimeHHMM(mr.eta)} 到` : "--:--"}
              {mr.late_by_min > 0 && ` (晚 ${mr.late_by_min} 分)`}
              {(mr.commute_over_min ?? 0) > 0 && ` (超预期 ${mr.commute_over_min} 分)`}
            </span>
          </div>
        ))}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        <span className="inline-flex items-center gap-1">
          <Clock className="h-3.5 w-3.5" />
          最长路程 {evaluation.max_duration_min ?? "--"} 分钟（估算）
        </span>
        {evaluation.total_duration_min !== null && (
          <span>合计 {evaluation.total_duration_min} 分钟</span>
        )}
        {evaluation.open_hours_raw && <span>营业 {evaluation.open_hours_raw}</span>}
      </div>

      {(unverifiedChecks.length > 0 || violatedChecks.length > 0) && (
        <div className="mt-3 space-y-1.5">
          {violatedChecks.map((c, idx) => (
            <div
              key={`${c.kind}-${idx}`}
              className="flex items-center gap-1.5 rounded-lg bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700"
            >
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{c.message}</span>
            </div>
          ))}
          {unverifiedChecks.map((c, idx) => (
            <div
              key={`${c.kind}-${idx}`}
              className="flex items-center justify-between gap-2 rounded-lg bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800"
            >
              <span className="flex items-center gap-1.5">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                待确认：{c.message}
              </span>
              {onPatchMissing && (
                <button
                  type="button"
                  onClick={() => onPatchMissing(evaluation)}
                  className="shrink-0 font-semibold underline"
                >
                  补全
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {onVote && voteOptionKey && (
        <VoteBar
          optionKey={voteOptionKey}
          summary={voteSummary}
          onVote={onVote}
        />
      )}

      {showActions && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {onConfirm && (
            <button
              type="button"
              onClick={() => onConfirm(evaluation.restaurant_id)}
              className="inline-flex min-h-[40px] flex-1 items-center justify-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-sm font-semibold text-white transition hover:bg-accent-hover"
            >
              <CheckCircle2 className="h-4 w-4" />
              选这家并生成群消息
            </button>
          )}
          {onLockToggle && (
            <button
              type="button"
              onClick={() => onLockToggle(evaluation.restaurant_id, !isLocked)}
              className="inline-flex min-h-[40px] items-center gap-1 rounded-xl border border-line bg-white px-3 py-2 text-xs font-medium text-ink hover:border-accent"
            >
              {isLocked ? <Unlock className="h-3.5 w-3.5" /> : <Lock className="h-3.5 w-3.5" />}
              {isLocked ? "解除锁定" : "锁定只改时间"}
            </button>
          )}
          {navLinks?.amap && (
            <a
              href={navLinks.amap}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-[40px] items-center gap-1 rounded-xl border border-line bg-white px-3 py-2 text-xs font-medium text-ink hover:border-accent"
            >
              <Navigation className="h-3.5 w-3.5 text-accent" />
              导航
            </a>
          )}
        </div>
      )}
    </div>
  );
}
