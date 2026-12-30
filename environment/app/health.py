"""Readiness reporting for the application and its sidecars."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ComponentStatus:
    name: str
    ok: bool
    detail: str = ""

    def as_dict(self) -> dict:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


def health_report(config, fleet_counts: dict, charger_count: int,
                  live: dict | None = None) -> dict:
    live = live or {}
    database = live.get("database") or {}
    cache = live.get("cache") or {}
    components = [
        ComponentStatus("application", True, config.service_name),
        ComponentStatus("database", bool(database.get("ok", True)),
                        str(database.get("detail", config.db_endpoint()))),
        ComponentStatus("cache", bool(cache.get("ok", True)),
                        str(cache.get("detail", config.cache_endpoint()))),
        ComponentStatus("fleet", fleet_counts.get("total", 0) > 0, str(fleet_counts.get("total", 0))),
        ComponentStatus("chargers", charger_count > 0, str(charger_count)),
    ]
    return {
        "ok": all(component.ok for component in components),
        "service": config.service_name,
        "environment": config.environment_name,
        "versions": [1, 2, 3],
        "components": [component.as_dict() for component in components],
        "fleet": dict(fleet_counts),
    }


def readiness(report: dict) -> tuple[bool, list[str]]:
    failing = [item["name"] for item in report["components"] if not item["ok"]]
    return not failing, failing


def liveness() -> dict:
    return {"ok": True, "probe": "live"}
