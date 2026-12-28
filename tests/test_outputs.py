import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "environment"))

from app.fleet_matcher import Shuttle, detour_allowed, soc_after
from app.geofence import point_in_polygon
from app.graph import CityGraph
from app.router_api import DispatchEngine, DispatchError, fare_usd
from app.seed_city import build_city, build_engine


def line_graph():
    graph = CityGraph()
    for index in range(6):
        graph.add_node(f"p{index}", float(index), 0.0)
    for index in range(5):
        graph.add_edge(f"p{index}", f"p{index + 1}", 2.0)
    return graph


def detour_graph():
    graph = CityGraph()
    graph.add_node("a", 0.0, 0.0)
    graph.add_node("b", 1.0, 0.0)
    graph.add_node("c", 2.0, 0.0)
    graph.add_node("d", 1.0, 1.0)
    graph.add_edge("a", "b", 1.0)
    graph.add_edge("b", "c", 1.0)
    graph.add_edge("a", "d", 1.5)
    graph.add_edge("d", "c", 1.5)
    return graph


RESTRICTED = [(0.5, -0.5), (1.5, -0.5), (1.5, 0.5), (0.5, 0.5)]
SURGE = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]


class GraphAndGeofenceTests(unittest.TestCase):
    def test_shortest_path_km_and_minutes(self):
        found = line_graph().shortest_path("p0", "p3")
        self.assertEqual(found[0], ["p0", "p1", "p2", "p3"])
        self.assertEqual(found[1], 6.0)
        self.assertAlmostEqual(found[2], 14.4)

    def test_same_node_route_is_zero(self):
        self.assertEqual(line_graph().shortest_path("p2", "p2"), (["p2"], 0.0, 0.0))

    def test_avoid_set_reroutes(self):
        found = detour_graph().shortest_path("a", "c", avoid={"b"})
        self.assertEqual(found[0], ["a", "d", "c"])
        self.assertEqual(found[1], 3.0)

    def test_unreachable_returns_none(self):
        graph = line_graph()
        graph.add_node("isolated", 9.0, 9.0)
        self.assertIsNone(graph.shortest_path("p0", "isolated"))

    def test_point_inside_and_outside(self):
        self.assertTrue(point_in_polygon((1.0, 0.0), RESTRICTED))
        self.assertFalse(point_in_polygon((2.0, 0.0), RESTRICTED))

    def test_point_on_boundary_is_inside(self):
        self.assertTrue(point_in_polygon((0.5, 0.0), RESTRICTED))

    def test_degenerate_polygon_is_empty(self):
        self.assertFalse(point_in_polygon((0.0, 0.0), [(0.0, 0.0), (1.0, 1.0)]))


