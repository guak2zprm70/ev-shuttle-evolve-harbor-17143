"""City road graph and shortest path search for the EV shuttle lab.

Coordinates are kilometres on a synthetic local plane. Edge lengths are
kilometres and are never shorter than the straight line distance in the
seeded city, which keeps the scaled Euclidean heuristic admissible.
"""

import heapq
import math
from dataclasses import dataclass, field

MINUTES_PER_KM = 2.4


@dataclass(frozen=True)
class Node:
    node_id: str
    x_km: float
    y_km: float

    def distance_to(self, other: "Node") -> float:
        return math.hypot(other.x_km - self.x_km, other.y_km - self.y_km)


@dataclass(frozen=True)
class Edge:
    target: str
    km: float
    minutes: float


@dataclass
class CityGraph:
    nodes: dict[str, Node] = field(default_factory=dict)
    adjacency: dict[str, list[Edge]] = field(default_factory=dict)

    def add_node(self, node_id: str, x_km: float, y_km: float) -> None:
        self.nodes[node_id] = Node(node_id, float(x_km), float(y_km))
        self.adjacency.setdefault(node_id, [])

    def add_edge(self, left: str, right: str, km: float, minutes: float | None = None) -> None:
        if left not in self.nodes or right not in self.nodes:
            raise KeyError("edge endpoint is not a known node")
        if km <= 0:
            raise ValueError("edge km must be positive")
        travel = float(minutes) if minutes is not None else km * MINUTES_PER_KM
        self.adjacency[left].append(Edge(right, float(km), travel))
        self.adjacency[right].append(Edge(left, float(km), travel))
        for node_id in (left, right):
            self.adjacency[node_id].sort(key=lambda edge: (edge.target, edge.km))

    def neighbours(self, node_id: str) -> list[str]:
        return [edge.target for edge in self.adjacency.get(node_id, [])]

    def degree(self, node_id: str) -> int:
        return len(self.adjacency.get(node_id, []))

    def edge_km(self, left: str, right: str) -> float | None:
        matches = [edge.km for edge in self.adjacency.get(left, []) if edge.target == right]
        return min(matches) if matches else None

    def edge_count(self) -> int:
        return sum(len(edges) for edges in self.adjacency.values()) // 2

    def bounds(self) -> tuple[float, float, float, float] | None:
        if not self.nodes:
            return None
        xs = [node.x_km for node in self.nodes.values()]
        ys = [node.y_km for node in self.nodes.values()]
        return min(xs), min(ys), max(xs), max(ys)

    def nearest_node(self, x_km: float, y_km: float) -> str | None:
        if not self.nodes:
            return None
        return min(
            self.nodes.values(),
            key=lambda node: (math.hypot(node.x_km - x_km, node.y_km - y_km), node.node_id),
        ).node_id

    def components(self) -> list[set[str]]:
        unseen = set(self.nodes)
        groups = []
        while unseen:
            seed = min(unseen)
            stack = [seed]
            group = set()
            while stack:
                current = stack.pop()
                if current in group:
                    continue
                group.add(current)
                stack.extend(self.neighbours(current))
            unseen -= group
            groups.append(group)
        return groups

    def is_connected(self) -> bool:
        return len(self.components()) <= 1

    def validate(self) -> list[str]:
        problems = []
        for source, edges in self.adjacency.items():
            if source not in self.nodes:
                problems.append(f"adjacency for unknown node {source}")
            for edge in edges:
                if edge.target not in self.nodes:
                    problems.append(f"edge to unknown node {edge.target}")
                if edge.km <= 0:
                    problems.append(f"non positive edge from {source}")
        return problems

    def summary(self) -> dict:
        return {
            "nodes": len(self.nodes),
            "edges": self.edge_count(),
            "connected": self.is_connected(),
            "bounds": self.bounds(),
        }

    def _heuristic_scale(self) -> float:
        scale = 1.0
        for source, edges in self.adjacency.items():
            start = self.nodes[source]
            for edge in edges:
                end = self.nodes[edge.target]
                straight = start.distance_to(end)
                if straight > 0:
                    scale = min(scale, edge.km / straight)
        return scale

    def shortest_path(
        self, start: str, goal: str, avoid: frozenset[str] | set[str] | None = None
    ) -> tuple[list[str], float, float] | None:
        """Return path, km and minutes, or None when no route exists."""
        if start not in self.nodes or goal not in self.nodes:
            raise KeyError("unknown node")
        blocked = set(avoid or set())
        blocked.discard(start)
        blocked.discard(goal)
        if start == goal:
            return [start], 0.0, 0.0
        scale = self._heuristic_scale()
        target = self.nodes[goal]

        def estimate(node_id: str) -> float:
            return scale * self.nodes[node_id].distance_to(target)

        frontier: list[tuple[float, float, str]] = [(estimate(start), 0.0, start)]
        best_km: dict[str, float] = {start: 0.0}
        minutes_at: dict[str, float] = {start: 0.0}
        parent: dict[str, str] = {}
        settled: set[str] = set()
        while frontier:
            _, km_so_far, current = heapq.heappop(frontier)
            if current in settled:
                continue
            if km_so_far > best_km.get(current, math.inf) + 1e-12:
                continue
            settled.add(current)
            if current == goal:
                path = [current]
                while path[-1] != start:
                    path.append(parent[path[-1]])
                path.reverse()
                return path, round(best_km[goal], 6), round(minutes_at[goal], 6)
            for edge in self.adjacency.get(current, []):
                if edge.target in blocked:
                    continue
                candidate = km_so_far + edge.km
                if candidate + 1e-12 < best_km.get(edge.target, math.inf):
                    best_km[edge.target] = candidate
                    minutes_at[edge.target] = minutes_at[current] + edge.minutes
                    parent[edge.target] = current
                    heapq.heappush(
                        frontier, (candidate + estimate(edge.target), candidate, edge.target)
                    )
        return None

    def route_km(self, start: str, goal: str, avoid: set[str] | None = None) -> float | None:
        found = self.shortest_path(start, goal, avoid)
        return None if found is None else found[1]
