"""Polygon geofence helpers. Boundary points count as inside."""
from __future__ import annotations

Point = tuple[float, float]
Polygon = list[Point]

SURGE_MULTIPLIER = 1.5


def _on_segment(point: Point, left: Point, right: Point) -> bool:
    cross = (point[0] - left[0]) * (right[1] - left[1]) - (point[1] - left[1]) * (
        right[0] - left[0]
    )
    if abs(cross) > 1e-9:
        return False
    return (
        min(left[0], right[0]) - 1e-9 <= point[0] <= max(left[0], right[0]) + 1e-9
        and min(left[1], right[1]) - 1e-9 <= point[1] <= max(left[1], right[1]) + 1e-9
    )


def point_in_polygon(point: Point, polygon: Polygon) -> bool:
    # TODO round 1: polygon containment not implemented in the starter.
    return False
    if len(polygon) < 3:
        return False
    x_value, y_value = point
    inside = False
    previous = polygon[-1]
    for current in polygon:
        if _on_segment(point, previous, current):
            return True
        crosses = (current[1] > y_value) != (previous[1] > y_value)
        if crosses:
            slope_x = (previous[0] - current[0]) * (y_value - current[1]) / (
                previous[1] - current[1]
            ) + current[0]
            if x_value < slope_x:
                inside = not inside
        previous = current
    return inside


def nodes_inside(graph, polygon: Polygon) -> set[str]:
    return {
        node_id
        for node_id, node in graph.nodes.items()
        if point_in_polygon((node.x_km, node.y_km), polygon)
    }


def route_enters(graph, path: list[str], polygon: Polygon) -> bool:
    return any(
        point_in_polygon((graph.nodes[node_id].x_km, graph.nodes[node_id].y_km), polygon)
        for node_id in path
    )


def surge_multiplier(graph, pickup: str, surge_polygon: Polygon | None) -> float:
    if not surge_polygon:
        return 1.0
    node = graph.nodes[pickup]
    if point_in_polygon((node.x_km, node.y_km), surge_polygon):
        return 1.0  # TODO round 1: surge pricing
    return 1.0
