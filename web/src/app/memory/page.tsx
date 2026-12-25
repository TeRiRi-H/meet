"use client";

import { FormEvent, useEffect, useState } from "react";
import { Check, KeyRound, ShieldCheck, Trash2 } from "lucide-react";
import { HubPicker } from "@/components/HubPicker";
import { api, clearStoredToken, setStoredToken } from "@/lib/api";
import { TRAVEL_MODE_LABEL } from "@/lib/format";
import type { CityInfo, TravelMode } from "@/lib/types";

export default function MemoryPage() {
  const [cities, setCities] = useState<CityInfo[]>([
    { city: "beijing", city_name: "北京", city_code: "010", adcode: "110000" },
    { city: "shanghai", city_name: "上海", city_code: "021", adcode: "310000" },
  ]);
  const [optIn, setOptIn] = useState(false);
  const [city, setCity] = useState("beijing");
  const [originLabel, setOriginLabel] = useState("");
  const [originLng, setOriginLng] = useState<number | null>(null);
  const [originLat, setOriginLat] = useState<number | null>(null);
  const [travelMode, setTravelMode] = useState<TravelMode>("transit");
  const [budgetMax, setBudgetMax] = useState("");
  const [dietaryText, setDietaryText] = useState("");
  const [recoveryOut, setRecoveryOut] = useState<string | null>(null);
  const [recoverInput, setRecoverInput] = useState("");
  const [hasRecovery, setHasRecovery] = useState(false);
  const [staleInfo, setStaleInfo] = useState<{ needs: boolean; days: number }>({
    needs: false,
    days: 0,
  });
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listCities()
      .then((res) => {
        if (res.cities.length) setCities(res.cities);
      })
      .catch(() => {});

    api
      .getMemoryProfile()
      .then((res) => {
        setOptIn(res.memory_opt_in);
        setHasRecovery(res.has_recovery_code);
        setStaleInfo({ needs: Boolean(res.needs_reconfirm), days: res.stale_days || 0 });
        if (res.preferences) {
          setCity(res.preferences.default_city || "beijing");
          setOriginLabel(res.preferences.default_origin_label || "");
          setOriginLng(res.preferences.default_origin_lng);
          setOriginLat(res.preferences.default_origin_lat);
          setTravelMode(res.preferences.default_travel_mode || "transit");
          setBudgetMax(
            res.preferences.default_budget_max ? String(res.preferences.default_budget_max) : "",
          );
          setDietaryText((res.preferences.dietary_tags || []).join(" "));
        }
      })
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async (genCode = false) => {
    setStatusMsg(null);
    const res = await api.upsertMemoryProfile({
      memory_opt_in: optIn,
      generate_recovery_code: genCode,
      preferences: optIn
        ? {
            default_city: city,
            default_origin_label: originLabel || null,
            default_origin_lng: originLng,
            default_origin_lat: originLat,
            default_travel_mode: travelMode,
            default_budget_max: budgetMax ? Number(budgetMax) : null,
            dietary_tags: dietaryText.split(/[\s,，]+/).filter(Boolean),
            favorite_poi_ids: [],
            blocked_poi_ids: [],
          }
        : undefined,
    });
    if (res.memory_token) setStoredToken("pgm_memory", res.memory_token);
    else if (!optIn) clearStoredToken("pgm_memory");
    setHasRecovery(res.has_recovery_code);
    setStaleInfo({ needs: false, days: 0 });
    if (res.recovery_code) setRecoveryOut(res.recovery_code);
    setStatusMsg(optIn ? "已加密保存你的偏好记忆" : "已停用记忆并清空已保存偏好");
  };

  const handleRecover = async (ev: FormEvent) => {
    ev.preventDefault();
    setStatusMsg(null);
    try {
      const res = await api.recoverMemory(recoverInput.trim());
      if (res.memory_token) setStoredToken("pgm_memory", res.memory_token);
      setOptIn(res.memory_opt_in);
      setHasRecovery(true);
      if (res.preferences) {
        setCity(res.preferences.default_city || "beijing");
        setOriginLabel(res.preferences.default_origin_label || "");
        setOriginLng(res.preferences.default_origin_lng);
        setOriginLat(res.preferences.default_origin_lat);
        setTravelMode(res.preferences.default_travel_mode || "transit");
        setBudgetMax(
          res.preferences.default_budget_max ? String(res.preferences.default_budget_max) : "",
        );
        setDietaryText((res.preferences.dietary_tags || []).join(" "));
      }
      setRecoverInput("");
      setStatusMsg("已成功恢复偏好记忆到当前设备");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "恢复失败");
    }
  };

  const handleReconfirm = async () => {
    await api.confirmMemoryProfile();
    setStaleInfo({ needs: false, days: 0 });
    setStatusMsg("已确认当前偏好仍在使用");
  };

  const handleDelete = async () => {
    if (!window.confirm("确认永久删除本机记忆与恢复码吗？")) return;
    await api.deleteMemory();
    clearStoredToken("pgm_memory");
    setOptIn(false);
    setHasRecovery(false);
    setRecoveryOut(null);
    setOriginLabel("");
    setBudgetMax("");
    setDietaryText("");
    setStatusMsg("已彻底删除所有偏好记忆");
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-line bg-white p-8 text-center text-sm text-muted">
        加载中...
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <section className="space-y-3 rounded-2xl border border-line bg-white p-4 shadow-card">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold text-ink">我的偏好记忆</h1>
            <p className="mt-1 flex items-center gap-1 text-xs text-muted">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
              默认关闭；仅在你授权后以加密方式保存在本机凭证下，无需注册账号。
            </p>
          </div>
          <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-semibold">
            <input
              type="checkbox"
              checked={optIn}
              onChange={(e) => setOptIn(e.target.checked)}
              className="h-4 w-4 accent-accent"
            />
            开启
          </label>
        </div>

        {optIn && staleInfo.needs && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
            <span>你的常用出发地与预算已超过 {staleInfo.days} 天未更新，搬家或换公司了吗？</span>
            <button
              type="button"
              onClick={() => void handleReconfirm()}
              className="rounded-full bg-amber-900 px-3 py-1 font-semibold text-white"
            >
              仍在使用，确认
            </button>
          </div>
        )}

        {optIn && (
          <div className="space-y-3 border-t border-line pt-3">
            <label className="block text-xs font-medium text-muted">
              默认城市
              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="mt-1 w-full rounded-xl border border-line bg-white px-3 py-2 text-sm text-ink"
              >
                {cities.map((c) => (
                  <option key={c.city} value={c.city}>
                    {c.city_name}
                  </option>
                ))}
              </select>
            </label>
            <div>
              <span className="text-xs font-medium text-muted">常用出发地铁站 / 商圈</span>
              <div className="mt-1">
                <HubPicker
                  city={city}
                  valueLabel={originLabel}
                  onSelect={(hub) => {
                    setOriginLabel(hub.label);
                    setOriginLng(hub.lng);
                    setOriginLat(hub.lat);
                  }}
                />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <label className="block text-xs font-medium text-muted">
                默认出行方式
                <select
                  value={travelMode}
                  onChange={(e) => setTravelMode(e.target.value as TravelMode)}
                  className="mt-1 w-full rounded-xl border border-line bg-white px-3 py-2 text-sm text-ink"
                >
                  {(Object.keys(TRAVEL_MODE_LABEL) as TravelMode[]).map((k) => (
                    <option key={k} value={k}>
                      {TRAVEL_MODE_LABEL[k]}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs font-medium text-muted">
                默认预算上限（元，私密）
                <input
                  type="number"
                  min={1}
                  value={budgetMax}
                  onChange={(e) => setBudgetMax(e.target.value)}
                  placeholder="不限"
                  className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink"
                />
              </label>
            </div>
            <label className="block text-xs font-medium text-muted">
              常年饮食忌口
              <input
                value={dietaryText}
                onChange={(e) => setDietaryText(e.target.value)}
                placeholder="例如：不吃辣 不吃海鲜"
                className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink"
              />
            </label>
          </div>
        )}

        <div className="flex flex-wrap gap-2 pt-2">
          <button
            type="button"
            onClick={() => void handleSave(false)}
            className="inline-flex min-h-[42px] flex-1 items-center justify-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-accent-hover"
          >
            <Check className="h-4 w-4" />
            保存设置
          </button>
          {optIn && staleInfo.needs && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
            <span>你的常用出发地与预算已超过 {staleInfo.days} 天未更新，搬家或换公司了吗？</span>
            <button
              type="button"
              onClick={() => void handleReconfirm()}
              className="rounded-full bg-amber-900 px-3 py-1 font-semibold text-white"
            >
              仍在使用，确认
            </button>
          </div>
        )}

        {optIn && (
            <button
              type="button"
              onClick={() => void handleSave(true)}
              className="inline-flex min-h-[42px] items-center gap-1 rounded-xl border border-line px-3 py-2 text-xs font-medium text-ink hover:border-accent"
            >
              <KeyRound className="h-3.5 w-3.5 text-accent" />
              {hasRecovery ? "重置恢复码" : "生成恢复码"}
            </button>
          )}
          <button
            type="button"
            onClick={() => void handleDelete()}
            className="inline-flex min-h-[42px] items-center gap-1 rounded-xl border border-rose-200 px-3 py-2 text-xs font-medium text-rose-600 hover:bg-rose-50"
          >
            <Trash2 className="h-3.5 w-3.5" />
            永久清空
          </button>
        </div>

        {recoveryOut && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <div className="font-semibold">请保存你的跨设备恢复码（仅展示这一次）：</div>
            <div className="mt-1 font-mono text-sm font-bold tracking-wider">{recoveryOut}</div>
          </div>
        )}

        {statusMsg && (
          <p className="rounded-xl bg-canvas px-3 py-2 text-xs text-ink">{statusMsg}</p>
        )}
      </section>

      <form
        onSubmit={handleRecover}
        className="space-y-2.5 rounded-2xl border border-line bg-white p-4 shadow-card"
      >
        <h2 className="text-sm font-bold text-ink">换设备恢复记忆</h2>
        <div className="flex gap-2">
          <input
            value={recoverInput}
            onChange={(e) => setRecoverInput(e.target.value)}
            placeholder="输入恢复码（如 XXXX-XXXX-XXXX）"
            className="flex-1 rounded-xl border border-line px-3 py-2 text-sm uppercase text-ink outline-none focus:border-accent"
          />
          <button
            type="submit"
            disabled={!recoverInput.trim()}
            className="rounded-xl bg-ink px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
          >
            恢复
          </button>
        </div>
      </form>
    </div>
  );
}
