"use client";

import { useEffect, useState } from "react";
import { Calendar, Check, Copy, Navigation, X } from "lucide-react";
import { copyToClipboard } from "@/lib/format";
import type { NavigationLinks } from "@/lib/types";

interface GroupMessageModalProps {
  open: boolean;
  message: string;
  finalNotice?: string;
  navLinks?: NavigationLinks;
  calendarUrl?: string;
  onClose: () => void;
  onCopied?: () => void;
}

export function GroupMessageModal({
  open,
  message,
  finalNotice,
  navLinks,
  calendarUrl,
  onClose,
  onCopied,
}: GroupMessageModalProps) {
  const [tab, setTab] = useState<"proposal" | "final">("proposal");
  const [draft, setDraft] = useState(message);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setTab("proposal");
    setDraft(message);
    setCopied(false);
  }, [message, open]);

  if (!open) return null;

  const switchTab = (next: "proposal" | "final") => {
    setTab(next);
    setDraft(next === "final" && finalNotice ? finalNotice : message);
    setCopied(false);
  };

  const handleCopy = async () => {
    const ok = await copyToClipboard(draft);
    if (ok) {
      setCopied(true);
      onCopied?.();
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
      <div className="w-full max-w-lg rounded-t-3xl bg-white p-5 shadow-xl sm:rounded-3xl">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-bold text-ink">
            {tab === "final" ? "收口定案通知" : "可发送的群消息提议"}
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full p-1.5 text-muted hover:bg-stone-100"
            aria-label="关闭"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {finalNotice && (
          <div className="mt-2.5 flex gap-1.5 rounded-xl bg-canvas p-1">
            <button
              type="button"
              onClick={() => switchTab("proposal")}
              className={`flex-1 rounded-lg py-1.5 text-xs font-semibold transition ${
                tab === "proposal" ? "bg-white text-ink shadow-sm" : "text-muted"
              }`}
            >
              征询文案
            </button>
            <button
              type="button"
              onClick={() => switchTab("final")}
              className={`flex-1 rounded-lg py-1.5 text-xs font-semibold transition ${
                tab === "final" ? "bg-white text-ink shadow-sm" : "text-muted"
              }`}
            >
              收口定案通知
            </button>
          </div>
        )}

        <p className="mt-1.5 text-xs text-muted">
          {tab === "final"
            ? "含确认人数汇总与直达导航，不包含任何个人出发地或预算底线。"
            : "涉及时间或预算的让步保留了征询语气，确认后请自行复制到群里发送。"}
        </p>
        <textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          rows={5}
          className="mt-3 w-full rounded-xl border border-line bg-canvas p-3 text-sm leading-relaxed text-ink outline-none focus:border-accent"
        />
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-accent-hover"
          >
            {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
            {copied ? "已复制，去群里粘贴吧" : "复制群消息"}
          </button>
          {calendarUrl && (
            <a
              href={calendarUrl}
              className="inline-flex min-h-[44px] items-center gap-1 rounded-xl border border-line px-3 py-2 text-xs font-medium text-ink hover:border-accent"
            >
              <Calendar className="h-4 w-4 text-accent" />
              日历 .ics
            </a>
          )}
          {navLinks?.amap && (
            <a
              href={navLinks.amap}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-[44px] items-center gap-1 rounded-xl border border-line px-3 py-2 text-xs font-medium text-ink hover:border-accent"
            >
              <Navigation className="h-4 w-4 text-accent" />
              高德导航
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
