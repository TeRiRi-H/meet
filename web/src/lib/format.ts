import type { SortStrategy, TravelMode } from "./types";

export function formatTimeHHMM(iso: string | null | undefined): string {
  if (!iso) return "--:--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(11, 16) || "--:--";
  return d.toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function formatDateTimeLabel(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("zh-CN", {
    month: "numeric",
    day: "numeric",
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function toLocalDateTimeInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function nextFridayEvening(hour = 19, minute = 0): string {
  const d = new Date();
  const day = d.getDay();
  const diff = (5 - day + 7) % 7 || 7;
  d.setDate(d.getDate() + diff);
  d.setHours(hour, minute, 0, 0);
  return toLocalDateTimeInput(d);
}

export function toIsoWithCST(localInput: string): string {
  if (!localInput) return new Date().toISOString();
  if (/[+-]\d{2}:\d{2}|Z$/.test(localInput)) return localInput;
  const trimmed = localInput.length === 16 ? `${localInput}:00` : localInput;
  return `${trimmed}+08:00`;
}

export const TRAVEL_MODE_LABEL: Record<TravelMode, string> = {
  transit: "地铁/公交",
  driving: "打车/驾车",
  walking: "步行",
  bicycling: "骑行",
};

export const STRATEGY_LABEL: Record<SortStrategy, string> = {
  minimax: "照顾最远的人",
  min_total: "大家合计少花时间",
  prioritize_member: "优先照顾某位朋友",
};

export async function copyToClipboard(text: string): Promise<boolean> {
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fallback below.
    }
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.focus();
    area.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(area);
    return ok;
  } catch {
    return false;
  }
}
