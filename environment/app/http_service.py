"""Real TCP HTTP surface for the dispatch engine.

The server is the standard library ThreadingHTTPServer. Handlers never
reach into engine internals directly: the entrypoint injects dispatch,
health, fleet, release and replay callbacks, so the HTTP behaviour
always follows whatever dispatch implementation the process was built
with, including a patched router.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _json_bytes(payload) -> bytes:
    return json.dumps(payload, sort_keys=True).encode("utf-8")


def make_handler(dispatch_callback, health_callback, fleet_callback=None,
                 release_callback=None, replay_callback=None):
    class DispatchHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            return

        def _send(self, status: int, payload: dict) -> None:
            body = _json_bytes(payload)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _not_found(self) -> None:
            self._send(404, {"ok": False, "status": 404, "code": "not_found"})

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8")) if raw else {}

        def _dispatch(self, version: int) -> None:
            try:
                payload = self._read_json()
                result = dispatch_callback(version, payload)
            except Exception as error:
                status = int(getattr(error, "status", 500))
                code = getattr(error, "code", "internal_error")
                self._send(status, {"ok": False, "status": status, "code": code})
                return
            self._send(200, result)

        def do_GET(self):
            path = self.path.split('?',1)[0]
            if path == "/health":
                report = health_callback()
                self._send(200 if report.get("ok") else 503, report)
                return
            if path == "/fleet" and fleet_callback is not None:
                self._send(200, {"shuttles": fleet_callback()})
                return
            if path.startswith("/receipts/") and path.endswith("/replay"):
                receipt_id = path.split("/")[2]
                if replay_callback is None:
                    self._not_found()
                    return
                try:
                    self._send(200, replay_callback(receipt_id))
                except Exception as error:
                    status = int(getattr(error, "status", 500))
                    code = getattr(error, "code", "internal_error")
                    self._send(status, {"ok": False, "status": status, "code": code})
                return
            self._not_found()

        def do_POST(self):
            path = self.path.split('?',1)[0]
            for version in (1, 2, 3):
                if path == f"/api/v{version}/dispatch":
                    self._dispatch(version)
                    return
            if path.startswith("/shuttles/") and path.endswith("/release"):
                shuttle_id = path.split("/")[2]
                if release_callback is None:
                    self._not_found()
                    return
                try:
                    payload = self._read_json()
                    release_callback(shuttle_id, payload.get("node_id"))
                except Exception as error:
                    status = int(getattr(error, "status", 500))
                    code = getattr(error, "code", "internal_error")
                    self._send(status, {"ok": False, "status": status, "code": code})
                    return
                self._send(200, {"ok": True, "shuttle_id": shuttle_id})
                return
            self._not_found()

    return DispatchHandler


def make_server(host: str, port: int, dispatch_callback, health_callback,
                fleet_callback=None, release_callback=None,
                replay_callback=None) -> ThreadingHTTPServer:
    handler = make_handler(
        dispatch_callback,
        health_callback,
        fleet_callback=fleet_callback,
        release_callback=release_callback,
        replay_callback=replay_callback,
    )
    server = ThreadingHTTPServer((host, int(port)), handler)
    server.daemon_threads = True
    return server


def serve(host: str, port: int, dispatch_callback, health_callback,
          fleet_callback=None, release_callback=None, replay_callback=None) -> None:
    server = make_server(
        host,
        port,
        dispatch_callback,
        health_callback,
        fleet_callback=fleet_callback,
        release_callback=release_callback,
        replay_callback=replay_callback,
    )
    try:
        server.serve_forever()
    finally:
        server.server_close()


ROUTE_TABLE = (
    ("GET", "/health", "live readiness with database and cache probes"),
    ("GET", "/fleet", "current fleet snapshot for depot boards"),
    ("POST", "/api/v1/dispatch", "first generation dispatch contract"),
    ("POST", "/api/v2/dispatch", "geofence surge and charge reserve contract"),
    ("POST", "/api/v3/dispatch", "accessibility and pooled detour contract"),
    ("GET", "/receipts/{receipt_id}/replay", "receipt replay with fare drift"),
    ("POST", "/shuttles/{shuttle_id}/release", "return a booked shuttle to service"),
)


def route_inventory() -> list[dict]:
    return [
        {"method": method, "path": path, "purpose": purpose}
        for method, path, purpose in ROUTE_TABLE
    ]


def dispatch_version_for_path(path: str):
    cleaned = path.split("?", 1)[0].rstrip("/")
    for version in (1, 2, 3):
        if cleaned == f"/api/v{version}/dispatch":
            return version
    return None


FIELD_CATALOG = (
    ("health_database", "PostgreSQL SELECT 1 probe result"),
    ("health_cache", "Redis PING probe result"),
    ("health_fleet", "seeded fleet size and availability"),
    ("dispatch_pickup", "pickup node identifier from the city grid"),
    ("dispatch_dropoff", "dropoff node identifier from the city grid"),
    ("dispatch_passengers", "passenger count bounded by vehicle capacity"),
    ("dispatch_wheelchair", "accessibility requirement flag for V3"),
    ("dispatch_pooled_km", "pooled route distance for the detour cap"),
    ("receipt_fare", "fare in USD rounded to cents"),
    ("receipt_surge", "surge multiplier applied on V2 and V3"),
    ("receipt_charger", "depot charger node inserted for charge reserve"),
    ("receipt_final_soc", "state of charge on arrival at the charger"),
    ("receipt_detour_ratio", "pooled distance divided by direct distance"),
    ("receipt_approach_km", "empty approach distance to the pickup"),
    ("receipt_route_km", "passenger carrying route distance"),
    ("receipt_minutes", "estimated trip minutes at city speed"),
    ("fleet_available", "shuttles free for the next dispatch"),
    ("fleet_ada", "accessible vans free for wheelchair trips"),
    ("fleet_mean_soc", "mean state of charge across free shuttles"),
    ("release_node", "node where the shuttle returns to service"),
    ("replay_drift", "fare drift between stored and recomputed receipt"),
    ("error_unknown_version", "client generation outside the supported set"),
    ("error_unknown_node", "pickup or dropoff outside the city grid"),
    ("error_no_shuttle", "no free shuttle can carry the party"),
    ("error_ada_unavailable", "no accessible van free for a V3 request"),
    ("error_soc_reserve", "every candidate breaches the charge reserve"),
    ("error_detour_cap", "pooled ratio above the V3 detour cap"),
    ("error_no_route", "no path avoids the restricted polygon"),
)


def field_catalog() -> list[dict]:
    return [{"field": name, "meaning": desc} for name, desc in FIELD_CATALOG]
