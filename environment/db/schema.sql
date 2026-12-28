-- Synthetic shuttle lab schema for the Postgres 16 sidecar.
-- The verifier engine is standard library Python; this schema records the
-- durable shape a production deployment would persist per dispatch.
CREATE TABLE IF NOT EXISTS nodes (
    node_id TEXT PRIMARY KEY,
    x_km DOUBLE PRECISION NOT NULL,
    y_km DOUBLE PRECISION NOT NULL
);
CREATE TABLE IF NOT EXISTS shuttles (
    shuttle_id TEXT PRIMARY KEY,
    node_id TEXT NOT NULL REFERENCES nodes(node_id),
    soc_percent DOUBLE PRECISION NOT NULL CHECK (soc_percent >= 0 AND soc_percent <= 100),
    ada BOOLEAN NOT NULL DEFAULT FALSE,
    capacity INTEGER NOT NULL DEFAULT 8,
    available BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS receipts (
    receipt_id TEXT PRIMARY KEY,
    version INTEGER NOT NULL CHECK (version IN (1, 2, 3)),
    shuttle_id TEXT NOT NULL REFERENCES shuttles(shuttle_id),
    pickup TEXT NOT NULL,
    dropoff TEXT NOT NULL,
    route_km DOUBLE PRECISION NOT NULL,
    fare_usd NUMERIC(10, 2) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS receipts_shuttle_idx ON receipts(shuttle_id);
