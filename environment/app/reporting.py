"""Operational reports over fleet state and completed dispatches."""

import csv
import io

from .battery import fleet_energy_summary


def fleet_report(shuttles) -> dict:
    fleet = list(shuttles)
    available = [shuttle for shuttle in fleet if shuttle.available]
    return {
        "shuttles": len(fleet),
        "available": len(available),
        "ada_available": sum(1 for shuttle in available if shuttle.ada),
        "mean_soc_available": (
            round(sum(s.soc_percent for s in available) / len(available), 3) if available else 0.0
        ),
        "energy": fleet_energy_summary([shuttle.soc_percent for shuttle in fleet]),
    }


def dispatch_report(results: list[dict]) -> dict:
    if not results:
        return {"trips": 0, "fare_total_usd": 0.0, "route_km_total": 0.0, "versions": {}}
    versions: dict[str, int] = {}
    for result in results:
        key = f"v{result['version']}"
        versions[key] = versions.get(key, 0) + 1
    return {
        "trips": len(results),
        "fare_total_usd": round(sum(item["fare_usd"] for item in results), 2),
        "route_km_total": round(sum(item["route_km"] for item in results), 6),
        "mean_fare_usd": round(sum(item["fare_usd"] for item in results) / len(results), 2),
        "versions": versions,
        "charger_legs": sum(1 for item in results if item.get("charger_node")),
    }


def render_fleet_text(report: dict) -> str:
    lines = [
        "fleet report",
        f"shuttles {report['shuttles']}",
        f"available {report['available']}",
        f"ada available {report['ada_available']}",
        f"mean soc available {report['mean_soc_available']}",
    ]
    return "\n".join(lines) + "\n"


def render_dispatch_csv(results: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["receipt_id", "version", "shuttle_id", "route_km", "fare_usd"])
    for result in results:
        writer.writerow(
            [
                result["receipt_id"],
                result["version"],
                result["shuttle_id"],
                result["route_km"],
                result["fare_usd"],
            ]
        )
    return buffer.getvalue()


def top_shuttles(results: list[dict], limit: int = 3) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for result in results:
        counts[result["shuttle_id"]] = counts.get(result["shuttle_id"], 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return ranked[:limit]
