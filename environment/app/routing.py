"""Route planning helpers built on the city road graph."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RoutePlan:
    path: list[str]
    km: float
    minutes: float

    @property
    def hops(self) -> int:
        return max(0, len(self.path) - 1)

    def summary(self) -> dict:
        return {"path": list(self.path), "km": self.km, "minutes": self.minutes, "hops": self.hops}


def plan_route(graph, start: str, goal: str, avoid=None) -> RoutePlan | None:
    found = graph.shortest_path(start, goal, avoid=avoid)
    if found is None:
        return None
    path, km, minutes = found
    return RoutePlan(path=list(path), km=km, minutes=minutes)


def path_distance_km(graph, path: list[str]) -> float | None:
    """Recompute a path length from adjacency, or None when a hop is absent."""
    total = 0.0
    for left, right in zip(path, path[1:]):
        edge_km = graph.edge_km(left, right)
        if edge_km is None:
            return None
        total += edge_km
    return round(total, 6)


def path_is_connected(graph, path: list[str]) -> bool:
    return path_distance_km(graph, path) is not None


def approach_ranking(graph, shuttle_nodes: dict[str, str], pickup: str) -> list[tuple[float, str]]:
    ranked = []
    for shuttle_id, node_id in shuttle_nodes.items():
        plan = plan_route(graph, node_id, pickup)
        if plan is not None:
            ranked.append((plan.km, shuttle_id))
    ranked.sort()
    return ranked


def route_via(graph, stops: list[str]) -> RoutePlan | None:
    """Join consecutive shortest legs through an ordered stop list."""
    if len(stops) < 2:
        return RoutePlan(path=list(stops), km=0.0, minutes=0.0)
    full_path: list[str] = []
    total_km = 0.0
    total_minutes = 0.0
    for left, right in zip(stops, stops[1:]):
        leg = plan_route(graph, left, right)
        if leg is None:
            return None
        segment = leg.path if not full_path else leg.path[1:]
        full_path.extend(segment)
        total_km += leg.km
        total_minutes += leg.minutes
    return RoutePlan(full_path, round(total_km, 6), round(total_minutes, 6))


def eta_minutes(plan: RoutePlan, boarding_minutes: float = 1.0) -> float:
    return round(plan.minutes + boarding_minutes, 6)
