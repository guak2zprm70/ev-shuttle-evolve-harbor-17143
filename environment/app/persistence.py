"""SQLite backed records for local runs and depot tooling.

The production topology stores the same entities in Postgres. This
adapter keeps the lab self contained with the standard library driver
while exercising real inserts, updates and indexed lookups.
"""

import json
import sqlite3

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
