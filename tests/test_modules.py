import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "environment"))

from app.audit_trail import EventLog
from app.battery import (
    BatteryProfile,
    can_cover,
    fleet_energy_summary,
    soc_band,
)
from app.cache_store import RedisCache
from app.chargers import ChargerRegistry, ChargerSite, charge_plan
from app.config import ServiceConfig, default_config
from app.errors import DispatchError, error_for, error_payload, known_codes
from app.fleet_matcher import Shuttle, ranked_chargers
from app.fleet_registry import FleetRegistry
from app.geofence import polygon_area_km2, polygon_bounds, polygon_centroid
from app.graph import CityGraph
from app.health import health_report, liveness, readiness
from app.metrics import MetricsCollector
from app.persistence import ShuttleRepository
from app.pricing import fare_table, quote_fare, refund_usd, split_fare
from app.receipts import ReceiptStore, receipt_id_for
from app.reporting import (
    dispatch_report,
    fleet_report,
    render_dispatch_csv,
    render_fleet_text,
    top_shuttles,
)
from app.routing import (
    approach_ranking,
    eta_minutes,
    path_distance_km,
    path_is_connected,
    plan_route,
    route_via,
)
from app.scheduling import BookingWindow, Schedule
from app.serialization import (
    fleet_from_json,
    fleet_to_json,
    parse_dispatch_payload,
    result_from_json,
    result_to_json,
    shuttle_from_dict,
    shuttle_to_dict,
)
from app.validation import validate_dispatch
from app.zones import Zone, ZoneSet


def small_graph():
    graph = CityGraph()
    for index in range(5):
        graph.add_node(f"p{index}", float(index), 0.0)
    for index in range(4):
        graph.add_edge(f"p{index}", f"p{index + 1}", 2.0)
    return graph


class ConfigAndErrorTests(unittest.TestCase):
    def test_default_config_summary(self):
        config = default_config()
        self.assertEqual(config.db_endpoint(), "db:5432/shuttle_lab")
        self.assertEqual(config.cache_endpoint(), "cache:6379")
        self.assertEqual(config.summary()["service"], "ev-shuttle-dispatch")

    def test_config_from_environment_mapping(self):
        config = ServiceConfig.from_mapping(
            {"SHUTTLE_DB_HOST": "postgres", "SHUTTLE_DB_PORT": "5433", "log_level": "DEBUG"}
        )
        self.assertEqual(config.db_host, "postgres")
        self.assertEqual(config.db_port, 5433)
        self.assertEqual(config.log_level, "debug")

    def test_config_rejects_bad_port_and_level(self):
        with self.assertRaises(ValueError):
            ServiceConfig.from_mapping({"db_port": 70000})
        with self.assertRaises(ValueError):
            ServiceConfig.from_mapping({"log_level": "chatty"})

    def test_error_catalogue(self):
        error = error_for("ada_unavailable")
        self.assertEqual(error.status, 409)
        self.assertFalse(error_payload(error)["ok"])
        self.assertIn("soc_reserve_unserviceable", known_codes())
        self.assertEqual(DispatchError(422, "x").detail, "x")


class PricingAndBatteryTests(unittest.TestCase):
    def test_quote_breakdown(self):
        quote = quote_fare(10.0, 1.5)
        self.assertEqual(quote.base_usd, 2.50)
        self.assertEqual(quote.distance_usd, 11.0)
        self.assertEqual(quote.total_usd, 20.25)
        self.assertEqual(quote.as_dict()["currency"], "USD")

    def test_fare_table_and_split(self):
        table = fare_table([0.0, 10.0])
        self.assertEqual([row["fare_usd"] for row in table], [2.50, 13.50])
        self.assertEqual(split_fare(10.0, 3), [3.34, 3.33, 3.33])
        self.assertEqual(sum(split_fare(7.77, 4)), 7.77)

    def test_refund_share(self):
        self.assertEqual(refund_usd(20.0, 5.0, 10.0), 10.0)
        self.assertEqual(refund_usd(20.0, 12.0, 10.0), 0.0)
        self.assertEqual(refund_usd(20.0, 0.0, 0.0), 20.0)

    def test_battery_profile_conversions(self):
        profile = BatteryProfile()
        self.assertEqual(profile.soc_to_kwh(50.0), 37.5)
        self.assertEqual(profile.kwh_to_soc(37.5), 50.0)
        self.assertEqual(profile.energy_for_km(10.0), 6.0)
        self.assertEqual(profile.range_km(55.0, 15.0), 50.0)
        self.assertEqual(profile.charge_minutes(20.0, 80.0, 50.0), 54.0)

    def test_soc_bands_and_cover(self):
        self.assertEqual(soc_band(90.0), "full")
        self.assertEqual(soc_band(60.0), "steady")
        self.assertEqual(soc_band(35.0), "working")
        self.assertEqual(soc_band(20.0), "low")
        self.assertEqual(soc_band(5.0), "critical")
        self.assertTrue(can_cover(23.0, 10.0))
        self.assertFalse(can_cover(22.0, 10.0))

    def test_fleet_energy_summary(self):
        summary = fleet_energy_summary([80.0, 40.0, 20.0])
        self.assertEqual(summary["count"], 3)
        self.assertEqual(summary["min_soc"], 20.0)
        self.assertEqual(fleet_energy_summary([])["count"], 0)


