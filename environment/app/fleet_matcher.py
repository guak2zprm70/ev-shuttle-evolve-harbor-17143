"""Fleet eligibility, charge estimates and pooled trip guidance."""

from dataclasses import dataclass

from .battery import CHARGER_TRIGGER_PERCENT, RESERVE_PERCENT, SOC_PER_KM
from .battery import soc_after as _battery_soc_after

SOC_RESERVE_PERCENT = RESERVE_PERCENT
DETOUR_CAP = 1.35
POOLED_GUIDANCE_RATIO = 1.50


@dataclass
class Shuttle:
    shuttle_id: str
    node_id: str
    soc_percent: float
    ada: bool = False
    capacity: int = 8
    available: bool = True

    def can_carry(self, passengers: int) -> bool:
        return self.available and self.capacity >= passengers

    def snapshot(self) -> dict:
        return {
            "shuttle_id": self.shuttle_id,
            "node_id": self.node_id,
            "soc_percent": self.soc_percent,
            "ada": self.ada,
            "capacity": self.capacity,
            "available": self.available,
        }


def soc_after(soc_percent: float, km: float) -> float:
    return _battery_soc_after(soc_percent, km)


def charger_leg(graph, dropoff: str, chargers: list[str]) -> tuple[str | None, float]:
    best_node: str | None = None
    best_km: float | None = None
    for charger in sorted(chargers):
        km = graph.route_km(dropoff, charger)
        if km is None:
            continue
        if best_km is None or km < best_km - 1e-12:
            best_node, best_km = charger, km
    if best_node is None or best_km is None:
        return None, 0.0
    return best_node, best_km


def ranked_chargers(graph, dropoff: str, chargers: list[str]) -> list[tuple[str, float]]:
    ranked = []
    for charger in chargers:
        km = graph.route_km(dropoff, charger)
        if km is not None:
            ranked.append((charger, km))
    ranked.sort(key=lambda item: (item[1], item[0]))
    return ranked


def evaluate_soc(graph, shuttle: Shuttle, trip_km: float, dropoff: str, chargers: list[str]):
    """Estimate charge at dropoff for the dispatch board."""
    return None, 0.0, soc_after(shuttle.soc_percent, trip_km)


def detour_ratio(pooled_km: float, direct_km: float) -> float:
    if direct_km <= 0:
        return 1.0 if pooled_km <= 0 else float("inf")
    return round(pooled_km / direct_km, 6)


def detour_allowed(pooled_km: float, direct_km: float) -> bool:
    return detour_ratio(pooled_km, direct_km) <= POOLED_GUIDANCE_RATIO + 1e-9


def eligible_shuttles(shuttles, passengers: int) -> list[Shuttle]:
    return [shuttle for shuttle in shuttles if shuttle.can_carry(passengers)]


def sort_by_approach(evaluated: list[tuple]) -> list[tuple]:
    return sorted(evaluated, key=lambda item: (item[0], item[1]))
