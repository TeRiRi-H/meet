"use client";

import { FormEvent, useMemo, useRef, useState, useEffect } from "react";
import Link from "next/link";
import {
  ChevronDown,
  ClipboardPaste,
  Copy,
  ExternalLink,
  Plus,
  Share2,
  Trash2,
  Check,
  AlertCircle,
} from "lucide-react";
import { ActivityStrip } from "@/components/ActivityStrip";
import { CandidateCard } from "@/components/CandidateCard";
import { ConflictChoiceCard } from "@/components/ConflictChoiceCard";
import { GroupMessageModal } from "@/components/GroupMessageModal";
import { HubPicker } from "@/components/HubPicker";
import { PasteImportModal } from "@/components/PasteImportModal";
import { StrategyTabs } from "@/components/StrategyTabs";
import { WhatIfSliders } from "@/components/WhatIfSliders";
import { api, setStoredToken } from "@/lib/api";
import { copyToClipboard, nextFridayEvening, toIsoWithCST, TRAVEL_MODE_LABEL } from "@/lib/format";
import type {
  CityInfo,
  ConflictOption,
  GatheringView,
  ParsedRestaurantCandidate,
  SortStrategy,
  TravelMode,
} from "@/lib/types";

interface DraftMember {
  id: string;
  display_name: string;
  role: "host" | "member";
  origin_label: string;
  origin_lng: number | null;
  origin_lat: number | null;
  hub_id?: string;
  city_code?: string;
  adcode?: string;
  preferred_cuisine: string;
  budget_max: string;
  travel_mode: TravelMode;
  max_commute_min: string;
  departure_time: string;
  dietary_text: string;
}

function getNextFriendName(members: DraftMember[]): string {
  const used = new Set(members.map((m) => m.display_name.trim()));
  for (let i = 0; i < 26; i += 1) {
    const candidate = `朋友 ${String.fromCharCode(65 + i)}`;
    if (!used.has(candidate)) return candidate;
  }
  let idx = 1;
  while (used.has(`朋友 ${idx}`)) idx += 1;
  return `朋友 ${idx}`;
}

const CITY_DEFAULTS: Record<
  string,
  Array<{ label: string; lng: number; lat: number; hub_id: string }>
> = {
  beijing: [
    { label: "国贸站", lng: 116.4618, lat: 39.9088, hub_id: "bj_guomao" },
    { label: "望京站", lng: 116.4694, lat: 39.9985, hub_id: "bj_wangjing" },
  ],
  shanghai: [
    { label: "人民广场站", lng: 121.4751, lat: 31.2328, hub_id: "sh_renminguangchang" },
    { label: "静安寺站", lng: 121.4455, lat: 31.2238, hub_id: "sh_jingansi" },
  ],
};

const QUICK_CUISINES = ["家常菜", "火锅", "江浙菜", "川菜", "日料", "粤菜"];

function parseOptionalPositiveInt(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const num = Number(trimmed);
  if (!Number.isFinite(num) || num <= 0) return null;
  return Math.round(num);
}

function createDefaultMembers(city: string): DraftMember[] {
  const presets = CITY_DEFAULTS[city] || CITY_DEFAULTS.beijing;
  return [
    {
      id: "m1",
      display_name: "我",
      role: "host",
      origin_label: presets[0].label,
      origin_lng: presets[0].lng,
      origin_lat: presets[0].lat,
      hub_id: presets[0].hub_id,
      preferred_cuisine: "",
      budget_max: "",
      travel_mode: "transit",
      max_commute_min: "",
      departure_time: "",
      dietary_text: "",
    },
    {
      id: "m2",
      display_name: "朋友 A",
      role: "member",
      origin_label: presets[1].label,
      origin_lng: presets[1].lng,
      origin_lat: presets[1].lat,
      hub_id: presets[1].hub_id,
      preferred_cuisine: "",
      budget_max: "",
      travel_mode: "transit",
      max_commute_min: "",
      departure_time: "",
      dietary_text: "",
    },
  ];
}

