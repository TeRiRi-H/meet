"use client";

import { useCallback, useEffect, useState } from "react";
import { ClipboardPaste, RotateCcw, Sparkles } from "lucide-react";
import { CandidateCard } from "@/components/CandidateCard";
import { ConflictChoiceCard } from "@/components/ConflictChoiceCard";
import { GroupMessageModal } from "@/components/GroupMessageModal";
import { PasteImportModal } from "@/components/PasteImportModal";
import { StrategyTabs } from "@/components/StrategyTabs";
import { WhatIfSliders } from "@/components/WhatIfSliders";
import { api } from "@/lib/api";
import type { ConflictOption, DemoResponse, SortStrategy } from "@/lib/types";

export default function DemoPage() {
  const [data, setData] = useState<DemoResponse | null>(null);
  const [azheDelayed, setAzheDelayed] = useState(false);
  const [xiaomanBudgetCap, setXiaomanBudgetCap] = useState(false);
  const [strategy, setStrategy] = useState<SortStrategy>("minimax");
  const [prioritizeMemberId, setPrioritizeMemberId] = useState<string | undefined>();
  const [selectedOptionKey, setSelectedOptionKey] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [customDraft, setCustomDraft] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const runStep = useCallback(
    async (opts: {
      azheDelayed: boolean;
      xiaomanBudgetCap: boolean;
      strategy: SortStrategy;
      prioritizeMemberId?: string;
      selectedOptionKey?: string | null;
    }) => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.stepDemoDinner({
          azhe_delayed: opts.azheDelayed,
          xiaoman_budget_cap: opts.xiaomanBudgetCap,
          strategy: opts.strategy,
          prioritize_member_id: opts.prioritizeMemberId,
          selected_option_key: opts.selectedOptionKey,
        });
        setData(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : "加载演示数据失败");
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    void runStep({
      azheDelayed: false,
      xiaomanBudgetCap: false,
      strategy: "minimax",
    });
  }, [runStep]);

  const applyChange = (next: {
    azheDelayed?: boolean;
    xiaomanBudgetCap?: boolean;
    strategy?: SortStrategy;
    prioritizeMemberId?: string;
    selectedOptionKey?: string | null;
  }) => {
    const a = next.azheDelayed ?? azheDelayed;
    const x = next.xiaomanBudgetCap ?? xiaomanBudgetCap;
    const s = next.strategy ?? strategy;
    const p = next.prioritizeMemberId ?? (s === "prioritize_member" ? prioritizeMemberId : undefined);
    const k = next.selectedOptionKey !== undefined ? next.selectedOptionKey : selectedOptionKey;
    setAzheDelayed(a);
    setXiaomanBudgetCap(x);
    setStrategy(s);
    setPrioritizeMemberId(p);
    setSelectedOptionKey(k);
    void runStep({
      azheDelayed: a,
      xiaomanBudgetCap: x,
      strategy: s,
      prioritizeMemberId: p,
      selectedOptionKey: k,
    });
  };

  const handleSelectConflict = async (opt: ConflictOption) => {
    setSelectedOptionKey(opt.option_key);
    await runStep({
      azheDelayed,
      xiaomanBudgetCap,
      strategy,
      prioritizeMemberId,
      selectedOptionKey: opt.option_key,
    });
    setModalOpen(true);
  };

  const decision = data?.decision;
  const members = [
    { id: "m_me", display_name: "我" },
    { id: "m_xiaoman", display_name: "小满" },
    { id: "m_azhe", display_name: "阿哲" },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2 rounded-2xl border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-900">
        <span className="inline-flex items-center gap-1.5 font-medium">
          <Sparkles className="h-3.5 w-3.5" />
          模拟演示数据 · 零登录、零定位、不消耗地图与模型配额
        </span>
        <button
          type="button"
          onClick={() =>
            applyChange({
              azheDelayed: false,
              xiaomanBudgetCap: false,
              strategy: "minimax",
              prioritizeMemberId: undefined,
              selectedOptionKey: null,
            })
          }
          className="inline-flex shrink-0 items-center gap-1 font-semibold underline"
        >
          <RotateCcw className="h-3 w-3" />
          重置
        </button>
      </div>

      <section className="rounded-2xl border border-line bg-white p-4 shadow-card">
        <h1 className="text-lg font-bold text-ink">周五三人晚餐体验剧场</h1>
        <p className="mt-1 text-xs leading-relaxed text-muted">
          周五 19:00 见。我与阿哲 18:10 出发，小满 18:15 出发。依次点击下方按钮体验临时变化与冲突二选一：
        </p>

        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => applyChange({ azheDelayed: !azheDelayed, selectedOptionKey: null })}
            className={`min-h-[38px] rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
              azheDelayed
                ? "bg-accent text-white"
                : "border border-line bg-canvas text-ink hover:border-accent"
            }`}
          >
            {azheDelayed ? "✓ 已加入：阿哲 18:40 出发" : "① 加入阿哲加班（18:40 出发）"}
          </button>
          <button
            type="button"
            onClick={() =>
              applyChange({ xiaomanBudgetCap: !xiaomanBudgetCap, selectedOptionKey: null })
            }
            className={`min-h-[38px] rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
              xiaomanBudgetCap
                ? "bg-accent text-white"
                : "border border-line bg-canvas text-ink hover:border-accent"
            }`}
          >
            {xiaomanBudgetCap ? "✓ 已加入：小满人均 ≤ 80 元" : "② 加入预算限制（人均 ≤ 80 元）"}
          </button>
          <button
            type="button"
            onClick={() => setPasteOpen(true)}
            className="inline-flex min-h-[38px] items-center gap-1 rounded-xl border border-line bg-canvas px-3 py-1.5 text-xs font-semibold text-ink hover:border-accent"
          >
            <ClipboardPaste className="h-3.5 w-3.5 text-accent" />
            粘贴口令拉店 PK
          </button>
        </div>

        {data?.imported_names && data.imported_names.length > 0 && (
          <p className="mt-2 rounded-lg bg-emerald-50 px-3 py-1.5 text-xs text-emerald-800">
            已从口令导入 {data.imported_names.join("、")} 参与三人对比。
          </p>
        )}

        {(azheDelayed || xiaomanBudgetCap) && (
          <p className="mt-2.5 rounded-lg bg-canvas px-3 py-1.5 text-xs text-muted">
            {azheDelayed && !xiaomanBudgetCap && "仅更新了阿哲的出发时间（18:10 → 18:40），其他条件不变。"}
            {!azheDelayed && xiaomanBudgetCap && "仅加入了人均 ≤ 80 元预算限制，其他条件不变。"}
            {azheDelayed && xiaomanBudgetCap && "保留了阿哲 18:40 出发与人均 ≤ 80 元两个约束，当前无全满足解，请从下方二选一。"}
          </p>
        )}

        <div className="mt-3 border-t border-line pt-3">
          <StrategyTabs
            value={strategy}
            members={members}
            prioritizeMemberId={prioritizeMemberId}
            onChange={(nextStrategy, memberId) =>
              applyChange({ strategy: nextStrategy, prioritizeMemberId: memberId })
            }
          />
        </div>
      </section>

      {error && (
        <div className="rounded-xl bg-rose-50 px-4 py-3 text-xs text-rose-700">{error}</div>
      )}

      {loading && !decision && (
        <div className="rounded-2xl border border-line bg-white p-8 text-center text-sm text-muted">
          正在计算三人路程与公平方案...
        </div>
      )}

      {decision && (
        <WhatIfSliders
          decision={decision}
          targetTimeIso={data?.target_time || "2026-12-25T19:00:00+08:00"}
          strictArrivalTime
          onNotifyBudgetDraft={(msg) => {
            setCustomDraft(msg);
            setModalOpen(true);
          }}
        />
      )}

      {decision && decision.outcome_type === "conflict" && (
        <ConflictChoiceCard
          summary={decision.conflict_summary || "存在条件冲突"}
          options={decision.conflict_options}
          fallbacks={decision.fallback_suggestions}
          selectedOptionKey={selectedOptionKey}
          onSelect={handleSelectConflict}
        />
      )}

      {decision && decision.recommended && (
        <div className="space-y-3">
          <CandidateCard
            evaluation={decision.recommended}
            badge="首选推荐"
            navLinks={data?.navigation_links}
            onConfirm={() => setModalOpen(true)}
          />
          {decision.backup && (
            <CandidateCard
              evaluation={decision.backup}
              badge="备选方案"
              showActions={false}
            />
          )}
        </div>
      )}

      {decision && decision.ranked_options.length > 2 && (
        <details className="rounded-2xl border border-line bg-white p-4">
          <summary className="cursor-pointer text-xs font-medium text-muted">
            查看其余 {decision.ranked_options.length - 2} 家候选餐厅对比
          </summary>
          <div className="mt-3 space-y-3">
            {decision.ranked_options.slice(2).map((ev) => (
              <CandidateCard key={ev.restaurant_id} evaluation={ev} showActions={false} />
            ))}
          </div>
        </details>
      )}

      {decision && decision.eliminated_options.length > 0 && (
        <details className="rounded-2xl border border-line bg-white p-4">
          <summary className="cursor-pointer text-xs font-medium text-muted">
            查看未满足条件的 {decision.eliminated_options.length} 家餐厅
          </summary>
          <div className="mt-3 space-y-3">
            {decision.eliminated_options.map((ev) => (
              <CandidateCard key={ev.restaurant_id} evaluation={ev} showActions={false} />
            ))}
          </div>
        </details>
      )}

      <PasteImportModal
        open={pasteOpen}
        demoMode
        onClose={() => setPasteOpen(false)}
        onDemoImport={async (text) => {
          const res = await api.demoImportText({
            text,
            azhe_delayed: azheDelayed,
            xiaoman_budget_cap: xiaomanBudgetCap,
            strategy,
            prioritize_member_id: prioritizeMemberId,
            selected_option_key: selectedOptionKey,
          });
          setData(res);
        }}
      />

      <GroupMessageModal
        open={modalOpen}
        message={customDraft || data?.group_message || ""}
        finalNotice={data?.final_notice}
        navLinks={data?.navigation_links}
        onClose={() => {
          setModalOpen(false);
          setCustomDraft(null);
        }}
      />
    </div>
  );
}
