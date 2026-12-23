"use client";

import { Calendar, CheckCircle2, Copy, Navigation } from "lucide-react";
import { formatDateTimeLabel } from "@/lib/format";
import type { NavigationLinks } from "@/lib/types";

interface ConfirmedCardProps {
  shareCode: string;
  confirmedTime: string | null;
  message: string | null;
  navLinks?: NavigationLinks;
  onCopyMessage: () => void;
}

export function ConfirmedCard({
  shareCode,
  confirmedTime,
  message,
  navLinks,
  onCopyMessage,
}: ConfirmedCardProps) {
  return (
    <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
      <div className="flex items-center gap-2 text-emerald-900">
        <CheckCircle2 className="h-5 w-5 text-emerald-600" />
        <h3 className="text-sm font-bold">已确认聚会方案</h3>
      </div>
      {confirmedTime && (
        <p className="mt-1 text-xs text-emerald-800">约定时间：{formatDateTimeLabel(confirmedTime)}</p>
      )}
      {message && (
        <p className="mt-2 rounded-xl bg-white p-3 text-xs leading-relaxed text-ink">{message}</p>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={onCopyMessage}
          className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
        >
          <Copy className="h-3.5 w-3.5" />
          复制群消息
        </button>
        <a
          href={`/api/v1/g/${encodeURIComponent(shareCode)}/calendar.ics`}
          className="inline-flex min-h-[40px] items-center gap-1 rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-medium text-emerald-900"
        >
          <Calendar className="h-3.5 w-3.5" />
          加入日历 .ics
        </a>
        {navLinks?.amap && (
          <a
            href={navLinks.amap}
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-h-[40px] items-center gap-1 rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-medium text-emerald-900"
          >
            <Navigation className="h-3.5 w-3.5" />
            打开我的导航
          </a>
        )}
      </div>
    </div>
  );
}
