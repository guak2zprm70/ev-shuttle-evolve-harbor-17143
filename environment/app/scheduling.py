"""Time window bookings for shuttles and depot charge bays."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BookingWindow:
    resource_id: str
    trip_id: str
    start_minute: int
    end_minute: int

    def __post_init__(self):
        if self.end_minute <= self.start_minute:
            raise ValueError("booking window must end after it starts")

    @property
    def duration_minutes(self) -> int:
        return self.end_minute - self.start_minute

    def overlaps(self, other: "BookingWindow") -> bool:
        if self.resource_id != other.resource_id:
            return False
        return self.start_minute < other.end_minute and other.start_minute < self.end_minute

    def contains(self, minute: int) -> bool:
        return self.start_minute <= minute < self.end_minute


class Schedule:
    def __init__(self):
        self.windows: list[BookingWindow] = []

    def conflicts(self, candidate: BookingWindow) -> list[BookingWindow]:
        return [window for window in self.windows if window.overlaps(candidate)]

    def book(self, candidate: BookingWindow) -> BookingWindow:
        if self.conflicts(candidate):
            raise ValueError(f"resource {candidate.resource_id} is busy in that window")
        self.windows.append(candidate)
        self.windows.sort(key=lambda item: (item.resource_id, item.start_minute))
        return candidate

    def cancel(self, trip_id: str) -> int:
        before = len(self.windows)
        self.windows = [window for window in self.windows if window.trip_id != trip_id]
        return before - len(self.windows)

    def windows_for(self, resource_id: str) -> list[BookingWindow]:
        return [window for window in self.windows if window.resource_id == resource_id]

    def is_free(self, resource_id: str, start_minute: int, end_minute: int) -> bool:
        probe = BookingWindow(resource_id, "probe", start_minute, end_minute)
        return not self.conflicts(probe)

    def next_free_minute(self, resource_id: str, earliest: int, duration: int) -> int:
        start = earliest
        while True:
            end = start + duration
            blocking = [
                window
                for window in self.windows_for(resource_id)
                if window.start_minute < end and start < window.end_minute
            ]
            if not blocking:
                return start
            start = max(window.end_minute for window in blocking)

    def utilisation(self, resource_id: str, horizon_minutes: int) -> float:
        if horizon_minutes <= 0:
            raise ValueError("horizon_minutes must be positive")
        booked = sum(window.duration_minutes for window in self.windows_for(resource_id))
        return round(booked / horizon_minutes, 6)