class VersionParityTests(unittest.TestCase):
    def test_v1_ignores_geofence_and_surge(self):
        engine = DispatchEngine(
            detour_graph(), [Shuttle("s1", "a", 90.0)], ["c"], RESTRICTED, SURGE
        )
        result = engine.dispatch(1, "a", "c")
        self.assertEqual(result["path"], ["a", "b", "c"])
        self.assertEqual(result["route_km"], 2.0)
        self.assertEqual(result["surge_multiplier"], 1.0)
        self.assertEqual(result["fare_usd"], 4.70)
        self.assertFalse(result["geofence_detour"])

    def test_v2_detours_around_restricted_polygon(self):
        engine = DispatchEngine(
            detour_graph(), [Shuttle("s1", "a", 90.0)], ["c"], RESTRICTED, None
        )
        result = engine.dispatch(2, "a", "c")
        self.assertEqual(result["path"], ["a", "d", "c"])
        self.assertEqual(result["route_km"], 3.0)
        self.assertTrue(result["geofence_detour"])

    def test_v2_surge_multiplies_fare(self):
        engine = DispatchEngine(
            detour_graph(), [Shuttle("s1", "a", 90.0)], ["c"], None, SURGE
        )
        result = engine.dispatch(2, "a", "c")
        self.assertEqual(result["surge_multiplier"], 1.5)
        self.assertEqual(result["fare_usd"], 7.05)

    def test_v1_fare_formula(self):
        self.assertEqual(fare_usd(10.0), 13.50)
        self.assertEqual(fare_usd(0.0), 2.50)

    def test_nearest_shuttle_wins_and_tie_breaks_by_id(self):
        engine = DispatchEngine(
            line_graph(),
            [Shuttle("s9", "p0", 90.0), Shuttle("s1", "p0", 90.0), Shuttle("s2", "p5", 90.0)],
            ["p5"],
        )
        self.assertEqual(engine.dispatch(1, "p0", "p1")["shuttle_id"], "s1")

    def test_booked_shuttle_is_not_reused_until_release(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        engine.dispatch(1, "p0", "p1")
        with self.assertRaises(DispatchError) as caught:
            engine.dispatch(1, "p0", "p1")
        self.assertEqual(caught.exception.status, 409)
        engine.release("s1", "p1")
        self.assertEqual(engine.dispatch(1, "p1", "p2")["shuttle_id"], "s1")


class SocTests(unittest.TestCase):
    def test_soc_after_uses_point_eight_per_km(self):
        self.assertEqual(soc_after(50.0, 10.0), 42.0)

    def test_exact_reserve_is_serviceable(self):
        # Route is 10 km, charger sits at dropoff, 23 - 8 = 15.0 exactly.
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 23.0)], ["p5"])
        result = engine.dispatch(2, "p0", "p5")
        self.assertEqual(result["final_soc_percent"], 15.0)
        self.assertEqual(result["charger_node"], "p5")
        self.assertEqual(result["charger_km"], 0.0)

    def test_below_reserve_is_422(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 22.9)], ["p5"])
        with self.assertRaises(DispatchError) as caught:
            engine.dispatch(2, "p0", "p5")
        self.assertEqual(caught.exception.status, 422)
        self.assertEqual(caught.exception.code, "soc_reserve_unserviceable")

    def test_v1_does_not_apply_soc_gate(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 10.0)], ["p5"])
        self.assertEqual(engine.dispatch(1, "p0", "p5")["status"], 200)

    def test_low_soc_shuttle_skipped_for_healthy_one(self):
        engine = DispatchEngine(
            line_graph(),
            [Shuttle("low", "p0", 20.0), Shuttle("healthy", "p1", 90.0)],
            ["p5"],
        )
        self.assertEqual(engine.dispatch(2, "p0", "p5")["shuttle_id"], "healthy")

    def test_charger_leg_inserted_below_trigger(self):
        # 35 - 8 = 27 post trip, then 2 km to charger at p4 leaves 25.4.
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 35.0)], ["p4"])
        result = engine.dispatch(2, "p0", "p5")
        self.assertEqual(result["charger_node"], "p4")
        self.assertEqual(result["charger_km"], 2.0)
        self.assertEqual(result["final_soc_percent"], 25.4)

    def test_no_charger_leg_at_or_above_trigger(self):
        # 38 - 8 = 30.0 exactly, trigger is below 30 so no charger leg.
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 38.0)], ["p4"])
        result = engine.dispatch(2, "p0", "p5")
        self.assertIsNone(result["charger_node"])
        self.assertEqual(result["final_soc_percent"], 30.0)

    def test_nearest_charger_is_chosen(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 35.0)], ["p0", "p4"])
        self.assertEqual(engine.dispatch(2, "p0", "p5")["charger_node"], "p4")


