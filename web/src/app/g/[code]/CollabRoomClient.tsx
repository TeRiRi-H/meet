"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { Clock, ShieldCheck, Trash2, UserMinus } from "lucide-react";
import { ActivityStrip } from "@/components/ActivityStrip";
import { CandidateCard } from "@/components/CandidateCard";
import { ConfirmedCard } from "@/components/ConfirmedCard";
import { ConflictChoiceCard } from "@/components/ConflictChoiceCard";
import { GroupMessageModal } from "@/components/GroupMessageModal";
import { HubPicker } from "@/components/HubPicker";
import { WeatherAlertBanner } from "@/components/WeatherAlertBanner";
import { api, clearStoredToken, setStoredToken } from "@/lib/api";
import {
  formatDateTimeLabel,
  formatTimeHHMM,
  nextFridayEvening,
  toIsoWithCST,
  TRAVEL_MODE_LABEL,
} from "@/lib/format";
import { subscribeGatheringEvents } from "@/lib/sse";
import type {
  GatheringView,
  PublicGatheringSummary,
  TravelMode,
  VoteCountSummary,
  VoteStance,
  WeatherAnalysisResponse,
} from "@/lib/types";

interface Props {
  shareCode: string;
  inviteToken: string;
}

function parseOptionalPositiveInt(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const num = Number(trimmed);
  if (!Number.isFinite(num) || num <= 0) return null;
  return Math.round(num);
}

