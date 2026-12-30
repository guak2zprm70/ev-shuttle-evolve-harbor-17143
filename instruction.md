# EV shuttle multi round evolution lab

You maintain a synthetic urban EV shuttle dispatch engine. The starter in
environment/app serves the original V1 behaviour. Three coupled
rounds of product change must land without breaking older clients. Work
only inside environment/app. The tests, solution and audit folders are
not mounted in the solve container.

## Clean room runbook

Build once with pinned images and packages, then run the service
against its PostgreSQL 16.4 and Redis 7.2 sidecars on the internal
network. The application image carries requirements.lock, the starter
under environment/app, the single init script under
environment/db/init, the fixtures and this brief. Direct dependencies
are pg8000 1.31.2 for PostgreSQL access through pg8000.dbapi and
redis 5.2.1 for cache access through redis.Redis, installed in the
image with pip install --no-cache-dir -r requirements.lock. The HTTP
surface is a real ThreadingHTTPServer listening on port 8080 inside
the internal network.

    docker compose build
    docker compose up -d db cache api
    docker compose run --rm verify
    docker compose down -v

The verify service waits for db, cache and api to report healthy,
then runs the full suite with PGHOST=db, REDIS_HOST=cache,
API_BASE_URL=http://api:8080 and REQUIRE_LIVE_INFRA=1, so the live
integration checks exercise the real database, the real cache and
the real HTTP endpoints. The solve service mounts only the starter
under environment. The api health endpoint answers at /health and
probes PostgreSQL with SELECT 1 plus Redis with PING whenever those
hosts are configured. Dispatch endpoints live at
/api/v1/dispatch, /api/v2/dispatch and /api/v3/dispatch, and each
booked dispatch is persisted to PostgreSQL and cached in Redis.

Local sandbox equivalent without Docker:

    python3 -m app.cli summary
    bash tests/test.sh

Without PGHOST and REDIS_HOST the persistence and cache layers use
their local offline modes, which exist for unit runs in a sandbox.


## Round history and parity matrix

Round 1, geofence and surge, milestone M2. V2 dispatch detours around a
restricted polygon when the shortest route enters it, and applies a 1.5
surge multiplier when the pickup node sits inside the surge polygon.
Boundary points count as inside. V1 keeps the original route and fare.

Round 2, battery reserve, milestone M3. V2 and V3 only assign a shuttle
whose state of charge stays at or above 15.0 percent after the approach
leg, the trip leg and, when inserted, the depot charger leg. Charge use
is 0.8 percent per kilometre. A charger leg to the nearest depot charger
is inserted when post trip charge would fall below 30.0 percent. Exact
15.0 percent is serviceable. When every candidate fails the reserve the
answer is status 422 with code soc_reserve_unserviceable. V1 has no gate.

Round 3, accessibility and pooling, milestone M4. V3 wheelchair requests
only receive ADA vans, status 409 code ada_unavailable when none is free.
Pooled route distance divided by direct route distance must stay at or
below 1.35, exact 1.35 allowed, otherwise status 422 code
detour_cap_exceeded. Receipt replay must report zero fare drift.

## Shared invariants

Nearest available shuttle by approach kilometres wins, ties break by
shuttle id. Capacity filters candidates. A booked shuttle is never
double booked under parallel dispatch and returns through release.
Fare is 2.50 USD plus 1.10 USD per route kilometre, times the surge
multiplier on V2 and V3, rounded to cents. Unknown version is 422,
unknown node is 404, invalid passenger count is 422, no shuttle is 409.

## Data

The seeded city has 600 nodes on a 25 by 24 grid, 45 shuttles and 5 depot
chargers, generated deterministically with seed 417143. All data is
synthetic. There is no live map, GPS feed or passenger record anywhere
in this task.
