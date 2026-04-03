"use client";

export default function FilterPanel({ filters, onChange }) {
  const update = (key, value) => onChange({ ...filters, [key]: value });

  return (
    <div className="p-4 space-y-5 overflow-y-auto h-full">
      <div>
        <h2 className="text-lg font-bold text-white mb-1">Filters</h2>
        <p className="text-xs text-gray-500">Adjust to refine your search</p>
      </div>

      <div className="filter-section">
        <label className="filter-label">
          Budget (AED) — up to {filters.price_max?.toLocaleString() || "500,000"}
        </label>
        <input
          type="range"
          className="range-slider"
          min={0}
          max={500000}
          step={5000}
          value={filters.price_max || 500000}
          onChange={(e) => update("price_max", Number(e.target.value))}
        />
        <div className="flex justify-between text-xs text-gray-500 mt-1">
          <span>0</span>
          <span>500,000</span>
        </div>
      </div>

      <div className="filter-section">
        <label className="filter-label">
          Min Budget (AED) — from {filters.price_min?.toLocaleString() || "0"}
        </label>
        <input
          type="range"
          className="range-slider"
          min={0}
          max={500000}
          step={5000}
          value={filters.price_min || 0}
          onChange={(e) => update("price_min", Number(e.target.value))}
        />
      </div>

      <div className="filter-section">
        <label className="filter-label">Bedrooms</label>
        <div className="flex gap-2">
          {[null, 0, 1, 2, 3, 4].map((val) => (
            <button
              key={val ?? "any"}
              onClick={() => update("bedrooms", val)}
              className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-all duration-200 ${
                filters.bedrooms === val
                  ? "bg-accent text-white shadow-glow"
                  : "bg-surface-elevated text-gray-400 hover:bg-surface-card"
              }`}
            >
              {val === null ? "Any" : val === 0 ? "Studio" : val}
            </button>
          ))}
        </div>
      </div>

      <div className="filter-section">
        <label className="filter-label">
          Area (sqft) — up to {filters.area_max?.toLocaleString() || "3,000"}
        </label>
        <input
          type="range"
          className="range-slider"
          min={200}
          max={5000}
          step={50}
          value={filters.area_max || 3000}
          onChange={(e) => update("area_max", Number(e.target.value))}
        />
        <div className="flex justify-between text-xs text-gray-500 mt-1">
          <span>200</span>
          <span>5,000</span>
        </div>
      </div>

      <div className="filter-section">
        <label className="filter-label">Furnished</label>
        <div className="flex gap-2">
          {[
            { label: "Any", value: null },
            { label: "Furnished", value: true },
            { label: "Unfurnished", value: false },
          ].map(({ label, value }) => (
            <button
              key={label}
              onClick={() => update("furnished", value)}
              className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-all duration-200 ${
                filters.furnished === value
                  ? "bg-accent text-white shadow-glow"
                  : "bg-surface-elevated text-gray-400 hover:bg-surface-card"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="h-px bg-border my-4" />

      <div>
        <h3 className="text-sm font-bold text-white mb-3 flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-zone-quiet animate-pulse" />
          Lifestyle Filters
        </h3>
      </div>

      <div className="filter-section">
        <label className="filter-label">
          Max Nuisance Tolerance — {filters.max_density || 100}
        </label>
        <input
          type="range"
          className="range-slider"
          min={0}
          max={100}
          step={5}
          value={filters.max_density || 100}
          onChange={(e) => {
            const val = Number(e.target.value);
            update("max_density", val);
          }}
        />
        <div className="flex justify-between text-xs mt-1">
          <span className="text-zone-quiet">Quiet</span>
          <span className="text-zone-loud">Busy</span>
        </div>
      </div>

      <div className="filter-section">
        <label className="filter-label">
          Max Noise Level — {filters.max_noise || 100}
        </label>
        <input
          type="range"
          className="range-slider"
          min={0}
          max={100}
          step={5}
          value={filters.max_noise || 100}
          onChange={(e) => update("max_noise", Number(e.target.value))}
        />
        <div className="flex justify-between text-xs mt-1">
          <span className="text-zone-quiet">Silent</span>
          <span className="text-zone-loud">Noisy</span>
        </div>
      </div>

      <div className="filter-section flex items-center justify-between">
        <label className="filter-label mb-0">Quiet Zones Only</label>
        <button
          onClick={() => {
            if (filters.max_density <= 50 && filters.max_noise <= 50) {
              onChange({ ...filters, max_density: 100, max_noise: 100 });
            } else {
              onChange({ ...filters, max_density: 50, max_noise: 50 });
            }
          }}
          className={`toggle-switch ${
            filters.max_density <= 50 && filters.max_noise <= 50
              ? "bg-accent"
              : "bg-surface-elevated"
          }`}
        >
          <span
            className={`toggle-switch-dot ${
              filters.max_density <= 50 && filters.max_noise <= 50
                ? "translate-x-5"
                : "translate-x-1"
            }`}
          />
        </button>
      </div>

      <div className="filter-section flex items-center justify-between">
        <label className="filter-label mb-0">Chiller Free</label>
        <button
          onClick={() => update("chiller_free", !filters.chiller_free)}
          className={`toggle-switch ${filters.chiller_free ? "bg-accent" : "bg-surface-elevated"}`}
        >
          <span
            className={`toggle-switch-dot ${filters.chiller_free ? "translate-x-5" : "translate-x-1"}`}
          />
        </button>
      </div>

      <div className="filter-section flex items-center justify-between">
        <label className="filter-label mb-0">Kitchen Appliances</label>
        <button
          onClick={() => update("appliances_included", !filters.appliances_included)}
          className={`toggle-switch ${filters.appliances_included ? "bg-accent" : "bg-surface-elevated"}`}
        >
          <span
            className={`toggle-switch-dot ${filters.appliances_included ? "translate-x-5" : "translate-x-1"}`}
          />
        </button>
      </div>
    </div>
  );
}
