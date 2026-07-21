import threading
import time

from .frame_extractor import FrameExtractor
from .classifier import ContentClassifier
from .timeline import TimelineStore


class ScanWorker:
    def __init__(self, file_path: str, timeline: TimelineStore, config):
        self._file_path = file_path
        self._timeline = timeline
        self._config = config
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._progress: float = 0.0
        self._scan_head: float = 0.0
        self._done: bool = False
        self._error: str | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._done = False
        self._progress = 0.0
        self._scan_head = 0.0
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5.0)

    def get_progress(self) -> float:
        return self._progress

    def get_scan_head(self) -> float:
        return self._scan_head

    def is_done(self) -> bool:
        return self._done

    def get_error(self) -> str | None:
        return self._error

    def _run(self):
        sweep_interval = float(self._config.scanner.sweep_interval)
        sweep_threshold = float(self._config.scanner.sweep_threshold)
        confirm_threshold = float(self._config.scanner.confirm_threshold)
        skip_duration = float(self._config.player.skip_duration)

        try:
            extractor = FrameExtractor(self._file_path)
            print(f"[SCANNER] FrameExtractor opened: {self._file_path}")
            classifier = ContentClassifier(self._config)
            print("[SCANNER] Classifier ready.")
            D = extractor.get_duration()
            print(f"[SCANNER] Duration = {D:.1f}s")

            if D <= 0:
                print("[ERROR] Could not determine video duration.")
                self._error = "Could not determine video duration (file may be unsupported or corrupt)."
                self._done = True
                return

            ts = 0.0
            while ts <= D:
                if self._stop_event.is_set():
                    break

                frame = extractor.get_frame(ts)
                if frame is None:
                    self._scan_head = ts
                    self._progress = min(ts / D, 1.0)
                    ts += sweep_interval
                    continue

                score = classifier.score(frame)

                if score > sweep_threshold:
                    marker_start = max(0.0, ts - (sweep_interval - 1))

                    confirmed = []
                    check_ts = ts
                    while check_ts <= D:
                        if self._stop_event.is_set():
                            break
                        cframe = extractor.get_frame(check_ts)
                        if cframe is None:
                            break
                        cscore = classifier.score(cframe)
                        if cscore > confirm_threshold:
                            confirmed.append((check_ts, cscore))
                            check_ts += skip_duration
                        else:
                            break

                    if confirmed and not self._stop_event.is_set():
                        marker_end = max(t for t, _ in confirmed)
                        confidence = max(s for _, s in confirmed)
                        self._timeline.add_marker(marker_start, marker_end, confidence, merge_threshold=skip_duration)
                        print(f"[MARKER] {marker_start:.1f}s -> {marker_end:.1f}s  conf={confidence:.2f}")
                        ts = marker_end + sweep_interval
                        self._scan_head = ts
                        self._progress = min(ts / D, 1.0)
                        continue

                # print(f"[SCANNER] {ts:.1f}s / {D:.1f}s — score {score:.2f}")
                print(f"[SCANNER] {time.strftime('%H:%M:%S', time.gmtime(ts))} / {time.strftime('%H:%M:%S', time.gmtime(D))} — score {score:.2f}")
                self._scan_head = ts
                self._progress = min(ts / D, 1.0)
                ts += sweep_interval

            extractor.close()
        except Exception as e:
            print(f"[ERROR] ScanWorker crashed: {e}")
            self._error = str(e)

        self._progress = 1.0
        self._done = True
        print("[SCANNER] Scan complete.")
