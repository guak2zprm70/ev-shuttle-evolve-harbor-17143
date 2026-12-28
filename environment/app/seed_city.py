"""Deterministic synthetic city. Seed 417143, no real trip data."""
from __future__ import annotations

import random

from .fleet_matcher import Shuttle
from .graph import CityGraph
from .router_api import DispatchEngine

SEED = 417143
COLUMNS = 25
ROWS = 24
SPACING_KM = 0.8


def node_id(column: int, row: int) -> str:
    return f"n{column:02d}_{row:02d}"


def build_city():
    graph = CityGraph()
    for row in range(ROWS):
        for column in range(COLUMNS):
            graph.add_node(node_id(column, row), column * SPACING_KM, row * SPACING_KM)
    for row in range(ROWS):
        for column in range(COLUMNS):
            if column + 1 < COLUMNS:
                graph.add_edge(node_id(column, row), node_id(column + 1, row), SPACING_KM)
            if row + 1 < ROWS:
                graph.add_edge(node_id(column, row), node_id(column, row + 1), SPACING_KM)
    rng = random.Random(SEED)
    shuttles = []
    for index in range(45):
        shuttles.append(
            Shuttle(
                shuttle_id=f"ev{index:02d}",
                node_id=node_id(rng.randrange(COLUMNS), rng.randrange(ROWS)),
                soc_percent=round(rng.uniform(38.0, 96.0), 1),
                ada=index % 5 == 0,
                capacity=6 if index % 5 == 0 else 8,
            )
        )
    chargers = [node_id(0, 0), node_id(24, 0), node_id(0, 23), node_id(24, 23), node_id(12, 12)]
    restricted = [(7.6, 7.6), (10.0, 7.6), (10.0, 10.0), (7.6, 10.0)]
    surge = [(0.0, 0.0), (3.2, 0.0), (3.2, 3.2), (0.0, 3.2)]
    return graph, shuttles, chargers, restricted, surge


def build_engine() -> DispatchEngine:
    graph, shuttles, chargers, restricted, surge = build_city()
    return DispatchEngine(graph, shuttles, chargers, restricted, surge)


if __name__ == "__main__":
    city_graph, fleet, depot_chargers, _, _ = build_city()
    print(f"nodes={len(city_graph.nodes)} shuttles={len(fleet)} chargers={len(depot_chargers)}")
