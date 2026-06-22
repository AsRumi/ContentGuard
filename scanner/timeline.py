import bisect
from dataclasses import dataclass, asdict


@dataclass
class Marker:
    start: float
    end: float
    confidence: float


class TimelineStore:
    def __init__(self):
        self._markers: list[Marker] = []

    def add_marker(self, start: float, end: float, confidence: float, merge_threshold: float = 10.0) -> None:
        new_start = start
        new_end = end
        new_conf = confidence

        # Merge with any existing markers that overlap or are within merge_threshold
        to_remove = []
        for i, m in enumerate(self._markers):
            if m.start <= new_end + merge_threshold and m.end >= new_start - merge_threshold:
                new_start = min(new_start, m.start)
                new_end = max(new_end, m.end)
                new_conf = max(new_conf, m.confidence)
                to_remove.append(i)

        for i in reversed(to_remove):
            self._markers.pop(i)

        merged = Marker(start=new_start, end=new_end, confidence=new_conf)
        # Insert in sorted order by start
        starts = [m.start for m in self._markers]
        idx = bisect.bisect_left(starts, merged.start)
        self._markers.insert(idx, merged)

    def get_markers(self) -> list[Marker]:
        return list(self._markers)

    def is_in_marker(self, timestamp: float) -> Marker | None:
        if not self._markers:
            return None
        starts = [m.start for m in self._markers]
        idx = bisect.bisect_right(starts, timestamp) - 1
        if idx >= 0:
            m = self._markers[idx]
            if m.start <= timestamp <= m.end:
                return m
        return None

    def next_marker_after(self, timestamp: float) -> Marker | None:
        starts = [m.start for m in self._markers]
        idx = bisect.bisect_right(starts, timestamp)
        if idx < len(self._markers):
            return self._markers[idx]
        return None

    def clear(self) -> None:
        self._markers.clear()

    def to_dict_list(self) -> list[dict]:
        return [asdict(m) for m in self._markers]

    @classmethod
    def from_dict_list(cls, data: list[dict]) -> "TimelineStore":
        store = cls()
        for d in data:
            store._markers.append(Marker(**d))
        return store

    def __len__(self):
        return len(self._markers)
