"use client";

import { History, ShieldCheck } from "lucide-react";
import type { ActivityLogEntry } from "@/lib/types";

interface ActivityStripProps {
  items?: ActivityLogEntry[];
}

function formatShortTime(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "";
  return dt.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
}

export function ActivityStrip({ items }: ActivityStripProps) {
  if (!items || items.length === 0) return null;
  const visible = items.slice(0, 5);
  const latest = visible[0];

  return (
    <details className="rounded-2xl border border-line bg-white px-4 py-2.5 shadow-card">
      <summary className="flex cursor-pointer items-center justify-between gap-2 text-xs">
        <span className="inline-flex min-w-0 items-center gap-1.5 text-ink">
          <History className="h-3.5 w-3.5 shrink-0 text-accent" />
          <span className="truncate font-medium">{latest.summary}</span>
          {latest.privacy_redacted && (
            <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald-600" aria-label="已隐私脱敏" />
          )}
        </span>
        <span className="shrink-0 text-[11px] text-muted">
          {items.length > 1 ? `最近 ${visible.length} 条记录` : formatShortTime(latest.at)}
        </span>
      </summary>
      <ul className="mt-2 space-y-1.5 border-t border-line pt-2 text-xs">
        {visible.map((entry) => (
          <li key={entry.id} className="flex items-center justify-between gap-2 text-muted">
            <span className="inline-flex min-w-0 items-center gap-1.5">
              {entry.privacy_redacted && (
                <ShieldCheck className="h-3 w-3 shrink-0 text-emerald-600" />
              )}
              <span className="truncate text-ink">{entry.summary}</span>
            </span>
            <span className="shrink-0 text-[11px] tabular-nums">{formatShortTime(entry.at)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
