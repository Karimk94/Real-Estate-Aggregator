"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import dynamic from "next/dynamic";
import FilterPanel from "../components/FilterPanel";
import PropertyList from "../components/PropertyList";
import AreaInsightsPanel from "../components/AreaInsightsPanel";
import AdminStatsPanel from "../components/AdminStatsPanel";

const MapView = dynamic(() => import("../components/MapView"), { ssr: false });

const DEFAULT_FILTERS = {
  price_min: 0,
  price_max: 500000,
  bedrooms: null,
  area_max: 3000,
  furnished: null,
  chiller_free: false,
  appliances_included: false,
  max_density: 100,
  max_noise: 100,
  commute_polygon: null,
};

export default function Home() {
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [properties, setProperties] = useState([]);
  const [zones, setZones] = useState([]);
  const [loading, setLoading] = useState(true);
  const [hoveredId, setHoveredId] = useState(null);
  const [insightLoading, setInsightLoading] = useState(false);
  const [selectedInsight, setSelectedInsight] = useState(null);
  const [selectedZoneSummary, setSelectedZoneSummary] = useState(null);
  const [compareRows, setCompareRows] = useState([]);
  const debounceRef = useRef(null);

  const fetchZones = useCallback(async () => {
    try {
      const res = await fetch("/api/v1/zones");
      if (res.ok) {
        const data = await res.json();
        setZones(data);
      }
    } catch (_) {}
  }, []);

  const fetchProperties = useCallback(async (f) => {
    setLoading(true);
    try {
      const body = {};
      if (f.price_min > 0) body.price_min = f.price_min;
      if (f.price_max < 500000) body.price_max = f.price_max;
      if (f.bedrooms !== null) body.bedrooms = f.bedrooms;
      if (f.furnished !== null) body.furnished = f.furnished;
      if (f.chiller_free) body.chiller_free = true;
      if (f.appliances_included) body.appliances_included = true;
      if (f.max_density < 100) body.max_density = f.max_density;
      if (f.max_noise < 100) body.max_noise = f.max_noise;
      if (f.commute_polygon) body.commute_polygon = f.commute_polygon;
      body.limit = 100;

      const res = await fetch("/api/properties/filter", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });

      if (res.ok) {
        const data = await res.json();
        setProperties(data);
      }
    } catch (_) {} finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchZones();
  }, [fetchZones]);

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => {
      fetchProperties(filters);
    }, 300);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [filters, fetchProperties]);

  const fetchPointInsights = useCallback(async (lng, lat) => {
    setInsightLoading(true);
    try {
      const [instantRes, profileRes] = await Promise.all([
        fetch(`/api/v1/score/point?lat=${lat}&lng=${lng}`),
        fetch(`/api/v1/score/point/hourly-profile?lat=${lat}&lng=${lng}`),
      ]);

      if (!instantRes.ok || !profileRes.ok) return;

      const instant = await instantRes.json();
      const profile = await profileRes.json();
      setSelectedInsight({ point: { latitude: lat, longitude: lng }, instant, profile });

      setCompareRows((prev) => {
        const key = `${lat.toFixed(4)},${lng.toFixed(4)}`;
        const existing = new Set(prev.map((p) => `${p.point.latitude.toFixed(4)},${p.point.longitude.toFixed(4)}`));
        if (existing.has(key)) return prev;
        const nextPoints = [...prev.map((p) => `${p.point.latitude},${p.point.longitude}`), `${lat},${lng}`].slice(-3);

        fetch(`/api/v1/score/compare?points=${encodeURIComponent(nextPoints.join(";"))}`)
          .then((res) => (res.ok ? res.json() : null))
          .then((data) => {
            if (data?.points) setCompareRows(data.points);
          })
          .catch(() => {});

        return prev;
      });
    } catch (_) {
    } finally {
      setInsightLoading(false);
    }
  }, []);

  return (
    <div className="flex h-screen w-screen overflow-hidden">
      <aside className="w-[380px] flex-shrink-0 flex flex-col bg-surface-secondary border-r border-border">
        <div className="px-4 pt-4 pb-2 border-b border-border">
          <div className="flex items-center gap-2 mb-1">
            <span className="w-2 h-2 rounded-full bg-accent animate-pulse" />
            <h1 className="text-sm font-bold uppercase tracking-wider text-gray-300">
              Real Estate Aggregator
            </h1>
          </div>
          <p className="text-[11px] text-gray-500 leading-tight">
            Spatial search powered by PostGIS
          </p>
        </div>

        <div className="flex-shrink-0 max-h-[55vh] overflow-y-auto border-b border-border">
          <FilterPanel filters={filters} onChange={setFilters} />
        </div>

        <AdminStatsPanel />

        <PropertyList
          properties={properties}
          loading={loading}
          onHover={setHoveredId}
        />
      </aside>

      <main className="flex-1 relative">
        <MapView
          zones={zones}
          properties={properties}
          filters={filters}
          hoveredId={hoveredId}
          onMapPointClick={fetchPointInsights}
          onZoneSelect={setSelectedZoneSummary}
          onCommutePolygonChange={(commutePolygon) =>
            setFilters((prev) => ({ ...prev, commute_polygon: commutePolygon }))
          }
        />

        <div className="absolute top-3 right-3 z-20 w-[360px] max-w-[calc(100vw-24px)] max-h-[calc(100vh-24px)] overflow-hidden rounded-xl border border-border bg-surface-secondary/90 backdrop-blur-sm">
          <AreaInsightsPanel
            insight={selectedInsight}
            zoneSummary={selectedZoneSummary}
            compare={compareRows}
            loading={insightLoading}
            onClearCompare={() => setCompareRows([])}
            variant="floating"
          />
        </div>
      </main>
    </div>
  );
}
