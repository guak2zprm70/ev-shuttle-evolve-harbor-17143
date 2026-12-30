# EV shuttle multi round evolution lab

You maintain a synthetic urban EV shuttle dispatch engine. The starter in
environment/app serves the original V1 behaviour. Three coupled
rounds of product change must land without breaking older clients. Work
only inside environment/app. The tests, solution and audit folders are
not mounted in the solve container.

## Clean room runbook

Build once with pinned images and packages, then run the application
against its Postgres and Redis sidecars on the internal network. The
application image carries the starter, its fixtures and this brief.

    docker compose build
    docker compose run --rm app

Local sandbox equivalent, standard library only:

    python3 -m app.cli summary
    bash tests/test.sh

Teardown is one command and leaves no volumes behind:

    docker compose down -v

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
