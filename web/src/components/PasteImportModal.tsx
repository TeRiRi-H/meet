"use client";

import { useState } from "react";
import { ClipboardPaste, Sparkles, X } from "lucide-react";
import type { ParsedRestaurantCandidate } from "@/lib/types";

interface PasteImportModalProps {
  open: boolean;
  onClose: () => void;
  demoMode?: boolean;
  onParse?: (text: string) => Promise<{ candidates: ParsedRestaurantCandidate[]; used_llm: boolean }>;
  onImport?: (items: ParsedRestaurantCandidate[]) => Promise<void>;
  onDemoImport?: (text: string) => Promise<void>;
}

const SAMPLE_CHAT = `我觉得可以看看这几家：
1. 兰溪小馆（国贸店）人均¥98
2. 四季民福烤鸭 人均¥128
3. 提督·TIDU（三里屯）`;

const SAMPLE_SHARE = `【山茶小院·江浙菜】人均¥86 打开大众点评查看 https://dpurl.cn/example
https://uri.amap.com/navigation?to=116.4618,39.9088,南门涮肉&mode=bus`;

export function PasteImportModal({
  open,
  onClose,
  demoMode = false,
  onParse,
  onImport,
  onDemoImport,
}: PasteImportModalProps) {
  const [text, setText] = useState("");
  const [candidates, setCandidates] = useState<ParsedRestaurantCandidate[]>([]);
  const [selected, setSelected] = useState<Record<number, boolean>>({});
  const [usedLlm, setUsedLlm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleParse = async () => {
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      if (demoMode && onDemoImport) {
        await onDemoImport(text.trim());
        setText("");
        setCandidates([]);
        onClose();
        return;
      }
      if (!onParse) return;
      const res = await onParse(text.trim());
      setCandidates(res.candidates);
      setUsedLlm(res.used_llm);
      const checks: Record<number, boolean> = {};
      res.candidates.forEach((_, idx) => {
        checks[idx] = true;
      });
      setSelected(checks);
      if (res.candidates.length === 0) {
        setError("没识别出餐厅名，试试换行编号或用【店名】包起来");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "解析失败，请重试");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmImport = async () => {
    if (!onImport) return;
    const chosen = candidates.filter((_, idx) => selected[idx]);
    if (chosen.length === 0) {
      setError("请至少勾选一家餐厅");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onImport(chosen);
      setText("");
      setCandidates([]);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "导入失败，请重试");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
      <div className="w-full max-w-lg rounded-t-3xl bg-white p-5 shadow-xl sm:rounded-3xl">
        <div className="flex items-center justify-between">
          <h3 className="inline-flex items-center gap-1.5 text-base font-bold text-ink">
            <ClipboardPaste className="h-4 w-4 text-accent" />
            粘贴群聊 / 点评 / 高德口令拉店 PK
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
        <p className="mt-1 text-xs text-muted">
          不爬外网、零封号风险；规则优先识别（上限 5 家），可一键填入示例体验。
        </p>

        <div className="mt-2.5 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setText(SAMPLE_CHAT);
              setCandidates([]);
              setError(null);
            }}
            className="inline-flex items-center gap-1 rounded-full border border-line bg-canvas px-2.5 py-1 text-[11px] font-medium text-ink hover:border-accent"
          >
            <Sparkles className="h-3 w-3 text-accent" />
            填入示例群聊列表
          </button>
          <button
            type="button"
            onClick={() => {
              setText(SAMPLE_SHARE);
              setCandidates([]);
              setError(null);
            }}
            className="inline-flex items-center gap-1 rounded-full border border-line bg-canvas px-2.5 py-1 text-[11px] font-medium text-ink hover:border-accent"
          >
            <Sparkles className="h-3 w-3 text-accent" />
            填入示例点评+高德口令
          </button>
        </div>

        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={4}
          placeholder="粘贴微信群里大家提到的店名、大众点评【店名】文案或高德分享链接..."
          className="mt-2.5 w-full rounded-xl border border-line bg-canvas p-3 text-xs leading-relaxed text-ink outline-none focus:border-accent"
        />

        {candidates.length > 0 && !demoMode && (
          <div className="mt-3 space-y-1.5 rounded-xl border border-line bg-canvas p-3">
            <div className="flex items-center justify-between text-[11px] text-muted">
              <span>识别出 {candidates.length} 家候选店，勾选后加入 PK 盘</span>
              {usedLlm && <span className="text-accent">已使用模型辅助抽取</span>}
            </div>
            {candidates.map((item, idx) => (
              <label
                key={`${item.name}-${idx}`}
                className="flex cursor-pointer items-center justify-between rounded-lg bg-white px-2.5 py-2 text-xs"
              >
                <span className="flex items-center gap-2 font-medium text-ink">
                  <input
                    type="checkbox"
                    checked={Boolean(selected[idx])}
                    onChange={(e) =>
                      setSelected((prev) => ({ ...prev, [idx]: e.target.checked }))
                    }
                    className="h-3.5 w-3.5 accent-accent"
                  />
                  {item.name}
                  {item.area_hint && <span className="text-muted">({item.area_hint})</span>}
                </span>
                <span className="text-muted tabular-nums">
                  {item.avg_cost_hint ? `¥${item.avg_cost_hint}` : "人均待核"}
                </span>
              </label>
            ))}
          </div>
        )}

        {error && (
          <div className="mt-2.5 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}

        <div className="mt-3 flex gap-2">
          {candidates.length === 0 || demoMode ? (
            <button
              type="button"
              disabled={busy || !text.trim()}
              onClick={() => void handleParse()}
              className="min-h-[42px] flex-1 rounded-xl bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-accent-hover disabled:opacity-50"
            >
              {busy ? "正在处理..." : demoMode ? "直接导入并参与 Demo 对比" : "解析候选店"}
            </button>
          ) : (
            <>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleParse()}
                className="min-h-[42px] rounded-xl border border-line px-3 py-2 text-xs font-medium text-ink hover:border-accent"
              >
                重新解析
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleConfirmImport()}
                className="min-h-[42px] flex-1 rounded-xl bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-accent-hover disabled:opacity-50"
              >
                {busy ? "正在加入 PK 盘..." : "加入 PK 盘并重算"}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
