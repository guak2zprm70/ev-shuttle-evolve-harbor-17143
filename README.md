# EV shuttle evolve harbor 17143

Offline Harbor task: evolve an EV micro transit dispatch engine across
three coupled rounds while V1, V2 and V3 clients stay compatible.

Single command container path:

    docker compose build
    docker compose run --rm verifier
    docker compose down -v

The verifier container runs with no network. The app service mounts only
environment, so tests, solution and audit material stay outside the
solve surface. The Postgres 16 sidecar loads environment/db/schema.sql
on the internal lab network.

Local sandbox path with no Docker and no installed packages:

    bash audit/verify_all.sh

That script proves the starter fails, the reference patch passes, the
alternative implementation passes, five negative controls are rejected,
mutation testing kills its mutants, milestone probes replay, the SPDX
scan is clean and sha256sum -c audit/SHA256SUMS verifies the tree.

Layout: instruction.md is the solver brief, environment/app is the
starter, solution holds solve.sh plus two independent patches, tests
holds the behavior and anti cheat suites, milestones and checkpoints
record M1 to M4, audit holds every verification script and its output.