class AdaAndDetourTests(unittest.TestCase):
    def test_wheelchair_gets_only_ada_van(self):
        engine = DispatchEngine(
            line_graph(),
            [Shuttle("plain", "p0", 90.0, ada=False), Shuttle("lift", "p2", 90.0, ada=True)],
            ["p5"],
        )
        result = engine.dispatch(3, "p0", "p1", wheelchair=True)
        self.assertEqual(result["shuttle_id"], "lift")
        self.assertTrue(result["ada"])

    def test_wheelchair_without_ada_is_409(self):
        engine = DispatchEngine(line_graph(), [Shuttle("plain", "p0", 90.0)], ["p5"])
        with self.assertRaises(DispatchError) as caught:
            engine.dispatch(3, "p0", "p1", wheelchair=True)
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(caught.exception.code, "ada_unavailable")

    def test_non_wheelchair_v3_can_use_plain_shuttle(self):
        engine = DispatchEngine(line_graph(), [Shuttle("plain", "p0", 90.0)], ["p5"])
        self.assertEqual(engine.dispatch(3, "p0", "p1")["shuttle_id"], "plain")

    def test_v2_wheelchair_flag_has_no_ada_gate(self):
        engine = DispatchEngine(line_graph(), [Shuttle("plain", "p0", 90.0)], ["p5"])
        self.assertEqual(engine.dispatch(2, "p0", "p1", wheelchair=True)["shuttle_id"], "plain")

    def test_exact_detour_cap_is_allowed(self):
        self.assertTrue(detour_allowed(13.5, 10.0))
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        result = engine.dispatch(3, "p0", "p5", pooled_route_km=13.5)
        self.assertEqual(result["detour_ratio"], 1.35)

    def test_above_detour_cap_is_422(self):
        self.assertFalse(detour_allowed(13.51, 10.0))
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        with self.assertRaises(DispatchError) as caught:
            engine.dispatch(3, "p0", "p5", pooled_route_km=13.51)
        self.assertEqual(caught.exception.status, 422)
        self.assertEqual(caught.exception.code, "detour_cap_exceeded")

    def test_receipt_replay_has_zero_drift(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        result = engine.dispatch(3, "p0", "p3")
        replay = engine.replay_receipt(result["receipt_id"])
        self.assertEqual(replay["drift_usd"], 0.0)
        self.assertEqual(replay["fare_usd"], result["fare_usd"])

    def test_unknown_receipt_is_404(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        with self.assertRaises(DispatchError) as caught:
            engine.replay_receipt("missing")
        self.assertEqual(caught.exception.status, 404)


class ValidationAndSeedTests(unittest.TestCase):
    def test_unknown_version_422(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        with self.assertRaises(DispatchError) as caught:
            engine.dispatch(4, "p0", "p1")
        self.assertEqual(caught.exception.status, 422)

    def test_unknown_node_404(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        with self.assertRaises(DispatchError) as caught:
            engine.dispatch(1, "nope", "p1")
        self.assertEqual(caught.exception.status, 404)

    def test_invalid_passengers_422(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        with self.assertRaises(DispatchError) as caught:
            engine.dispatch(1, "p0", "p1", passengers=0)
        self.assertEqual(caught.exception.status, 422)

    def test_capacity_filter(self):
        engine = DispatchEngine(
            line_graph(),
            [Shuttle("small", "p0", 90.0, capacity=4), Shuttle("big", "p1", 90.0, capacity=8)],
            ["p5"],
        )
        self.assertEqual(engine.dispatch(1, "p0", "p1", passengers=6)["shuttle_id"], "big")

    def test_seed_city_shape_and_determinism(self):
        graph_a, fleet_a, chargers_a, _, _ = build_city()
        graph_b, fleet_b, chargers_b, _, _ = build_city()
        self.assertEqual(len(graph_a.nodes), 600)
        self.assertEqual(len(fleet_a), 45)
        self.assertEqual(len(chargers_a), 5)
        self.assertEqual(
            [(s.shuttle_id, s.node_id, s.soc_percent, s.ada) for s in fleet_a],
            [(s.shuttle_id, s.node_id, s.soc_percent, s.ada) for s in fleet_b],
        )
        self.assertEqual(chargers_a, chargers_b)
        self.assertEqual(len(graph_b.nodes), 600)

    def test_seed_engine_dispatches_all_versions(self):
        for version in (1, 2, 3):
            engine = build_engine()
            result = engine.dispatch(version, "n00_00", "n02_00")
            self.assertEqual(result["status"], 200)
            self.assertEqual(result["version"], version)

    def test_sixteen_parallel_dispatches_never_double_book(self):
        shuttles = [Shuttle(f"s{index:02d}", "p0", 95.0, ada=index % 2 == 0) for index in range(20)]
        engine = DispatchEngine(line_graph(), shuttles, ["p5"])
        outcomes = []
        errors = []

        def worker(version):
            try:
                outcomes.append(engine.dispatch(version, "p0", "p1")["shuttle_id"])
            except DispatchError as error:
                errors.append(error.code)

        threads = [threading.Thread(target=worker, args=(1 + index % 3,)) for index in range(16)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(outcomes), 16)
        self.assertEqual(len(set(outcomes)), 16)


class ExtraEdgeTests(unittest.TestCase):
    def test_restricted_route_without_detour_is_422(self):
        graph = CityGraph()
        graph.add_node("a", 0.0, 0.0)
        graph.add_node("b", 1.0, 0.0)
        graph.add_node("c", 2.0, 0.0)
        graph.add_edge("a", "b", 1.0)
        graph.add_edge("b", "c", 1.0)
        engine = DispatchEngine(graph, [Shuttle("s1", "a", 90.0)], ["c"], RESTRICTED, None)
        with self.assertRaises(DispatchError) as caught:
            engine.dispatch(2, "a", "c")
        self.assertEqual(caught.exception.status, 422)
        self.assertEqual(caught.exception.code, "no_route")

    def test_surge_outside_polygon_is_flat(self):
        engine = DispatchEngine(detour_graph(), [Shuttle("s1", "c", 90.0)], ["c"], None, SURGE)
        result = engine.dispatch(2, "c", "a")
        self.assertEqual(result["surge_multiplier"], 1.0)

    def test_pooled_below_cap_reports_ratio(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        result = engine.dispatch(3, "p0", "p5", pooled_route_km=12.0)
        self.assertEqual(result["detour_ratio"], 1.2)

    def test_receipt_id_deterministic_across_engines(self):
        first = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        second = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        self.assertEqual(
            first.dispatch(3, "p0", "p3")["receipt_id"],
            second.dispatch(3, "p0", "p3")["receipt_id"],
        )

    def test_unreachable_charger_fails_reserve(self):
        graph = line_graph()
        graph.add_node("depot", 20.0, 20.0)
        engine = DispatchEngine(graph, [Shuttle("s1", "p0", 35.0)], ["depot"])
        with self.assertRaises(DispatchError) as caught:
            engine.dispatch(2, "p0", "p5")
        self.assertEqual(caught.exception.code, "soc_reserve_unserviceable")


if __name__ == "__main__":
    unittest.main()