class FleetAndChargerTests(unittest.TestCase):
    def test_registry_booking_cycle(self):
        registry = FleetRegistry([Shuttle("a", "p0", 90.0, ada=True), Shuttle("b", "p1", 80.0)])
        self.assertEqual(registry.counts()["ada_available"], 1)
        registry.book(registry.get("a"))
        self.assertEqual(registry.counts()["booked"], 1)
        with self.assertRaises(DispatchError):
            registry.book(registry.get("a"))
        registry.release("a", "p2")
        self.assertEqual(registry.get("a").node_id, "p2")
        self.assertEqual(len(registry.snapshot()), 2)
        self.assertEqual(registry.energy_summary()["count"], 2)

    def test_registry_rejects_duplicates_and_bad_soc(self):
        with self.assertRaises(ValueError):
            FleetRegistry([Shuttle("a", "p0", 90.0), Shuttle("a", "p1", 80.0)])
        with self.assertRaises(ValueError):
            FleetRegistry([Shuttle("a", "p0", 140.0)])
        with self.assertRaises(DispatchError):
            FleetRegistry([]).get("missing")

    def test_registry_relocate_clamps_soc(self):
        registry = FleetRegistry([Shuttle("a", "p0", 90.0)])
        registry.relocate("a", "p3", 130.0)
        self.assertEqual(registry.get("a").soc_percent, 100.0)

    def test_charger_registry_ranking(self):
        registry = ChargerRegistry.from_nodes(["p0", "p4"])
        site, km = registry.nearest(small_graph(), "p3")
        self.assertEqual(site.node_id, "p4")
        self.assertEqual(km, 2.0)
        self.assertEqual(registry.total_plugs(), 8)
        registry.set_in_service(site.site_id, False)
        self.assertEqual(registry.node_ids(), ["p0"])
        self.assertEqual(len(registry.summaries()), 2)

    def test_charger_site_and_plan(self):
        site = ChargerSite("depot-x", "p0", plugs=2, power_kw=120.0)
        self.assertEqual(site.session_minutes(20.0, 80.0), 22.5)
        plan = charge_plan(20.0, 80.0, 50.0)
        self.assertEqual(plan["energy_kwh"], 45.0)
        self.assertEqual(plan["minutes"], 54.0)

    def test_ranked_chargers_helper(self):
        ranked = ranked_chargers(small_graph(), "p4", ["p0", "p3"])
        self.assertEqual(ranked[0], ("p3", 2.0))


