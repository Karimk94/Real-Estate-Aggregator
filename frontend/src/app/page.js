"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import dynamic from "next/dynamic";
import FilterPanel from "../components/FilterPanel";
import PropertyList from "../components/PropertyList";

const MapView = dynamic(() => import("../components/MapView"), { ssr: false });

const DEFAULT_FILTERS = {
  price_min: 0,
  price_max: 500000,
  bedrooms: null,
  area_max: 3000,
  furnished: null,
  max_density: 100,
  max_noise: 100,
};

export default function Home() {
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [properties, setProperties] = useState([]);
  const [zones, setZones] = useState([]);
  const [loading, setLoading] = useState(true);
  const [hoveredId, setHoveredId] = useState(null);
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
      if (f.max_density < 100) body.max_density = f.max_density;
      if (f.max_noise < 100) body.max_noise = f.max_noise;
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
        />
      </main>
    </div>
  );
}
