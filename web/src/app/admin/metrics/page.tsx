"use client";

import { FormEvent, useState } from "react";
import { BarChart3, Lock } from "lucide-react";
import { api } from "@/lib/api";
import type { AdminMetricsResponse } from "@/lib/types";

function pct(val: number): string {
  return `${(val * 100).toFixed(1)}%`;
}

export default function AdminMetricsPage() {
  const [token, setToken] = useState("");
  const [metrics, setMetrics] = useState<AdminMetricsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleLoad = async (ev: FormEvent) => {
    ev.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.getAdminMetrics(token.trim());
      setMetrics(res);
    } catch (err) {
      setMetrics(null);
      setError(err instanceof Error ? err.message : "查询失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleLoad}
        className="space-y-3 rounded-2xl border border-line bg-white p-4 shadow-card"
      >
        <div className="flex items-center gap-2">
          <BarChart3 className="h-5 w-5 text-accent" />
          <h1 className="text-lg font-bold text-ink">真实价值验证看板</h1>
        </div>
        <p className="text-xs text-muted">
          强制排除体验局（is_demo=true），严格区分方案确认率与群消息复制率。
        </p>
        <div className="flex gap-2">
          <div className="flex flex-1 items-center gap-2 rounded-xl border border-line px-3 py-2">
            <Lock className="h-4 w-4 text-muted" />
            <input
              type="password"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="输入 ADMIN_TOKEN"
              className="w-full bg-transparent text-sm outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={loading || !token.trim()}
            className="rounded-xl bg-ink px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
          >
            {loading ? "查询中..." : "查看看板"}
          </button>
        </div>
        {error && <p className="text-xs text-rose-600">{error}</p>}
      </form>

      {metrics && (
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <StatCard label="真实建局数" value={String(metrics.real_gatherings_created)} />
            <StatCard
              label="首条提议中位耗时"
              value={
                metrics.median_seconds_to_first_proposal !== null
                  ? `${metrics.median_seconds_to_first_proposal}s`
                  : "--"
              }
            />
            <StatCard label="已排除体验事件" value={String(metrics.demo_events_excluded)} />
            <StatCard
              label="方案确认率"
              value={pct(metrics.confirmation_rate)}
              sub={`${metrics.proposals_confirmed}/${metrics.proposals_generated}`}
            />
            <StatCard
              label="群消息复制率(单列)"
              value={pct(metrics.group_message_copy_rate)}
              sub={`${metrics.group_messages_copied}/${metrics.proposals_generated}`}
            />
            <StatCard
              label="变更重算成功率"
              value={pct(metrics.recompute_success_rate)}
            />
            <StatCard
              label="邀请打开→提交转化"
              value={pct(metrics.invite_open_to_submit_rate)}
            />
            <StatCard
              label="发起人 30 天复访率"
              value={pct(metrics.host_retention_30d_rate)}
              sub={`${metrics.hosts_returning_30d}/${metrics.hosts_active_30d}`}
            />
            <StatCard
              label="高德 POI 月配额"
              value={`${metrics.provider_quota.poi_used}/${metrics.provider_quota.poi_limit}`}
              sub={`缓存命中 ${metrics.provider_quota.cache_hits}`}
            />
          </div>

          {Object.keys(metrics.withdraw_reasons).length > 0 && (
            <div className="rounded-2xl border border-line bg-white p-4 shadow-card">
              <h2 className="text-sm font-bold text-ink">成员退出原因分布</h2>
              <div className="mt-2 space-y-1 text-xs">
                {Object.entries(metrics.withdraw_reasons).map(([reason, count]) => (
                  <div key={reason} className="flex justify-between">
                    <span className="text-muted">{reason}</span>
                    <span className="font-semibold tabular-nums text-ink">{count}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function StatCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-2xl border border-line bg-white p-3.5 shadow-card">
      <div className="text-[11px] text-muted">{label}</div>
      <div className="mt-1 text-xl font-bold tabular-nums text-ink">{value}</div>
      {sub && <div className="mt-0.5 text-[11px] text-muted">{sub}</div>}
    </div>
  );
}
