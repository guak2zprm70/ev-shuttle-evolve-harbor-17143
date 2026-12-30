"""Dispatch records in Postgres, with a SQLite mode for offline runs.

When PGHOST is present in the environment the PostgresRepository below
connects to a real PostgreSQL server through pg8000.dbapi and runs SQL
in transactions. The SQLite ShuttleRepository serves offline unit runs
where no database host is configured, exercising the same insert,
update and indexed lookup shapes against local tables.
"""

import json
import os
import sqlite3

try:
    import pg8000.dbapi
except ImportError:  # pragma: no cover - exercised only without the driver
    pg8000 = None

DDL = [
    """
    CREATE TABLE IF NOT EXISTS shuttle_state (
        shuttle_id TEXT PRIMARY KEY,
        node_id TEXT NOT NULL,
        soc_percent REAL NOT NULL,
        ada INTEGER NOT NULL DEFAULT 0,
        capacity INTEGER NOT NULL DEFAULT 8,
        available INTEGER NOT NULL DEFAULT 1
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS trip_receipt (
        receipt_id TEXT PRIMARY KEY,
        shuttle_id TEXT NOT NULL,
        version INTEGER NOT NULL,
        fare_usd REAL NOT NULL,
        payload TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS trip_receipt_shuttle ON trip_receipt (shuttle_id)",
    """
    CREATE TABLE IF NOT EXISTS dispatch_event (
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT NOT NULL,
        payload TEXT NOT NULL
    )
    """,
]


class ShuttleRepository:
    def __init__(self, location: str = ":memory:"):
        self.connection = sqlite3.connect(location)
        self.connection.row_factory = sqlite3.Row
        for statement in DDL:
            self.connection.execute(statement)
        self.connection.commit()

    def upsert_shuttle(self, shuttle) -> None:
        self.connection.execute(
            "INSERT INTO shuttle_state VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(shuttle_id) DO UPDATE SET node_id=excluded.node_id, "
            "soc_percent=excluded.soc_percent, ada=excluded.ada, "
            "capacity=excluded.capacity, available=excluded.available",
            (
                shuttle.shuttle_id,
                shuttle.node_id,
                shuttle.soc_percent,
                int(shuttle.ada),
                shuttle.capacity,
                int(shuttle.available),
            ),
        )
        self.connection.commit()

    def shuttle_row(self, shuttle_id: str) -> dict | None:
        row = self.connection.execute(
            "SELECT * FROM shuttle_state WHERE shuttle_id = ?", (shuttle_id,)
        ).fetchone()
        return None if row is None else dict(row)

    def available_count(self) -> int:
        row = self.connection.execute(
            "SELECT COUNT(*) AS n FROM shuttle_state WHERE available = 1"
        ).fetchone()
        return int(row["n"])

    def save_receipt(self, result: dict) -> None:
        self.connection.execute(
            "INSERT OR REPLACE INTO trip_receipt VALUES (?, ?, ?, ?, ?)",
            (
                result["receipt_id"],
                result["shuttle_id"],
                result["version"],
                result["fare_usd"],
                json.dumps(result, sort_keys=True),
            ),
        )
        self.connection.commit()

    def receipt_payload(self, receipt_id: str) -> dict | None:
        row = self.connection.execute(
            "SELECT payload FROM trip_receipt WHERE receipt_id = ?", (receipt_id,)
        ).fetchone()
        return None if row is None else json.loads(row["payload"])

    def record_event(self, event_type: str, payload: dict) -> int:
        cursor = self.connection.execute(
            "INSERT INTO dispatch_event (event_type, payload) VALUES (?, ?)",
            (event_type, json.dumps(payload, sort_keys=True)),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def event_count(self, event_type: str | None = None) -> int:
        if event_type is None:
            row = self.connection.execute("SELECT COUNT(*) AS n FROM dispatch_event").fetchone()
        else:
            row = self.connection.execute(
                "SELECT COUNT(*) AS n FROM dispatch_event WHERE event_type = ?", (event_type,)
            ).fetchone()
        return int(row["n"])

    def close(self) -> None:
        self.connection.close()


def postgres_settings(environ=None) -> dict:
    values = dict(os.environ if environ is None else environ)
    return {
        "host": values.get("PGHOST", ""),
        "port": int(values.get("PGPORT", "5432")),
        "database": values.get("PGDATABASE", "shuttle_lab"),
        "user": values.get("PGUSER", "shuttle"),
        "password": values.get("PGPASSWORD", "shuttle"),
    }


class PostgresRepository:
    """Real PostgreSQL access through pg8000.dbapi.

    Every caller closes the repository in a finally block. Writes run
    inside one transaction per public method and commit on success.
    """

    def __init__(self, environ=None):
        settings = postgres_settings(environ)
        if not settings["host"]:
            raise ValueError("PGHOST is required for PostgresRepository")
        if pg8000 is None:
            raise RuntimeError("pg8000 driver is required when PGHOST is set")
        self.settings = settings
        self.connection = pg8000.dbapi.connect(
            host=settings["host"],
            port=settings["port"],
            database=settings["database"],
            user=settings["user"],
            password=settings["password"],
        )

    def _run(self, sql: str, params: tuple = (), fetch: str = "none"):
        cursor = self.connection.cursor()
        try:
            cursor.execute(sql, params)
            if fetch == "one":
                return cursor.fetchone()
            if fetch == "all":
                return cursor.fetchall()
            return None
        finally:
            cursor.close()

    def ping(self) -> bool:
        row = self._run("SELECT 1", fetch="one")
        return bool(row and int(row[0]) == 1)

    def table_names(self) -> list[str]:
        rows = self._run(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' ORDER BY table_name",
            fetch="all",
        )
        return [str(row[0]) for row in rows]

    def row_count(self, table: str) -> int:
        allowed = {"nodes", "shuttles", "receipts", "charger_sites", "zones",
                   "dispatch_events", "road_edges", "booking_windows"}
        if table not in allowed:
            raise ValueError(f"unknown table {table}")
        return int(self._run(f"SELECT count(*) FROM {table}", fetch="one")[0])

    def ensure_node(self, node_id: str, x_km: float = 0.0, y_km: float = 0.0) -> None:
        self._run(
            "INSERT INTO nodes (node_id, x_km, y_km) VALUES (%s, %s, %s) "
            "ON CONFLICT (node_id) DO NOTHING",
            (node_id, float(x_km), float(y_km)),
        )

    def upsert_shuttle(self, shuttle_id: str, node_id: str, soc_percent: float,
                       ada: bool, capacity: int, available: bool) -> None:
        self.ensure_node(node_id)
        self._run(
            "INSERT INTO shuttles (shuttle_id, node_id, soc_percent, ada, "
            "capacity, available) VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (shuttle_id) DO UPDATE SET node_id = EXCLUDED.node_id, "
            "soc_percent = EXCLUDED.soc_percent, ada = EXCLUDED.ada, "
            "capacity = EXCLUDED.capacity, available = EXCLUDED.available, "
            "updated_at = now()",
            (shuttle_id, node_id, float(soc_percent), bool(ada),
             int(capacity), bool(available)),
        )

    def save_dispatch(self, result: dict, shuttle_snapshot: dict | None = None) -> None:
        snapshot = shuttle_snapshot or {}
        self.ensure_node(str(result["pickup"]))
        self.ensure_node(str(result["dropoff"]))
        if result.get("charger_node"):
            self.ensure_node(str(result["charger_node"]))
        self.upsert_shuttle(
            str(result["shuttle_id"]),
            str(snapshot.get("node_id", result["pickup"])),
            float(snapshot.get("soc_percent", result.get("final_soc_percent") or 50.0)),
            bool(result.get("ada", snapshot.get("ada", False))),
            int(snapshot.get("capacity", 8)),
            bool(snapshot.get("available", False)),
        )
        self._run(
            "INSERT INTO receipts (receipt_id, version, shuttle_id, pickup, "
            "dropoff, passengers, wheelchair, route_km, approach_km, fare_usd, "
            "surge_multiplier, charger_node, charger_km, final_soc_percent, "
            "detour_ratio) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
            "%s, %s, %s, %s, %s) ON CONFLICT (receipt_id) DO NOTHING",
            (
                str(result["receipt_id"]), int(result["version"]),
                str(result["shuttle_id"]), str(result["pickup"]),
                str(result["dropoff"]), int(result.get("passengers", 1)),
                bool(result.get("wheelchair", False)),
                float(result["route_km"]), float(result.get("approach_km", 0.0)),
                float(result["fare_usd"]), float(result.get("surge_multiplier", 1.0)),
                result.get("charger_node"), float(result.get("charger_km", 0.0)),
                result.get("final_soc_percent"), result.get("detour_ratio"),
            ),
        )
        self._run(
            "INSERT INTO dispatch_events (event_type, shuttle_id, receipt_id, "
            "payload) VALUES (%s, %s, %s, %s::jsonb)",
            ("dispatch_booked", str(result["shuttle_id"]),
             str(result["receipt_id"]), json.dumps(result, sort_keys=True)),
        )
        self.connection.commit()

    def receipt_row(self, receipt_id: str):
        row = self._run(
            "SELECT receipt_id, shuttle_id, fare_usd FROM receipts "
            "WHERE receipt_id = %s",
            (receipt_id,),
            fetch="one",
        )
        if row is None:
            return None
        return {"receipt_id": row[0], "shuttle_id": row[1],
                "fare_usd": float(row[2])}

    def close(self) -> None:
        if self.connection is not None:
            try:
                self.connection.close()
            finally:
                self.connection = None

    def __enter__(self) -> "PostgresRepository":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def postgres_health(environ=None) -> dict:
    settings = postgres_settings(environ)
    if not settings["host"]:
        return {"ok": True, "live": False, "detail": "sqlite mode, PGHOST unset"}
    repo = PostgresRepository(environ)
    try:
        return {
            "ok": repo.ping(),
            "live": True,
            "detail": f"{settings['host']}:{settings['port']}/{settings['database']}",
        }
    finally:
        repo.close()


def persist_dispatch(result: dict, shuttle_snapshot: dict | None = None,
                     environ=None) -> dict:
    settings = postgres_settings(environ)
    if not settings["host"]:
        return {"persisted": False, "live": False}
    repo = PostgresRepository(environ)
    try:
        repo.save_dispatch(result, shuttle_snapshot)
        return {
            "persisted": True,
            "live": True,
            "receipts": repo.row_count("receipts"),
        }
    finally:
        repo.close()


def postgres_summary(environ=None) -> dict:
    settings = postgres_settings(environ)
    if not settings["host"]:
        return {"mode": "sqlite", "live": False, "tables": []}
    repo = PostgresRepository(environ)
    try:
        tables = repo.table_names()
        counts = {}
        for table in ("nodes", "shuttles", "receipts", "charger_sites",
                      "zones", "dispatch_events"):
            counts[table] = repo.row_count(table) if table in tables else 0
        return {
            "mode": "postgres",
            "live": True,
            "host": settings["host"],
            "database": settings["database"],
            "tables": tables,
            "row_counts": counts,
        }
    finally:
        repo.close()
