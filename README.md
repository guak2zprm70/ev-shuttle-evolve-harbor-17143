# EV shuttle evolve harbor 17143

Offline Harbor task: evolve an EV micro transit dispatch engine across
three coupled rounds while V1, V2 and V3 clients stay compatible. The
starter is a multi module service covering routing, zones, fleet and
charge state, pricing, receipts, scheduling, persistence, reporting,
metrics and depot operations tooling.

Single command container path with pinned images:

    docker compose build
    docker compose run --rm app
    docker compose down -v

The application image packages only the starter under environment, its
fixtures and the task brief. Postgres 16 loads environment/db/schema.sql
plus the operating indexes migration, Redis 7.2 serves as the cache
sidecar, and both sidecars report health on the internal lab network
before the application starts.

Local sandbox path with no Docker and no installed packages:

    bash audit/verify_all.sh

That script proves the starter fails with a real gradient, the
reference patch passes, the alternative implementation passes, five
negative controls are rejected, mutation testing kills its mutants,
milestone checkpoint scripts replay in a solved copy, the compliance
scan is clean and sha256sum -c audit/SHA256SUMS verifies the tree.

Layout: instruction.md is the solver brief, environment/app is the
starter, environment/db holds the Postgres schema and migration,
solution holds solve.sh plus two independent patches, tests holds the
behavior, module, operations and anti cheat suites with an executable
test.sh entrypoint, milestones and checkpoints record M1 to M4, and
audit holds every verification script and its recorded output.