export function QuickPlanner() {
  const [cities, setCities] = useState<CityInfo[]>([
    { city: "beijing", city_name: "北京", city_code: "010", adcode: "110000", has_local_hubs: true, is_popular: true },
    { city: "shanghai", city_name: "上海", city_code: "021", adcode: "310000", has_local_hubs: true, is_popular: true },
  ]);
  const [city, setCity] = useState("beijing");
  const [cityQuery, setCityQuery] = useState("");
  const [cityDropdownOpen, setCityDropdownOpen] = useState(false);
  const [members, setMembers] = useState<DraftMember[]>(() => createDefaultMembers("beijing"));
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [targetTime, setTargetTime] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [memoryBanner, setMemoryBanner] = useState<{ staleDays: number } | null>(null);

  // Result state rendered directly on the same page.
  const [view, setView] = useState<GatheringView | null>(null);
  const [inviteUrl, setInviteUrl] = useState<string | null>(null);
  const [copiedInvite, setCopiedInvite] = useState(false);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [msgModalOpen, setMsgModalOpen] = useState(false);
  const [modalProposal, setModalProposal] = useState("");
  const [modalFinal, setModalFinal] = useState("");
  const resultsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api
      .listCities()
      .then((res) => {
        if (res.cities.length) setCities(res.cities);
      })
      .catch(() => {});

    api
      .getMemoryProfile()
      .then((profile) => {
        if (!profile.memory_opt_in || !profile.preferences) return;
        const p = profile.preferences;
        if (p.default_city && (p.default_city === "beijing" || p.default_city === "shanghai")) {
          setCity(p.default_city);
        }
        setMembers((prev) =>
          prev.map((m, idx) =>
            idx === 0
              ? {
                  ...m,
                  origin_label: p.default_origin_label || m.origin_label,
                  origin_lng: p.default_origin_lng ?? m.origin_lng,
                  origin_lat: p.default_origin_lat ?? m.origin_lat,
                  travel_mode: p.default_travel_mode || m.travel_mode,
                  budget_max: p.default_budget_max ? String(p.default_budget_max) : m.budget_max,
                  dietary_text: p.dietary_tags.join(" "),
                }
              : m,
          ),
        );
        if (profile.needs_reconfirm) {
          setMemoryBanner({ staleDays: profile.stale_days || 90 });
        }
      })
      .catch(() => {});
  }, []);

  const handleCityChange = (nextCity: string) => {
    const clean = nextCity.trim();
    if (!clean) return;
    setCityQuery("");
    setCityDropdownOpen(false);
    if (clean === city) return;
    setCity(clean);
    const presets = CITY_DEFAULTS[clean];
    setMembers((prev) =>
      prev.map((m, idx) =>
        presets?.[idx]
          ? {
              ...m,
              origin_label: presets[idx].label,
              origin_lng: presets[idx].lng,
              origin_lat: presets[idx].lat,
              hub_id: presets[idx].hub_id,
              city_code: undefined,
              adcode: undefined,
            }
          : {
              ...m,
              origin_label: "",
              origin_lng: null,
              origin_lat: null,
              hub_id: undefined,
              city_code: undefined,
              adcode: undefined,
            },
      ),
    );
  };

  const selectedCityInfo = useMemo(
    () =>
      cities.find((c) => c.city === city || c.city_name === city) || {
        city,
        city_name: city,
        city_code: "",
        adcode: "",
        has_local_hubs: false,
      },
    [cities, city],
  );

  const popularCities = useMemo(() => {
    const pop = cities.filter((c) => c.is_popular);
    return pop.length > 0 ? pop.slice(0, 10) : cities.slice(0, 10);
  }, [cities]);

  const filteredCities = useMemo(() => {
    const q = cityQuery.trim().toLowerCase();
    if (!q) return cities;
    return cities.filter(
      (c) =>
        c.city_name.toLowerCase().includes(q) ||
        c.city.toLowerCase().includes(q) ||
        c.city_code.includes(q),
    );
  }, [cities, cityQuery]);

  const updateMember = (idx: number, patch: Partial<DraftMember>) => {
    setMembers((prev) => prev.map((item, i) => (i === idx ? { ...item, ...patch } : item)));
  };

  const addMember = () => {
    setMembers((prev) => [
      ...prev,
      {
        id: `m_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
        display_name: getNextFriendName(prev),
        role: "member",
        origin_label: "",
        origin_lng: null,
        origin_lat: null,
        preferred_cuisine: "",
        budget_max: "",
        travel_mode: "transit",
        max_commute_min: "",
        departure_time: "",
        dietary_text: "",
      },
    ]);
  };

  const handleConfirmMemory = async () => {
    try {
      await api.confirmMemoryProfile();
      setMemoryBanner(null);
    } catch {
      setMemoryBanner(null);
    }
  };

  const handleSubmit = async (ev: FormEvent) => {
    ev.preventDefault();
    setError(null);
    const invalid = members.find((m) => m.origin_lng === null || m.origin_lat === null);
    if (invalid) {
      setError(`请先为「${invalid.display_name}」选择一个出发地铁站或商圈`);
      return;
    }
    setSubmitting(true);
    try {
      const aggregatedCuisines = Array.from(
        new Set(
          members.flatMap((m) =>
            m.preferred_cuisine
              .split(/[\s,，、]+/)
              .map((s) => s.trim())
              .filter(Boolean),
          ),
        ),
      );
      const created = await api.createGathering({
        title: `${selectedCityInfo.city_name}${members.length}人碰个面`,
        mode: "solo",
        city,
        target_time: targetTime ? toIsoWithCST(targetTime) : null,
        strict_arrival_time: Boolean(targetTime),
        cuisine_keywords: aggregatedCuisines,
        strategy: "minimax",
        participants: members.map((m) => ({
          display_name: m.display_name.trim() || "成员",
          role: m.role,
          origin: {
            label: m.origin_label.trim() || "已选站点",
            lng: m.origin_lng as number,
            lat: m.origin_lat as number,
            hub_id: m.hub_id,
            city_code: m.city_code || selectedCityInfo.city_code || undefined,
            adcode: m.adcode || selectedCityInfo.adcode || undefined,
          },
          earliest_departure_at: m.departure_time ? toIsoWithCST(m.departure_time) : null,
          travel_mode: m.travel_mode,
          budget_max: parseOptionalPositiveInt(m.budget_max),
          budget_level: parseOptionalPositiveInt(m.budget_max) !== null ? "must" : "any",
          dietary_tags: m.dietary_text.split(/[\s,，]+/).filter(Boolean),
          dietary_level: "must",
          preferred_cuisines: m.preferred_cuisine
            .split(/[\s,，、]+/)
            .map((s) => s.trim())
            .filter(Boolean),
          max_commute_min: parseOptionalPositiveInt(m.max_commute_min),
        })),
      });
      if (created.host_secret) {
        setStoredToken(`pgm_host_${created.share_code}`, created.host_secret);
        setStoredToken(`pgm_host_${created.id}`, created.host_secret);
      }
      setView(created);
      setInviteUrl(null);
      setTimeout(() => {
        resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 60);
    } catch (err) {
      setError(err instanceof Error ? err.message : "计算推荐失败，请稍后重试");
    } finally {
      setSubmitting(false);
    }
  };

  const handleStrategy = async (strategy: SortStrategy, prioritizeMemberId?: string) => {
    if (!view) return;
    try {
      const updated = await api.recompute(view.share_code, {
        expected_fields: { strategy: view.strategy },
        strategy,
        prioritize_member_id: prioritizeMemberId,
      });
      setView(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "切换排序失败");
    }
  };

  const handleLock = async (restaurantId: string, lock: boolean) => {
    if (!view) return;
    try {
      const updated = await api.recompute(view.share_code, {
        expected_fields: { locked_restaurant_id: view.locked_restaurant_id },
        locked_restaurant_id: lock ? restaurantId : undefined,
        unlock_restaurant: !lock,
      });
      setView(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "锁定失败");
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
      setModalProposal(res.group_message);
      setModalFinal(res.final_notice || res.gathering.final_notice_draft || "");
      setMsgModalOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "确认方案失败");
    }
  };

  const handleApplyTimeDelay = async (newIso: string) => {
    if (!view) return;
    try {
      const updated = await api.recompute(view.share_code, {
        target_time: newIso,
        strict_arrival_time: true,
      });
      setView(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "应用新时间失败");
    }
  };

  const handleEnableInvite = async () => {
    if (!view) return;
    try {
      const res = await api.toggleInvite(view.share_code, "enable");
      if (res.invite_path && typeof window !== "undefined") {
        const full = `${window.location.origin}${res.invite_path}`;
        setInviteUrl(full);
        const ok = await copyToClipboard(full);
        if (ok) {
          setCopiedInvite(true);
          setTimeout(() => setCopiedInvite(false), 2000);
        }
      }
      setView((prev) => (prev ? { ...prev, mode: "collab", invite_enabled: true } : prev));
    } catch (err) {
      setError(err instanceof Error ? err.message : "生成协作链接失败");
    }
  };

  const membersForStrategy = useMemo(() => {
    if (view?.participants?.length) {
      return view.participants.map((p) => ({ id: p.id, display_name: p.display_name }));
    }
    return (view?.participants_summary || []).map((p) => ({
      id: p.id,
      display_name: p.display_name,
    }));
  }, [view]);

  const decision = view?.decision;

  return (
    <div className="space-y-5">
      <section className="space-y-2 text-center sm:pt-3">
        <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">
          选好城市与所在地，立刻算出都方便的餐厅
        </h1>
        <p className="mx-auto max-w-lg text-xs leading-relaxed text-muted sm:text-sm">
          想吃什么、预算、通勤方式与预期时间都可选填，不填也能综合推荐；算完可直接在本页调整或发给朋友一起定。
        </p>
      </section>

      {memoryBanner && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
          <span className="inline-flex items-center gap-1.5">
            <AlertCircle className="h-4 w-4 shrink-0" />
            常用出发地与偏好已超过 {memoryBanner.staleDays} 天未核对，搬家或换公司了吗？
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void handleConfirmMemory()}
              className="rounded-full bg-amber-900 px-2.5 py-1 font-semibold text-white"
            >
              仍在使用
            </button>
            <Link href="/memory" className="font-semibold underline">
              去修改
            </Link>
          </div>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-3">
        <section className="space-y-2.5 rounded-2xl border border-line bg-white px-4 py-3 shadow-card">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-muted">
              所在城市：<strong className="text-ink">{selectedCityInfo.city_name}</strong>
              {!selectedCityInfo.has_local_hubs && (
                <span className="ml-1.5 rounded-full bg-sky-50 px-2 py-0.5 text-[10px] font-medium text-sky-700">
                  高德实时搜站
                </span>
              )}
            </span>
            <span className="text-[11px] text-muted">无需填家庭住址 · 支持全国任意城市</span>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {popularCities.map((c) => (
              <button
                key={c.city}
                type="button"
                onClick={() => handleCityChange(c.city)}
                className={`min-h-[30px] rounded-full px-3 text-xs font-semibold transition ${
                  city === c.city || city === c.city_name
                    ? "bg-accent text-white"
                    : "border border-line bg-canvas text-ink hover:border-accent"
                }`}
              >
                {c.city_name}
              </button>
            ))}
          </div>

          <div className="relative">
            <input
              value={cityQuery}
              onFocus={() => setCityDropdownOpen(true)}
              onBlur={() => setTimeout(() => setCityDropdownOpen(false), 160)}
              onChange={(e) => {
                setCityQuery(e.target.value);
                setCityDropdownOpen(true);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && cityQuery.trim()) {
                  e.preventDefault();
                  const exact = filteredCities[0];
                  handleCityChange(exact ? exact.city : cityQuery.trim());
                }
              }}
              placeholder="搜索更多城市或直接输入任意城市名（如：苏州、大理、桂林）"
              className="w-full rounded-xl border border-line bg-canvas px-3 py-2 text-xs text-ink outline-none focus:border-accent"
            />
            {cityDropdownOpen && (
              <div className="absolute left-0 right-0 z-30 mt-1 max-h-56 overflow-y-auto rounded-xl border border-line bg-white p-1.5 shadow-lg">
                {cityQuery.trim().length >= 2 &&
                  !filteredCities.some(
                    (c) => c.city_name === cityQuery.trim() || c.city === cityQuery.trim().toLowerCase(),
                  ) && (
                    <button
                      type="button"
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => handleCityChange(cityQuery.trim())}
                      className="mb-1 flex w-full items-center justify-between rounded-lg bg-accent-soft px-3 py-2 text-left text-xs font-semibold text-accent"
                    >
                      <span>直接使用「{cityQuery.trim()}」</span>
                      <span className="text-[11px] font-normal">通过高德实时检索</span>
                    </button>
                  )}
                <div className="grid grid-cols-3 gap-1 sm:grid-cols-5">
                  {filteredCities.map((c) => (
                    <button
                      key={c.city}
                      type="button"
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => handleCityChange(c.city)}
                      className={`rounded-lg px-2 py-1.5 text-center text-xs transition ${
                        city === c.city
                          ? "bg-accent font-semibold text-white"
                          : "text-ink hover:bg-canvas"
                      }`}
                    >
                      {c.city_name}
                    </button>
                  ))}
                </div>
                {filteredCities.length === 0 && cityQuery.trim().length < 2 && (
                  <p className="px-3 py-2 text-xs text-muted">输入完整城市名（至少 2 个字）即可使用</p>
                )}
              </div>
            )}
          </div>
        </section>

        <section className="space-y-3">
          {members.map((m, idx) => (
            <div
              key={m.id}
              className="space-y-2.5 rounded-2xl border border-line bg-white p-4 shadow-card"
            >
              <div className="flex items-center gap-2">
                <input
                  value={m.display_name}
                  onChange={(e) => updateMember(idx, { display_name: e.target.value })}
                  aria-label="成员昵称"
                  className="w-24 shrink-0 rounded-xl border border-line bg-canvas px-2.5 py-2 text-xs font-bold text-ink outline-none focus:border-accent"
                />
                <div className="min-w-0 flex-1">
                  <HubPicker
                    city={city}
                    cityName={selectedCityInfo.city_name}
                    hasLocalHubs={Boolean(selectedCityInfo.has_local_hubs)}
                    valueLabel={m.origin_label}
                    placeholder={
                      selectedCityInfo.has_local_hubs
                        ? "所在地（必填，搜地铁站或商圈）"
                        : `输入${selectedCityInfo.city_name}的地铁站、商圈或地标`
                    }
                    onSelect={(hub) =>
                      updateMember(idx, {
                        origin_label: hub.label,
                        origin_lng: hub.lng,
                        origin_lat: hub.lat,
                        hub_id: hub.hub_id,
                        city_code: hub.city_code,
                        adcode: hub.adcode,
                      })
                    }
                    onClear={() =>
                      updateMember(idx, {
                        origin_lng: null,
                        origin_lat: null,
                        hub_id: undefined,
                        city_code: undefined,
                        adcode: undefined,
                      })
                    }
                  />
                </div>
                {members.length > 1 && (
                  <button
                    type="button"
                    onClick={() => setMembers((prev) => prev.filter((_, i) => i !== idx))}
                    className="rounded-lg p-2 text-muted hover:bg-rose-50 hover:text-rose-600"
                    aria-label="删除成员"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>

              <div className="space-y-2 pt-0.5">
                <p className="text-[11px] text-muted">以下均可选填，留空不限</p>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <input
                    value={m.preferred_cuisine}
                    onChange={(e) => updateMember(idx, { preferred_cuisine: e.target.value })}
                    placeholder="想吃什么（如火锅）"
                    className="rounded-xl border border-line px-2.5 py-2 text-xs text-ink outline-none focus:border-accent"
                  />
                  <input
                    type="number"
                    min={1}
                    max={100000}
                    value={m.budget_max}
                    onChange={(e) => updateMember(idx, { budget_max: e.target.value })}
                    placeholder="预算上限（元）"
                    className="rounded-xl border border-line px-2.5 py-2 text-xs text-ink outline-none focus:border-accent"
                  />
                  <select
                    value={m.travel_mode}
                    onChange={(e) =>
                      updateMember(idx, { travel_mode: e.target.value as TravelMode })
                    }
                    className="rounded-xl border border-line bg-white px-2.5 py-2 text-xs text-ink outline-none focus:border-accent"
                  >
                    {(Object.keys(TRAVEL_MODE_LABEL) as TravelMode[]).map((k) => (
                      <option key={k} value={k}>
                        {TRAVEL_MODE_LABEL[k]}
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    min={1}
                    max={300}
                    value={m.max_commute_min}
                    onChange={(e) => updateMember(idx, { max_commute_min: e.target.value })}
                    placeholder="预期通勤(分钟)"
                    className="rounded-xl border border-line px-2.5 py-2 text-xs text-ink outline-none focus:border-accent"
                  />
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {QUICK_CUISINES.map((tag) => (
                    <button
                      key={tag}
                      type="button"
                      onClick={() => updateMember(idx, { preferred_cuisine: tag })}
                      className={`rounded-full px-2 py-0.5 text-[11px] transition ${
                        m.preferred_cuisine === tag
                          ? "bg-accent-soft font-semibold text-accent"
                          : "bg-canvas text-muted hover:text-ink"
                      }`}
                    >
                      {tag}
                    </button>
                  ))}
                </div>
              </div>

              {showAdvanced && (
                <div className="grid grid-cols-1 gap-2 border-t border-line pt-2.5 sm:grid-cols-2">
                  <label className="block text-[11px] text-muted">
                    最早出发时间（可选）
                    <input
                      type="datetime-local"
                      value={m.departure_time}
                      onChange={(e) => updateMember(idx, { departure_time: e.target.value })}
                      className="mt-1 w-full rounded-xl border border-line px-2.5 py-1.5 text-xs text-ink outline-none focus:border-accent"
                    />
                  </label>
                  <label className="block text-[11px] text-muted">
                    忌口限制（可选，如：不吃辣）
                    <input
                      value={m.dietary_text}
                      onChange={(e) => updateMember(idx, { dietary_text: e.target.value })}
                      placeholder="不吃辣、素食、清真"
                      className="mt-1 w-full rounded-xl border border-line px-2.5 py-1.5 text-xs text-ink outline-none focus:border-accent"
                    />
                  </label>
                </div>
              )}
            </div>
          ))}
        </section>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <button
            type="button"
            onClick={addMember}
            className="inline-flex min-h-[40px] items-center gap-1 rounded-xl border border-dashed border-line bg-white px-4 text-xs font-medium text-muted hover:border-accent hover:text-accent"
          >
            <Plus className="h-3.5 w-3.5" />
            加一位朋友
          </button>
          <button
            type="button"
            onClick={() => {
              const next = !showAdvanced;
              setShowAdvanced(next);
              if (next && !targetTime) {
                setTargetTime(nextFridayEvening(19, 0));
              }
            }}
            className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink"
          >
            <ChevronDown
              className={`h-3.5 w-3.5 transition ${showAdvanced ? "rotate-180" : ""}`}
            />
            {showAdvanced ? "收起时间与忌口设置" : "更多可选（指定开饭时刻 / 出发时间 / 忌口）"}
          </button>
        </div>

        {showAdvanced && (
          <div className="rounded-2xl border border-line bg-white p-3.5 shadow-card">
            <label className="block text-xs font-medium text-muted">
              指定开饭时刻（留空则按通勤预期时间推荐，不强卡钟点）
              <div className="mt-1 flex gap-2">
                <input
                  type="datetime-local"
                  value={targetTime}
                  onChange={(e) => setTargetTime(e.target.value)}
                  className="flex-1 rounded-xl border border-line px-3 py-2 text-xs text-ink outline-none focus:border-accent"
                />
                {targetTime && (
                  <button
                    type="button"
                    onClick={() => setTargetTime("")}
                    className="rounded-xl border border-line px-3 text-xs text-muted hover:text-ink"
                  >
                    清空
                  </button>
                )}
              </div>
            </label>
          </div>
        )}

        {error && (
          <div className="rounded-xl bg-rose-50 px-4 py-2.5 text-xs text-rose-700">{error}</div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="min-h-[48px] w-full rounded-2xl bg-accent py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-accent-hover disabled:opacity-50"
        >
          {submitting ? "正在综合计算路程与推荐..." : "综合推荐餐厅"}
        </button>
      </form>

      {view && (
        <div ref={resultsRef} className="space-y-4 border-t border-line pt-5">
          <section className="space-y-3 rounded-2xl border border-line bg-white p-4 shadow-card">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-ink">综合推荐结果</h2>
                <p className="text-[11px] text-muted">
                  已按逆速度加权与本地地铁枢纽初筛 · 0 额外地图配额损耗
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setPasteOpen(true)}
                  className="inline-flex min-h-[34px] items-center gap-1 rounded-full border border-line bg-canvas px-3 text-xs font-medium text-ink hover:border-accent"
                >
                  <ClipboardPaste className="h-3.5 w-3.5 text-accent" />
                  粘贴口令拉店 PK
                </button>
                <button
                  type="button"
                  onClick={() => void handleEnableInvite()}
                  className="inline-flex min-h-[34px] items-center gap-1 rounded-full border border-line bg-canvas px-3 text-xs font-medium text-ink hover:border-accent"
                >
                  {copiedInvite ? (
                    <Check className="h-3.5 w-3.5 text-emerald-600" />
                  ) : (
                    <Share2 className="h-3.5 w-3.5 text-accent" />
                  )}
                  {copiedInvite ? "已复制邀请链接" : "生成多人协作链接"}
                </button>
                <Link
                  href={`/host/${view.share_code}`}
                  className="inline-flex min-h-[34px] items-center gap-1 rounded-full border border-line px-3 text-xs font-medium text-muted hover:text-ink"
                >
                  完整工作台
                  <ExternalLink className="h-3 w-3" />
                </Link>
              </div>
            </div>

            {inviteUrl && (
              <div className="flex items-center justify-between gap-2 rounded-xl bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
                <span className="truncate font-mono">{inviteUrl}</span>
                <button
                  type="button"
                  onClick={() => void copyToClipboard(inviteUrl)}
                  className="inline-flex shrink-0 items-center gap-1 font-semibold underline"
                >
                  <Copy className="h-3 w-3" /> 复制
                </button>
              </div>
            )}

            <StrategyTabs
              value={view.strategy}
              members={membersForStrategy}
              onChange={handleStrategy}
            />
          </section>

          <ActivityStrip items={view.recent_changes} />

          {decision && (
            <WhatIfSliders
              decision={decision}
              targetTimeIso={view.target_time}
              strictArrivalTime={view.strict_arrival_time}
              onApplyTimeDelay={(iso) => void handleApplyTimeDelay(iso)}
              onNotifyBudgetDraft={(msg) => {
                setModalProposal(msg);
                setModalFinal(view.final_notice_draft || msg);
                setMsgModalOpen(true);
              }}
            />
          )}

          {decision && decision.outcome_type === "conflict" && (
            <ConflictChoiceCard
              summary={decision.conflict_summary || "存在条件冲突"}
              options={decision.conflict_options}
              fallbacks={decision.fallback_suggestions}
              onSelect={(opt) => void handleConfirm(opt.restaurant_id, opt)}
            />
          )}

          {decision && decision.recommended && (
            <div className="space-y-3">
              <CandidateCard
                evaluation={decision.recommended}
                badge="首选推荐"
                isLocked={view.locked_restaurant_id === decision.recommended.restaurant_id}
                navLinks={view.navigation_links}
                onLockToggle={handleLock}
                onConfirm={(rid) => void handleConfirm(rid)}
              />
              {decision.backup && (
                <CandidateCard
                  evaluation={decision.backup}
                  badge="备选方案"
                  isLocked={view.locked_restaurant_id === decision.backup.restaurant_id}
                  onLockToggle={handleLock}
                  onConfirm={(rid) => void handleConfirm(rid)}
                />
              )}
            </div>
          )}

          {decision && decision.ranked_options.length > 2 && (
            <details className="rounded-2xl border border-line bg-white p-4">
              <summary className="cursor-pointer text-xs font-medium text-muted">
                展开查看其余 {decision.ranked_options.length - 2} 家达标餐厅
              </summary>
              <div className="mt-3 space-y-3">
                {decision.ranked_options.slice(2).map((ev) => (
                  <CandidateCard
                    key={ev.restaurant_id}
                    evaluation={ev}
                    onConfirm={(rid) => void handleConfirm(rid)}
                  />
                ))}
              </div>
            </details>
          )}

          {decision && decision.eliminated_options.length > 0 && (
            <details className="rounded-2xl border border-line bg-white p-4">
              <summary className="cursor-pointer text-xs font-medium text-muted">
                查看未满足预算或通勤预期的 {decision.eliminated_options.length} 家餐厅
              </summary>
              <div className="mt-3 space-y-3">
                {decision.eliminated_options.map((ev) => (
                  <CandidateCard key={ev.restaurant_id} evaluation={ev} showActions={false} />
                ))}
              </div>
            </details>
          )}

          <p className="text-center text-[11px] text-muted">{view.estimate_disclaimer}</p>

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
            message={modalProposal}
            finalNotice={modalFinal}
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
      )}
    </div>
  );
}
