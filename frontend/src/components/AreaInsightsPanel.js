"use client";

import { useEffect, useState } from "react";

function hourLabel(hour) {
  const suffix = hour >= 12 ? "PM" : "AM";
  const normalized = hour % 12 === 0 ? 12 : hour % 12;
  return `${normalized}${suffix}`;
}

function scoreTone(score) {
  if (score <= 35) return "text-emerald-300";
  if (score <= 55) return "text-lime-300";
  if (score <= 75) return "text-amber-300";
  return "text-rose-300";
}

function scoreBar(score, colorClass) {
  return (
    <div className="w-full h-2 rounded bg-surface-elevated overflow-hidden">
      <div className={`h-full ${colorClass}`} style={{ width: `${score}%` }} />
    </div>
  );
}

function freshnessTone(minutes) {
  if (minutes <= 5) return "text-emerald-300";
  if (minutes <= 30) return "text-amber-300";
  return "text-rose-300";
}

function compactTime(isoString) {
  if (!isoString) return "n/a";
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return "n/a";
  return dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function dayLabel(dow) {
  return ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][dow] || "Today";
}

function statusLabel(status) {
  if (status === "live") return "Live";
  if (status === "rate_limited") return "Delayed";
  if (status === "fallback") return "Estimated";
  return "Unknown";
}

function confidenceBadgeByReliability(score) {
  if (typeof score !== "number") {
    return { label: "Confidence: Unknown", tone: "text-gray-300 bg-gray-700/40 border-gray-500/40" };
  }
  if (score >= 0.8) {
    return { label: "Confidence: High", tone: "text-emerald-200 bg-emerald-600/20 border-emerald-400/40" };
  }
  if (score >= 0.6) {
    return { label: "Confidence: Medium", tone: "text-amber-200 bg-amber-600/20 border-amber-400/40" };
  }
  return { label: "Confidence: Low", tone: "text-rose-200 bg-rose-600/20 border-rose-400/40" };
}

function zoneCoverageBadge(propertyCount) {
  if (propertyCount >= 8) {
    return { label: "Coverage: High", tone: "text-emerald-200 bg-emerald-600/20 border-emerald-400/40" };
  }
  if (propertyCount >= 3) {
    return { label: "Coverage: Medium", tone: "text-amber-200 bg-amber-600/20 border-amber-400/40" };
  }
  return { label: "Coverage: Low", tone: "text-rose-200 bg-rose-600/20 border-rose-400/40" };
}

