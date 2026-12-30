"""Battery pack model used by fleet planning and depot operations."""

from dataclasses import dataclass

PACK_CAPACITY_KWH = 75.0
CONSUMPTION_KWH_PER_KM = 0.60
SOC_PER_KM = 0.8
RESERVE_PERCENT = 15.0
CHARGER_TRIGGER_PERCENT = 30.0
FAST_CHARGE_KW = 120.0
DEPOT_CHARGE_KW = 50.0


@dataclass(frozen=True)
class BatteryProfile:
    capacity_kwh: float = PACK_CAPACITY_KWH
    consumption_kwh_per_km: float = CONSUMPTION_KWH_PER_KM

    def soc_to_kwh(self, soc_percent: float) -> float:
        return round(self.capacity_kwh * soc_percent / 100.0, 6)

    def kwh_to_soc(self, energy_kwh: float) -> float:
        return round(100.0 * energy_kwh / self.capacity_kwh, 6)

    def energy_for_km(self, km: float) -> float:
        return round(km * self.consumption_kwh_per_km, 6)

    def soc_drop_for_km(self, km: float) -> float:
        return round(km * SOC_PER_KM, 6)

    def range_km(self, soc_percent: float, floor_percent: float = 0.0) -> float:
        usable = max(0.0, soc_percent - floor_percent)
        return round(usable / SOC_PER_KM, 6)

    def charge_minutes(
        self, from_percent: float, to_percent: float, power_kw: float = DEPOT_CHARGE_KW
    ) -> float:
        if power_kw <= 0:
            raise ValueError("power_kw must be positive")
        needed = max(0.0, self.soc_to_kwh(to_percent) - self.soc_to_kwh(from_percent))
        return round(60.0 * needed / power_kw, 6)


DEFAULT_PROFILE = BatteryProfile()


def soc_after(soc_percent: float, km: float) -> float:
    return round(soc_percent - km * SOC_PER_KM, 6)


def soc_band(soc_percent: float) -> str:
    """Coarse charge band for dispatcher dashboards and depot queues."""
    if soc_percent >= 80.0:
        return "full"
    if soc_percent >= 50.0:
        return "steady"
    if soc_percent >= CHARGER_TRIGGER_PERCENT:
        return "working"
    if soc_percent >= RESERVE_PERCENT:
        return "low"
    return "critical"


def can_cover(soc_percent: float, km: float, floor_percent: float = RESERVE_PERCENT) -> bool:
    return soc_after(soc_percent, km) + 1e-9 >= floor_percent


def fleet_energy_summary(soc_values: list[float]) -> dict:
    if not soc_values:
        return {"count": 0, "mean_soc": 0.0, "min_soc": 0.0, "bands": {}}
    bands: dict[str, int] = {}
    for value in soc_values:
        bands[soc_band(value)] = bands.get(soc_band(value), 0) + 1
    return {
        "count": len(soc_values),
        "mean_soc": round(sum(soc_values) / len(soc_values), 3),
        "min_soc": min(soc_values),
        "max_soc": max(soc_values),
        "bands": bands,
        "total_kwh": round(sum(DEFAULT_PROFILE.soc_to_kwh(v) for v in soc_values), 3),
    }
