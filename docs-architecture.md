# Architecture and operations runbook

## Service shape

Two containers plus one verifier profile. The app container runs the
FastAPI surface from environment/app/main.py under uvicorn, mounting only
environment read only. The db container is Postgres 16 with the schema
in environment/db/schema.sql on an internal network. The verifier
container runs audit/verify_all.sh with network_mode none and is the
only service that sees tests, solution and audit material.

## Module boundaries

graph.py owns nodes, edges and shortest path search. geofence.py owns
polygon containment, restricted node selection and surge pricing.
fleet_matcher.py owns charge maths, charger selection and the pooled
detour cap. router_api.py owns version gating, candidate evaluation,
booking under a lock, fare maths and receipt replay. seed_city.py owns
the deterministic synthetic city. Each product round lands in exactly
one owning module plus the version gate in router_api.py, which is why
the milestone checkpoints replay cleanly round by round.

## Failure modes

Unknown node returns 404. Unknown version and invalid passenger counts
return 422. No free shuttle and no accessible van return 409. Charge
reserve and detour cap violations return 422 with stable error codes.
A route that cannot detour around the restricted polygon returns 422
no_route instead of silently crossing it.

## Operations

Build with docker compose build. Verify with docker compose run --rm
verifier. Tear down with docker compose down -v, which removes the
internal network and any database volume. Local verification without
Docker is bash audit/verify_all.sh and needs only Python 3.12 standard
library. Resource ceilings are 2 CPUs and 1536 MB for the verifier,
1 CPU and 768 MB for each long running service.
