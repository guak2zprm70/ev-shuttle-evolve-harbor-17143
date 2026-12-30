# Architecture and operations runbook

## Service shape

Three containers share one internal network with no published ports.
The app container is built from the pinned Python 3.12 slim image and
packages only the starter, its fixtures and the task brief. The db
container is Postgres 16 Alpine with the schema and operating indexes
migration mounted into its init directory. The cache container is
Redis 7.2 Alpine with persistence switched off. Both sidecars expose
healthchecks, and the application waits for healthy sidecars before it
starts. Teardown removes the network and the database volume.

## Module boundaries

graph.py and routing.py own the road network and route plans.
geofence.py and zones.py own polygon containment and named operating
areas. fleet_matcher.py, fleet_registry.py, battery.py and chargers.py
own vehicles, booking state, charge maths and depot sites. pricing.py
and receipts.py own fares and replayable trip records. validation.py
and errors.py own request checks and the error catalogue. scheduling.py,
persistence.py, reporting.py, metrics.py, audit_trail.py,
serialization.py, health.py and cli.py cover depot operations around
the dispatch core. router_api.py composes those pieces into the
versioned dispatch surface, and seed_city.py builds the deterministic
synthetic city used by every offline run.

## Failure modes

Unknown node and unknown receipt return 404. Unknown version, invalid
passenger counts, charge reserve violations and detour cap violations
return 422 with stable error codes. No free shuttle and no accessible
van return 409. A route that cannot detour around the restricted
polygon returns 422 no_route instead of crossing it.

## Operations

Build with docker compose build. Run the seeded summary with docker
compose run --rm app. Tear down with docker compose down -v. Local
verification without Docker is bash audit/verify_all.sh and needs only
the Python 3.12 standard library. The test entrypoint is bash
tests/test.sh. Resource ceilings are 1 CPU and 768 MB for the
application and database services and half a CPU with 256 MB for the
cache sidecar.
