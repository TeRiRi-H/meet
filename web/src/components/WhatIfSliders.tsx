"use client";

import { useMemo, useState } from "react";
import { Check, Copy, SlidersHorizontal, Sparkles } from "lucide-react";
import { copyToClipboard } from "@/lib/format";
import type { DecisionResult, RestaurantEval } from "@/lib/types";

interface WhatIfSlidersProps {
  decision: DecisionResult;
  targetTimeIso: string;
  strictArrivalTime?: boolean;
  onApplyTimeDelay?: (newTargetTimeIso: string, delayMin: number) => void;
  onNotifyBudgetDraft?: (message: string) => void;
}

interface SimulatedItem {
  ev: RestaurantEval;
  wasFeasible: boolean;
  nowFeasible: boolean;
  hasUnverified: boolean;
  extraTimeNeeded: number;
  extraBudgetNeeded: number;
}

function addMinutesIso(iso: string, minutes: number): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  dt.setMinutes(dt.getMinutes() + minutes);
  return dt.toISOString();
}

function formatHHMM(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "--:--";
  return dt.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
}

export function WhatIfSliders({
  decision,
  targetTimeIso,
  strictArrivalTime = true,
  onApplyTimeDelay,
  onNotifyBudgetDraft,
}: WhatIfSlidersProps) {
  const [timeRelaxMin, setTimeRelaxMin] = useState(0);
  const [budgetRelaxYuan, setBudgetRelaxYuan] = useState(0);
  const [copiedBudget, setCopiedBudget] = useState(false);

  const effectiveBudget = decision.effective_budget_max;
  const allCandidates = useMemo(() => {
    const map = new Map<string, RestaurantEval>();
    for (const item of [...decision.ranked_options, ...decision.eliminated_options]) {
      map.set(item.restaurant_id, item);
    }
    return Array.from(map.values());
  }, [decision]);

  const simulated = useMemo<SimulatedItem[]>(() => {
    return allCandidates.map((ev) => {
      let extraTimeNeeded = 0;
      let extraBudgetNeeded = 0;
      let otherHardViolation = false;
      let hasUnverified = false;

      for (const check of ev.checks) {
        if (check.level !== "must") continue;
        if (check.status === "unverified") {
          hasUnverified = true;
          continue;
        }
        if (check.status !== "violated") continue;
        if (check.kind === "arrival_time" || check.kind === "commute_limit") {
          extraTimeNeeded = Math.max(extraTimeNeeded, check.delta || 0);
        } else if (check.kind === "budget") {
          extraBudgetNeeded = Math.max(extraBudgetNeeded, check.delta || 0);
        } else {
          otherHardViolation = true;
        }
      }

      const timeOk = extraTimeNeeded <= timeRelaxMin;
      const budgetOk =
        extraBudgetNeeded === 0 ||
        (ev.avg_cost_est !== null && extraBudgetNeeded <= budgetRelaxYuan);
      const nowFeasible = !otherHardViolation && timeOk && budgetOk;

      return {
        ev,
        wasFeasible: !ev.has_must_violation,
        nowFeasible,
        hasUnverified,
        extraTimeNeeded,
        extraBudgetNeeded,
      };
    });
  }, [allCandidates, timeRelaxMin, budgetRelaxYuan]);

  const newlyUnlocked = useMemo(
    () => simulated.filter((s) => !s.wasFeasible && s.nowFeasible),
    [simulated],
  );
  const feasibleCount = useMemo(
    () => simulated.filter((s) => s.nowFeasible).length,
    [simulated],
  );

  if (allCandidates.length === 0) return null;

  const adjustedTimeIso = addMinutesIso(targetTimeIso, timeRelaxMin);
  const hasAdjustment = timeRelaxMin > 0 || budgetRelaxYuan > 0;

  const buildBudgetInquiry = () => {
    const sample = newlyUnlocked[0]?.ev || simulated.find((s) => s.nowFeasible)?.ev;
    const shopText = sample ? `多出「${sample.name}」等 ${newlyUnlocked.length || feasibleCount} 家选择` : `可选 ${feasibleCount} 家餐厅`;
    const timePart =
      timeRelaxMin > 0
        ? strictArrivalTime
          ? `把开饭时间挪到 ${formatHHMM(adjustedTimeIso)}（+${timeRelaxMin} 分钟）`
          : `通勤预期放宽 ${timeRelaxMin} 分钟`
        : "";
    const budgetPart = budgetRelaxYuan > 0 ? `人均预算放宽 ${budgetRelaxYuan} 元` : "";
    const combo = [timePart, budgetPart].filter(Boolean).join("，并");
    return `如果大家愿意${combo}，就能${shopText}，大家看这样行吗？`;
  };

  const handleBudgetCopy = async () => {
    const text = buildBudgetInquiry();
    if (onNotifyBudgetDraft) {
      onNotifyBudgetDraft(text);
      return;
    }
    const ok = await copyToClipboard(text);
    if (ok) {
      setCopiedBudget(true);
      setTimeout(() => setCopiedBudget(false), 2000);
    }
  };

  return (
    <section className="space-y-3 rounded-2xl border border-line bg-white p-4 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-sm font-bold text-ink">
          <SlidersHorizontal className="h-4 w-4 text-accent" />
          What-If 权衡滑条
        </div>
        <span className="rounded-full bg-canvas px-2.5 py-0.5 text-[11px] text-muted">
          纯本地即时试算 · 0 配额消耗
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-muted">
              {strictArrivalTime ? "晚一点开饭" : "放宽通勤预期"}
            </span>
            <span className="font-bold text-ink tabular-nums">
              {timeRelaxMin > 0
                ? strictArrivalTime
                  ? `+${timeRelaxMin} 分钟（${formatHHMM(adjustedTimeIso)}）`
                  : `+${timeRelaxMin} 分钟`
                : "不调整"}
            </span>
          </div>
          <input
            type="range"
            min={0}
            max={45}
            step={5}
            value={timeRelaxMin}
            onChange={(e) => setTimeRelaxMin(Number(e.target.value))}
            className="w-full accent-accent"
          />
        </label>

        <label className="block space-y-1.5">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-muted">
              {effectiveBudget !== null ? `预算放宽（当前上限 ¥${effectiveBudget}）` : "预算放宽试算"}
            </span>
            <span className="font-bold text-ink tabular-nums">
              {budgetRelaxYuan > 0 ? `+${budgetRelaxYuan} 元` : "不调整"}
            </span>
          </div>
          <input
            type="range"
            min={0}
            max={80}
            step={5}
            disabled={effectiveBudget === null}
            value={budgetRelaxYuan}
            onChange={(e) => setBudgetRelaxYuan(Number(e.target.value))}
            className="w-full accent-accent disabled:opacity-40"
          />
        </label>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-canvas px-3 py-2 text-xs">
        <span className="text-ink">
          当前可去 <strong className="tabular-nums">{feasibleCount}</strong> / {allCandidates.length} 家
          {newlyUnlocked.length > 0 && (
            <span className="ml-2 inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 font-semibold text-emerald-800">
              <Sparkles className="h-3 w-3" />
              新解锁 {newlyUnlocked.length} 家
            </span>
          )}
        </span>
        {hasAdjustment && (
          <button
            type="button"
            onClick={() => {
              setTimeRelaxMin(0);
              setBudgetRelaxYuan(0);
            }}
            className="text-muted underline hover:text-ink"
          >
            归零
          </button>
        )}
      </div>

      {hasAdjustment && newlyUnlocked.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {newlyUnlocked.slice(0, 6).map(({ ev, hasUnverified }) => (
            <span
              key={ev.restaurant_id}
              className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800"
            >
              {ev.name}
              {ev.avg_cost_est !== null ? ` ¥${ev.avg_cost_est}` : " 人均待确认"}
              {hasUnverified && <span className="text-[10px] text-amber-700">· 待确认</span>}
            </span>
          ))}
        </div>
      )}

      {hasAdjustment && (
        <div className="flex flex-wrap gap-2">
          {timeRelaxMin > 0 && strictArrivalTime && onApplyTimeDelay && (
            <button
              type="button"
              onClick={() => onApplyTimeDelay(adjustedTimeIso, timeRelaxMin)}
              className="inline-flex min-h-[36px] items-center justify-center rounded-xl bg-accent px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-accent-hover"
            >
              应用 {formatHHMM(adjustedTimeIso)} 开饭
            </button>
          )}
          <button
            type="button"
            onClick={() => void handleBudgetCopy()}
            className="inline-flex min-h-[36px] items-center gap-1 rounded-xl border border-line bg-white px-3.5 py-1.5 text-xs font-semibold text-ink hover:border-accent"
          >
            {copiedBudget ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5 text-accent" />}
            {copiedBudget ? "已复制征询文案" : "复制让步征询文案（不改写原预算）"}
          </button>
        </div>
      )}
    </section>
  );
}
