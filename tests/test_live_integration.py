import json
import os
import unittest
import urllib.request
import uuid

LIVE_REQUIRED = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST")
)


@unittest.skipUnless(LIVE_REQUIRED, "live infrastructure not configured")
class LiveIntegrationTests(unittest.TestCase):
    def pg_connection(self):
        import pg8000.dbapi

        return pg8000.dbapi.connect(
            host=os.environ.get("PGHOST", "db"),
            port=int(os.environ.get("PGPORT", "5432")),
            database=os.environ.get("PGDATABASE", "shuttle_lab"),
            user=os.environ.get("PGUSER", "shuttle"),
            password=os.environ.get("PGPASSWORD", "shuttle"),
        )

    def redis_client(self):
        import redis

        return redis.Redis(
            host=os.environ.get("REDIS_HOST", "cache"),
            port=int(os.environ.get("REDIS_PORT", "6379")),
            decode_responses=True,
            socket_connect_timeout=5.0,
            socket_timeout=5.0,
        )

    def scalar(self, connection, sql, params=()):
        cursor = connection.cursor()
        try:
            cursor.execute(sql, params)
            return cursor.fetchone()[0]
        finally:
            cursor.close()

    def test_live_postgres_redis_and_http_end_to_end(self):
        base_url = os.environ.get("API_BASE_URL", "http://api:8080").rstrip("/")

        connection = self.pg_connection()
        try:
            self.assertEqual(int(self.scalar(connection, "SELECT 1")), 1)
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public'"
                )
                tables = {row[0] for row in cursor.fetchall()}
            finally:
                cursor.close()
            for table in ("nodes", "shuttles", "receipts", "charger_sites",
                          "zones", "dispatch_events"):
                self.assertIn(table, tables)
            self.assertGreaterEqual(
                int(self.scalar(connection, "SELECT count(*) FROM nodes")), 5)
            self.assertEqual(
                int(self.scalar(connection, "SELECT count(*) FROM charger_sites")), 5)
            self.assertEqual(
                int(self.scalar(connection, "SELECT count(*) FROM zones")), 2)
            receipts_before = int(
                self.scalar(connection, "SELECT count(*) FROM receipts"))
        finally:
            connection.close()

        client = self.redis_client()
        try:
            self.assertTrue(client.ping())
            commands_before = int(client.info("stats")["total_commands_processed"])
            probe_key = "shuttle:live-probe:" + uuid.uuid4().hex[:12]
            self.assertTrue(client.setex(probe_key, 120, "probe-value"))
            self.assertEqual(client.get(probe_key), "probe-value")
            self.assertGreater(client.ttl(probe_key), 0)
            self.assertEqual(client.sadd(probe_key + ":set", "member-a"), 1)
            self.assertIn("member-a", client.smembers(probe_key + ":set"))
            self.assertEqual(client.delete(probe_key, probe_key + ":set"), 2)
            commands_after = int(client.info("stats")["total_commands_processed"])
            self.assertGreater(commands_after, commands_before)
        finally:
            client.close()

        with urllib.request.urlopen(base_url + "/health", timeout=10) as response:
            self.assertEqual(response.status, 200)
            health = json.loads(response.read().decode("utf-8"))
        self.assertTrue(health["ok"])
        components = {item["name"]: item["ok"] for item in health["components"]}
        self.assertTrue(components["database"])
        self.assertTrue(components["cache"])

        body = json.dumps(
            {"pickup": "n01_01", "dropoff": "n02_01", "passengers": 1}
        ).encode("utf-8")
        request = urllib.request.Request(
            base_url + "/api/v2/dispatch",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            self.assertEqual(response.status, 200)
            result = json.loads(response.read().decode("utf-8"))
        self.assertEqual(result["status"], 200)
        self.assertEqual(result["route_km"], 0.8)
        self.assertEqual(result["surge_multiplier"], 1.5)
        self.assertEqual(result["fare_usd"], 5.07)
        self.assertTrue(result["persisted"])
        self.assertTrue(result["cached"])

        connection = self.pg_connection()
        try:
            receipts_after = int(
                self.scalar(connection, "SELECT count(*) FROM receipts"))
            self.assertGreater(receipts_after, receipts_before)
            stored = self.scalar(
                connection,
                "SELECT count(*) FROM receipts WHERE receipt_id = %s",
                (result["receipt_id"],),
            )
            self.assertEqual(int(stored), 1)
            events = self.scalar(
                connection,
                "SELECT count(*) FROM dispatch_events WHERE receipt_id = %s",
                (result["receipt_id"],),
            )
            self.assertGreaterEqual(int(events), 1)
        finally:
            connection.close()

        client = self.redis_client()
        try:
            receipt_key = "shuttle:receipt:" + result["receipt_id"]
            cached = client.get(receipt_key)
            self.assertIsNotNone(cached)
            self.assertEqual(json.loads(cached)["receipt_id"], result["receipt_id"])
            self.assertGreater(client.ttl(receipt_key), 0)
            self.assertIn(result["shuttle_id"], client.smembers("shuttle:booked"))
        finally:
            client.close()


if __name__ == "__main__":
    unittest.main()
