"use client";

import { useState, useEffect, useCallback, useRef } from "react";

const POLL_INTERVAL_MS = 60_000;

function compactTime(isoString) {
  if (!isoString) return "never";
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return "n/a";
  return dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function healthColor(stats) {
  if (!stats) return "bg-gray-600";
  if (stats.last_error) return "bg-rose-500";
  if (!stats.last_completed_at) return "bg-amber-500";
  const msSince = Date.now() - new Date(stats.last_completed_at).getTime();
  if (msSince > 20 * 60 * 1000) return "bg-amber-500"; // stale if > 20 min
  return "bg-emerald-500";
}

export default function AdminStatsPanel() {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshMsg, setRefreshMsg] = useState(null);
  const timerRef = useRef(null);

  const fetchStats = useCallback(async () => {
    try {
      const res = await fetch("/api/v1/admin/hotspots");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData(await res.json());
      setLoadError(null);
    } catch (err) {
      setLoadError(err.message);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    fetchStats();
    timerRef.current = setInterval(fetchStats, POLL_INTERVAL_MS);
    return () => clearInterval(timerRef.current);
  }, [open, fetchStats]);

  const handleRefresh = async () => {
    setRefreshing(true);
    setRefreshMsg(null);
    try {
      const res = await fetch("/api/v1/admin/hotspots/refresh?timezone=Asia%2FDubai", {
        method: "POST",
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const result = await res.json();
      setRefreshMsg(`Refreshed ${result.refreshed_count ?? 0} point(s)`);
      await fetchStats();
    } catch (err) {
      setRefreshMsg(`Error: ${err.message}`);
    } finally {
      setRefreshing(false);
    }
  };

  const stats = data?.refresh_stats;
  const topPoints = data?.top_points ?? [];

  return (
    <div className="border-b border-border bg-surface-secondary/80">
      {/* Header / toggle */}
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between px-4 py-2 text-xs text-gray-400 hover:text-gray-200 transition-colors"
      >
        <span className="flex items-center gap-2 font-semibold uppercase tracking-wider">
          <span className={`w-2 h-2 rounded-full ${healthColor(stats)}`} />
          Background Refresh Monitor
        </span>
        <span className="text-[10px]">{open ? "▲" : "▼"}</span>
      </button>

      {open && (
        <div className="px-4 pb-3 space-y-3">
          {loadError && (
            <p className="text-[11px] text-rose-400">Failed to load: {loadError}</p>
          )}

          {/* Refresh stats */}
          {stats && (
            <div className="bg-surface-card rounded-lg border border-border p-2.5 space-y-1.5">
              <p className="text-[10px] font-semibold text-gray-400 uppercase tracking-wide mb-1">
                Refresh Stats
              </p>
              <Row label="Tracked points" value={data.tracked_points ?? 0} />
              <Row label="Last run" value={compactTime(stats.last_completed_at)} />
              <Row
                label="Last duration"
                value={stats.last_duration_ms != null ? `${stats.last_duration_ms} ms` : "—"}
              />
              <Row label="Points refreshed (last)" value={stats.last_refreshed_count ?? 0} />
              <Row label="Total runs" value={stats.total_refresh_runs ?? 0} />
              <Row label="Total points refreshed" value={stats.total_refreshed_points ?? 0} />
              {stats.last_error && (
                <div className="mt-1 text-[10px] text-rose-400 break-all">
                  Last error: {stats.last_error}
                </div>
              )}
            </div>
          )}

          {/* Top hotspots */}
          {topPoints.length > 0 && (
            <div className="bg-surface-card rounded-lg border border-border p-2.5 space-y-1">
              <p className="text-[10px] font-semibold text-gray-400 uppercase tracking-wide mb-1">
                Top Hotspots ({topPoints.length})
              </p>
              {topPoints.map((pt, i) => (
                <div key={i} className="flex items-center justify-between text-[11px]">
                  <span className="text-gray-400 font-mono truncate max-w-[140px]">
                    {pt.latitude?.toFixed(4)}, {pt.longitude?.toFixed(4)}
                  </span>
                  <span className="text-accent font-semibold">{pt.hits} hits</span>
                </div>
              ))}
            </div>
          )}

          {/* Manual refresh */}
          <div className="flex items-center gap-2">
            <button
              onClick={handleRefresh}
              disabled={refreshing}
              className="flex-1 py-1.5 text-[11px] font-semibold rounded-lg bg-accent/20 border border-accent/40 text-accent hover:bg-accent/30 disabled:opacity-40 transition-colors"
            >
              {refreshing ? "Refreshing…" : "Refresh now"}
            </button>
            <button
              onClick={fetchStats}
              className="py-1.5 px-2.5 text-[11px] rounded-lg bg-surface-elevated border border-border text-gray-400 hover:text-gray-200 transition-colors"
              title="Reload stats"
            >
              ↺
            </button>
          </div>

          {refreshMsg && (
            <p className={`text-[11px] ${refreshMsg.startsWith("Error") ? "text-rose-400" : "text-emerald-400"}`}>
              {refreshMsg}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

function Row({ label, value }) {
  return (
    <div className="flex items-center justify-between text-[11px]">
      <span className="text-gray-500">{label}</span>
      <span className="text-gray-200 font-mono">{value}</span>
    </div>
  );
}
