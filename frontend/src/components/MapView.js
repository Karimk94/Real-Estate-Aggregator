"use client";

import { useEffect, useRef, useCallback } from "react";
import mapboxgl from "mapbox-gl";

const DUBAI_CENTER = [55.18, 25.10];
const DUBAI_ZOOM = 11;
// ... (I will use multi_replace for this to be safer)

function getZoneColor(density, noise) {
  const avg = (density + noise) / 2;
  if (avg <= 40) return "rgba(34, 197, 94, 0.35)";
  if (avg <= 55) return "rgba(74, 222, 128, 0.30)";
  if (avg <= 70) return "rgba(245, 158, 11, 0.30)";
  return "rgba(239, 68, 68, 0.30)";
}

function getZoneBorderColor(density, noise) {
  const avg = (density + noise) / 2;
  if (avg <= 40) return "#22c55e";
  if (avg <= 55) return "#4ade80";
  if (avg <= 70) return "#f59e0b";
  return "#ef4444";
}

function isZoneFiltered(zone, maxDensity, maxNoise) {
  if (maxDensity !== null && maxDensity !== undefined && zone.density_score > maxDensity) return true;
  if (maxNoise !== null && maxNoise !== undefined && zone.noise_score > maxNoise) return true;
  return false;
}

export default function MapView({ zones, properties, filters, hoveredId }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const markersRef = useRef([]);
  const popupRef = useRef(null);

  const initMap = useCallback(() => {
    if (!containerRef.current || mapRef.current) return;

    const token = process.env.NEXT_PUBLIC_MAPBOX_TOKEN;
    if (!token) return;

    mapboxgl.accessToken = token;
    const map = new mapboxgl.Map({
      container: containerRef.current,
      style: "mapbox://styles/mapbox/dark-v11",
      center: DUBAI_CENTER,
      zoom: DUBAI_ZOOM,
      attributionControl: false,
    });

    map.addControl(new mapboxgl.NavigationControl(), "top-right");
    map.addControl(new mapboxgl.AttributionControl({ compact: true }), "bottom-right");

    map.once("idle", () => {
      map.resize();
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const cleanup = initMap();
    return () => cleanup?.();
  }, [initMap]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !zones.length) return;

    const handler = () => {
      if (map.getSource("zones")) {
        map.removeLayer("zones-fill");
        map.removeLayer("zones-border");
        map.removeLayer("zones-label");
        map.removeSource("zones");
      }

      const features = zones.map((zone) => {
        const filtered = isZoneFiltered(zone, filters.max_density, filters.max_noise);
        return {
          type: "Feature",
          properties: {
            id: zone.id,
            name: zone.name,
            density_score: zone.density_score,
            noise_score: zone.noise_score,
            filtered: filtered,
            fillColor: filtered
              ? "rgba(58, 58, 74, 0.25)"
              : getZoneColor(zone.density_score, zone.noise_score),
            borderColor: filtered
              ? "#3a3a4a"
              : getZoneBorderColor(zone.density_score, zone.noise_score),
          },
          geometry: zone.geojson,
        };
      });

      map.addSource("zones", {
        type: "geojson",
        data: { type: "FeatureCollection", features },
      });

      map.addLayer({
        id: "zones-fill",
        type: "fill",
        source: "zones",
        paint: {
          "fill-color": ["get", "fillColor"],
          "fill-opacity": 1,
        },
      });

      map.addLayer({
        id: "zones-border",
        type: "line",
        source: "zones",
        paint: {
          "line-color": ["get", "borderColor"],
          "line-width": 2,
          "line-dasharray": [2, 1],
        },
      });

      map.addLayer({
        id: "zones-label",
        type: "symbol",
        source: "zones",
        layout: {
          "text-field": ["get", "name"],
          "text-size": 12,
          "text-font": ["DIN Pro Medium", "Arial Unicode MS Regular"],
          "text-anchor": "center",
        },
        paint: {
          "text-color": [
            "case",
            ["get", "filtered"],
            "#666",
            "#fff",
          ],
          "text-halo-color": "rgba(0,0,0,0.7)",
          "text-halo-width": 1,
        },
      });
    };

    if (map.isStyleLoaded()) {
      handler();
    } else {
      map.on("style.load", handler);
    }
  }, [zones, filters.max_density, filters.max_noise]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    if (popupRef.current) {
      popupRef.current.remove();
      popupRef.current = null;
    }

    properties.forEach(({ listing, zone_name, zone_density, zone_noise }) => {
      const el = document.createElement("div");
      el.style.width = "14px";
      el.style.height = "14px";
      el.style.borderRadius = "50%";
      el.style.border = "2px solid #fff";
      el.style.cursor = "pointer";
      el.style.transition = "transform 150ms ease, box-shadow 150ms ease";
      el.style.backgroundColor = "#6366f1";

      if (hoveredId === listing.id) {
        el.style.transform = "scale(1.6)";
        el.style.boxShadow = "0 0 12px rgba(99,102,241,0.6)";
        el.style.zIndex = "10";
      }

      const marker = new mapboxgl.Marker({ element: el })
        .setLngLat([listing.longitude, listing.latitude])
        .addTo(map);

      el.addEventListener("click", () => {
        if (popupRef.current) popupRef.current.remove();

        const popup = new mapboxgl.Popup({
          offset: 15,
          closeButton: true,
          maxWidth: "260px",
        }).setHTML(`
          <div style="font-family:Inter,system-ui,sans-serif; color:#f0f0f5; padding:4px 0;">
            <div style="font-weight:600; font-size:13px; margin-bottom:4px;">${listing.title}</div>
            <div style="color:#6366f1; font-weight:700; font-size:14px; margin-bottom:6px;">${listing.price.toLocaleString()} AED</div>
            <div style="font-size:11px; color:#9898a8; line-height:1.6;">
              ${listing.bedrooms === 0 ? "Studio" : listing.bedrooms + " bed"} · ${listing.bathrooms} bath · ${listing.area_sqft.toLocaleString()} sqft<br/>
              ${listing.furnished ? "Furnished" : "Unfurnished"} · ${listing.property_type}
              ${zone_name ? `<br/><span style="color:${zone_density <= 50 ? "#22c55e" : zone_density <= 70 ? "#f59e0b" : "#ef4444"}">● ${zone_name}</span>` : ""}
            </div>
          </div>
        `);

        popup.addClassName("dark-popup");
        marker.setPopup(popup);
        popup.addTo(map);
        popupRef.current = popup;
      });

      markersRef.current.push(marker);
    });
  }, [properties, hoveredId]);

  return (
    <div style={{ position: "absolute", top: 0, right: 0, bottom: 0, left: 0 }}>
      <div ref={containerRef} style={{ position: "absolute", top: 0, right: 0, bottom: 0, left: 0 }} />
      {!process.env.NEXT_PUBLIC_MAPBOX_TOKEN && (
        <div className="absolute inset-0 flex items-center justify-center bg-surface-secondary">
          <div className="text-center p-6">
            <div className="text-5xl mb-4">🗺️</div>
            <p className="text-gray-400 text-sm font-medium">
              Set NEXT_PUBLIC_MAPBOX_TOKEN to enable the map
            </p>
            <p className="text-gray-600 text-xs mt-2">
              Get a free token at mapbox.com
            </p>
          </div>
        </div>
      )}
      <div className="absolute top-3 left-3 z-10">
        <div className="bg-surface-card/90 backdrop-blur-sm border border-border rounded-lg px-3 py-2 space-y-1">
          <p className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider">Zone Legend</p>
          <div className="flex items-center gap-1.5 text-[11px] text-gray-300">
            <span className="w-2.5 h-2.5 rounded-sm bg-zone-quiet/50 border border-zone-quiet" />
            Quiet
          </div>
          <div className="flex items-center gap-1.5 text-[11px] text-gray-300">
            <span className="w-2.5 h-2.5 rounded-sm bg-zone-moderate/50 border border-zone-moderate" />
            Moderate
          </div>
          <div className="flex items-center gap-1.5 text-[11px] text-gray-300">
            <span className="w-2.5 h-2.5 rounded-sm bg-zone-loud/50 border border-zone-loud" />
            Busy
          </div>
          <div className="flex items-center gap-1.5 text-[11px] text-gray-300">
            <span className="w-2.5 h-2.5 rounded-sm bg-zone-filtered/50 border border-zone-filtered" />
            Filtered
          </div>
        </div>
      </div>
    </div>
  );
}
