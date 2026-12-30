"""Append only dispatch event log with a hash chain over entries."""

import hashlib
import json
from dataclasses import dataclass, field

GENESIS = "0" * 64


def _entry_hash(previous: str, event_type: str, payload: dict) -> str:
    material = previous + event_type + json.dumps(payload, sort_keys=True)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


@dataclass
class EventLog:
    entries: list[dict] = field(default_factory=list)

    def append(self, event_type: str, payload: dict) -> dict:
        previous = self.entries[-1]["hash"] if self.entries else GENESIS
        entry = {
            "sequence": len(self.entries) + 1,
            "event_type": event_type,
            "payload": dict(payload),
            "previous": previous,
            "hash": _entry_hash(previous, event_type, payload),
        }
        self.entries.append(entry)
        return dict(entry)

    def verify_chain(self) -> bool:
        previous = GENESIS
        for entry in self.entries:
            if entry["previous"] != previous:
                return False
            expected = _entry_hash(previous, entry["event_type"], entry["payload"])
            if entry["hash"] != expected:
                return False
            previous = entry["hash"]
        return True

    def count_by_type(self) -> dict:
        counts: dict[str, int] = {}
        for entry in self.entries:
            counts[entry["event_type"]] = counts.get(entry["event_type"], 0) + 1
        return counts

    def latest(self, event_type: str | None = None) -> dict | None:
        for entry in reversed(self.entries):
            if event_type is None or entry["event_type"] == event_type:
                return dict(entry)
        return None

    def export_jsonl(self) -> str:
        return "".join(json.dumps(entry, sort_keys=True) + "\n" for entry in self.entries)
