# Hyper-Filtered Real Estate Aggregator

A full-stack spatial property search platform powered by **FastAPI**, **Next.js**, and **PostgreSQL/PostGIS**. Properties are indexed with a GIST spatial index and filtered through lifestyle zone analysis — areas with high density or noise are automatically excluded from results.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Docker Compose                          │
│                                                                │
│  ┌──────────────┐    HTTP/JSON    ┌──────────────────────────┐ │
│  │   frontend   │ ──────────────▶ │        backend           │ │
│  │  Next.js 15  │                 │  FastAPI 0.115           │ │
│  │  port 3000   │                 │  port 8000               │ │
│  │              │                 │                          │ │
│  │  App Router  │                 │  ┌─────────┐ ┌────────┐ │ │
│  │  React 19    │                 │  │ Pydantic│ │ CRUD   │ │ │
│  │  SSR         │                 │  │ Schemas │ │ Layer  │ │ │
│  └──────────────┘                 │  └─────────┘ └────┬───┘ │ │
│                                   │               ┌───┴───┐ │ │
│                                   │               │Spatial│ │ │
│                                   │               │Filter │ │ │
│                                   │               │Engine │ │ │
│                                   │               └───┬───┘ │ │
│                                   │  ┌────────────────┴───┐ │ │
│                                   │  │ SQLAlchemy 2       │ │ │
│                                   │  │ GeoAlchemy2        │ │ │
│                                   │  │ asyncpg            │ │ │
│                                   │  └────────┬───────────┘ │ │
│                                   └───────────┼─────────────┘ │
│                                        SQL    │               │
│                                   ┌───────────┴─────────────┐ │
│                                   │           db            │ │
│                                   │  PostgreSQL 16          │ │
│                                   │  PostGIS 3.4            │ │
│                                   │  port 5432              │ │
│                                   │                         │ │
│                                   │  property_listings      │ │
│                                   │  lifestyle_zones        │ │
│                                   │  GIST spatial indexes   │ │
│                                   └─────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

### Technology Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Frontend | Next.js 15 / React 19 | SSR, App Router, file-based routing |
| Styling | Tailwind CSS 3.4 | Utility-first CSS with custom dark theme |
| Map | Mapbox GL JS 3 | Interactive map with zone polygons and property pins |
| Backend | FastAPI 0.115 | Async REST API, auto-generated OpenAPI docs |
| ORM | SQLAlchemy 2 + GeoAlchemy2 | Async database access with PostGIS bindings |
| Database | PostgreSQL 16 + PostGIS 3.4 | GIST-indexed spatial queries |
| External APIs | Google Maps Places, OpenStreetMap Overpass | Reverse geocoding, boundary polygons |
| HTTP Client | httpx | Async external API calls |
| Migrations | Alembic | Async-aware schema versioning |
| Orchestration | Docker Compose | Single-command development environment |

---

## Database Schema

### `property_listings`

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `title` | VARCHAR(256) | Listing title |
| `description` | TEXT | Full description |
| `price` | FLOAT | Price in AED |
| `bedrooms` | INTEGER | Number of bedrooms |
| `bathrooms` | INTEGER | Number of bathrooms |
| `area_sqft` | FLOAT | Unit area in sq ft |
| `property_type` | VARCHAR(64) | apartment, studio, villa, townhouse, penthouse |
| `listing_status` | VARCHAR(32) | active, sold, pending |
| `furnished` | BOOLEAN | Whether the unit is furnished |
| `source` | VARCHAR(128) | Data source label (e.g., bayut_api) |
| `location` | Geometry(Point, 4326) | GIST-indexed coordinates |
| `created_at` | TIMESTAMPTZ | Server-side default |

### `lifestyle_zones`

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `name` | VARCHAR(256) UNIQUE | Zone name (e.g., "Barsha Heights") |
| `geometry` | Geometry(MultiPolygon, 4326) | GIST-indexed zone boundary |
| `density_score` | INTEGER (0–100) | Population density rating |
| `noise_score` | INTEGER (0–100) | Noise pollution rating |
| `walkability_score` | INTEGER (0–100) | Walkability rating |
| `green_space_pct` | FLOAT | Percentage of green areas |
| `metadata_json` | JSONB | Extra tags and attributes |
| `created_at` | TIMESTAMPTZ | Server-side default |

---

## Spatial Querying Logic

### Filter Endpoint (`POST /api/properties/filter`)

The core filtering pipeline:

1. **Partition zones** into "passing" (meet lifestyle thresholds) and "failing" (exceed thresholds)
2. **Exclude listings** that spatially intersect (`ST_Intersects`) any failing zone
3. **Left-join passing zones** so results include zone metadata
4. **Apply attribute filters** (price, bedrooms, furnished, property_type)
5. **Optional radius search** (`ST_DWithin`) for geographic proximity

```sql
-- Simplified representation of the generated query
WITH passing_zones AS (
    SELECT * FROM lifestyle_zones
    WHERE density_score <= :max_density AND noise_score <= :max_noise
),
failing_zones AS (
    SELECT geometry FROM lifestyle_zones
    WHERE id NOT IN (SELECT id FROM passing_zones)
)
SELECT pl.*, pz.name, pz.density_score, pz.noise_score
FROM property_listings pl
LEFT JOIN passing_zones pz ON ST_Intersects(pl.location, pz.geometry)
WHERE NOT EXISTS (
    SELECT 1 FROM failing_zones fz
    WHERE ST_Intersects(pl.location, fz.geometry)
)
AND pl.price BETWEEN :price_min AND :price_max
AND pl.bedrooms = :bedrooms
AND pl.furnished = :furnished
```

### Radius Search

Uses `ST_DWithin` with spheroid-accurate distance in meters:

```sql
WHERE ST_DWithin(location, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326), :radius_m, true)
```

---

## External API Integrations

### Google Maps Places API

- **Reverse Geocoding**: `reverse_geocode(lat, lng)` → formatted address string
- **Nearby Places**: `nearby_places(lat, lng, radius, place_type)` → list of POIs with ratings

Requires `GOOGLE_MAPS_API_KEY`. Gracefully returns `None`/`[]` when the key is not configured.

### OpenStreetMap Overpass API

- **Boundary Polygons**: `get_boundary_polygon(area_name)` → raw Overpass JSON for a named area
- **Amenity Search**: `get_amenities_in_area(area_name, amenity_type)` → list of amenity nodes

Uses the public Overpass endpoint by default. Configurable via `OSM_OVERPASS_URL`.

---

## Data Ingestion Pipeline

The simulated scraper (`app/ingestion/pipeline.py`) generates realistic property listings across five Dubai areas (JLT, Dubai Marina, Barsha Heights, Downtown Dubai, Business Bay) with:

- Coordinates constrained to each area's bounding box
- Prices scaled by bedroom count (studios ~45k, 1-bed ~75k, 2-bed ~120k, etc.)
- Random furnished status and property types

Run ad-hoc ingestion:

```python
from app.ingestion.pipeline import run_ingestion
await run_ingestion(db, count=50)
```

---

## Startup Ingestion

On backend startup, the service clears previous listings/zones and ingests fresh Dubai rental listings from Bayut14 (RapidAPI), then auto-generates lifestyle zones from verified OSM boundaries.