class RoutingZoneGraphTests(unittest.TestCase):
    def test_plan_route_and_path_checks(self):
        graph = small_graph()
        plan = plan_route(graph, "p0", "p3")
        self.assertEqual(plan.km, 6.0)
        self.assertEqual(plan.hops, 3)
        self.assertEqual(path_distance_km(graph, plan.path), 6.0)
        self.assertTrue(path_is_connected(graph, plan.path))
        self.assertFalse(path_is_connected(graph, ["p0", "p3"]))
        self.assertEqual(eta_minutes(plan), plan.minutes + 1.0)

    def test_route_via_stops(self):
        plan = route_via(small_graph(), ["p0", "p2", "p4"])
        self.assertEqual(plan.path, ["p0", "p1", "p2", "p3", "p4"])
        self.assertEqual(plan.km, 8.0)
        self.assertEqual(route_via(small_graph(), ["p1"]).km, 0.0)

    def test_approach_ranking(self):
        ranked = approach_ranking(small_graph(), {"far": "p4", "near": "p1"}, "p0")
        self.assertEqual(ranked[0], (2.0, "near"))

    def test_graph_queries(self):
        graph = small_graph()
        self.assertEqual(graph.edge_count(), 4)
        self.assertEqual(graph.degree("p2"), 2)
        self.assertEqual(graph.neighbours("p0"), ["p1"])
        self.assertEqual(graph.edge_km("p0", "p1"), 2.0)
        self.assertIsNone(graph.edge_km("p0", "p4"))
        self.assertEqual(graph.bounds(), (0.0, 0.0, 4.0, 0.0))
        self.assertEqual(graph.nearest_node(2.2, 0.1), "p2")
        self.assertTrue(graph.is_connected())
        self.assertEqual(graph.validate(), [])
        self.assertEqual(graph.summary()["nodes"], 5)

    def test_polygon_geometry(self):
        square = [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)]
        self.assertEqual(polygon_area_km2(square), 4.0)
        self.assertEqual(polygon_bounds(square), (0.0, 0.0, 2.0, 2.0))
        self.assertEqual(polygon_centroid(square), (1.0, 1.0))
        self.assertEqual(polygon_area_km2([(0.0, 0.0)]), 0.0)

    def test_zone_set(self):
        graph = small_graph()
        zone = Zone("core", [(0.5, -0.5), (2.5, -0.5), (2.5, 0.5), (0.5, 0.5)], "operating")
        self.assertTrue(zone.contains(1.0, 0.0))
        self.assertEqual(zone.node_ids(graph), {"p1", "p2"})
        zones = ZoneSet(extra_zones=[zone])
        self.assertEqual(zones.names_at(graph, "p1"), ["core"])
        zones.add_zone(Zone("west", [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]))
        self.assertEqual(len(zones.summaries(graph)), 2)


class RecordsAndReportsTests(unittest.TestCase):
    def sample_result(self):
        return {
            "status": 200,
            "version": 1,
            "shuttle_id": "a",
            "route_km": 10.0,
            "approach_km": 2.0,
            "fare_usd": 13.50,
            "surge_multiplier": 1.0,
            "charger_node": None,
        }

    def test_receipt_store_replay(self):
        store = ReceiptStore()
        core = {"shuttle_id": "a", "route_km": 10.0}
        receipt_id = store.issue(core, self.sample_result())
        self.assertEqual(receipt_id, receipt_id_for(core))
        self.assertEqual(store.replay(receipt_id)["drift_usd"], 0.0)
        self.assertEqual(store.count(), 1)
        self.assertEqual(store.total_fares_usd(), 13.50)
        self.assertEqual(len(store.by_shuttle("a")), 1)
        self.assertIn(receipt_id, store.export_json())
        with self.assertRaises(DispatchError):
            store.get("missing")

    def test_metrics_collector(self):
        metrics = MetricsCollector()
        metrics.record_dispatch(self.sample_result())
        metrics.record_rejection("no_shuttle_available")
        snapshot = metrics.snapshot()
        self.assertEqual(snapshot["dispatches"]["total"], 1)
        self.assertEqual(snapshot["success_rate"], 0.5)
        self.assertEqual(snapshot["mean_route_km"], 10.0)
        metrics.reset()
        self.assertEqual(metrics.success_rate(), 1.0)

    def test_event_log_hash_chain(self):
        log = EventLog()
        log.append("dispatch_booked", {"shuttle_id": "a"})
        log.append("shuttle_released", {"shuttle_id": "a"})
        self.assertTrue(log.verify_chain())
        self.assertEqual(log.count_by_type()["dispatch_booked"], 1)
        self.assertEqual(log.latest()["event_type"], "shuttle_released")
        log.entries[0]["payload"]["shuttle_id"] = "tampered"
        self.assertFalse(log.verify_chain())

    def test_reports(self):
        fleet = [Shuttle("a", "p0", 90.0, ada=True), Shuttle("b", "p1", 50.0, available=False)]
        report = fleet_report(fleet)
        self.assertEqual(report["available"], 1)
        self.assertIn("fleet report", render_fleet_text(report))
        results = [dict(self.sample_result(), receipt_id="r1"), dict(self.sample_result(), receipt_id="r2")]
        summary = dispatch_report(results)
        self.assertEqual(summary["trips"], 2)
        self.assertEqual(summary["fare_total_usd"], 27.0)
        self.assertEqual(top_shuttles(results), [("a", 2)])
        self.assertIn("receipt_id,version", render_dispatch_csv(results))
        self.assertEqual(dispatch_report([])["trips"], 0)

    def test_serialization_round_trips(self):
        shuttle = Shuttle("a", "p0", 90.0, ada=True)
        self.assertEqual(shuttle_from_dict(shuttle_to_dict(shuttle)), shuttle)
        self.assertEqual(fleet_from_json(fleet_to_json([shuttle])), [shuttle])
        payload = parse_dispatch_payload({"pickup": "p0", "dropoff": "p1", "pooled_route_km": "3"})
        self.assertEqual(payload["pooled_route_km"], 3.0)
        result = dict(self.sample_result(), receipt_id="r1")
        self.assertEqual(result_from_json(result_to_json(result))["receipt_id"], "r1")
        with self.assertRaises(ValueError):
            result_from_json("{}")

    def test_health_report(self):
        report = health_report(default_config(), {"total": 45, "available": 45}, 5)
        self.assertTrue(report["ok"])
        self.assertEqual(readiness(report), (True, []))
        self.assertTrue(liveness()["ok"])
        empty = health_report(default_config(), {"total": 0}, 0)
        self.assertFalse(readiness(empty)[0])


