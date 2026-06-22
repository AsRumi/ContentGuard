import threading
import time

from .mpv_controller import MPVController
from scanner.timeline import TimelineStore


class SkipEngine:
    def __init__(self, controller: MPVController, timeline: TimelineStore, config):
        self._controller = controller
        self._timeline = timeline
        self._config = config
        self._enabled = True
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_skip: tuple[float, float] | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3.0)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def get_last_skip(self) -> tuple[float, float] | None:
        return self._last_skip

    def _run(self):
        poll_ms = float(self._config.player.poll_interval_ms)
        resume_offset = float(self._config.player.resume_offset)
        skip_trigger_window = float(self._config.player.skip_trigger_window)
        poll_sec = poll_ms / 1000.0

        while not self._stop_event.is_set():
            if not self._enabled:
                time.sleep(poll_sec)
                continue

            pos = self._controller.get_position()
            if pos is None:
                time.sleep(poll_sec)
                continue

            look_ahead_pos = pos + skip_trigger_window
            marker = self._timeline.is_in_marker(look_ahead_pos)

            if marker:
                skip_to = marker.end + resume_offset
                self._controller.seek(skip_to)
                print(f"[SKIP] {pos:.1f}s -> skipped to {skip_to:.1f}s (marker {marker.start:.1f}-{marker.end:.1f}s)")
                self._last_skip = (marker.start, marker.end)
                time.sleep(2.0)
            else:
                time.sleep(poll_sec)
