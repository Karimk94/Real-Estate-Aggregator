"use client";

import { useEffect, useRef, useCallback, useState } from "react";
import mapboxgl from "mapbox-gl";

const DUBAI_CENTER = [55.18, 25.1];
const DUBAI_ZOOM = 11;

function getZoneColor(density, noise, hasProperties) {
  const avg = (density + noise) / 2;
  const opacity = hasProperties ? 0.45 : 0.2;
  if (avg <= 40) return `rgba(34, 197, 94, ${opacity})`;
  if (avg <= 55) return `rgba(74, 222, 128, ${opacity})`;
  if (avg <= 70) return `rgba(245, 158, 11, ${opacity})`;
  return `rgba(239, 68, 68, ${opacity})`;
}

function getZoneBorderColor(density, noise) {
  const avg = (density + noise) / 2;
  if (avg <= 40) return "#22c55e";
  if (avg <= 55) return "#4ade80";
  if (avg <= 70) return "#f59e0b";
  return "#ef4444";
}

function getScoreBarColor(score, invert = false) {
  const s = invert ? 100 - score : score;
  if (s <= 30) return "#22c55e";
  if (s <= 50) return "#84cc16";
  if (s <= 70) return "#f59e0b";
  return "#ef4444";
}

function getScoreLabel(score) {
  if (score <= 25) return "Very Low";
  if (score <= 45) return "Low";
  if (score <= 60) return "Moderate";
  if (score <= 80) return "High";
  return "Very High";
}

function getWalkabilityLabel(score) {
  if (score <= 25) return "Car Dependent";
  if (score <= 45) return "Somewhat Walkable";
  if (score <= 70) return "Walkable";
  return "Very Walkable";
}

function isZoneFiltered(zone, maxDensity, maxNoise) {
  if (maxDensity !== null && maxDensity !== undefined && zone.density_score > maxDensity) return true;
  if (maxNoise !== null && maxNoise !== undefined && zone.noise_score > maxNoise) return true;
  return false;
}

function isPointInPolygon(point, polygon) {
  const [px, py] = point;
  const coords =
    polygon.type === "MultiPolygon"
      ? polygon.coordinates.flat()
      : polygon.coordinates;
  for (const ring of coords) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i];
      const [xj, yj] = ring[j];
      if (yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) {
        inside = !inside;
      }
    }
    if (inside) return true;
  }
  return false;
}

function buildZoneTooltipHTML(props) {
  const { name, density_score, noise_score, walkability_score, green_space_pct, property_count } = props;

  const scoreBar = (value, color) =>
    `<div style="flex:1;height:6px;background:#1e1e2e;border-radius:3px;overflow:hidden;">
      <div style="width:${value}%;height:100%;background:${color};border-radius:3px;"></div>
    </div>`;

  return `
    <div style="font-family:Inter,system-ui,sans-serif;color:#f0f0f5;padding:2px 0;min-width:220px;">
      <div style="font-weight:700;font-size:14px;margin-bottom:2px;letter-spacing:0.3px;">${name}</div>
      <div style="color:#9898a8;font-size:10px;margin-bottom:8px;">${property_count} ${property_count === 1 ? "property" : "properties"} in this area</div>
      <div style="display:flex;flex-direction:column;gap:8px;">
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:3px;">
            <span style="font-size:11px;color:#b0b0c0;">👥 Crowdedness</span>
            <span style="font-size:11px;font-weight:600;color:${getScoreBarColor(density_score)}">${getScoreLabel(density_score)}</span>
          </div>
          <div style="display:flex;align-items:center;gap:6px;">
            ${scoreBar(density_score, getScoreBarColor(density_score))}
            <span style="font-size:10px;color:#888;min-width:24px;text-align:right;">${density_score}</span>
          </div>
        </div>
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:3px;">
            <span style="font-size:11px;color:#b0b0c0;">🔊 Noise Level</span>
            <span style="font-size:11px;font-weight:600;color:${getScoreBarColor(noise_score)}">${getScoreLabel(noise_score)}</span>
          </div>
          <div style="display:flex;align-items:center;gap:6px;">
            ${scoreBar(noise_score, getScoreBarColor(noise_score))}
            <span style="font-size:10px;color:#888;min-width:24px;text-align:right;">${noise_score}</span>
          </div>
        </div>
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:3px;">
            <span style="font-size:11px;color:#b0b0c0;">🚶 Walkability</span>
            <span style="font-size:11px;font-weight:600;color:${getScoreBarColor(walkability_score, true)}">${getWalkabilityLabel(walkability_score)}</span>
          </div>
          <div style="display:flex;align-items:center;gap:6px;">
            ${scoreBar(walkability_score, getScoreBarColor(walkability_score, true))}
            <span style="font-size:10px;color:#888;min-width:24px;text-align:right;">${walkability_score}</span>
          </div>
        </div>
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:3px;">
            <span style="font-size:11px;color:#b0b0c0;">🌳 Green Space</span>
            <span style="font-size:11px;font-weight:600;color:${getScoreBarColor(100 - green_space_pct * 2, true)}">${green_space_pct}%</span>
          </div>
          <div style="display:flex;align-items:center;gap:6px;">
            ${scoreBar(green_space_pct * 2, getScoreBarColor(100 - green_space_pct * 2, true))}
            <span style="font-size:10px;color:#888;min-width:24px;text-align:right;">${green_space_pct}%</span>
          </div>
        </div>
      </div>
    </div>
  `;
}

