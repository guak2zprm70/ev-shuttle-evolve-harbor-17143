-- Shuttle dispatch schema for the PostgreSQL 16.4 sidecar.
-- The api service persists every booked dispatch into these tables
-- through pg8000.dbapi. This file is the single init script mounted
-- into the database entrypoint directory. All seeded rows are
-- synthetic operating data for the lab city.

CREATE TABLE IF NOT EXISTS nodes (
    node_id TEXT PRIMARY KEY,
    x_km DOUBLE PRECISION NOT NULL,
    y_km DOUBLE PRECISION NOT NULL,
    district TEXT NOT NULL DEFAULT 'central'
);

CREATE TABLE IF NOT EXISTS road_edges (
    left_node TEXT NOT NULL REFERENCES nodes(node_id),
    right_node TEXT NOT NULL REFERENCES nodes(node_id),
    km DOUBLE PRECISION NOT NULL CHECK (km > 0),
    minutes DOUBLE PRECISION NOT NULL CHECK (minutes > 0),
    PRIMARY KEY (left_node, right_node)
);

CREATE TABLE IF NOT EXISTS zones (
    zone_name TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('restricted', 'surge', 'operating')),
    polygon JSONB NOT NULL,
    area_km2 DOUBLE PRECISION NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS charger_sites (
    site_id TEXT PRIMARY KEY,
    node_id TEXT NOT NULL REFERENCES nodes(node_id),
    plugs INTEGER NOT NULL DEFAULT 4 CHECK (plugs > 0),
    power_kw DOUBLE PRECISION NOT NULL DEFAULT 50.0 CHECK (power_kw > 0),
    in_service BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS shuttles (
    shuttle_id TEXT PRIMARY KEY,
    node_id TEXT NOT NULL REFERENCES nodes(node_id),
    soc_percent DOUBLE PRECISION NOT NULL CHECK (soc_percent >= 0 AND soc_percent <= 100),
    ada BOOLEAN NOT NULL DEFAULT FALSE,
    capacity INTEGER NOT NULL DEFAULT 8 CHECK (capacity > 0),
    available BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS receipts (
    receipt_id TEXT PRIMARY KEY,
    version INTEGER NOT NULL CHECK (version IN (1, 2, 3)),
    shuttle_id TEXT NOT NULL REFERENCES shuttles(shuttle_id),
    pickup TEXT NOT NULL REFERENCES nodes(node_id),
    dropoff TEXT NOT NULL REFERENCES nodes(node_id),
    passengers INTEGER NOT NULL DEFAULT 1 CHECK (passengers >= 1),
    wheelchair BOOLEAN NOT NULL DEFAULT FALSE,
    route_km DOUBLE PRECISION NOT NULL CHECK (route_km >= 0),
    approach_km DOUBLE PRECISION NOT NULL DEFAULT 0,
    fare_usd NUMERIC(10, 2) NOT NULL,
    surge_multiplier NUMERIC(6, 3) NOT NULL DEFAULT 1.0,
    charger_node TEXT REFERENCES nodes(node_id),
    charger_km DOUBLE PRECISION NOT NULL DEFAULT 0,
    final_soc_percent DOUBLE PRECISION,
    detour_ratio DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS dispatch_events (
    event_id BIGSERIAL PRIMARY KEY,
    event_type TEXT NOT NULL,
    shuttle_id TEXT REFERENCES shuttles(shuttle_id),
    receipt_id TEXT REFERENCES receipts(receipt_id),
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    entry_hash TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS booking_windows (
    window_id BIGSERIAL PRIMARY KEY,
    shuttle_id TEXT NOT NULL REFERENCES shuttles(shuttle_id),
    trip_id TEXT NOT NULL,
    start_minute INTEGER NOT NULL,
    end_minute INTEGER NOT NULL CHECK (end_minute > start_minute),
    UNIQUE (shuttle_id, trip_id)
);

CREATE INDEX IF NOT EXISTS receipts_shuttle_idx ON receipts(shuttle_id);
CREATE INDEX IF NOT EXISTS receipts_created_idx ON receipts(created_at);
CREATE INDEX IF NOT EXISTS shuttles_available_idx ON shuttles(available, ada);
CREATE INDEX IF NOT EXISTS dispatch_events_type_idx ON dispatch_events(event_type);
CREATE INDEX IF NOT EXISTS booking_windows_shuttle_idx
    ON booking_windows(shuttle_id, start_minute);

INSERT INTO nodes (node_id, x_km, y_km, district) VALUES
    ('n00_00', 0.0, 0.0, 'south-west'),
    ('n24_00', 19.2, 0.0, 'south-east'),
    ('n00_23', 0.0, 18.4, 'north-west'),
    ('n24_23', 19.2, 18.4, 'north-east'),
    ('n12_12', 9.6, 9.6, 'north-central')
ON CONFLICT (node_id) DO NOTHING;

INSERT INTO charger_sites (site_id, node_id, plugs, power_kw) VALUES
    ('depot-0', 'n00_00', 6, 50.0),
    ('depot-1', 'n24_00', 6, 50.0),
    ('depot-2', 'n00_23', 6, 50.0),
    ('depot-3', 'n24_23', 6, 50.0),
    ('depot-4', 'n12_12', 10, 120.0)
ON CONFLICT (site_id) DO NOTHING;

INSERT INTO zones (zone_name, kind, polygon, area_km2) VALUES
    ('restricted', 'restricted',
     '[[7.6,7.6],[10.0,7.6],[10.0,10.0],[7.6,10.0]]'::jsonb, 5.76),
    ('surge', 'surge',
     '[[0.0,0.0],[3.2,0.0],[3.2,3.2],[0.0,3.2]]'::jsonb, 10.24)
ON CONFLICT (zone_name) DO NOTHING;

CREATE OR REPLACE VIEW fleet_board AS
SELECT shuttle_id, node_id, soc_percent, ada, capacity, available
FROM shuttles
ORDER BY shuttle_id;

CREATE OR REPLACE VIEW daily_receipt_totals AS
SELECT date_trunc('day', created_at) AS day,
       version,
       count(*) AS trips,
       sum(fare_usd) AS fare_total_usd,
       sum(route_km) AS route_km_total
FROM receipts
GROUP BY day, version;

INSERT INTO shuttles (shuttle_id, node_id, soc_percent, ada, capacity, available)
VALUES ('ev-seed', 'n12_12', 88.0, TRUE, 6, TRUE)
ON CONFLICT (shuttle_id) DO NOTHING;

-- Operating indexes for depot board queries over the dispatch tables.
-- Every statement guards on existence, so the init script is safe to
-- reapply against a database that already carries the schema.

CREATE INDEX IF NOT EXISTS shuttles_node_idx ON shuttles(node_id);
CREATE INDEX IF NOT EXISTS shuttles_soc_idx ON shuttles(soc_percent);
CREATE INDEX IF NOT EXISTS receipts_version_idx ON receipts(version);
CREATE INDEX IF NOT EXISTS receipts_charger_idx ON receipts(charger_node);
CREATE INDEX IF NOT EXISTS charger_sites_node_idx ON charger_sites(node_id);
CREATE INDEX IF NOT EXISTS zones_kind_idx ON zones(kind);

COMMENT ON TABLE receipts IS 'One row per issued trip receipt';
COMMENT ON TABLE dispatch_events IS 'Append only dispatch event log';
COMMENT ON TABLE charger_sites IS 'Depot charging sites in the lab city';
