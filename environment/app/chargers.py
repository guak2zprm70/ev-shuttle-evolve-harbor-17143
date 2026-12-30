"""Depot charger sites and charge session planning."""

from dataclasses import dataclass

from .battery import DEFAULT_PROFILE


@dataclass
class ChargerSite:
    site_id: str
    node_id: str
    plugs: int = 4
    power_kw: float = 50.0
    in_service: bool = True

    def session_minutes(self, from_percent: float, to_percent: float) -> float:
        return DEFAULT_PROFILE.charge_minutes(from_percent, to_percent, self.power_kw)

    def summary(self) -> dict:
        return {
            "site_id": self.site_id,
            "node_id": self.node_id,
            "plugs": self.plugs,
            "power_kw": self.power_kw,
            "in_service": self.in_service,
        }


class ChargerRegistry:
    def __init__(self, sites: list[ChargerSite]):
        self.sites = {site.site_id: site for site in sites}

    @classmethod
    def from_nodes(cls, nodes: list[str]) -> "ChargerRegistry":
        return cls(
            [ChargerSite(f"depot-{index}", node) for index, node in enumerate(nodes)]
        )

    def active_sites(self) -> list[ChargerSite]:
        return [site for site in self.sites.values() if site.in_service]

    def node_ids(self) -> list[str]:
        return [site.node_id for site in self.active_sites()]

    def total_plugs(self) -> int:
        return sum(site.plugs for site in self.active_sites())

    def ranked_from(self, graph, node_id: str) -> list[tuple[ChargerSite, float]]:
        ranked = []
        for site in self.active_sites():
            km = graph.route_km(node_id, site.node_id)
            if km is not None:
                ranked.append((site, km))
        ranked.sort(key=lambda item: (item[1], item[0].site_id))
        return ranked

    def nearest(self, graph, node_id: str) -> tuple[ChargerSite | None, float]:
        ranked = self.ranked_from(graph, node_id)
        if not ranked:
            return None, 0.0
        return ranked[0]

    def set_in_service(self, site_id: str, in_service: bool) -> ChargerSite:
        site = self.sites[site_id]
        site.in_service = in_service
        return site

    def summaries(self) -> list[dict]:
        return [self.sites[key].summary() for key in sorted(self.sites)]


def charge_plan(from_percent: float, target_percent: float, power_kw: float) -> dict:
    minutes = DEFAULT_PROFILE.charge_minutes(from_percent, target_percent, power_kw)
    energy = DEFAULT_PROFILE.soc_to_kwh(target_percent) - DEFAULT_PROFILE.soc_to_kwh(
        from_percent
    )
    return {
        "from_percent": from_percent,
        "target_percent": target_percent,
        "energy_kwh": round(max(0.0, energy), 6),
        "minutes": minutes,
        "power_kw": power_kw,
    }
