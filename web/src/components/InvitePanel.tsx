"use client";

import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { Check, Copy, Link2, RefreshCw, ShieldCheck } from "lucide-react";
import { copyToClipboard } from "@/lib/format";

interface InvitePanelProps {
  inviteEnabled: boolean;
  invitePath: string | null;
  onToggle: (action: "enable" | "disable" | "reset") => Promise<void>;
}

export function InvitePanel({ inviteEnabled, invitePath, onToggle }: InvitePanelProps) {
  const [qrUrl, setQrUrl] = useState<string>("");
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);

  const fullUrl =
    invitePath && typeof window !== "undefined"
      ? `${window.location.origin}${invitePath}`
      : invitePath || "";

  useEffect(() => {
    let alive = true;
    if (inviteEnabled && fullUrl) {
      QRCode.toDataURL(fullUrl, { width: 168, margin: 1 })
        .then((url) => {
          if (alive) setQrUrl(url);
        })
        .catch(() => {});
    } else {
      setQrUrl("");
    }
    return () => {
      alive = false;
    };
  }, [inviteEnabled, fullUrl]);

  const run = async (action: "enable" | "disable" | "reset") => {
    setBusy(true);
    try {
      await onToggle(action);
      setCopied(false);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-2xl border border-line bg-white p-4 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Link2 className="h-4 w-4 text-accent" />
          <h3 className="text-sm font-bold text-ink">邀请朋友免注册填报</h3>
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={() => run(inviteEnabled ? "disable" : "enable")}
          className="rounded-full border border-line px-3 py-1 text-xs font-medium text-ink hover:border-accent"
        >
          {inviteEnabled ? "关闭邀请" : "开启邀请链接"}
        </button>
      </div>
      <p className="mt-1.5 flex items-center gap-1 text-xs text-muted">
        <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
        朋友私下填写出发地、预算与备注，不会向他人公开；团内仅展示预计耗时。
      </p>

      {inviteEnabled && fullUrl && (
        <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-center">
          {qrUrl && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={qrUrl}
              alt="邀请二维码"
              className="h-28 w-28 rounded-xl border border-line p-1"
            />
          )}
          <div className="flex-1 space-y-2">
            <div className="break-all rounded-xl bg-canvas px-3 py-2 text-xs text-ink">
              {fullUrl}
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={async () => {
                  if (await copyToClipboard(fullUrl)) setCopied(true);
                }}
                className="inline-flex items-center gap-1 rounded-xl bg-ink px-3 py-1.5 text-xs font-semibold text-white"
              >
                {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? "已复制链接" : "复制邀请链接"}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => run("reset")}
                className="inline-flex items-center gap-1 rounded-xl border border-line px-3 py-1.5 text-xs text-muted hover:text-ink"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                重置链接
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