export default function AreaInsightsPanel({ insight, zoneSummary, compare, loading, onClearCompare, variant = "sidebar" }) {
  const [selectedHour, setSelectedHour] = useState(null);
  const currentHour = new Date().getHours();
  const isFloating = variant === "floating";

  useEffect(() => {
    if (!insight?.profile?.profile?.length) return;
    const nowHour = new Date().getHours();
    const candidate = insight.profile.profile.find((bucket) => bucket.hour === nowHour);
    setSelectedHour(candidate?.hour ?? insight.profile.profile[0].hour);
  }, [insight]);

  const profileBuckets = insight?.profile?.profile ?? [];

  const selectedBucket =
    profileBuckets.find((bucket) => bucket.hour === selectedHour) || profileBuckets[0];

  const pointConfidence = confidenceBadgeByReliability(insight?.instant?.meta?.reliability_score);
  const zoneConfidence = zoneCoverageBadge(zoneSummary?.property_count ?? 0);

  if (!insight && !zoneSummary && (!compare || compare.length === 0)) {
    return (
      <div className={`p-4 ${isFloating ? "" : "border-b border-border bg-surface-secondary/80"}`}>
        <h3 className="text-sm font-bold text-white mb-1">Area Insights</h3>
        <p className="text-xs text-gray-500">Click any map point or property to see current crowd and noise, then pick another time to preview later conditions.</p>
      </div>
    );
  }

  return (
    <div className={`p-4 space-y-4 ${isFloating ? "h-full overflow-x-hidden" : "border-b border-border bg-surface-secondary/80"}`}>
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold text-white">Area Insights</h3>
        {loading && (
          <span className="inline-flex items-center gap-2 text-[10px] text-gray-500" aria-live="polite">
            <span className="w-3.5 h-3.5 rounded-full border-2 border-gray-600 border-t-accent animate-spin" />
            Updating
          </span>
        )}
      </div>

      {insight && (
        <div className="bg-surface-card rounded-xl border border-border p-3 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="text-[11px] text-gray-400">
              Lat {insight.point.latitude.toFixed(5)}, Lng {insight.point.longitude.toFixed(5)}
            </div>
            <span className={`text-[10px] font-semibold px-2 py-1 rounded-full border ${pointConfidence.tone}`}>
              {pointConfidence.label}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <div className="text-[10px] text-gray-500 mb-1">Crowd now</div>
              <div className={`text-lg font-bold ${scoreTone(insight.instant.scores.crowd_score)}`}>
                {insight.instant.scores.crowd_score}
              </div>
              {scoreBar(insight.instant.scores.crowd_score, "bg-amber-500")}
            </div>
            <div>
              <div className="text-[10px] text-gray-500 mb-1">Noise now</div>
              <div className={`text-lg font-bold ${scoreTone(insight.instant.scores.noise_score)}`}>
                {insight.instant.scores.noise_score}
              </div>
              {scoreBar(insight.instant.scores.noise_score, "bg-rose-500")}
            </div>
          </div>

          <div className="text-[10px] text-gray-500 leading-relaxed">
            Area: {insight.instant.meta.zone_name || "Unmapped"} | confidence {Math.round(insight.instant.scores.crowd_confidence * 100)}%
          </div>

          {typeof insight.instant.meta.reliability_score === "number" && (
            <div className="text-[10px] text-gray-500">
              Data reliability: {Math.round(insight.instant.meta.reliability_score * 100)}%
            </div>
          )}

          {insight.instant.meta.source_freshness_minutes && (
            <div className="space-y-1">
              <div className="text-[10px] text-gray-500">Data freshness</div>
              {Object.entries(insight.instant.meta.source_freshness_minutes).map(([name, minutes]) => (
                <div key={name} className="text-[10px] flex items-center justify-between">
                  <span className="text-gray-500">
                    {name.replaceAll("_", " ")} ({statusLabel(insight.instant.meta.source_status?.[name])})
                  </span>
                  <span className={freshnessTone(minutes)}>
                    {minutes}m old · {compactTime(insight.instant.meta.source_updated_at?.[name])}
                  </span>
                </div>
              ))}
            </div>
          )}

          {selectedBucket && (
            <div className="bg-surface-elevated/40 border border-border rounded-lg p-2.5 space-y-2">
              <div className="text-[10px] text-gray-400">
                Time preview ({dayLabel(insight.profile.dow)})
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-[10px] text-gray-500">
                  <span>24h pattern</span>
                  <span className="inline-flex items-center gap-2">
                    <span className="inline-flex items-center gap-1">
                      <span className="w-2 h-2 rounded-full bg-sky-400" /> Now
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="w-2 h-2 rounded-sm bg-amber-500" /> Crowd
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="w-2 h-2 rounded-sm bg-rose-500" /> Noise
                    </span>
                  </span>
                </div>
                <div className="overflow-hidden">
                  <div className="h-16 w-full bg-surface-elevated/60 border border-border rounded-md px-2 py-1 flex items-end gap-1">
                    {profileBuckets.map((hourBucket) => {
                      const active = hourBucket.hour === selectedBucket.hour;
                      const isCurrentHour = hourBucket.hour === currentHour;
                      const crowdHeight = `${Math.max(10, hourBucket.crowd_score)}%`;
                      const noiseHeight = `${Math.max(10, hourBucket.noise_score)}%`;
                      return (
                        <button
                          key={hourBucket.hour}
                          type="button"
                          title={`${hourLabel(hourBucket.hour)} - crowd ${hourBucket.crowd_score}, noise ${hourBucket.noise_score}`}
                          onClick={() => setSelectedHour(hourBucket.hour)}
                          className={`flex-1 min-w-0 h-full rounded-sm transition-colors flex items-end justify-center gap-0.5 relative overflow-hidden ${active ? "bg-accent/25 ring-1 ring-accent/70" : "bg-transparent hover:bg-white/5"} ${isCurrentHour ? "outline outline-1 outline-sky-400/70" : ""}`}
                          aria-label={`Select ${hourLabel(hourBucket.hour)}`}
                        >
                          {isCurrentHour && (
                            <span className="absolute -top-1 left-1/2 -translate-x-1/2 w-1.5 h-1.5 rounded-full bg-sky-400" />
                          )}
                          <span className="w-1.5 rounded-t-sm bg-amber-500" style={{ height: crowdHeight }} />
                          <span className="w-1.5 rounded-t-sm bg-rose-500" style={{ height: noiseHeight }} />
                        </button>
                      );
                    })}
                  </div>
                </div>
                <div className="flex items-center justify-between text-[10px] text-gray-500 px-0.5">
                  <span>12AM</span>
                  <span>6AM</span>
                  <span>12PM</span>
                  <span>6PM</span>
                  <span>11PM</span>
                </div>
              </div>

              <div>
                <div className="text-[10px] text-gray-500 mb-1">
                  Selected time: {hourLabel(selectedBucket.hour)}
                </div>
                <input
                  type="range"
                  min={0}
                  max={23}
                  step={1}
                  value={selectedBucket.hour}
                  onChange={(e) => setSelectedHour(Number(e.target.value))}
                  className="range-slider w-full"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <div className="text-[10px] text-gray-500 mb-1">Crowd at {hourLabel(selectedBucket.hour)}</div>
                  <div className={`text-base font-bold ${scoreTone(selectedBucket.crowd_score)}`}>
                    {selectedBucket.crowd_score}
                  </div>
                  {scoreBar(selectedBucket.crowd_score, "bg-amber-500")}
                </div>
                <div>
                  <div className="text-[10px] text-gray-500 mb-1">Noise at {hourLabel(selectedBucket.hour)}</div>
                  <div className={`text-base font-bold ${scoreTone(selectedBucket.noise_score)}`}>
                    {selectedBucket.noise_score}
                  </div>
                  {scoreBar(selectedBucket.noise_score, "bg-rose-500")}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {zoneSummary && (
        <div className="bg-surface-card rounded-xl border border-border p-3 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="text-xs font-semibold text-gray-300">Selected Area Overview</div>
            <span className={`text-[10px] font-semibold px-2 py-1 rounded-full border ${zoneConfidence.tone}`}>
              {zoneConfidence.label}
            </span>
          </div>
          <div className="text-[11px] text-gray-400">{zoneSummary.name}</div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <div className="text-[10px] text-gray-500 mb-1">Overall crowd</div>
              <div className={`text-base font-bold ${scoreTone(zoneSummary.density_score)}`}>
                {zoneSummary.density_score}
              </div>
              {scoreBar(zoneSummary.density_score, "bg-amber-500")}
            </div>
            <div>
              <div className="text-[10px] text-gray-500 mb-1">Overall noise</div>
              <div className={`text-base font-bold ${scoreTone(zoneSummary.noise_score)}`}>
                {zoneSummary.noise_score}
              </div>
              {scoreBar(zoneSummary.noise_score, "bg-rose-500")}
            </div>
          </div>

          <div className="text-[10px] text-gray-500">
            Walkability: {zoneSummary.walkability_score} | Green space: {zoneSummary.green_space_pct}% | Listings in view: {zoneSummary.property_count}
          </div>
          <div className="text-[10px] text-gray-500">
            Coverage is based on how many active listings are currently in this zone.
          </div>
        </div>
      )}

      {compare && compare.length > 0 && (
        <div className="bg-surface-card rounded-xl border border-border p-3 space-y-2">
          <div className="flex items-center justify-between">
            <p className="text-xs text-gray-300 font-semibold">Compare points ({compare.length}/3)</p>
            <button
              type="button"
              className="text-[10px] text-gray-500 hover:text-gray-300"
              onClick={onClearCompare}
            >
              Clear
            </button>
          </div>
          <div className="max-h-52 overflow-y-auto space-y-2 pr-1">
            {compare.map((row, idx) => (
              <div key={`${row.point.latitude}-${row.point.longitude}-${idx}`} className="text-[11px] text-gray-300 border border-border rounded-lg p-2">
                <div className="text-gray-400 mb-1">
                  {row.zone_name || "Unmapped area"}
                </div>
                <div>Avg crowd {row.average_crowd} | Avg noise {row.average_noise}</div>
                <div className="text-[10px] text-gray-500">
                  Peak crowd {hourLabel(row.peak_crowd_hour)} | Peak noise {hourLabel(row.peak_noise_hour)} | Quietest {hourLabel(row.quietest_hour)}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