- Ingestion target count is configured in [backend/app/main.py](backend/app/main.py#L1)
- Maximum Bayut pages is configured via `INGESTION_MAX_PAGES` in [backend/app/config.py](backend/app/config.py#L1)

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `POSTGRES_USER` | `postgres` | PostgreSQL superuser name |
| `POSTGRES_PASSWORD` | `postgres` | PostgreSQL superuser password |
| `POSTGRES_DB` | `real_estate` | Database name |
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@db:5432/real_estate` | Async SQLAlchemy connection string |
| `BACKEND_CORS_ORIGINS` | `["http://localhost:3000"]` | JSON array of allowed CORS origins |
| `RAPIDAPI_KEY` | (empty) | RapidAPI key used for Bayut14 listing ingestion |
| `RAPIDAPI_HOST` | `bayut14.p.rapidapi.com` | Bayut14 RapidAPI host |
| `INGESTION_SOURCES` | `bayut14` | Comma-separated provider ids (currently supports: bayut14) |
| `INGESTION_PURPOSE` | `for-rent` | Bayut listing purpose (for-rent / for-sale) |
| `INGESTION_SORT_ORDERS` | `latest,price_asc,price_desc` | Comma-separated Bayut sort orders to broaden coverage |
| `INGESTION_MAX_PAGES` | `8` | Maximum Bayut pages to fetch per startup |
| `INGESTION_GOOGLE_REVERSE_GEOCODE_LIMIT` | `25` | Max Google reverse-geocode lookups per startup for listings with unknown area |
| `GOOGLE_MAPS_API_KEY` | (empty) | Google Maps API key (optional) |
| `OSM_OVERPASS_URL` | `https://overpass-api.de/api/interpreter` | Overpass API endpoint |
| `NEXT_PUBLIC_MAPBOX_TOKEN` | (empty) | Mapbox GL JS access token (get free at mapbox.com) |

Copy `.env.example` to `.env` and customize before running:

```bash
cp .env.example .env
```

---

## Quick Start

### Prerequisites

- Docker Engine 24+
- Docker Compose v2

### Launch

```bash
docker compose up --build
```

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| Backend (API) | http://localhost:8000 |
| API Docs (Swagger) | http://localhost:8000/docs |
| Database | `localhost:5432` |

### Refresh Data

Restart backend to re-run ingestion and zone generation:

```bash
docker compose restart backend
```

---

## API Reference

### `GET /health`

Returns `{"status": "ok"}`.

### `GET /api/v1/properties`

List all property listings. Query parameters: `limit` (1–200), `offset`.

### `GET /api/v1/properties/{id}`

Get a single listing. Returns 404 if not found.

### `GET /api/v1/zones`

List all lifestyle zones with GeoJSON geometries. Used by the frontend to render zone polygons on the map.

### `POST /api/v1/properties`

Create a property listing. Body:

```json
{
  "title": "Modern Downtown Loft",
  "price": 450000,
  "bedrooms": 2,
  "bathrooms": 1,
  "area_sqft": 1200,
  "property_type": "apartment",
  "furnished": false,
  "latitude": 25.1950,
  "longitude": 55.2740
}
```

### `POST /api/v1/zones`

Create a lifestyle zone. Body:

```json
{
  "name": "Dubai Marina",
  "wkt": "MULTIPOLYGON(((55.13 25.075, 55.15 25.075, 55.15 25.09, 55.13 25.09, 55.13 25.075)))",
  "density_score": 65,
  "noise_score": 60,
  "walkability_score": 80,
  "green_space_pct": 8.0
}
```

### `POST /api/properties/filter`

Hyper-filter endpoint. Body:

```json
{
  "bedrooms": 1,
  "furnished": false,
  "property_type": "apartment",
  "price_min": 95000,
  "price_max": 115000,
  "max_density": 70,
  "max_noise": 65
}
```

Response includes matched listings with zone metadata:

```json
[
  {
    "listing": { "id": 2, "title": "Modern 1-Bed JLT Cluster", "price": 105000, ... },
    "zone_name": "JLT",
    "zone_density": 55,
    "zone_noise": 45
  }
]
```

---

## Development Workflow

### Backend Hot Reload

The backend directory is bind-mounted. Uvicorn runs with `--reload`.

### Frontend Hot Reload

Next.js dev server provides Fast Refresh on every save.

### Database Access

```bash
docker compose exec db psql -U postgres -d real_estate
```

### Stopping

```bash
docker compose down        # stop containers
docker compose down -v     # stop and delete database volume
```

---

## Frontend UI

The frontend is a split-screen interface:

- **Left sidebar (380px)**: Filter panel (sliders, toggles, selectors) + scrollable property cards
- **Right area**: Mapbox GL JS map with zone polygons and property pins

### Zone Visualization

Zone polygons are color-coded by combined density/noise score:
- 🟢 **Green** — Quiet zones (avg ≤ 50)
- 🟡 **Yellow** — Moderate zones (avg 51–70)
- 🔴 **Red** — Busy zones (avg > 70)
- ⬜ **Gray** — Filtered-out zones (exceed tolerance thresholds)

When the user adjusts tolerance sliders, zones that fail the threshold are grayed out and their property pins are removed from the map.

---

## Project Structure

```
Real Estate Aggregator/
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── script.py.mako
│   └── app/
│       ├── __init__.py
│       ├── main.py
│       ├── config.py
│       ├── database.py
│       ├── models.py
│       ├── schemas.py
│       ├── crud.py
│       ├── routers/
│       │   ├── __init__.py
│       │   └── properties.py
│       ├── services/
│       │   ├── __init__.py
│       │   ├── google_maps.py
│       │   └── openstreetmap.py
│       └── ingestion/
│           ├── __init__.py
│           ├── pipeline.py
│           └── seed.py
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── next.config.js
    ├── tailwind.config.js
    ├── postcss.config.js
    └── src/
        ├── app/
        │   ├── layout.js
        │   ├── page.js
        │   └── globals.css
        └── components/
            ├── FilterPanel.js
            ├── PropertyList.js
            └── MapView.js
```