export default function MapView({ zones, properties, filters, hoveredId, onCommutePolygonChange, onMapPointClick, onZoneSelect }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const markersRef = useRef([]);
  const popupRef = useRef(null);
  const zonePopupRef = useRef(null);
  const zoneHandlersRef = useRef({ mousemove: null, mouseleave: null, click: null });
  const commuteMarkerRef = useRef(null);
  const [dropCommutePinMode, setDropCommutePinMode] = useState(false);
  const [commutePin, setCommutePin] = useState(null);
  const [commuteIsochrone, setCommuteIsochrone] = useState(null);

  // Always-fresh ref so marker click closures see the latest mode without re-registering
  const dropCommutePinModeRef = useRef(false);
  dropCommutePinModeRef.current = dropCommutePinMode;

  const clearCommutePin = useCallback(() => {
    setCommutePin(null);
    setCommuteIsochrone(null);
    onCommutePolygonChange?.(null);
  }, [onCommutePolygonChange]);

  const fetchCommuteIsochrone = useCallback(async (lng, lat) => {
    const token = process.env.NEXT_PUBLIC_MAPBOX_TOKEN;
    if (!token) return;
    const url = `https://api.mapbox.com/isochrone/v1/mapbox/driving/${lng},${lat}?contours_minutes=15&polygons=true&denoise=1&generalize=50&access_token=${token}`;
    const res = await fetch(url);
    if (!res.ok) return;
    const data = await res.json();
    const geometry = data?.features?.[0]?.geometry || null;
    if (!geometry) return;
    setCommuteIsochrone(geometry);
    if (onCommutePolygonChange) onCommutePolygonChange(geometry);
  }, [onCommutePolygonChange]);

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
    map.once("idle", () => map.resize());

    // Expose globally for debugging (remove in production)
    if (typeof window !== "undefined") window.__map = map;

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
    if (!map) return;

    const onMapClickForCommute = async (e) => {
      const lng = e.lngLat.lng;
      const lat = e.lngLat.lat;

      if (!dropCommutePinMode) {
        onMapPointClick?.(lng, lat);
        return;
      }

      setCommutePin([lng, lat]);
      setDropCommutePinMode(false);
      await fetchCommuteIsochrone(lng, lat);
    };

    map.on("click", onMapClickForCommute);
    return () => {
      map.off("click", onMapClickForCommute);
    };
  }, [dropCommutePinMode, fetchCommuteIsochrone, onMapPointClick]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (commuteMarkerRef.current) {
      commuteMarkerRef.current.remove();
      commuteMarkerRef.current = null;
    }
    if (!commutePin) return;

    const el = document.createElement("div");
    el.style.cssText = "width:12px;height:12px;border-radius:9999px;background:#2563eb;border:2px solid #dbeafe;box-shadow:0 0 0 4px rgba(37,99,235,0.25);";
    commuteMarkerRef.current = new mapboxgl.Marker({ element: el }).setLngLat(commutePin).addTo(map);
  }, [commutePin]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const upsertIsochrone = () => {
      if (map.getLayer("commute-iso-fill")) map.removeLayer("commute-iso-fill");
      if (map.getLayer("commute-iso-line")) map.removeLayer("commute-iso-line");
      if (map.getSource("commute-iso")) map.removeSource("commute-iso");
      if (!commuteIsochrone) return;

      map.addSource("commute-iso", {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: [{ type: "Feature", properties: {}, geometry: commuteIsochrone }],
        },
      });

      map.addLayer({
        id: "commute-iso-fill",
        type: "fill",
        source: "commute-iso",
        paint: {
          "fill-color": "#2563eb",
          "fill-opacity": 0.25,
        },
      });

      map.addLayer({
        id: "commute-iso-line",
        type: "line",
        source: "commute-iso",
        paint: {
          "line-color": "#1d4ed8",
          "line-width": 2,
        },
      });
    };

    if (map.isStyleLoaded()) {
      upsertIsochrone();
    } else {
      map.once("style.load", upsertIsochrone);
    }
  }, [commuteIsochrone]);

  // ──────────────── Render zones ────────────────
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !zones.length) return;

    // Compute which zones have properties
    const propCounts = {};
    zones.forEach((zone) => {
      let count = 0;
      properties.forEach(({ listing }) => {
        if (zone.geojson && isPointInPolygon([listing.longitude, listing.latitude], zone.geojson)) {
          count++;
        }
      });
      propCounts[zone.id] = count;
    });

    const setupZoneLayers = () => {
      // ─── Remove old event handlers first ───
      const h = zoneHandlersRef.current;
      if (h.mousemove) { map.off("mousemove", "zones-fill", h.mousemove); }
      if (h.mouseleave) { map.off("mouseleave", "zones-fill", h.mouseleave); }
      if (h.click) { map.off("click", "zones-fill", h.click); }

      // ─── Remove old layers/source ───
      ["zones-fill", "zones-border", "zones-label", "zones-prop-count"].forEach((id) => {
        if (map.getLayer(id)) map.removeLayer(id);
      });
      if (map.getSource("zones")) map.removeSource("zones");

      // ─── Build GeoJSON features ───
      const features = zones.map((zone, idx) => {
        const filtered = isZoneFiltered(zone, filters.max_density, filters.max_noise);
        const hasProperties = (propCounts[zone.id] || 0) > 0;
        return {
          type: "Feature",
          id: idx, // numeric id for Mapbox feature-state
          properties: {
            zoneId: zone.id,
            name: zone.name,
            density_score: zone.density_score,
            noise_score: zone.noise_score,
            walkability_score: zone.walkability_score,
            green_space_pct: zone.green_space_pct,
            property_count: propCounts[zone.id] || 0,
            has_properties: hasProperties,
            filtered: filtered,
            fillColor: filtered
              ? "rgba(58, 58, 74, 0.15)"
              : getZoneColor(zone.density_score, zone.noise_score, hasProperties),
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
        generateId: false,
      });

      // Fill layer
      map.addLayer({
        id: "zones-fill",
        type: "fill",
        source: "zones",
        paint: {
          "fill-color": ["get", "fillColor"],
          "fill-opacity": 1,
        },
      });

      // Border layer
      map.addLayer({
        id: "zones-border",
        type: "line",
        source: "zones",
        paint: {
          "line-color": ["get", "borderColor"],
          "line-width": ["case", ["get", "has_properties"], 2.5, 1.5],
          "line-dasharray": [2, 1],
        },
      });

      // Zone name label
      map.addLayer({
        id: "zones-label",
        type: "symbol",
        source: "zones",
        layout: {
          "text-field": ["get", "name"],
          "text-size": 13,
          "text-font": ["DIN Pro Bold", "Arial Unicode MS Bold"],
          "text-anchor": "center",
          "text-offset": [0, -0.5],
          "text-allow-overlap": false,
        },
        paint: {
          "text-color": ["case", ["get", "filtered"], "#555", "#fff"],
          "text-halo-color": "rgba(0,0,0,0.8)",
          "text-halo-width": 1.5,
        },
      });

      // Property count label
      map.addLayer({
        id: "zones-prop-count",
        type: "symbol",
        source: "zones",
        filter: [">", ["get", "property_count"], 0],
        layout: {
          "text-field": ["concat", ["to-string", ["get", "property_count"]], " properties"],
          "text-size": 10,
          "text-font": ["DIN Pro Medium", "Arial Unicode MS Regular"],
          "text-anchor": "center",
          "text-offset": [0, 0.7],
          "text-allow-overlap": false,
        },
        paint: {
          "text-color": "#b0b0c0",
          "text-halo-color": "rgba(0,0,0,0.6)",
          "text-halo-width": 1,
        },
      });

      // ─── Hover handler ───
      let hoveredFeatureId = null;

      const onMouseMove = (e) => {
        if (!e.features || e.features.length === 0) return;
        map.getCanvas().style.cursor = "pointer";

        const feature = e.features[0];
        const currentId = feature.id;

        // Avoid re-creating popup for same zone
        if (hoveredFeatureId === currentId && zonePopupRef.current) {
          zonePopupRef.current.setLngLat(e.lngLat);
          return;
        }

        hoveredFeatureId = currentId;

        // Remove old popup
        if (zonePopupRef.current) {
          zonePopupRef.current.remove();
          zonePopupRef.current = null;
        }

        const popup = new mapboxgl.Popup({
          closeButton: false,
          closeOnClick: false,
          maxWidth: "280px",
          offset: 15,
          className: "dark-popup",
        })
          .setLngLat(e.lngLat)
          .setHTML(buildZoneTooltipHTML(feature.properties))
          .addTo(map);

        zonePopupRef.current = popup;
      };

      const onMouseLeave = () => {
        map.getCanvas().style.cursor = "";
        hoveredFeatureId = null;
        if (zonePopupRef.current) {
          zonePopupRef.current.remove();
          zonePopupRef.current = null;
        }
      };

      const onClick = (e) => {
        if (!e.features || e.features.length === 0) return;

        const feature = e.features[0];

        onZoneSelect?.({
          id: feature.properties.zoneId,
          name: feature.properties.name,
          density_score: Number(feature.properties.density_score),
          noise_score: Number(feature.properties.noise_score),
          walkability_score: Number(feature.properties.walkability_score),
          green_space_pct: Number(feature.properties.green_space_pct),
          property_count: Number(feature.properties.property_count),
        });

        // Remove existing popups
        if (popupRef.current) popupRef.current.remove();
        if (zonePopupRef.current) zonePopupRef.current.remove();

        const popup = new mapboxgl.Popup({
          closeButton: true,
          closeOnClick: true,
          maxWidth: "280px",
          offset: 15,
          className: "dark-popup",
        })
          .setLngLat(e.lngLat)
          .setHTML(buildZoneTooltipHTML(feature.properties))
          .addTo(map);

        zonePopupRef.current = popup;
      };

      // Register event handlers
      map.on("mousemove", "zones-fill", onMouseMove);
      map.on("mouseleave", "zones-fill", onMouseLeave);
      map.on("click", "zones-fill", onClick);

      // Store refs for cleanup
      zoneHandlersRef.current = { mousemove: onMouseMove, mouseleave: onMouseLeave, click: onClick };
    };

    if (map.isStyleLoaded()) {
      setupZoneLayers();
    } else {
      map.on("style.load", setupZoneLayers);
    }

    return () => {
      if (zonePopupRef.current) {
        zonePopupRef.current.remove();
        zonePopupRef.current = null;
      }
    };
  }, [zones, properties, filters.max_density, filters.max_noise, onZoneSelect]);

  // ──────────────── Render property markers ────────────────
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
      el.style.cssText = `
        width:14px; height:14px; border-radius:50%; border:2px solid #fff;
        cursor:pointer; transition:transform 150ms ease, box-shadow 150ms ease;
        background-color:#6366f1; pointer-events:auto;
      `;

      if (hoveredId === listing.id) {
        el.style.transform = "scale(1.6)";
        el.style.boxShadow = "0 0 12px rgba(99,102,241,0.6)";
        el.style.zIndex = "10";
      }

      const marker = new mapboxgl.Marker({ element: el })
        .setLngLat([listing.longitude, listing.latitude])
        .addTo(map);

      el.addEventListener("click", (evt) => {
        evt.stopPropagation(); // Don't let it bubble to the canvas / zone click handler

        // If commute pin mode is active, use this listing's location as the pin,
        // but still open the property popup and update insights.
        if (dropCommutePinModeRef.current) {
          setCommutePin([listing.longitude, listing.latitude]);
          setDropCommutePinMode(false);
          fetchCommuteIsochrone(listing.longitude, listing.latitude);
        }

        if (popupRef.current) popupRef.current.remove();
        if (zonePopupRef.current) { zonePopupRef.current.remove(); zonePopupRef.current = null; }

        const popup = new mapboxgl.Popup({
          offset: 15,
          closeButton: true,
          maxWidth: "260px",
          className: "dark-popup",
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

        marker.setPopup(popup);
        popup.addTo(map);
        popupRef.current = popup;

        // Update area insights panel for this listing's coordinates
        onMapPointClick?.(listing.longitude, listing.latitude);
      });

      markersRef.current.push(marker);
    });
  }, [properties, hoveredId, fetchCommuteIsochrone, onMapPointClick]);

  return (
    <div style={{ position: "absolute", top: 0, right: 0, bottom: 0, left: 0 }}>
      <div ref={containerRef} style={{ position: "absolute", top: 0, right: 0, bottom: 0, left: 0 }} />
      {!process.env.NEXT_PUBLIC_MAPBOX_TOKEN && (
        <div className="absolute inset-0 flex items-center justify-center bg-surface-secondary">
          <div className="text-center p-6">
            <div className="text-5xl mb-4">🗺️</div>
            <p className="text-gray-400 text-sm font-medium">Set NEXT_PUBLIC_MAPBOX_TOKEN to enable the map</p>
            <p className="text-gray-600 text-xs mt-2">Get a free token at mapbox.com</p>
          </div>
        </div>
      )}
      <div className="absolute top-3 left-3 z-30">
        <div className="bg-surface-card/90 backdrop-blur-sm border border-border rounded-lg px-3 py-2 space-y-1">
          <p className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider">Zone Legend</p>
          <div className="flex items-center gap-1.5 text-[11px] text-gray-300">
            <span className="w-2.5 h-2.5 rounded-sm bg-zone-quiet/50 border border-zone-quiet" /> Quiet
          </div>
          <div className="flex items-center gap-1.5 text-[11px] text-gray-300">
            <span className="w-2.5 h-2.5 rounded-sm bg-zone-moderate/50 border border-zone-moderate" /> Moderate
          </div>
          <div className="flex items-center gap-1.5 text-[11px] text-gray-300">
            <span className="w-2.5 h-2.5 rounded-sm bg-zone-loud/50 border border-zone-loud" /> Busy
          </div>
          <div className="flex items-center gap-1.5 text-[11px] text-gray-300">
            <span className="w-2.5 h-2.5 rounded-sm bg-zone-filtered/50 border border-zone-filtered" /> Filtered
          </div>
          <p className="text-[9px] text-gray-500 pt-1 border-t border-border/50">
            Click a zone for details
          </p>
        </div>
      </div>
      <div className="absolute top-36 left-3 z-30 flex items-center gap-2">
        <button
          type="button"
          className={`px-3 py-2 rounded-lg text-xs font-semibold border transition-colors ${dropCommutePinMode ? "bg-blue-600/90 text-white border-blue-300 animate-pulse" : "bg-surface-card/90 text-blue-100 border-blue-400/50 hover:bg-blue-900/30"}`}
          onClick={() => setDropCommutePinMode((v) => !v)}
        >
          {dropCommutePinMode ? "Click map or property to set pin" : "Drop Commute Pin"}
        </button>
        {commutePin && !dropCommutePinMode && (
          <button
            type="button"
            className="px-3 py-2 rounded-lg text-xs font-semibold border border-rose-400/50 bg-surface-card/90 text-rose-300 hover:bg-rose-900/30 transition-colors"
            onClick={clearCommutePin}
          >
            Clear Pin
          </button>
        )}
      </div>
    </div>
  );
}
