"use client";

import { CloudRain, Sun, Umbrella } from "lucide-react";
import { TRAVEL_MODE_LABEL } from "@/lib/format";
import type { WeatherAnalysisResponse } from "@/lib/types";

interface WeatherAlertBannerProps {
  data: WeatherAnalysisResponse | null;
  onShareWeatherMessage?: (message: string) => void;
}

export function WeatherAlertBanner({ data, onShareWeatherMessage }: WeatherAlertBannerProps) {
  if (!data) return null;

  if (!data.is_severe) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-white px-3.5 py-2.5 text-xs text-muted">
        <Sun className="h-4 w-4 text-amber-500" />
        <span>
          {data.forecast.city_name} {data.forecast.forecast_date} 预计「{data.forecast.condition_text}」
          {data.forecast.temperature_c !== null ? ` · 约 ${data.forecast.temperature_c}℃` : ""}
          （在线实时核查）
        </span>
      </div>
    );
  }

  return (
    <div className="space-y-2.5 rounded-2xl border border-sky-200 bg-sky-50 p-4 text-xs text-sky-950">
      <div className="flex items-start gap-2">
        <CloudRain className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" />
        <div>
          <div className="font-bold">
            天气提醒：{data.forecast.condition_text}
            {data.severity_reasons.length > 0 ? `（${data.severity_reasons.join("、")}）` : ""}
          </div>
          <p className="mt-0.5 leading-relaxed text-sky-900">{data.advice}</p>
        </div>
      </div>

      {data.mode_alternatives.length > 0 && (
        <div className="space-y-1.5 rounded-xl bg-white/85 p-2.5">
          <div className="font-semibold text-ink">受影响成员交通切换对比：</div>
          {data.mode_alternatives.map((alt) => (
            <div key={alt.member_id} className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium text-ink">
                {alt.display_name}（原{TRAVEL_MODE_LABEL[alt.current_mode]}）
              </span>
              <span className="tabular-nums text-muted">
                切地铁约 {alt.transit_duration_min ?? "--"} 分 / 打车约{" "}
                {alt.driving_duration_min ?? "--"} 分
              </span>
            </div>
          ))}
        </div>
      )}

      {data.shelter_restaurants.length > 0 && (
        <div className="text-[11px] text-sky-900">
          距地铁口 300m 内备选：
          {data.shelter_restaurants
            .slice(0, 3)
            .map((r) => `${r.name}(约${r.metro_distance_m}m)`)
            .join("、")}
        </div>
      )}

      {data.weather_group_message && onShareWeatherMessage && (
        <button
          type="button"
          onClick={() => onShareWeatherMessage(data.weather_group_message!)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-sky-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-800"
        >
          <Umbrella className="h-3.5 w-3.5" />
          一键带天气提醒复制群消息
        </button>
      )}
    </div>
  );
}
