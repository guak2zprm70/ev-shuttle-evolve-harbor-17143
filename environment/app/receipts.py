"""Trip receipts with deterministic identifiers and replay checks."""

import hashlib
import json

from .errors import DispatchError
from .pricing import fare_usd

RECEIPT_ID_LENGTH = 16


def receipt_id_for(core: dict) -> str:
    encoded = json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:RECEIPT_ID_LENGTH]


class ReceiptStore:
    def __init__(self):
        self.records: dict[str, dict] = {}

    def issue(self, core: dict, result: dict) -> str:
        receipt_id = receipt_id_for(core)
        stored = dict(result)
        stored["receipt_id"] = receipt_id
        self.records[receipt_id] = stored
        return receipt_id

    def get(self, receipt_id: str) -> dict:
        stored = self.records.get(receipt_id)
        if stored is None:
            raise DispatchError(404, "unknown_receipt")
        return dict(stored)

    def replay(self, receipt_id: str) -> dict:
        stored = self.get(receipt_id)
        recomputed = fare_usd(stored["route_km"], stored["surge_multiplier"])
        return {
            "receipt_id": receipt_id,
            "fare_usd": stored["fare_usd"],
            "recomputed_fare_usd": recomputed,
            "drift_usd": round(recomputed - stored["fare_usd"], 2),
        }

    def count(self) -> int:
        return len(self.records)

    def total_fares_usd(self) -> float:
        return round(sum(record["fare_usd"] for record in self.records.values()), 2)

    def by_shuttle(self, shuttle_id: str) -> list[dict]:
        return [
            dict(record)
            for record in self.records.values()
            if record.get("shuttle_id") == shuttle_id
        ]

    def export_json(self) -> str:
        ordered = [self.records[key] for key in sorted(self.records)]
        return json.dumps(ordered, sort_keys=True)
