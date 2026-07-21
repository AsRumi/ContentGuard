import bisect
import re
from dataclasses import dataclass, asdict


@dataclass
class Marker:
    start: float
    end: float
    confidence: float


def _format_timestamp(secs: float) -> str:
    """Whole-second HH:MM:SS, for the human-editable text export."""
    total = int(round(max(0.0, secs)))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def _parse_timestamp(token: str) -> float:
    """Parse HH:MM:SS / MM:SS / SS (optionally with decimals) into seconds."""
    token = token.strip()
    if not token:
        raise ValueError("empty timestamp")
    parts = token.split(':')
    if len(parts) > 3:
        raise ValueError(f"too many ':' in '{token}'")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        raise ValueError(f"non-numeric timestamp '{token}'")
    secs = 0.0
    for n in nums:  # sexagesimal fold: [h,m,s] -> ((h*60)+m)*60+s
        secs = secs * 60 + n
    if secs < 0:
        raise ValueError(f"negative timestamp '{token}'")
    return secs


_CONF_RE = re.compile(r'conf[:=\s]*([0-9]*\.?[0-9]+)', re.IGNORECASE)


def _parse_conf(text: str) -> float:
    match = _CONF_RE.search(text)
    if not match:
        return 1.0
    try:
        return max(0.0, min(1.0, float(match.group(1))))
    except ValueError:
        return 1.0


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

    # ── Human-editable text export/import ──

    def to_txt(self, source_name: str = "") -> str:
        """Serialise markers to an editable plain-text format.

        One marker per line as ``HH:MM:SS --> HH:MM:SS`` with an optional,
        ignored ``(conf: ...)`` note. Comment (`#`) and blank lines are allowed
        so the user can annotate freely before re-importing.
        """
        header = "# ContentGuard timestamps"
        if source_name:
            header += f" for: {source_name}"
        lines = [
            header,
            "# Edit freely, then Import back into ContentGuard.",
            "# Format per line:  HH:MM:SS --> HH:MM:SS",
            "# Lines starting with '#' and blank lines are ignored.",
            "# The trailing '(conf: ...)' is optional and ignored on import.",
            "#",
        ]
        for m in self._markers:
            lines.append(
                f"{_format_timestamp(m.start)} --> {_format_timestamp(m.end)}"
                f"   (conf: {m.confidence:.2f})"
            )
        return "\n".join(lines) + "\n"

    @classmethod
    def from_txt(cls, text: str) -> tuple["TimelineStore", list[str]]:
        """Parse the text format produced by ``to_txt`` (leniently).

        Returns ``(store, errors)`` where ``errors`` describes any skipped lines
        so the UI can report them. Overlapping/out-of-order entries are merged
        and sorted (the skip engine relies on a clean, sorted list); distinct
        non-overlapping markers the user added are preserved as-is.
        """
        store = cls()
        errors: list[str] = []
        for lineno, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith('#'):
                continue
            if '-->' not in line:
                errors.append(f"line {lineno}: missing '-->' ({line})")
                continue
            left, right = line.split('-->', 1)
            left_tokens = left.split()
            right_tokens = right.split()
            if not left_tokens or not right_tokens:
                errors.append(f"line {lineno}: missing a timestamp ({line})")
                continue
            try:
                # Tolerate leading bullets/labels on the left and a trailing
                # conf/comment on the right.
                start = _parse_timestamp(left_tokens[-1])
                end = _parse_timestamp(right_tokens[0])
            except ValueError as e:
                errors.append(f"line {lineno}: {e}")
                continue
            if end <= start:
                errors.append(f"line {lineno}: end is not after start ({line})")
                continue
            store.add_marker(start, end, _parse_conf(right), merge_threshold=0.0)
        return store, errors

    def __len__(self):
        return len(self._markers)
