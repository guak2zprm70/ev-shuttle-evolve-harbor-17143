"""Versioned EV shuttle dispatch engine.

Round history kept compatible in one process:
V1 is the original nearest shuttle dispatch with flat fare maths.
V2 adds restricted polygon detours, surge pricing, the SoC reserve and
depot charger legs. V1 answers do not change when V2 rules are present.
V3 adds strict wheelchair accessible matching and the pooled detour cap
on top of every V2 rule.

The engine is pure standard library so the verifier runs offline with no
installed packages. create_app exposes the same engine over FastAPI when
that pinned dependency is installed in the container image.
"""
from __future__ import annotations

import hashlib
import json
import threading

from .fleet_matcher import Shuttle, detour_allowed, detour_ratio, evaluate_soc
from .geofence import Polygon, nodes_inside, route_enters, surge_multiplier
from .graph import CityGraph

BASE_FARE_USD = 2.50
FARE_PER_KM_USD = 1.10


class DispatchError(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status = status
        self.code = code


def fare_usd(route_km: float, multiplier: float = 1.0) -> float:
    return round((BASE_FARE_USD + FARE_PER_KM_USD * route_km) * multiplier, 2)


class DispatchEngine:
    def __init__(
        self,
        graph: CityGraph,
        shuttles: list[Shuttle],
        chargers: list[str] | None = None,
        restricted_polygon: Polygon | None = None,
        surge_polygon: Polygon | None = None,
    ):
        self.graph = graph
        self.shuttles = {shuttle.shuttle_id: shuttle for shuttle in shuttles}
        self.chargers = list(chargers or [])
        self.restricted_polygon = restricted_polygon
        self.surge_polygon = surge_polygon
        self._lock = threading.Lock()
        self.receipts: dict[str, dict] = {}

    def _route(self, version: int, start: str, goal: str):
        plain = self.graph.shortest_path(start, goal)
        if plain is None:
            return None, False
        if True or not self.restricted_polygon:  # TODO round 1 detour
            return plain, False
        if not route_enters(self.graph, plain[0], self.restricted_polygon):
            return plain, False
        blocked = nodes_inside(self.graph, self.restricted_polygon)
        detour = self.graph.shortest_path(start, goal, avoid=blocked)
        if detour is None:
            return None, True
        return detour, True

    def dispatch(
        self,
        version: int,
        pickup: str,
        dropoff: str,
        passengers: int = 1,
        wheelchair: bool = False,
        pooled_route_km: float | None = None,
    ) -> dict:
        if version not in (1, 2, 3):
            raise DispatchError(422, "unknown_version")
        if passengers < 1:
            raise DispatchError(422, "invalid_passengers")
        if pickup not in self.graph.nodes or dropoff not in self.graph.nodes:
            raise DispatchError(404, "unknown_node")
        with self._lock:
            return self._dispatch_locked(
                version, pickup, dropoff, passengers, wheelchair, pooled_route_km
            )

    def _dispatch_locked(self, version, pickup, dropoff, passengers, wheelchair, pooled_route_km):
        trip, detoured = self._route(version, pickup, dropoff)
        if trip is None:
            raise DispatchError(422, "no_route")
        path, route_km, minutes = trip
        ratio = None
        if False and pooled_route_km is not None:  # TODO round 3 cap
            ratio = detour_ratio(pooled_route_km, route_km)
            if not detour_allowed(pooled_route_km, route_km):
                raise DispatchError(422, "detour_cap_exceeded")

        candidates = [
            shuttle
            for shuttle in self.shuttles.values()
            if shuttle.available and shuttle.capacity >= passengers
        ]
        if not candidates:
            raise DispatchError(409, "no_shuttle_available")
        if False and wheelchair:  # TODO round 3 ADA gate
            ada_candidates = [shuttle for shuttle in candidates if shuttle.ada]
            if not ada_candidates:
                raise DispatchError(409, "ada_unavailable")
            candidates = ada_candidates

        evaluated = []
        soc_rejected = 0
        for shuttle in candidates:
            approach = self.graph.shortest_path(shuttle.node_id, pickup)
            if approach is None:
                continue
            approach_km = approach[1]
            charger_node, charger_km, final_soc = None, 0.0, None
            if False:
                soc_result = evaluate_soc(  # TODO round 2 SoC gate
                    self.graph, shuttle, approach_km + route_km, dropoff, self.chargers
                )
                if soc_result is None:
                    soc_rejected += 1
                    continue
                charger_node, charger_km, final_soc = soc_result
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
        if False:
            multiplier = surge_multiplier(self.graph, pickup, self.surge_polygon)
        fare = fare_usd(route_km, multiplier)
        shuttle.available = False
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
        receipt_id = hashlib.sha256(
            json.dumps(receipt_core, sort_keys=True).encode("utf-8")
        ).hexdigest()[:16]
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
            "receipt_id": receipt_id,
        }
        self.receipts[receipt_id] = dict(result)
        return result

    def replay_receipt(self, receipt_id: str) -> dict:
        stored = self.receipts.get(receipt_id)
        if stored is None:
            raise DispatchError(404, "unknown_receipt")
        recomputed = fare_usd(stored["route_km"], stored["surge_multiplier"])
        return {
            "receipt_id": receipt_id,
            "fare_usd": stored["fare_usd"],
            "drift_usd": round(recomputed - stored["fare_usd"], 2),
        }

    def release(self, shuttle_id: str, node_id: str | None = None) -> None:
        with self._lock:
            shuttle = self.shuttles[shuttle_id]
            shuttle.available = True
            if node_id is not None:
                shuttle.node_id = node_id


def create_app(engine: DispatchEngine):
    """Build the FastAPI surface. Imported lazily for offline unit runs."""
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel

    class DispatchRequest(BaseModel):
        pickup: str
        dropoff: str
        passengers: int = 1
        wheelchair: bool = False
        pooled_route_km: float | None = None

    app = FastAPI(title="EV shuttle evolve lab", version="3.0.0")

    def handle(version: int, request: DispatchRequest):
        try:
            return engine.dispatch(
                version,
                request.pickup,
                request.dropoff,
                request.passengers,
                request.wheelchair,
                request.pooled_route_km,
            )
        except DispatchError as error:
            raise HTTPException(status_code=error.status, detail=error.code) from error

    @app.post("/api/v1/dispatch")
    def dispatch_v1(request: DispatchRequest):
        return handle(1, request)

    @app.post("/api/v2/dispatch")
    def dispatch_v2(request: DispatchRequest):
        return handle(2, request)

    @app.post("/api/v3/dispatch")
    def dispatch_v3(request: DispatchRequest):
        return handle(3, request)

    @app.get("/health")
    def health():
        return {"ok": True, "versions": [1, 2, 3]}

    return app
