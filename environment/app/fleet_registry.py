"""In memory fleet registry with booking state transitions."""

from .battery import fleet_energy_summary
from .errors import DispatchError
from .fleet_matcher import Shuttle


class FleetRegistry:
    def __init__(self, shuttles: list[Shuttle]):
        self.by_id: dict[str, Shuttle] = {}
        for shuttle in shuttles:
            self.add(shuttle)

    def add(self, shuttle: Shuttle) -> None:
        if shuttle.shuttle_id in self.by_id:
            raise ValueError(f"duplicate shuttle id {shuttle.shuttle_id}")
        if shuttle.capacity < 1:
            raise ValueError("shuttle capacity must be positive")
        if not 0.0 <= shuttle.soc_percent <= 100.0:
            raise ValueError("soc_percent must sit between 0 and 100")
        self.by_id[shuttle.shuttle_id] = shuttle

    def get(self, shuttle_id: str) -> Shuttle:
        shuttle = self.by_id.get(shuttle_id)
        if shuttle is None:
            raise DispatchError(404, "unknown_shuttle")
        return shuttle

    def all(self) -> list[Shuttle]:
        return [self.by_id[key] for key in sorted(self.by_id)]

    def available(self, passengers: int = 1) -> list[Shuttle]:
        return [shuttle for shuttle in self.by_id.values() if shuttle.can_carry(passengers)]

    def accessible(self, passengers: int = 1) -> list[Shuttle]:
        return [shuttle for shuttle in self.available(passengers) if shuttle.ada]

    def book(self, shuttle: Shuttle) -> None:
        if not shuttle.available:
            raise DispatchError(409, "no_shuttle_available")
        shuttle.available = False

    def release(self, shuttle_id: str, node_id: str | None = None) -> Shuttle:
        shuttle = self.get(shuttle_id)
        shuttle.available = True
        if node_id is not None:
            shuttle.node_id = node_id
        return shuttle

    def relocate(self, shuttle_id: str, node_id: str, soc_percent: float | None = None) -> Shuttle:
        shuttle = self.get(shuttle_id)
        shuttle.node_id = node_id
        if soc_percent is not None:
            shuttle.soc_percent = max(0.0, min(100.0, float(soc_percent)))
        return shuttle

    def counts(self) -> dict:
        fleet = self.all()
        return {
            "total": len(fleet),
            "available": sum(1 for shuttle in fleet if shuttle.available),
            "booked": sum(1 for shuttle in fleet if not shuttle.available),
            "ada_total": sum(1 for shuttle in fleet if shuttle.ada),
            "ada_available": sum(1 for shuttle in fleet if shuttle.ada and shuttle.available),
            "seats_available": sum(s.capacity for s in fleet if s.available),
        }

    def snapshot(self) -> list[dict]:
        return [shuttle.snapshot() for shuttle in self.all()]

    def energy_summary(self) -> dict:
        return fleet_energy_summary([shuttle.soc_percent for shuttle in self.all()])
