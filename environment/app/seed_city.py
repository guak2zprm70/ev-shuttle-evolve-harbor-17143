"""Deterministic synthetic city used by the lab and container checks.

Seed 417143 drives fleet placement and charge levels. The street grid,
depot chargers and operating zones are fixed geometry, and every record
is generated locally with no passenger or map data from outside.
"""

import json
import random

from .chargers import ChargerRegistry
from .fleet_matcher import Shuttle
from .graph import CityGraph
from .reporting import fleet_report
from .router_api import DispatchEngine

SEED = 417143
COLUMNS = 25
ROWS = 24
SPACING_KM = 0.8
FLEET_SIZE = 45
DISTRICT_COLUMNS = ("west", "central", "east")


def node_id(column: int, row: int) -> str:
    return f"n{column:02d}_{row:02d}"


def parse_node_id(value: str) -> tuple[int, int]:
    column_text, row_text = value[1:].split("_", 1)
    return int(column_text), int(row_text)


def district_for_node(value: str) -> str:
    column, row = parse_node_id(value)
    band = DISTRICT_COLUMNS[min(2, column * 3 // COLUMNS)]
    side = "south" if row < ROWS // 2 else "north"
    return f"{side}-{band}"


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
    for index in range(FLEET_SIZE):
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


def city_profile() -> dict:
    return {
        "seed": SEED,
        "columns": COLUMNS,
        "rows": ROWS,
        "spacing_km": SPACING_KM,
        "nodes": COLUMNS * ROWS,
        "fleet_size": FLEET_SIZE,
        "districts": [f"{side}-{band}" for side in ("south", "north") for band in DISTRICT_COLUMNS],
    }


def charger_registry() -> ChargerRegistry:
    _, _, chargers, _, _ = build_city()
    return ChargerRegistry.from_nodes(chargers)


def fleet_by_district(shuttles) -> dict:
    counts: dict[str, int] = {}
    for shuttle in shuttles:
        district = district_for_node(shuttle.node_id)
        counts[district] = counts.get(district, 0) + 1
    return dict(sorted(counts.items()))


def build_engine() -> DispatchEngine:
    graph, shuttles, chargers, restricted, surge = build_city()
    return DispatchEngine(graph, shuttles, chargers, restricted, surge)


def seed_summary() -> dict:
    graph, fleet, chargers, _, _ = build_city()
    return {
        "profile": city_profile(),
        "graph": graph.summary(),
        "fleet": fleet_report(fleet),
        "fleet_by_district": fleet_by_district(fleet),
        "chargers": chargers,
    }


if __name__ == "__main__":
    summary = seed_summary()
    print(
        "nodes={nodes} shuttles={shuttles} chargers={chargers}".format(
            nodes=summary["graph"]["nodes"],
            shuttles=summary["fleet"]["shuttles"],
            chargers=len(summary["chargers"]),
        )
    )
    print(json.dumps(summary["profile"], sort_keys=True))
