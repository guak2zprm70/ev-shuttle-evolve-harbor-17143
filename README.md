# EV shuttle evolve harbor 17143

Offline Harbor task, version v3.0.0: evolve an EV micro transit
dispatch engine across three coupled rounds while V1, V2 and V3
clients stay compatible. The starter is a multi module service
covering routing, zones, fleet and charge state, pricing, receipts,
scheduling, persistence, caching, HTTP serving, reporting, metrics
and depot operations tooling. Every business module is imported and
exercised by the entrypoint in environment/app/main.py.

Single command container path with pinned images and packages:

    docker compose build
    docker compose up -d db cache api
    docker compose run --rm verify
    docker compose down -v

The application image packages requirements.lock, the starter under
environment/app, the single database init script under
environment/db/init, the fixtures and the task brief, and installs
pg8000 1.31.2 plus redis 5.2.1 with
pip install --no-cache-dir -r requirements.lock. PostgreSQL 16.4
loads environment/db/init/001_schema.sql, Redis 7.2 serves as the
cache sidecar, and the api service serves HTTP on port 8080 inside
the internal bridge network. The solve service mounts only the
starter under environment. The verify service waits for healthy db,
cache and api services, then runs the full suite including live
integration checks against the real database, cache and HTTP
endpoints with REQUIRE_LIVE_INFRA=1.

Local sandbox path with no Docker:

    bash audit/verify_all.sh

That script proves the starter fails with a real gradient, the
reference patch passes, the alternative implementation passes, five
negative controls are rejected, mutation testing kills its mutants,
milestone checkpoint scripts replay in a solved copy, the compliance
scan is clean and sha256sum -c audit/SHA256SUMS verifies the tree.
Live sidecar behaviour is verified through docker compose verify on
a host with Docker, since the sandbox used for offline stages has no
Docker daemon.

Layout: instruction.md is the solver brief, environment/app is the
starter, environment/db/init holds the single PostgreSQL init
script, environment/fixtures holds the seeded city profile,
solution holds solve.sh plus two independent patches, tests holds
the behavior, module, operations, anti cheat and live integration
suites with an executable test.sh entrypoint, milestones and
checkpoints record M1 to M4, and audit holds every verification
script and its recorded output.
