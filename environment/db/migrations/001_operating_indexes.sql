-- Operating indexes for depot board queries over the dispatch tables.
-- Applied after schema.sql by the database entrypoint ordering, and safe
-- to reapply because every statement guards on existence.

CREATE INDEX IF NOT EXISTS shuttles_node_idx ON shuttles(node_id);
CREATE INDEX IF NOT EXISTS shuttles_soc_idx ON shuttles(soc_percent);
CREATE INDEX IF NOT EXISTS receipts_version_idx ON receipts(version);
CREATE INDEX IF NOT EXISTS receipts_charger_idx ON receipts(charger_node);
CREATE INDEX IF NOT EXISTS charger_sites_node_idx ON charger_sites(node_id);
CREATE INDEX IF NOT EXISTS zones_kind_idx ON zones(kind);

COMMENT ON TABLE receipts IS 'One row per issued trip receipt';
COMMENT ON TABLE dispatch_events IS 'Append only dispatch event log';
COMMENT ON TABLE charger_sites IS 'Depot charging sites in the lab city';