class SchedulingPersistenceValidationTests(unittest.TestCase):
    def test_schedule_conflicts_and_next_free(self):
        schedule = Schedule()
        schedule.book(BookingWindow("ev01", "trip-1", 60, 90))
        self.assertFalse(schedule.is_free("ev01", 80, 100))
        self.assertTrue(schedule.is_free("ev02", 80, 100))
        with self.assertRaises(ValueError):
            schedule.book(BookingWindow("ev01", "trip-2", 80, 100))
        self.assertEqual(schedule.next_free_minute("ev01", 60, 30), 90)
        self.assertEqual(schedule.utilisation("ev01", 120), 0.25)
        self.assertEqual(schedule.cancel("trip-1"), 1)
        self.assertTrue(schedule.is_free("ev01", 60, 90))

    def test_booking_window_rules(self):
        window = BookingWindow("ev01", "trip-1", 10, 40)
        self.assertEqual(window.duration_minutes, 30)
        self.assertTrue(window.contains(10))
        self.assertFalse(window.contains(40))
        with self.assertRaises(ValueError):
            BookingWindow("ev01", "bad", 40, 40)

    def test_sqlite_repository(self):
        repo = ShuttleRepository()
        shuttle = Shuttle("a", "p0", 90.0, ada=True)
        repo.upsert_shuttle(shuttle)
        shuttle.available = False
        repo.upsert_shuttle(shuttle)
        self.assertEqual(repo.available_count(), 0)
        self.assertEqual(repo.shuttle_row("a")["ada"], 1)
        result = {
            "receipt_id": "r1",
            "shuttle_id": "a",
            "version": 1,
            "fare_usd": 4.70,
            "route_km": 2.0,
        }
        repo.save_receipt(result)
        self.assertEqual(repo.receipt_payload("r1")["fare_usd"], 4.70)
        repo.record_event("dispatch_booked", {"receipt_id": "r1"})
        self.assertEqual(repo.event_count("dispatch_booked"), 1)
        repo.close()

    def test_validate_dispatch_rejections(self):
        nodes = {"p0", "p1"}
        good = validate_dispatch(2, "p0", "p1", 2, False, None, nodes)
        self.assertEqual(good.version, 2)
        for args in [
            (9, "p0", "p1", 1, False, None),
            (1, "p0", "p1", 0, False, None),
            (1, "p0", "nope", 1, False, None),
            (1, "p0", "p1", 1, "yes", None),
            (1, "p0", "p1", 1, False, -1.0),
        ]:
            with self.assertRaises(DispatchError):
                validate_dispatch(*args, nodes)


class CacheStoreTests(unittest.TestCase):
    def test_memory_cache_roundtrip(self):
        cache = RedisCache(memory=True)
        try:
            self.assertTrue(cache.ping())
            self.assertFalse(cache.live)
            cache.setex("shuttle:receipt:probe", 120, "{\"ok\": true}")
            self.assertEqual(cache.get("shuttle:receipt:probe"), "{\"ok\": true}")
            self.assertGreater(cache.ttl("shuttle:receipt:probe"), 0)
            self.assertEqual(cache.sadd("shuttle:booked", "ev01"), 1)
            self.assertIn("ev01", cache.smembers("shuttle:booked"))
            self.assertEqual(cache.delete("shuttle:receipt:probe"), 1)
            self.assertIsNone(cache.get("shuttle:receipt:probe"))
        finally:
            cache.close()


if __name__ == "__main__":
    unittest.main()
