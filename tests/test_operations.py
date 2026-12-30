import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "environment"))

from app.cli import main as cli_main
from app.fleet_matcher import Shuttle
from app.graph import CityGraph
from app.router_api import DispatchEngine
from app.seed_city import (
    build_city,
    build_engine,
    charger_registry,
    city_profile,
    district_for_node,
    fleet_by_district,
    parse_node_id,
    seed_summary,
)


def line_graph():
    graph = CityGraph()
    for index in range(6):
        graph.add_node(f"p{index}", float(index), 0.0)
    for index in range(5):
        graph.add_edge(f"p{index}", f"p{index + 1}", 2.0)
    return graph


class EngineOperationsTests(unittest.TestCase):
    def test_dispatch_payload_entrypoint(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        result = engine.dispatch_payload(1, {"pickup": "p0", "dropoff": "p2", "passengers": 2})
        self.assertEqual(result["route_km"], 4.0)
        self.assertEqual(result["pickup_zones"], [])

    def test_operations_summary_shape(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        engine.dispatch(1, "p0", "p1")
        summary = engine.operations_summary()
        self.assertEqual(summary["receipts"], 1)
        self.assertEqual(summary["events"]["dispatch_booked"], 1)
        self.assertEqual(summary["graph"]["nodes"], 6)
        self.assertEqual(engine.trip_report()["trips"], 1)
        self.assertTrue(engine.health()["ok"])
        self.assertEqual(len(engine.fleet_snapshot()), 1)

    def test_rejection_is_counted_and_logged(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        with self.assertRaises(Exception):
            engine.dispatch(1, "p0", "p1", passengers=99)
        self.assertEqual(engine.metrics.snapshot()["rejections"]["invalid_passengers"], 1)
        self.assertTrue(engine.events.verify_chain())

    def test_release_unknown_shuttle_is_404(self):
        engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
        with self.assertRaises(Exception) as caught:
            engine.release("ghost")
        self.assertEqual(caught.exception.status, 404)


class SeedCityOperationsTests(unittest.TestCase):
    def test_city_profile_and_districts(self):
        profile = city_profile()
        self.assertEqual(profile["nodes"], 600)
        self.assertEqual(parse_node_id("n12_07"), (12, 7))
        self.assertEqual(district_for_node("n00_00"), "south-west")
        self.assertEqual(district_for_node("n24_23"), "north-east")

    def test_seed_summary_and_registry(self):
        summary = seed_summary()
        self.assertEqual(summary["graph"]["nodes"], 600)
        self.assertEqual(summary["fleet"]["shuttles"], 45)
        self.assertEqual(sum(summary["fleet_by_district"].values()), 45)
        self.assertEqual(charger_registry().total_plugs(), 20)
        _, fleet, _, _, _ = build_city()
        self.assertEqual(sum(fleet_by_district(fleet).values()), 45)

    def test_seeded_engine_health_and_zones(self):
        engine = build_engine()
        self.assertTrue(engine.health()["ok"])
        summary = engine.operations_summary()
        self.assertEqual(len(summary["zones"]), 2)
        self.assertEqual(len(summary["chargers"]), 5)


class CliTests(unittest.TestCase):
    def run_cli(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = cli_main(argv)
        return code, json.loads(buffer.getvalue())

    def test_cli_quote(self):
        code, payload = self.run_cli(["quote", "10"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["fare_usd"], 13.50)

    def test_cli_summary(self):
        code, payload = self.run_cli(["summary"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["nodes"], 600)
        self.assertEqual(payload["fleet"]["shuttles"], 45)

    def test_cli_health_and_dispatch(self):
        code, payload = self.run_cli(["health"])
        self.assertEqual(code, 0)
        self.assertTrue(payload["ok"])
        code, payload = self.run_cli(["dispatch", "--version", "1"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], 200)


class DeploymentFileTests(unittest.TestCase):
    def test_compose_declares_sidecars_and_healthchecks(self):
        text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("postgres:16-alpine", text)
        self.assertIn("redis:7.2-alpine", text)
        self.assertIn("healthcheck:", text)
        self.assertIn("internal: true", text)
        self.assertIn("service_healthy", text)
        self.assertIn("schema.sql", text)

    def test_dockerfile_packages_only_starter_surface(self):
        text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        for excluded in ("tests", "solution", "audit", "checkpoints", "milestones", "verifier"):
            self.assertNotIn(f"COPY {excluded}", text)
        self.assertIn("COPY environment", text)
        self.assertIn("instruction.md", text)

    def test_fixture_profile_matches_seed(self):
        fixture = json.loads(
            (ROOT / "environment" / "fixtures" / "city_profile.json").read_text(encoding="utf-8")
        )
        self.assertEqual(fixture["seed"], 417143)
        self.assertEqual(fixture["nodes"], 600)
        self.assertEqual(fixture["energy"]["reserve_percent"], 15.0)

    def test_schema_covers_operating_tables(self):
        text = (ROOT / "environment" / "db" / "schema.sql").read_text(encoding="utf-8")
        for table in ("nodes", "shuttles", "receipts", "charger_sites", "zones", "dispatch_events"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", text)


if __name__ == "__main__":
    unittest.main()
