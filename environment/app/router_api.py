"""Versioned EV shuttle dispatch engine.

One process serves three client generations. The shared core validates
the request, prices the trip, books the nearest eligible shuttle under
a lock and issues a replayable receipt. Zone, charge and accessibility
data travel with every dispatch so depot boards and client receipts
describe the same trip.

create_app exposes the same engine over a real ThreadingHTTPServer.
The entrypoint injects the dispatch callback, so HTTP behaviour
follows the engine implementation the process was built with.
"""

import threading

from .audit_trail import EventLog
from .chargers import ChargerRegistry
from .config import ServiceConfig, default_config
from .errors import DispatchError, error_payload
from .fleet_matcher import Shuttle, detour_allowed, detour_ratio, evaluate_soc
from .fleet_registry import FleetRegistry
from .geofence import Polygon, nodes_inside, route_enters, surge_multiplier
from .graph import CityGraph
from .health import health_report
from .metrics import MetricsCollector
from .pricing import BASE_FARE_USD, FARE_PER_KM_USD, fare_usd
from .receipts import ReceiptStore
from .reporting import dispatch_report, fleet_report
from .scheduling import BookingWindow, Schedule
from .routing import plan_route
from .serialization import parse_dispatch_payload
from .validation import validate_dispatch
from .zones import ZoneSet

__all__ = [
    "BASE_FARE_USD",
    "FARE_PER_KM_USD",
    "DispatchEngine",
    "DispatchError",
    "create_app",
    "fare_usd",
]


