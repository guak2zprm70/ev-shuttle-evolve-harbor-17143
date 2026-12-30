"""Process local counters for dispatch outcomes and route shapes."""

from collections import Counter


class MetricsCollector:
    def __init__(self):
        self.dispatches: Counter = Counter()
        self.rejections: Counter = Counter()
        self.route_km_total = 0.0
        self.fare_total_usd = 0.0
        self.approach_km_total = 0.0

    def record_dispatch(self, result: dict) -> None:
        self.dispatches[f"v{result['version']}"] += 1
        self.dispatches["total"] += 1
        self.route_km_total += float(result["route_km"])
        self.approach_km_total += float(result["approach_km"])
        self.fare_total_usd += float(result["fare_usd"])

    def record_rejection(self, code: str) -> None:
        self.rejections[code] += 1
        self.rejections["total"] += 1

    def success_rate(self) -> float:
        attempts = self.dispatches["total"] + self.rejections["total"]
        if attempts == 0:
            return 1.0
        return round(self.dispatches["total"] / attempts, 6)

    def mean_route_km(self) -> float:
        if self.dispatches["total"] == 0:
            return 0.0
        return round(self.route_km_total / self.dispatches["total"], 6)

    def mean_approach_km(self) -> float:
        if self.dispatches["total"] == 0:
            return 0.0
        return round(self.approach_km_total / self.dispatches["total"], 6)

    def snapshot(self) -> dict:
        return {
            "dispatches": dict(sorted(self.dispatches.items())),
            "rejections": dict(sorted(self.rejections.items())),
            "success_rate": self.success_rate(),
            "mean_route_km": self.mean_route_km(),
            "mean_approach_km": self.mean_approach_km(),
            "fare_total_usd": round(self.fare_total_usd, 2),
        }

    def reset(self) -> None:
        self.dispatches.clear()
        self.rejections.clear()
        self.route_km_total = 0.0
        self.fare_total_usd = 0.0
        self.approach_km_total = 0.0
