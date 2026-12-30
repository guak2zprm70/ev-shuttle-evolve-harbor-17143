# Architecture and operations runbook

## Service shape

Five services share one internal bridge network with no published
ports. The db service is PostgreSQL 16.4 Alpine with the single init
script from environment/db/init mounted into its entrypoint
directory and a pg_isready healthcheck. The cache service is Redis
7.2 Alpine with persistence switched off and a redis-cli ping
healthcheck. The api service is built from the pinned Python 3.12
slim image, installs requirements.lock with
pip install --no-cache-dir -r requirements.lock, and serves a real
ThreadingHTTPServer on port 8080. Its /health endpoint probes
PostgreSQL with SELECT 1 through pg8000.dbapi and Redis with PING
through redis.Redis whenever PGHOST and REDIS_HOST are configured.
The solve service mounts only the starter under environment. The
verify service waits for healthy db, cache and api services and runs
the full suite with REQUIRE_LIVE_INFRA=1, including live integration
checks that write and read back real database rows, real cache keys
with TTL, and real HTTP dispatch responses. Teardown with
docker compose down -v removes the network and the database volume.

## Module boundaries

graph.py and routing.py own the road network and route plans.
geofence.py and zones.py own polygon containment and named operating
areas. fleet_matcher.py, fleet_registry.py, battery.py and
chargers.py own vehicles, booking state, charge maths and depot
sites. pricing.py and receipts.py own fares and replayable trip
records. validation.py and errors.py own request checks and the
error catalogue. persistence.py owns PostgreSQL access through
pg8000.dbapi plus a SQLite mode for offline unit runs, cache_store.py
owns Redis access through redis.Redis plus a memory mode for offline
unit runs, and http_service.py owns the ThreadingHTTPServer surface
behind injected callbacks. scheduling.py, reporting.py, metrics.py,
audit_trail.py, serialization.py, health.py and cli.py cover depot
operations around the dispatch core. router_api.py composes those
pieces into the versioned dispatch surface, seed_city.py builds the
deterministic synthetic city, and main.py imports and exercises
every business module at startup before serving.

## Failure modes

Unknown node and unknown receipt return 404. Unknown version,
invalid passenger counts, charge reserve violations and detour cap
violations return 422 with stable error codes. No free shuttle and
no accessible van return 409. A route that cannot detour around the
restricted polygon returns 422 no_route instead of crossing it.
When live hosts are configured, a failed database or cache probe
makes /health answer 503 with the failing component named.

## Operations

Build with docker compose build. Start the stack with
docker compose up -d db cache api. Run the full live suite with
docker compose run --rm verify. Tear down with
docker compose down -v. Local verification without Docker is
bash audit/verify_all.sh and covers the offline stages. The test
entrypoint is bash tests/test.sh. Resource ceilings are 1 CPU and
768 MB for the api, db, solve and verify services and half a CPU
with 256 MB for the cache service.
