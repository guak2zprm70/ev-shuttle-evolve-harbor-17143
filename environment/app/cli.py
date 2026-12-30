"""Command line entrypoints for depot operators and container checks.

Examples run fully offline against the seeded synthetic city:

    python3 -m app.cli summary
    python3 -m app.cli quote 12.5
    python3 -m app.cli health
"""

import argparse
import json

from .config import default_config
from .health import health_report
from .pricing import quote_fare
from .reporting import fleet_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shuttle", description="EV shuttle lab tools")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("summary", help="seeded city and fleet summary")
    quote = subparsers.add_parser("quote", help="fare quote for a route distance")
    quote.add_argument("route_km", type=float)
    quote.add_argument("--multiplier", type=float, default=1.0)
    subparsers.add_parser("health", help="readiness report for the seeded engine")
    dispatch = subparsers.add_parser("dispatch", help="one seeded dispatch")
    dispatch.add_argument("--version", type=int, default=1)
    dispatch.add_argument("--pickup", default="n00_00")
    dispatch.add_argument("--dropoff", default="n02_00")
    subparsers.add_parser("serve", help="run the HTTP dispatch service")
    return parser


def command_summary() -> dict:
    from .seed_city import build_city, city_profile

    graph, fleet, chargers, restricted, surge = build_city()
    return {
        "profile": city_profile(),
        "nodes": len(graph.nodes),
        "chargers": chargers,
        "restricted_vertices": len(restricted),
        "surge_vertices": len(surge),
        "fleet": fleet_report(fleet),
    }


def command_health() -> dict:
    from .cache_store import cache_health
    from .persistence import postgres_health
    from .seed_city import build_engine

    engine = build_engine()
    live = {"database": postgres_health(), "cache": cache_health()}
    return health_report(
        default_config(), engine.registry.counts(), len(engine.chargers), live=live
    )


def command_dispatch(version: int, pickup: str, dropoff: str) -> dict:
    from .seed_city import build_engine

    return build_engine().dispatch(version, pickup, dropoff)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "summary":
        payload = command_summary()
    elif args.command == "quote":
        payload = quote_fare(args.route_km, args.multiplier).as_dict()
    elif args.command == "health":
        payload = command_health()
    elif args.command == "serve":
        from .main import serve

        serve()
        return 0
    else:
        payload = command_dispatch(args.version, args.pickup, args.dropoff)
    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
