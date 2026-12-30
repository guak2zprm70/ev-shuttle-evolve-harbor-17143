"""Named operating zones layered over the road graph."""

from dataclasses import dataclass, field

from .geofence import Polygon, nodes_inside, point_in_polygon, polygon_area_km2


@dataclass(frozen=True)
class Zone:
    name: str
    polygon: Polygon
    kind: str = "operating"

    def contains(self, x_km: float, y_km: float) -> bool:
        return point_in_polygon((x_km, y_km), self.polygon)

    def area_km2(self) -> float:
        return polygon_area_km2(self.polygon)

    def node_ids(self, graph) -> set[str]:
        return nodes_inside(graph, self.polygon)

    def summary(self, graph=None) -> dict:
        data = {"name": self.name, "kind": self.kind, "area_km2": self.area_km2()}
        if graph is not None:
            data["nodes"] = len(self.node_ids(graph))
        return data


@dataclass
class ZoneSet:
    restricted_polygon: Polygon | None = None
    surge_polygon: Polygon | None = None
    extra_zones: list[Zone] = field(default_factory=list)

    @property
    def restricted(self) -> Zone | None:
        if not self.restricted_polygon:
            return None
        return Zone("restricted", self.restricted_polygon, "restricted")

    @property
    def surge(self) -> Zone | None:
        if not self.surge_polygon:
            return None
        return Zone("surge", self.surge_polygon, "surge")

    def zones(self) -> list[Zone]:
        found = [zone for zone in (self.restricted, self.surge) if zone is not None]
        return found + list(self.extra_zones)

    def names_at(self, graph, node_id: str) -> list[str]:
        node = graph.nodes[node_id]
        return [zone.name for zone in self.zones() if zone.contains(node.x_km, node.y_km)]

    def add_zone(self, zone: Zone) -> None:
        self.extra_zones = [item for item in self.extra_zones if item.name != zone.name]
        self.extra_zones.append(zone)

    def summaries(self, graph) -> list[dict]:
        return [zone.summary(graph) for zone in self.zones()]
