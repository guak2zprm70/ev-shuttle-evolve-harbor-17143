"""Request validation for dispatch calls across client versions."""

from dataclasses import dataclass

from .errors import DispatchError

SUPPORTED_VERSIONS = (1, 2, 3)
MAX_PASSENGERS = 12


@dataclass(frozen=True)
class DispatchRequestData:
    version: int
    pickup: str
    dropoff: str
    passengers: int = 1
    wheelchair: bool = False
    pooled_route_km: float | None = None

    def as_dict(self) -> dict:
        return {
            "version": self.version,
            "pickup": self.pickup,
            "dropoff": self.dropoff,
            "passengers": self.passengers,
            "wheelchair": self.wheelchair,
            "pooled_route_km": self.pooled_route_km,
        }


def validate_version(version) -> int:
    if isinstance(version, bool) or version not in SUPPORTED_VERSIONS:
        raise DispatchError(422, "unknown_version")
    return int(version)


def validate_passengers(passengers, maximum: int = MAX_PASSENGERS) -> int:
    if isinstance(passengers, bool) or not isinstance(passengers, int):
        raise DispatchError(422, "invalid_passengers")
    if passengers < 1 or passengers > maximum:
        raise DispatchError(422, "invalid_passengers")
    return passengers


def validate_nodes(pickup, dropoff, known_nodes) -> None:
    if not isinstance(pickup, str) or not isinstance(dropoff, str):
        raise DispatchError(404, "unknown_node")
    if pickup not in known_nodes or dropoff not in known_nodes:
        raise DispatchError(404, "unknown_node")


def validate_pooled(pooled_route_km) -> float | None:
    if pooled_route_km is None:
        return None
    if isinstance(pooled_route_km, bool):
        raise DispatchError(422, "invalid_pooled_route")
    value = float(pooled_route_km)
    if value < 0:
        raise DispatchError(422, "invalid_pooled_route")
    return value


def validate_dispatch(
    version,
    pickup,
    dropoff,
    passengers,
    wheelchair,
    pooled_route_km,
    known_nodes,
    maximum_passengers: int = MAX_PASSENGERS,
) -> DispatchRequestData:
    checked_version = validate_version(version)
    checked_passengers = validate_passengers(passengers, maximum_passengers)
    validate_nodes(pickup, dropoff, known_nodes)
    if not isinstance(wheelchair, bool):
        raise DispatchError(422, "invalid_request", "wheelchair must be a boolean")
    return DispatchRequestData(
        version=checked_version,
        pickup=pickup,
        dropoff=dropoff,
        passengers=checked_passengers,
        wheelchair=wheelchair,
        pooled_route_km=validate_pooled(pooled_route_km),
    )
