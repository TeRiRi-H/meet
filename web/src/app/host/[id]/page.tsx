"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { ClipboardPaste, Plus, RefreshCw } from "lucide-react";
import { ActivityStrip } from "@/components/ActivityStrip";
import { CandidateCard } from "@/components/CandidateCard";
import { ConfirmedCard } from "@/components/ConfirmedCard";
import { ConflictChoiceCard } from "@/components/ConflictChoiceCard";
import { GroupMessageModal } from "@/components/GroupMessageModal";
import { InvitePanel } from "@/components/InvitePanel";
import { ManualRestaurantDialog } from "@/components/ManualRestaurantDialog";
import { PasteImportModal } from "@/components/PasteImportModal";
import { QuickChatBar } from "@/components/QuickChatBar";
import { StrategyTabs } from "@/components/StrategyTabs";
import { WeatherAlertBanner } from "@/components/WeatherAlertBanner";
import { WhatIfSliders } from "@/components/WhatIfSliders";
import { api } from "@/lib/api";
import { formatDateTimeLabel } from "@/lib/format";
import { subscribeGatheringEvents } from "@/lib/sse";
import type {
  ConflictOption,
  GatheringView,
  ParsedRestaurantCandidate,
  RestaurantEval,
  SortStrategy,
  VoteCountSummary,
  VoteStance,
  WeatherAnalysisResponse,
} from "@/lib/types";