export default function CollabRoomClient({ shareCode, inviteToken }: Props) {
  const [pub, setPub] = useState<PublicGatheringSummary | null>(null);
  const [view, setView] = useState<GatheringView | null>(null);
  const [weather, setWeather] = useState<WeatherAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [msgOpen, setMsgOpen] = useState(false);
  const [msgText, setMsgText] = useState("");
  const [staleBanner, setStaleBanner] = useState(false);

  // Join form states
  const [name, setName] = useState("");
  const [originLabel, setOriginLabel] = useState("");
  const [originLng, setOriginLng] = useState(116.4618);
  const [originLat, setOriginLat] = useState(39.9088);
  const [hubId, setHubId] = useState<string | undefined>();
  const [departTime, setDepartTime] = useState(() => nextFridayEvening(18, 15));
  const [mode, setMode] = useState<TravelMode>("transit");
  const [budgetMax, setBudgetMax] = useState("");
  const [preferredCuisine, setPreferredCuisine] = useState("");
  const [maxCommuteMin, setMaxCommuteMin] = useState("");
  const [dietaryText, setDietaryText] = useState("");
  const [privateNote, setPrivateNote] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadJoined = useCallback(async () => {
    try {
      const data = await api.getGathering(shareCode);
      setView(data);
      setStaleBanner(data.is_stale);
      void api
        .getWeatherAnalysis(shareCode)
        .then(setWeather)
        .catch(() => {});
      return true;
    } catch {
      return false;
    }
  }, [shareCode]);

  useEffect(() => {
    const boot = async () => {
      setLoading(true);
      setError(null);
      const alreadyIn = await loadJoined();
      if (!alreadyIn) {
        try {
          const summary = await api.getPublicSummary(shareCode, inviteToken);
          setPub(summary);
          const mem = await api.getMemoryProfile().catch(() => null);
          if (mem?.memory_opt_in && mem.preferences) {
            setOriginLabel(mem.preferences.default_origin_label || "");
            if (mem.preferences.default_origin_lng !== null) {
              setOriginLng(mem.preferences.default_origin_lng);
            }
            if (mem.preferences.default_origin_lat !== null) {
              setOriginLat(mem.preferences.default_origin_lat);
            }
            setMode(mem.preferences.default_travel_mode || "transit");
            if (mem.preferences.default_budget_max) {
              setBudgetMax(String(mem.preferences.default_budget_max));
            }
            setDietaryText(mem.preferences.dietary_tags.join(" "));
          }
        } catch (err) {
          setError(err instanceof Error ? err.message : "邀请链接无效或已关闭");
        }
      }
      setLoading(false);
    };
    void boot();
  }, [shareCode, inviteToken, loadJoined]);

  useEffect(() => {
    if (!view?.id) return;
    return subscribeGatheringEvents(view.id, (type) => {
      if (type === "snapshot_updated" || type === "vote_updated") {
        setStaleBanner(true);
        void loadJoined();
      }
    });
  }, [view?.id, loadJoined]);

  const votesByKey = useMemo(() => {
    const map: Record<string, VoteCountSummary> = {};
    for (const item of view?.votes_summary || []) map[item.option_key] = item;
    return map;
  }, [view?.votes_summary]);

  const handleJoin = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!inviteToken) {
      setError("缺少邀请令牌，请使用发起人发送的完整邀请链接");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const joined = await api.joinGathering(shareCode, {
        invite_token: inviteToken,
        display_name: name.trim(),
        origin_label: originLabel.trim() || "已选站点",
        origin_lng: originLng,
        origin_lat: originLat,
        hub_id: hubId,
        earliest_departure_at: toIsoWithCST(departTime),
        travel_mode: mode,
        budget_max: parseOptionalPositiveInt(budgetMax),
        budget_level: parseOptionalPositiveInt(budgetMax) !== null ? "must" : "any",
        dietary_tags: dietaryText.split(/[\s,，]+/).filter(Boolean),
        dietary_level: "must",
        preferred_cuisines: preferredCuisine
          .split(/[\s,，、]+/)
          .map((s) => s.trim())
          .filter(Boolean),
        max_commute_min: parseOptionalPositiveInt(maxCommuteMin),
        private_note: privateNote.trim() || null,
      });
      if (joined.participant_token) {
        setStoredToken(`pgm_part_${shareCode}`, joined.participant_token);
      }
      setView(joined);
      void api
        .getWeatherAnalysis(shareCode)
        .then(setWeather)
        .catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "提交失败，请重试");
    } finally {
      setSubmitting(false);
    }
  };

  const handleQuickUpdate = async (
    body: Parameters<typeof api.updateMe>[1],
  ) => {
    if (!view) return;
    setError(null);
    try {
      const updated = await api.updateMe(shareCode, {
        expected_participant_version: view.my_profile?.row_version,
        ...body,
      });
      setView(updated);
      if (updated.group_message_draft) {
        setMsgText(updated.group_message_draft);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "更新失败");
      void loadJoined();
    }
  };

  const handleWithdrawDelete = async () => {
    if (!window.confirm("确认撤回并永久删除你的个人资料吗？")) return;
    try {
      await api.deleteMe(shareCode, "主动撤回删除");
      clearStoredToken(`pgm_part_${shareCode}`);
      setView(null);
      const summary = await api.getPublicSummary(shareCode, inviteToken).catch(() => null);
      setPub(summary);
    } catch (err) {
      setError(err instanceof Error ? err.message : "撤回失败");
    }
  };

  const handleVote = async (optionKey: string, stance: VoteStance) => {
    if (!view) return;
    try {
      await api.castVote(shareCode, {
        expected_revision: view.revision,
        option_key: optionKey,
        stance,
      });
      await loadJoined();
    } catch (err) {
      setError(err instanceof Error ? err.message : "表态失败");
    }
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-line bg-white p-8 text-center text-sm text-muted">
        正在打开聚会房间...
      </div>
    );
  }

  if (!view && pub) {
    return (
      <form onSubmit={handleJoin} className="space-y-4">
        <section className="rounded-2xl border border-line bg-white p-4 shadow-card">
          <h1 className="text-lg font-bold text-ink">加入「{pub.title}」</h1>
          <p className="mt-1 text-xs text-muted">
            {formatDateTimeLabel(pub.target_time)} · 已有 {pub.participants_count} 人加入
            {pub.cuisine_keywords.length ? ` · ${pub.cuisine_keywords.join("/")}` : ""}
          </p>
          <p className="mt-2 flex items-center gap-1.5 rounded-xl bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            免注册填写。你的出发地、预算上限和私人备注不会公开给他人；团内只展示预计路程耗时。
          </p>
        </section>

        <section className="space-y-3 rounded-2xl border border-line bg-white p-4 shadow-card">
          <label className="block text-xs font-medium text-muted">
            怎么称呼你（群里昵称）
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="例如：小满"
              className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink outline-none focus:border-accent"
            />
          </label>
          <div className="space-y-1">
            <span className="text-xs font-medium text-muted">出发附近地铁站 / 商圈</span>
            <HubPicker
              city={pub.city}
              valueLabel={originLabel}
              onSelect={(hub) => {
                setOriginLabel(hub.label);
                setOriginLng(hub.lng);
                setOriginLat(hub.lat);
                setHubId(hub.hub_id);
              }}
            />
          </div>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <label className="block text-xs font-medium text-muted">
              最早能几点出发
              <input
                type="datetime-local"
                value={departTime}
                onChange={(e) => setDepartTime(e.target.value)}
                className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-xs text-ink outline-none focus:border-accent"
              />
            </label>
            <label className="block text-xs font-medium text-muted">
              出行方式
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as TravelMode)}
                className="mt-1 w-full rounded-xl border border-line bg-white px-3 py-2 text-xs text-ink outline-none focus:border-accent"
              >
                {(Object.keys(TRAVEL_MODE_LABEL) as TravelMode[]).map((k) => (
                  <option key={k} value={k}>
                    {TRAVEL_MODE_LABEL[k]}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <label className="block text-xs font-medium text-muted">
              人均预算上限（私密，可选）
              <input
                type="number"
                min={1}
                max={100000}
                value={budgetMax}
                onChange={(e) => setBudgetMax(e.target.value)}
                placeholder="不限"
                className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-xs text-ink outline-none focus:border-accent"
              />
            </label>
            <label className="block text-xs font-medium text-muted">
              忌口（可选）
              <input
                value={dietaryText}
                onChange={(e) => setDietaryText(e.target.value)}
                placeholder="如：不吃辣、清真"
                className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-xs text-ink outline-none focus:border-accent"
              />
            </label>
          </div>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <label className="block text-xs font-medium text-muted">
              想吃什么（可选）
              <input
                value={preferredCuisine}
                onChange={(e) => setPreferredCuisine(e.target.value)}
                placeholder="如：火锅、家常菜、江浙菜"
                className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-xs text-ink outline-none focus:border-accent"
              />
            </label>
            <label className="block text-xs font-medium text-muted">
              通勤预期时间上限（分钟，可选）
              <input
                type="number"
                min={1}
                max={300}
                value={maxCommuteMin}
                onChange={(e) => setMaxCommuteMin(e.target.value)}
                placeholder="如：35"
                className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-xs text-ink outline-none focus:border-accent"
              />
            </label>
          </div>
          <label className="block text-xs font-medium text-muted">
            私人备注（仅自己可见）
            <input
              value={privateNote}
              onChange={(e) => setPrivateNote(e.target.value)}
              placeholder="例如：这周想省一点"
              className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-xs text-ink outline-none focus:border-accent"
            />
          </label>
        </section>

        {error && (
          <div className="rounded-xl bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">{error}</div>
        )}

        <button
          type="submit"
          disabled={submitting || !name.trim()}
          className="min-h-[48px] w-full rounded-2xl bg-accent py-3 text-sm font-semibold text-white hover:bg-accent-hover disabled:opacity-50"
        >
          {submitting ? "正在提交并重新计算..." : "提交并查看公平方案"}
        </button>
      </form>
    );
  }

  if (!view) {
    return (
      <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error || "无法访问该聚会"}
      </div>
    );
  }

  const decision = view.decision;

  return (
    <div className="space-y-4">
      <section className="rounded-2xl border border-line bg-white p-4 shadow-card">
        <h1 className="text-lg font-bold text-ink">{view.title}</h1>
        <p className="mt-0.5 text-xs text-muted">
          {formatDateTimeLabel(view.target_time)} · 版本 v{view.revision}
        </p>

        {view.participants_summary && view.participants_summary.length > 0 && (
          <div className="mt-3 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
            {view.participants_summary.map((m) => (
              <div
                key={m.id}
                className={`flex items-center justify-between rounded-xl px-3 py-2 text-xs ${
                  m.status === "withdrawn"
                    ? "bg-stone-100 text-muted line-through"
                    : m.has_late_risk
                      ? "bg-rose-50 text-rose-800"
                      : "bg-canvas text-ink"
                }`}
              >
                <span className="font-medium">{m.display_name}</span>
                <span className="tabular-nums">
                  {m.status === "withdrawn"
                    ? "已退出"
                    : m.duration_min !== null
                      ? `${m.duration_min} 分钟 · ${formatTimeHHMM(m.eta)} 到`
                      : "计算中"}
                </span>
              </div>
            ))}
          </div>
        )}

        {view.my_profile && (
          <div className="mt-3 border-t border-line pt-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <button
                type="button"
                onClick={() => void handleQuickUpdate({ late_by_minutes: 15 })}
                className="inline-flex items-center gap-1 rounded-full border border-line px-3 py-1.5 hover:border-accent"
              >
                <Clock className="h-3.5 w-3.5 text-accent" />
                晚到 15 分钟
              </button>
              <button
                type="button"
                onClick={() => void handleQuickUpdate({ late_by_minutes: 30 })}
                className="inline-flex items-center gap-1 rounded-full border border-line px-3 py-1.5 hover:border-accent"
              >
                <Clock className="h-3.5 w-3.5 text-accent" />
                晚到 30 分钟
              </button>
              <button
                type="button"
                onClick={() =>
                  void handleQuickUpdate({
                    status: view.my_profile?.status === "withdrawn" ? "ready" : "withdrawn",
                    withdraw_reason: "临时有事",
                  })
                }
                className="inline-flex items-center gap-1 rounded-full border border-line px-3 py-1.5 text-muted hover:text-ink"
              >
                <UserMinus className="h-3.5 w-3.5" />
                {view.my_profile.status === "withdrawn" ? "我又能去了" : "临时去不了"}
              </button>
              <button
                type="button"
                onClick={() => void handleWithdrawDelete()}
                className="inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-rose-600 hover:bg-rose-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                撤回资料
              </button>
            </div>
          </div>
        )}
      </section>

      {staleBanner && (
        <div className="rounded-xl bg-amber-50 px-3.5 py-2 text-xs text-amber-800">
          房间条件已更新，已自动为你同步最新方案。
        </div>
      )}
      {error && (
        <div className="rounded-xl bg-rose-50 px-3.5 py-2 text-xs text-rose-700">{error}</div>
      )}

      <ActivityStrip items={view.recent_changes} />

      <WeatherAlertBanner
        data={weather}
        onShareWeatherMessage={(m) => {
          setMsgText(m);
          setMsgOpen(true);
        }}
      />

      {view.status === "confirmed" && (
        <ConfirmedCard
          shareCode={view.share_code}
          confirmedTime={view.confirmed_time}
          message={view.confirmed_message}
          navLinks={view.my_profile?.navigation_links || view.navigation_links}
          onCopyMessage={() => {
            setMsgText(view.confirmed_message || "");
            setMsgOpen(true);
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
          onSelect={(opt) => {
            setMsgText(opt.tradeoff_text);
            void handleVote(opt.option_key, "approve");
          }}
        />
      )}

      {decision && decision.recommended && (
        <CandidateCard
          evaluation={decision.recommended}
          badge="首选推荐"
          showActions={false}
          voteOptionKey="top_1"
          voteSummary={votesByKey["top_1"]}
          onVote={handleVote}
          navLinks={view.my_profile?.navigation_links || view.navigation_links}
        />
      )}

      {decision && decision.backup && (
        <CandidateCard
          evaluation={decision.backup}
          badge="备选方案"
          showActions={false}
          voteOptionKey="top_2"
          voteSummary={votesByKey["top_2"]}
          onVote={handleVote}
        />
      )}

      <p className="text-center text-[11px] text-muted">{view.estimate_disclaimer}</p>

      <GroupMessageModal
        open={msgOpen}
        message={msgText}
        navLinks={view.my_profile?.navigation_links || view.navigation_links}
        calendarUrl={
          view.status === "confirmed"
            ? `/api/v1/g/${encodeURIComponent(view.share_code)}/calendar.ics`
            : undefined
        }
        onClose={() => setMsgOpen(false)}
        onCopied={() => {
          void api.trackCopyMessage(view.share_code).catch(() => {});
        }}
      />
    </div>
  );
}