class DispatchEngine:
    def __init__(
        self,
        graph: CityGraph,
        shuttles: list[Shuttle],
        chargers: list[str] | None = None,
        restricted_polygon: Polygon | None = None,
        surge_polygon: Polygon | None = None,
        config: ServiceConfig | None = None,
    ):
        self.graph = graph
        self.registry = FleetRegistry(shuttles)
        self.shuttles = self.registry.by_id
        self.chargers = list(chargers or [])
        self.charger_registry = ChargerRegistry.from_nodes(self.chargers)
        self.restricted_polygon = restricted_polygon
        self.surge_polygon = surge_polygon
        self.zones = ZoneSet(restricted_polygon, surge_polygon)
        self.config = config or default_config()
        self._lock = threading.Lock()
        self.receipt_store = ReceiptStore()
        self.receipts = self.receipt_store.records
        self.metrics = MetricsCollector()
        self.events = EventLog()
        self.schedule = Schedule()
        self._booking_trips: dict[str, str] = {}

    def _route(self, version: int, start: str, goal: str):
        plain = plan_route(self.graph, start, goal)
        if plain is None:
            return None, False
        return (plain.path, plain.km, plain.minutes), False

    def dispatch(
        self,
        version: int,
        pickup: str,
        dropoff: str,
        passengers: int = 1,
        wheelchair: bool = False,
        pooled_route_km: float | None = None,
    ) -> dict:
        with self._lock:
            try:
                request = validate_dispatch(
                    version,
                    pickup,
                    dropoff,
                    passengers,
                    wheelchair,
                    pooled_route_km,
                    self.graph.nodes,
                    self.config.max_passengers,
                )
                return self._dispatch_locked(request)
            except DispatchError as error:
                self.metrics.record_rejection(error.code)
                self.events.append(
                    "dispatch_rejected",
                    {"version": version, "code": error.code, "pickup": pickup},
                )
                raise

    def dispatch_payload(self, version: int, payload: dict) -> dict:
        parsed = parse_dispatch_payload(payload)
        return self.dispatch(version, **parsed)

    def _dispatch_locked(self, request) -> dict:
        version = request.version
        pickup = request.pickup
        dropoff = request.dropoff
        passengers = request.passengers
        wheelchair = request.wheelchair
        pooled_route_km = request.pooled_route_km
        trip, detoured = self._route(version, pickup, dropoff)
        if trip is None:
            raise DispatchError(422, "no_route")
        path, route_km, minutes = trip
        ratio = None
        if pooled_route_km is not None:
            ratio = detour_ratio(pooled_route_km, route_km)

        candidates = self.registry.available(passengers)
        if not candidates:
            raise DispatchError(409, "no_shuttle_available")
        if wheelchair:
            accessible = [shuttle for shuttle in candidates if shuttle.ada]
            if accessible:
                candidates = accessible

        evaluated = []
        soc_rejected = 0
        for shuttle in candidates:
            approach = plan_route(self.graph, shuttle.node_id, pickup)
            if approach is None:
                continue
            approach_km = approach.km
            charger_node, charger_km, final_soc = evaluate_soc(
                self.graph, shuttle, approach_km + route_km, dropoff, self.chargers
            )
            evaluated.append(
                (approach_km, shuttle.shuttle_id, shuttle, charger_node, charger_km, final_soc)
            )
        if not evaluated:
            if version >= 2 and soc_rejected:
                raise DispatchError(422, "soc_reserve_unserviceable")
            raise DispatchError(409, "no_shuttle_available")
        evaluated.sort(key=lambda item: (item[0], item[1]))
        approach_km, _, shuttle, charger_node, charger_km, final_soc = evaluated[0]

        multiplier = 1.0
        fare = fare_usd(route_km, multiplier)
        self.registry.book(shuttle)
        receipt_core = {
            "version": version,
            "pickup": pickup,
            "dropoff": dropoff,
            "passengers": passengers,
            "wheelchair": bool(wheelchair),
            "shuttle_id": shuttle.shuttle_id,
            "route_km": route_km,
            "fare_usd": fare,
        }
        result = {
            "status": 200,
            "version": version,
            "shuttle_id": shuttle.shuttle_id,
            "ada": shuttle.ada,
            "path": path,
            "route_km": route_km,
            "approach_km": approach_km,
            "minutes": minutes,
            "fare_usd": fare,
            "surge_multiplier": multiplier,
            "geofence_detour": detoured,
            "charger_node": charger_node,
            "charger_km": charger_km,
            "final_soc_percent": final_soc,
            "detour_ratio": ratio,
            "pickup": pickup,
            "dropoff": dropoff,
            "passengers": passengers,
            "wheelchair": bool(wheelchair),
            "pickup_zones": self.zones.names_at(self.graph, pickup),
            "receipt_id": "",
        }
        result["receipt_id"] = self.receipt_store.issue(receipt_core, result)
        window_end = max(1, int(minutes) + 1)
        self.schedule.book(
            BookingWindow(shuttle.shuttle_id, result["receipt_id"], 0, window_end)
        )
        self._booking_trips[shuttle.shuttle_id] = result["receipt_id"]
        self.metrics.record_dispatch(result)
        self.events.append(
            "dispatch_booked",
            {
                "version": version,
                "shuttle_id": shuttle.shuttle_id,
                "receipt_id": result["receipt_id"],
                "route_km": route_km,
            },
        )
        return result

    def replay_receipt(self, receipt_id: str) -> dict:
        return self.receipt_store.replay(receipt_id)

    def release(self, shuttle_id: str, node_id: str | None = None) -> None:
        with self._lock:
            self.registry.release(shuttle_id, node_id)
            trip_id = self._booking_trips.pop(shuttle_id, None)
            if trip_id is not None:
                self.schedule.cancel(trip_id)
            self.events.append("shuttle_released", {"shuttle_id": shuttle_id, "node_id": node_id})

    def fleet_snapshot(self) -> list[dict]:
        return self.registry.snapshot()

    def health(self) -> dict:
        return health_report(self.config, self.registry.counts(), len(self.chargers))

    def operations_summary(self) -> dict:
        return {
            "config": self.config.summary(),
            "fleet": fleet_report(self.registry.all()),
            "metrics": self.metrics.snapshot(),
            "receipts": self.receipt_store.count(),
            "events": self.events.count_by_type(),
            "zones": self.zones.summaries(self.graph),
            "chargers": self.charger_registry.summaries(),
            "graph": self.graph.summary(),
        }

    def trip_report(self) -> dict:
        return dispatch_report(list(self.receipt_store.records.values()))


def create_app(engine: DispatchEngine, host: str = "127.0.0.1", port: int = 0,
               dispatch_callback=None, health_callback=None):
    """Build the HTTP server around injected engine callbacks.

    The dispatch callback is resolved at call time through the engine
    object, so a patched router changes HTTP behaviour with no change
    in the HTTP layer itself.
    """
    from .http_service import make_server

    def delayed_dispatch(version: int, payload: dict) -> dict:
        if dispatch_callback is not None:
            return dispatch_callback(version, payload)
        return engine.dispatch_payload(version, payload)

    def delayed_health() -> dict:
        if health_callback is not None:
            return health_callback()
        return engine.health()

    return make_server(
        host,
        port,
        delayed_dispatch,
        delayed_health,
        fleet_callback=lambda: engine.fleet_snapshot(),
        release_callback=lambda shuttle_id, node_id: engine.release(shuttle_id, node_id),
        replay_callback=lambda receipt_id: engine.replay_receipt(receipt_id),
    )
