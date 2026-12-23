"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Trash2 } from "lucide-react";
import { HubPicker } from "@/components/HubPicker";
import { api, setStoredToken } from "@/lib/api";
import { nextFridayEvening, toIsoWithCST, TRAVEL_MODE_LABEL } from "@/lib/format";
import type { CityInfo, ConstraintLevel, TravelMode } from "@/lib/types";

interface DraftMember {
  id: string;
  display_name: string;
  role: "host" | "member";
  origin_label: string;
  origin_lng: number;
  origin_lat: number;
  hub_id?: string;
  departure_time: string;
  travel_mode: TravelMode;
  budget_max: string;
  budget_level: ConstraintLevel;
  dietary_text: string;
  private_note: string;
}

export default function NewGatheringPage() {
  const router = useRouter();
  const [cities, setCities] = useState<CityInfo[]>([
    { city: "beijing", city_name: "北京", city_code: "010", adcode: "110000" },
    { city: "shanghai", city_name: "上海", city_code: "021", adcode: "310000" },
  ]);
  const [title, setTitle] = useState("周五约饭");
  const [mode, setMode] = useState<"solo" | "collab">("solo");
  const [city, setCity] = useState("beijing");
  const [targetTime, setTargetTime] = useState(() => nextFridayEvening(19, 0));
  const [cuisine, setCuisine] = useState("家常菜");
  const [rememberMe, setRememberMe] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [members, setMembers] = useState<DraftMember[]>(() => [
    {
      id: "m1",
      display_name: "我",
      role: "host",
      origin_label: "国贸站",
      origin_lng: 116.4618,
      origin_lat: 39.9088,
      hub_id: "bj_guomao",
      departure_time: nextFridayEvening(18, 10),
      travel_mode: "transit",
      budget_max: "",
      budget_level: "any",
      dietary_text: "",
      private_note: "",
    },
    {
      id: "m2",
      display_name: "朋友 A",
      role: "member",
      origin_label: "望京站",
      origin_lng: 116.4694,
      origin_lat: 39.9985,
      hub_id: "bj_wangjing",
      departure_time: nextFridayEvening(18, 15),
      travel_mode: "transit",
      budget_max: "",
      budget_level: "any",
      dietary_text: "",
      private_note: "",
    },
  ]);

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
        if (p.default_city) setCity(p.default_city);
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
      })
      .catch(() => {});
  }, []);

  const updateMember = (idx: number, patch: Partial<DraftMember>) => {
    setMembers((prev) => prev.map((item, i) => (i === idx ? { ...item, ...patch } : item)));
  };

  const addMember = () => {
    const label = `朋友 ${String.fromCharCode(64 + members.length)}`;
    setMembers((prev) => [
      ...prev,
      {
        id: `m_${Date.now()}`,
        display_name: label,
        role: "member",
        origin_label: "",
        origin_lng: city === "shanghai" ? 121.4751 : 116.404,
        origin_lat: city === "shanghai" ? 31.2328 : 39.915,
        departure_time: nextFridayEvening(18, 10),
        travel_mode: "transit",
        budget_max: "",
        budget_level: "any",
        dietary_text: "",
        private_note: "",
      },
    ]);
  };

  const handleSubmit = async (ev: FormEvent) => {
    ev.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const host = members[0];
      if (rememberMe && host) {
        const memRes = await api.upsertMemoryProfile({
          memory_opt_in: true,
          preferences: {
            default_city: city,
            default_origin_label: host.origin_label || null,
            default_origin_lng: host.origin_lng,
            default_origin_lat: host.origin_lat,
            default_travel_mode: host.travel_mode,
            default_budget_max: host.budget_max ? Number(host.budget_max) : null,
            dietary_tags: host.dietary_text.split(/[\s,，]+/).filter(Boolean),
            favorite_poi_ids: [],
            blocked_poi_ids: [],
          },
        });
        if (memRes.memory_token) setStoredToken("pgm_memory", memRes.memory_token);
      }

      const activeMembers = mode === "collab" ? [members[0]] : members;
      const created = await api.createGathering({
        title: title.trim() || "聚餐约饭",
        mode,
        city,
        target_time: toIsoWithCST(targetTime),
        cuisine_keywords: cuisine.split(/[\s,，]+/).filter(Boolean),
        strategy: "minimax",
        participants: activeMembers.map((m) => ({
          display_name: m.display_name.trim() || "成员",
          role: m.role,
          origin: {
            label: m.origin_label.trim() || "市中心站",
            lng: m.origin_lng,
            lat: m.origin_lat,
            hub_id: m.hub_id,
          },
          earliest_departure_at: toIsoWithCST(m.departure_time),
          travel_mode: m.travel_mode,
          budget_max: m.budget_max ? Number(m.budget_max) : null,
          budget_level: m.budget_max ? "must" : "any",
          dietary_tags: m.dietary_text.split(/[\s,，]+/).filter(Boolean),
          dietary_level: "must",
          private_note: m.private_note.trim() || null,
        })),
      });
      if (created.host_secret) {
        setStoredToken(`pgm_host_${created.share_code}`, created.host_secret);
        setStoredToken(`pgm_host_${created.id}`, created.host_secret);
      }
      router.push(`/host/${created.share_code}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建聚会失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <section className="space-y-3 rounded-2xl border border-line bg-white p-4 shadow-card">
        <h1 className="text-lg font-bold text-ink">发起一次约饭</h1>
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => setMode("solo")}
            className={`min-h-[42px] rounded-xl border text-xs font-semibold transition ${
              mode === "solo"
                ? "border-accent bg-accent-soft text-accent"
                : "border-line bg-white text-muted"
            }`}
          >
            我来代填多人条件
          </button>
          <button
            type="button"
            onClick={() => setMode("collab")}
            className={`min-h-[42px] rounded-xl border text-xs font-semibold transition ${
              mode === "collab"
                ? "border-accent bg-accent-soft text-accent"
                : "border-line bg-white text-muted"
            }`}
          >
            发链接大家各自填
          </button>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block text-xs font-medium text-muted">
            聚会名称
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink outline-none focus:border-accent"
            />
          </label>
          <label className="block text-xs font-medium text-muted">
            城市
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="mt-1 w-full rounded-xl border border-line bg-white px-3 py-2 text-sm text-ink outline-none focus:border-accent"
            >
              {cities.map((c) => (
                <option key={c.city} value={c.city}>
                  {c.city_name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-xs font-medium text-muted">
            想几点见
            <input
              type="datetime-local"
              value={targetTime}
              onChange={(e) => setTargetTime(e.target.value)}
              className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink outline-none focus:border-accent"
            />
          </label>
          <label className="block text-xs font-medium text-muted">
            想吃什么（可选）
            <input
              value={cuisine}
              onChange={(e) => setCuisine(e.target.value)}
              placeholder="如：家常菜、火锅、江浙菜"
              className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink outline-none focus:border-accent"
            />
          </label>
        </div>
      </section>

      <section className="space-y-3">
        {(mode === "collab" ? members.slice(0, 1) : members).map((m, idx) => (
          <div
            key={m.id}
            className="space-y-3 rounded-2xl border border-line bg-white p-4 shadow-card"
          >
            <div className="flex items-center justify-between">
              <input
                value={m.display_name}
                onChange={(e) => updateMember(idx, { display_name: e.target.value })}
                className="rounded-lg border border-transparent px-1 py-0.5 text-sm font-bold text-ink focus:border-line focus:outline-none"
              />
              {mode === "solo" && idx > 0 && (
                <button
                  type="button"
                  onClick={() => setMembers((prev) => prev.filter((_, i) => i !== idx))}
                  className="text-muted hover:text-rose-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
            </div>

            <HubPicker
              city={city}
              valueLabel={m.origin_label}
              onSelect={(hub) =>
                updateMember(idx, {
                  origin_label: hub.label,
                  origin_lng: hub.lng,
                  origin_lat: hub.lat,
                  hub_id: hub.hub_id,
                })
              }
            />

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
              <label className="block text-xs text-muted">
                最早出发
                <input
                  type="datetime-local"
                  value={m.departure_time}
                  onChange={(e) => updateMember(idx, { departure_time: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-line px-2.5 py-2 text-xs text-ink outline-none focus:border-accent"
                />
              </label>
              <label className="block text-xs text-muted">
                出行方式
                <select
                  value={m.travel_mode}
                  onChange={(e) =>
                    updateMember(idx, { travel_mode: e.target.value as TravelMode })
                  }
                  className="mt-1 w-full rounded-xl border border-line bg-white px-2.5 py-2 text-xs text-ink outline-none focus:border-accent"
                >
                  {(Object.keys(TRAVEL_MODE_LABEL) as TravelMode[]).map((k) => (
                    <option key={k} value={k}>
                      {TRAVEL_MODE_LABEL[k]}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs text-muted">
                人均上限（元，可选）
                <input
                  type="number"
                  min={1}
                  value={m.budget_max}
                  onChange={(e) => updateMember(idx, { budget_max: e.target.value })}
                  placeholder="不限"
                  className="mt-1 w-full rounded-xl border border-line px-2.5 py-2 text-xs text-ink outline-none focus:border-accent"
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <input
                value={m.dietary_text}
                onChange={(e) => updateMember(idx, { dietary_text: e.target.value })}
                placeholder="忌口（可选，如：不吃辣、素食）"
                className="rounded-xl border border-line px-3 py-2 text-xs text-ink outline-none focus:border-accent"
              />
              <input
                value={m.private_note}
                onChange={(e) => updateMember(idx, { private_note: e.target.value })}
                placeholder="私人备注（不会公开给他人）"
                className="rounded-xl border border-line px-3 py-2 text-xs text-ink outline-none focus:border-accent"
              />
            </div>
          </div>
        ))}

        {mode === "solo" && (
          <button
            type="button"
            onClick={addMember}
            className="inline-flex min-h-[42px] w-full items-center justify-center gap-1 rounded-2xl border border-dashed border-line bg-white/60 text-xs font-medium text-muted hover:border-accent hover:text-accent"
          >
            <Plus className="h-4 w-4" />
            再添加一位朋友
          </button>
        )}
      </section>

      <label className="flex items-center gap-2 rounded-xl border border-line bg-white px-3.5 py-2.5 text-xs text-muted">
        <input
          type="checkbox"
          checked={rememberMe}
          onChange={(e) => setRememberMe(e.target.checked)}
          className="h-4 w-4 rounded accent-accent"
        />
        <span>允许在本机记住我的常用出发站与忌口，下次约饭自动带入（默认关闭，随时可清空）</span>
      </label>

      {error && (
        <div className="rounded-xl bg-rose-50 px-4 py-2.5 text-xs text-rose-700">{error}</div>
      )}

      <button
        type="submit"
        disabled={submitting}
        className="min-h-[48px] w-full rounded-2xl bg-accent py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-accent-hover disabled:opacity-50"
      >
        {submitting ? "正在查路线并计算公平方案..." : mode === "collab" ? "创建并开启邀请" : "开始算路选店"}
      </button>
    </form>
  );
}
