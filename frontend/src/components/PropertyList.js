"use client";

function getZoneBadgeStyle(density, noise) {
  const avg = ((density || 0) + (noise || 0)) / 2;
  if (avg <= 50) return "bg-zone-quiet/20 text-zone-quiet";
  if (avg <= 70) return "bg-zone-moderate/20 text-zone-moderate";
  return "bg-zone-loud/20 text-zone-loud";
}

function getZoneLabel(density, noise) {
  const avg = ((density || 0) + (noise || 0)) / 2;
  if (avg <= 50) return "Quiet";
  if (avg <= 70) return "Moderate";
  return "Busy";
}

export default function PropertyList({ properties, loading, onHover }) {
  if (loading) {
    return (
      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {[...Array(5)].map((_, i) => (
          <div key={i} className="property-card animate-pulse">
            <div className="h-4 bg-surface-elevated rounded w-3/4 mb-3" />
            <div className="h-3 bg-surface-elevated rounded w-1/2 mb-2" />
            <div className="h-3 bg-surface-elevated rounded w-1/3" />
          </div>
        ))}
      </div>
    );
  }

  if (!properties.length) {
    return (
      <div className="flex-1 flex items-center justify-center p-8">
        <div className="text-center">
          <div className="text-4xl mb-3">🏠</div>
          <p className="text-gray-400 text-sm">
            No properties match your filters.
          </p>
          <p className="text-gray-500 text-xs mt-1">
            Try adjusting your criteria.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-3">
      <p className="text-xs text-gray-500 mb-2">
        {properties.length} {properties.length === 1 ? "result" : "results"}
      </p>
      {properties.map(({ listing, zone_name, zone_density, zone_noise }, idx) => (
        <div
          key={`${listing.id}-${zone_name || idx}`}
          className="property-card"
          onMouseEnter={() => onHover?.(listing.id)}
          onMouseLeave={() => onHover?.(null)}
        >
          <div className="flex items-start justify-between mb-2">
            <h3 className="text-sm font-semibold text-white leading-tight pr-2">
              {listing.title}
            </h3>
            <span className="text-accent font-bold text-sm whitespace-nowrap">
              {listing.price.toLocaleString()} AED
            </span>
          </div>

          <p className="text-xs text-gray-400 mb-3 line-clamp-1">
            {listing.description}
          </p>

          <div className="flex items-center gap-3 text-xs text-gray-400 mb-3">
            <span className="flex items-center gap-1">
              🛏️ {listing.bedrooms === 0 ? "Studio" : `${listing.bedrooms} bed`}
            </span>
            <span className="flex items-center gap-1">
              🛁 {listing.bathrooms} bath
            </span>
            <span className="flex items-center gap-1">
              📐 {listing.area_sqft.toLocaleString()} sqft
            </span>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            {zone_name && (
              <span
                className={`zone-badge ${getZoneBadgeStyle(
                  zone_density,
                  zone_noise
                )}`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    getZoneLabel(zone_density, zone_noise) === "Quiet"
                      ? "bg-zone-quiet"
                      : getZoneLabel(zone_density, zone_noise) === "Moderate"
                      ? "bg-zone-moderate"
                      : "bg-zone-loud"
                  }`}
                />
                {zone_name} · {getZoneLabel(zone_density, zone_noise)}
              </span>
            )}
            <span
              className={`zone-badge ${
                listing.furnished
                  ? "bg-accent/15 text-accent"
                  : "bg-surface-elevated text-gray-500"
              }`}
            >
              {listing.furnished ? "Furnished" : "Unfurnished"}
            </span>
            <span className="zone-badge bg-surface-elevated text-gray-500">
              {listing.property_type}
            </span>
            {listing.chiller_free && (
              <span className="zone-badge bg-cyan-500/15 text-cyan-300">
                Chiller Free
              </span>
            )}
            {listing.appliances_included && (
              <span className="zone-badge bg-emerald-500/15 text-emerald-300">
                Kitchen Appliances
              </span>
            )}
            {listing.bills_included && (
              <span className="zone-badge bg-sky-500/15 text-sky-300">
                Bills Included
              </span>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