export default function HostWorkspacePage() {
  const params = useParams<{ id: string }>();
  const ref = params.id;
  const [view, setView] = useState<GatheringView | null>(null);
  const [weather, setWeather] = useState<WeatherAnalysisResponse | null>(null);
  const [invitePath, setInvitePath] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatFeedback, setChatFeedback] = useState<string | null>(null);
  const [clarifications, setClarifications] = useState<string[]>([]);
  const [manualOpen, setManualOpen] = useState(false);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [patchTarget, setPatchTarget] = useState<RestaurantEval | null>(null);
  const [msgModalOpen, setMsgModalOpen] = useState(false);
  const [modalMessage, setModalMessage] = useState("");
  const [modalFinalNotice, setModalFinalNotice] = useState("");
  const [staleNotice, setStaleNotice] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await api.getGathering(ref);
      setView(data);
      setStaleNotice(data.is_stale);
      void api
        .getWeatherAnalysis(ref)
        .then(setWeather)
        .catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载聚会失败，请确认链接是否有效");
    } finally {
      setLoading(false);
    }
  }, [ref]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!view?.id) return;
    return subscribeGatheringEvents(view.id, (type, payload) => {
      if (type === "snapshot_updated" || type === "vote_updated") {
        if (payload.revision && payload.revision > view.revision) {
          setStaleNotice(true);
          void load();
        } else if (type === "vote_updated") {
          void load();
        }
      }
    });
  }, [view?.id, view?.revision, load]);

  const votesByKey = useMemo(() => {
    const map: Record<string, VoteCountSummary> = {};
    for (const item of view?.votes_summary || []) map[item.option_key] = item;
    return map;
  }, [view?.votes_summary]);

  const membersForStrategy = useMemo(() => {
    if (view?.participants?.length) {
      return view.participants.map((p) => ({ id: p.id, display_name: p.display_name }));
    }
    return (view?.participants_summary || []).map((p) => ({
      id: p.id,
      display_name: p.display_name,
    }));
  }, [view]);

  const handleStrategy = async (strategy: SortStrategy, prioritizeMemberId?: string) => {
    if (!view) return;
    try {
      const updated = await api.recompute(view.share_code, {
        expected_revision: view.revision,
        strategy,
        prioritize_member_id: prioritizeMemberId,
      });
      setView(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "切换策略失败");
      void load();
    }
  };

  const handleLock = async (restaurantId: string, lock: boolean) => {
    if (!view) return;
    try {
      const updated = await api.recompute(view.share_code, {
        expected_revision: view.revision,
        locked_restaurant_id: lock ? restaurantId : undefined,
        unlock_restaurant: !lock,
      });
      setView(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "更新锁定状态失败");
    }
  };

  const handleConfirm = async (restaurantId: string, opt?: ConflictOption) => {
    if (!view) return;
    try {
      const res = await api.confirmGathering(view.share_code, {
        restaurant_id: restaurantId,
        confirmed_time: opt?.suggested_time || undefined,
        selected_option_key: opt?.option_key,
      });
      setView(res.gathering);
      setModalMessage(res.group_message);
      setModalFinalNotice(res.final_notice || res.gathering.final_notice_draft || "");
      setMsgModalOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "确认方案失败");
    }
  };

  const handleChat = async (message: string) => {
    if (!view) return;
    setChatLoading(true);
    setChatFeedback(null);
    setClarifications([]);
    try {
      const res = await api.chatUpdate(view.share_code, message, view.revision);
      setChatFeedback(res.message);
      setClarifications(res.clarification_needed || []);
      setView(res.gathering);
    } catch (err) {
      setChatFeedback(err instanceof Error ? err.message : "解析失败，请直接用工作台按钮调整");
    } finally {
      setChatLoading(false);
    }
  };

  const handleManualSubmit = async (payload: {
    restaurant_id?: string;
    name?: string;
    near_station?: string;
    avg_cost_est?: number;
    open_hours_raw?: string;
  }) => {
    if (!view) return;
    const updated = await api.addOrPatchRestaurant(view.share_code, {
      expected_revision: view.revision,
      ...payload,
    });
    setView(updated);
  };

  const handleInviteToggle = async (action: "enable" | "disable" | "reset") => {
    if (!view) return;
    const res = await api.toggleInvite(view.share_code, action);
    if (res.invite_path) setInvitePath(res.invite_path);
    else if (!res.invite_enabled) setInvitePath(null);
    await load();
  };

  const handleVote = async (optionKey: string, stance: VoteStance) => {
    if (!view) return;
    try {
      await api.castVote(view.share_code, {
        expected_revision: view.revision,
        option_key: optionKey,
        stance,
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "表态失败");
    }
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-line bg-white p-8 text-center text-sm text-muted">
        正在加载聚会工作台...
      </div>
    );
  }

  if (!view) {
    return (
      <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error || "未找到该聚会"}
      </div>
    );
  }

  const decision = view.decision;

  return (
    <div className="space-y-4">
      <section className="rounded-2xl border border-line bg-white p-4 shadow-card">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h1 className="text-lg font-bold text-ink">{view.title}</h1>
            <p className="mt-0.5 text-xs text-muted">
              {formatDateTimeLabel(view.target_time)} · 版本 v{view.revision} ·{" "}
              {view.mode === "collab" ? "多人协作模式" : "单人代填模式"}
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => setPasteOpen(true)}
              className="inline-flex items-center gap-1 rounded-full border border-line px-3 py-1.5 text-xs font-medium text-ink hover:border-accent"
            >
              <ClipboardPaste className="h-3.5 w-3.5 text-accent" />
              粘贴拉店
            </button>
            <button
              type="button"
              onClick={() => {
                setPatchTarget(null);
                setManualOpen(true);
              }}
              className="inline-flex items-center gap-1 rounded-full border border-line px-3 py-1.5 text-xs font-medium text-ink hover:border-accent"
            >
              <Plus className="h-3.5 w-3.5" />
              添加餐厅
            </button>
          </div>
        </div>

        <div className="mt-3 border-t border-line pt-3">
          <StrategyTabs
            value={view.strategy}
            members={membersForStrategy}
            onChange={handleStrategy}
          />
        </div>
      </section>

      {staleNotice && (
        <div className="flex items-center justify-between rounded-xl bg-amber-50 px-3.5 py-2 text-xs text-amber-800">
          <span>条件已更新，待复核最新方案</span>
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex items-center gap-1 font-semibold underline"
          >
            <RefreshCw className="h-3 w-3" /> 刷新
          </button>
        </div>
      )}

      {error && (
        <div className="rounded-xl bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">{error}</div>
      )}

      <ActivityStrip items={view.recent_changes} />

      <WeatherAlertBanner
        data={weather}
        onShareWeatherMessage={(msg) => {
          setModalMessage(msg);
          setModalFinalNotice(view.final_notice_draft || "");
          setMsgModalOpen(true);
        }}
      />

      {view.status === "confirmed" && (
        <ConfirmedCard
          shareCode={view.share_code}
          confirmedTime={view.confirmed_time}
          message={view.confirmed_message}
          navLinks={view.navigation_links}
          onCopyMessage={() => {
            setModalMessage(view.confirmed_message || "");
            setModalFinalNotice(view.final_notice_draft || "");
            setMsgModalOpen(true);
          }}
        />
      )}

      <InvitePanel
        inviteEnabled={view.invite_enabled}
        invitePath={invitePath}
        onToggle={handleInviteToggle}
      />

      {decision && (
        <WhatIfSliders
          decision={decision}
          targetTimeIso={view.target_time}
          strictArrivalTime={view.strict_arrival_time}
          onApplyTimeDelay={async (newIso) => {
            try {
              const updated = await api.recompute(view.share_code, {
                target_time: newIso,
                strict_arrival_time: true,
              });
              setView(updated);
            } catch (err) {
              setError(err instanceof Error ? err.message : "应用新时间失败");
            }
          }}
          onNotifyBudgetDraft={(msg) => {
            setModalMessage(msg);
            setModalFinalNotice(view.final_notice_draft || "");
            setMsgModalOpen(true);
          }}
        />
      )}

      {decision && decision.outcome_type === "conflict" && (
        <ConflictChoiceCard
          summary={decision.conflict_summary || "存在条件冲突"}
          options={decision.conflict_options}
          fallbacks={decision.fallback_suggestions}
          votesByKey={votesByKey}
          onVote={handleVote}
          onSelect={(opt) => void handleConfirm(opt.restaurant_id, opt)}
        />
      )}

      {decision && decision.recommended && (
        <div className="space-y-3">
          <CandidateCard
            evaluation={decision.recommended}
            badge={decision.outcome_type === "locked_warning" ? "已锁定(需留意)" : "首选推荐"}
            isLocked={view.locked_restaurant_id === decision.recommended.restaurant_id}
            navLinks={view.navigation_links}
            voteOptionKey="top_1"
            voteSummary={votesByKey["top_1"]}
            onVote={handleVote}
            onLockToggle={handleLock}
            onConfirm={(rid) => void handleConfirm(rid)}
            onPatchMissing={(rest) => {
              setPatchTarget(rest);
              setManualOpen(true);
            }}
          />
          {decision.backup && (
            <CandidateCard
              evaluation={decision.backup}
              badge="备选方案"
              isLocked={view.locked_restaurant_id === decision.backup.restaurant_id}
              voteOptionKey="top_2"
              voteSummary={votesByKey["top_2"]}
              onVote={handleVote}
              onLockToggle={handleLock}
              onConfirm={(rid) => void handleConfirm(rid)}
              onPatchMissing={(rest) => {
                setPatchTarget(rest);
                setManualOpen(true);
              }}
            />
          )}
        </div>
      )}

      <QuickChatBar
        loading={chatLoading}
        feedback={chatFeedback}
        clarifications={clarifications}
        onSubmit={handleChat}
      />

      <p className="text-center text-[11px] text-muted">{view.estimate_disclaimer}</p>

      <ManualRestaurantDialog
        open={manualOpen}
        targetRestaurant={patchTarget}
        onClose={() => setManualOpen(false)}
        onSubmit={handleManualSubmit}
      />

      <PasteImportModal
        open={pasteOpen}
        onClose={() => setPasteOpen(false)}
        onParse={(text) => api.parseRestaurantText(view.share_code, text)}
        onImport={async (items: ParsedRestaurantCandidate[]) => {
          const updated = await api.batchImportRestaurants(view.share_code, items);
          setView(updated);
        }}
      />

      <GroupMessageModal
        open={msgModalOpen}
        message={modalMessage}
        finalNotice={modalFinalNotice || view.final_notice_draft || undefined}
        navLinks={view.navigation_links}
        calendarUrl={
          view.status === "confirmed"
            ? `/api/v1/g/${encodeURIComponent(view.share_code)}/calendar.ics`
            : undefined
        }
        onClose={() => setMsgModalOpen(false)}
        onCopied={() => {
          void api.trackCopyMessage(view.share_code).catch(() => {});
        }}
      />
    </div>
  );
}
