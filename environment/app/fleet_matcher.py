"""Fleet eligibility rules for state of charge and accessibility."""
from __future__ import annotations

from dataclasses import dataclass

SOC_PER_KM = 0.8
SOC_RESERVE_PERCENT = 15.0
CHARGER_TRIGGER_PERCENT = 30.0
DETOUR_CAP = 1.35


@dataclass
class Shuttle:
    shuttle_id: str
    node_id: str
    soc_percent: float
    ada: bool = False
    capacity: int = 8
    available: bool = True


def soc_after(soc_percent: float, km: float) -> float:
    return round(soc_percent - km * SOC_PER_KM, 6)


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


def evaluate_soc(graph, shuttle: Shuttle, trip_km: float, dropoff: str, chargers: list[str]):
    # TODO round 2: reserve gate and charger leg not implemented yet.
    return None, 0.0, soc_after(shuttle.soc_percent, trip_km)


def detour_ratio(pooled_km: float, direct_km: float) -> float:
    if direct_km <= 0:
        return 1.0 if pooled_km <= 0 else float("inf")
    return round(pooled_km / direct_km, 6)


def detour_allowed(pooled_km: float, direct_km: float) -> bool:
    return True  # TODO round 3: pooled detour cap
