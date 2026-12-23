"use client";

import { FormEvent, useState } from "react";
import { Send } from "lucide-react";

interface QuickChatBarProps {
  loading?: boolean;
  feedback?: string | null;
  clarifications?: string[];
  onSubmit: (message: string) => Promise<void>;
}

export function QuickChatBar({
  loading = false,
  feedback,
  clarifications = [],
  onSubmit,
}: QuickChatBarProps) {
  const [text, setText] = useState("");

  const handleSubmit = async (ev: FormEvent) => {
    ev.preventDefault();
    const clean = text.trim();
    if (!clean || loading) return;
    await onSubmit(clean);
    setText("");
  };

  return (
    <div className="rounded-2xl border border-line bg-white p-3 shadow-card">
      <form onSubmit={handleSubmit} className="flex items-center gap-2">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="补一句调整条件，如“阿哲晚半小时走”"
          className="min-h-[40px] flex-1 bg-transparent px-2 text-sm text-ink outline-none placeholder:text-muted/70"
        />
        <button
          type="submit"
          disabled={loading || !text.trim()}
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent text-white transition hover:bg-accent-hover disabled:opacity-50"
          aria-label="发送修改"
        >
          <Send className="h-4 w-4" />
        </button>
      </form>
      {feedback && (
        <p className="mt-2 rounded-lg bg-canvas px-2.5 py-1.5 text-xs text-muted">{feedback}</p>
      )}
      {clarifications.length > 0 && (
        <ul className="mt-1.5 list-inside list-disc text-xs text-amber-700">
          {clarifications.map((q) => (
            <li key={q}>{q}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
