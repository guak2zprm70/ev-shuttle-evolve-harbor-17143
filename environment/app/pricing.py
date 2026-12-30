"""Fare maths for completed shuttle trips.

The tariff has a fixed boarding component plus a distance component.
Zone pricing enters through a multiplier supplied by the caller, and the
final amount is rounded to whole cents before it reaches a receipt.
"""

from dataclasses import dataclass

BASE_FARE_USD = 2.50
FARE_PER_KM_USD = 1.10
CURRENCY = "USD"


@dataclass(frozen=True)
class FareQuote:
    route_km: float
    multiplier: float
    base_usd: float
    distance_usd: float
    total_usd: float
    currency: str = CURRENCY

    def as_dict(self) -> dict:
        return {
            "route_km": self.route_km,
            "multiplier": self.multiplier,
            "base_usd": self.base_usd,
            "distance_usd": self.distance_usd,
            "fare_usd": self.total_usd,
            "currency": self.currency,
        }


def quote_fare(route_km: float, multiplier: float = 1.0) -> FareQuote:
    if route_km < 0:
        raise ValueError("route_km must not be negative")
    if multiplier <= 0:
        raise ValueError("multiplier must be positive")
    distance = FARE_PER_KM_USD * route_km
    total = round((BASE_FARE_USD + distance) * multiplier, 2)
    return FareQuote(
        route_km=round(float(route_km), 6),
        multiplier=float(multiplier),
        base_usd=BASE_FARE_USD,
        distance_usd=round(distance, 6),
        total_usd=total,
    )


def fare_usd(route_km: float, multiplier: float = 1.0) -> float:
    return quote_fare(route_km, multiplier).total_usd


def fare_table(distances_km: list[float], multiplier: float = 1.0) -> list[dict]:
    """Price a list of distances, preserving the caller's ordering."""
    return [quote_fare(km, multiplier).as_dict() for km in distances_km]


def split_fare(total_usd: float, passengers: int) -> list[float]:
    """Split a fare across passengers with cent level reconciliation."""
    if passengers < 1:
        raise ValueError("passengers must be positive")
    cents = int(round(total_usd * 100))
    share, remainder = divmod(cents, passengers)
    parts = [share + (1 if index < remainder else 0) for index in range(passengers)]
    return [part / 100.0 for part in parts]


def refund_usd(fare: float, travelled_km: float, route_km: float) -> float:
    """Refund the untravelled share of a prepaid fare."""
    if route_km <= 0:
        return round(fare, 2)
    remaining = max(0.0, min(1.0, 1.0 - travelled_km / route_km))
    return round(fare * remaining, 2)
