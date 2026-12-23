"use client";

import { FormEvent, useEffect, useState } from "react";
import { X } from "lucide-react";
import type { RestaurantEval } from "@/lib/types";

interface ManualRestaurantDialogProps {
  open: boolean;
  targetRestaurant?: RestaurantEval | null;
  onClose: () => void;
  onSubmit: (payload: {
    restaurant_id?: string;
    search_by_name?: string;
    name?: string;
    near_station?: string;
    avg_cost_est?: number;
    open_hours_raw?: string;
  }) => Promise<void>;
}

export function ManualRestaurantDialog({
  open,
  targetRestaurant,
  onClose,
  onSubmit,
}: ManualRestaurantDialogProps) {
  const [name, setName] = useState("");
  const [nearStation, setNearStation] = useState("");
  const [cost, setCost] = useState("");
  const [hours, setHours] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(targetRestaurant?.name || "");
    setNearStation(targetRestaurant?.near_station || "");
    setCost(targetRestaurant?.avg_cost_est ? String(targetRestaurant.avg_cost_est) : "");
    setHours(targetRestaurant?.open_hours_raw || "");
  }, [open, targetRestaurant]);

  if (!open) return null;

  const isPatch = Boolean(targetRestaurant);

  const handleSubmit = async (ev: FormEvent) => {
    ev.preventDefault();
    setSaving(true);
    try {
      const parsedCost = cost.trim() ? Number(cost.trim()) : undefined;
      if (isPatch && targetRestaurant) {
        await onSubmit({
          restaurant_id: targetRestaurant.restaurant_id,
          avg_cost_est: parsedCost,
          open_hours_raw: hours.trim() || undefined,
        });
      } else {
        await onSubmit({
          name: name.trim() || undefined,
          near_station: nearStation.trim() || undefined,
          avg_cost_est: parsedCost,
          open_hours_raw: hours.trim() || undefined,
        });
      }
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-md space-y-3 rounded-t-3xl bg-white p-5 shadow-xl sm:rounded-3xl"
      >
        <div className="flex items-center justify-between">
          <h3 className="text-base font-bold text-ink">
            {isPatch ? `补全「${targetRestaurant?.name}」信息` : "手动添加餐厅进对比盘"}
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full p-1.5 text-muted hover:bg-stone-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {!isPatch && (
          <>
            <label className="block text-xs font-medium text-muted">
              餐厅名称
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="例如：朋友常去的那家川菜馆"
                className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink outline-none focus:border-accent"
              />
            </label>
            <label className="block text-xs font-medium text-muted">
              附近地铁站（可选）
              <input
                value={nearStation}
                onChange={(e) => setNearStation(e.target.value)}
                placeholder="例如：三里屯 / 西桥站 A 口"
                className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink outline-none focus:border-accent"
              />
            </label>
          </>
        )}

        <label className="block text-xs font-medium text-muted">
          预计人均消费（元，标为发起人补充）
          <input
            type="number"
            min={1}
            max={10000}
            value={cost}
            onChange={(e) => setCost(e.target.value)}
            placeholder="例如：80"
            className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink outline-none focus:border-accent"
          />
        </label>
        <label className="block text-xs font-medium text-muted">
          营业时间（例如 11:00-22:00）
          <input
            value={hours}
            onChange={(e) => setHours(e.target.value)}
            placeholder="11:00-22:00"
            className="mt-1 w-full rounded-xl border border-line px-3 py-2 text-sm text-ink outline-none focus:border-accent"
          />
        </label>

        <button
          type="submit"
          disabled={saving}
          className="min-h-[44px] w-full rounded-xl bg-accent py-2 text-sm font-semibold text-white hover:bg-accent-hover disabled:opacity-50"
        >
          {saving ? "保存并重算中..." : "保存并立即重算"}
        </button>
      </form>
    </div>
  );
}
