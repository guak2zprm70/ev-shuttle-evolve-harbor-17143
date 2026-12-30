"""JSON shapes exchanged with dispatch clients and depot tooling."""

import json

from .fleet_matcher import Shuttle


def shuttle_to_dict(shuttle: Shuttle) -> dict:
    return shuttle.snapshot()


def shuttle_from_dict(data: dict) -> Shuttle:
    return Shuttle(
        shuttle_id=str(data["shuttle_id"]),
        node_id=str(data["node_id"]),
        soc_percent=float(data["soc_percent"]),
        ada=bool(data.get("ada", False)),
        capacity=int(data.get("capacity", 8)),
        available=bool(data.get("available", True)),
    )


def fleet_to_json(shuttles) -> str:
    return json.dumps([shuttle_to_dict(item) for item in shuttles], sort_keys=True)


def fleet_from_json(text: str) -> list[Shuttle]:
    return [shuttle_from_dict(item) for item in json.loads(text)]


def parse_dispatch_payload(data: dict) -> dict:
    """Normalise a client payload before engine validation runs."""
    if not isinstance(data, dict):
        raise ValueError("dispatch payload must be an object")
    pooled = data.get("pooled_route_km")
    return {
        "pickup": data.get("pickup"),
        "dropoff": data.get("dropoff"),
        "passengers": data.get("passengers", 1),
        "wheelchair": data.get("wheelchair", False),
        "pooled_route_km": None if pooled is None else float(pooled),
    }


def result_to_json(result: dict) -> str:
    return json.dumps(result, sort_keys=True)


def result_from_json(text: str) -> dict:
    data = json.loads(text)
    if not isinstance(data, dict) or "receipt_id" not in data:
        raise ValueError("result payload is missing its receipt identifier")
    return data
