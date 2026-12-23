"use client";

import { useEffect, useState } from "react";
import { Calendar, Check, Copy, Navigation, X } from "lucide-react";
import { copyToClipboard } from "@/lib/format";
import type { NavigationLinks } from "@/lib/types";

interface GroupMessageModalProps {
  open: boolean;
  message: string;
  navLinks?: NavigationLinks;
  calendarUrl?: string;
  onClose: () => void;
  onCopied?: () => void;
}

export function GroupMessageModal({
  open,
  message,
  navLinks,
  calendarUrl,
  onClose,
  onCopied,
}: GroupMessageModalProps) {
  const [draft, setDraft] = useState(message);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setDraft(message);
    setCopied(false);
  }, [message, open]);

  if (!open) return null;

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
          <h3 className="text-base font-bold text-ink">可发送的群消息提议</h3>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full p-1.5 text-muted hover:bg-stone-100"
            aria-label="关闭"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <p className="mt-1 text-xs text-muted">
          涉及时间或预算的让步保留了征询语气，确认后请自行复制到群里发送。
        </p>
        <textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          rows={4}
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
