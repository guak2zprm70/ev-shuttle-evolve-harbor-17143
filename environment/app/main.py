"""Container entrypoint for the dispatch service.

One command builds the seeded city, wires every business module into
the runtime, and serves the dispatch engine over a real
ThreadingHTTPServer. When PGHOST and REDIS_HOST are present, each
booked dispatch is persisted to PostgreSQL through pg8000.dbapi and
cached in Redis through redis.Redis, each on a connection that is
closed in a finally block. The HTTP layer only ever calls the injected
callbacks defined here, so its behaviour follows the engine code in
this process.
"""

import os

from . import SERVICE_VERSION
from .audit_trail import EventLog
from .battery import soc_after
from .cache_store import RedisCache, cache_dispatch, cache_health
from .chargers import ChargerRegistry
from .cli import build_parser
from .config import ServiceConfig
from .errors import known_codes
from .fleet_matcher import Shuttle, detour_allowed
from .fleet_registry import FleetRegistry
from .geofence import point_in_polygon
from .graph import CityGraph
from .health import health_report, liveness
from .http_service import make_handler, make_server
from .metrics import MetricsCollector
from .persistence import ShuttleRepository, persist_dispatch, postgres_health
from .pricing import fare_usd
from .receipts import ReceiptStore
from .reporting import fleet_report
from .router_api import DispatchEngine, create_app
from .routing import plan_route
from .scheduling import BookingWindow, Schedule
from .seed_city import build_city, city_profile
from .serialization import parse_dispatch_payload
from .validation import validate_dispatch
from .zones import ZoneSet


def wiring_report(engine: DispatchEngine) -> dict:
    """Exercise every business module once and report the wiring.

    The probes are read only against the seeded city plus throwaway
    in-memory objects, so building the service proves each module is
    imported and callable in this process without booking a shuttle.
    """
    graph = engine.graph
    probe_graph = CityGraph()
    probe_graph.add_node("wiring-a", 0.0, 0.0)
    probe_graph.add_node("wiring-b", 1.0, 0.0)
    probe_graph.add_edge("wiring-a", "wiring-b", 1.0)
    probe_shuttle = Shuttle("wiring-ev", "wiring-a", 90.0)
    registry = FleetRegistry([probe_shuttle])
    events = EventLog()
    events.append("wiring_probe", {"service": SERVICE_VERSION})
    metrics = MetricsCollector()
    schedule = Schedule()
    schedule.book(BookingWindow("wiring-ev", "wiring-trip", 0, 5))
    cache = RedisCache(memory=True)
    try:
        cache.setex("wiring:probe", 60, SERVICE_VERSION)
        cache_value = cache.get("wiring:probe")
        cache.delete("wiring:probe")
    finally:
        cache.close()
    repository = ShuttleRepository()
    try:
        repository.upsert_shuttle(probe_shuttle)
        stored = repository.shuttle_row("wiring-ev")
    finally:
        repository.close()
    handler_class = make_handler(
        lambda version, payload: engine.dispatch_payload(version, payload),
        lambda: engine.health(),
    )
    parsed = parse_dispatch_payload({"pickup": "n00_00", "dropoff": "n02_00"})
    validated = validate_dispatch(
        1, parsed["pickup"], parsed["dropoff"], 1, False, None, graph.nodes, 12
    )
    zones = ZoneSet(engine.restricted_polygon, engine.surge_polygon)
    return {
        "service_version": SERVICE_VERSION,
        "config": engine.config.summary(),
        "city": city_profile(),
        "graph_nodes": graph.summary()["nodes"],
        "probe_route_km": plan_route(probe_graph, "wiring-a", "wiring-b").km,
        "registry_total": registry.counts()["total"],
        "fleet": fleet_report(engine.registry.all())["shuttles"],
        "chargers": ChargerRegistry.from_nodes(engine.chargers).total_plugs(),
        "zone_names": zones.names_at(graph, "n00_00"),
        "origin_in_surge": point_in_polygon((0.8, 0.8), engine.surge_polygon),
        "soc_after_10km": soc_after(90.0, 10.0),
        "detour_cap_ok": detour_allowed(1.35, 1.0),
        "fare_probe_usd": fare_usd(10.0, 1.0),
        "receipts_issued": ReceiptStore().count(),
        "metrics_success_rate": metrics.success_rate(),
        "events_logged": events.count_by_type().get("wiring_probe", 0),
        "schedule_free_after": schedule.is_free("wiring-ev", 5, 9),
        "cache_probe": cache_value,
        "stored_shuttle": None if stored is None else stored["shuttle_id"],
        "error_codes": len(known_codes()),
        "cli_commands": build_parser().prog,
        "liveness": liveness()["ok"],
        "validated_pickup": validated.pickup,
        "http_handler": handler_class.__name__,
        "http_server_factory": make_server.__name__,
        "health_ok": engine.health()["ok"],
    }


def build_engine_from_env(environ=None) -> DispatchEngine:
    values = dict(os.environ if environ is None else environ)
    config = ServiceConfig.from_mapping(values)
    graph, shuttles, chargers, restricted, surge = build_city()
    return DispatchEngine(graph, shuttles, chargers, restricted, surge, config=config)


def live_health(engine: DispatchEngine, environ=None) -> dict:
    live = {"database": postgres_health(environ), "cache": cache_health(environ)}
    return health_report(
        engine.config, engine.registry.counts(), len(engine.chargers), live=live
    )


def dispatch_with_live(engine: DispatchEngine, version: int, payload: dict,
                       environ=None) -> dict:
    result = engine.dispatch_payload(version, payload)
    shuttle = engine.shuttles.get(result["shuttle_id"])
    snapshot = shuttle.snapshot() if shuttle is not None else None
    persisted = persist_dispatch(result, snapshot, environ=environ)
    cached = cache_dispatch(result, environ=environ)
    result = dict(result)
    result["persisted"] = bool(persisted.get("persisted"))
    result["cached"] = bool(cached.get("cached"))
    return result


def build_service(host: str = "127.0.0.1", port: int = 0, environ=None):
    engine = build_engine_from_env(environ)
    wiring = wiring_report(engine)

    def dispatch_callback(version: int, payload: dict) -> dict:
        return dispatch_with_live(engine, version, payload, environ=environ)

    def health_callback() -> dict:
        report = live_health(engine, environ=environ)
        report["wiring_modules"] = len(wiring)
        return report

    server = create_app(
        engine,
        host=host,
        port=port,
        dispatch_callback=dispatch_callback,
        health_callback=health_callback,
    )
    return server, engine


engine = build_engine_from_env()
wiring = wiring_report(engine)


def health_payload() -> dict:
    return live_health(engine)


def serve(environ=None) -> None:
    values = dict(os.environ if environ is None else environ)
    host = values.get("API_HOST", "0.0.0.0")
    port = int(values.get("API_PORT", values.get("PORT", "8080")))
    server, _engine = build_service(host=host, port=port, environ=values)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    serve()
