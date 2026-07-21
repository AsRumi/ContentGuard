import os
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "2"

import cv2
import numpy as np
from PIL import Image

# Labels from nudenet 3.4.2 that indicate explicit content worth skipping.
_EXPLICIT_LABELS = {
    "FEMALE_GENITALIA_EXPOSED",
    "MALE_GENITALIA_EXPOSED",
    "FEMALE_BREAST_EXPOSED",
    "BUTTOCKS_EXPOSED",
    "ANUS_EXPOSED",
}

# Optional higher-accuracy detector. If this file is present it is used instead
# of the bundled 320n nano model. Download instructions are in the README.
_MODEL_640 = Path(__file__).resolve().parent.parent / "models" / "640m.onnx"

# Skin-signal defaults, used if the corresponding keys are absent from config.
_DEFAULT_SKIN_DETECTION = True
_DEFAULT_SKIN_FRACTION_TRIGGER = 0.40

# NSFW-classifier defaults (target AdamCodd/vit-base-nsfw-detector).
_DEFAULT_NSFW_ENABLED = True
_DEFAULT_NSFW_THRESHOLD = 0.50
_DEFAULT_NSFW_INPUT_SIZE = 384
_DEFAULT_NSFW_NORM_MEAN = 0.5
_DEFAULT_NSFW_NORM_STD = 0.5
_DEFAULT_NSFW_INDEX = 1


def _as_bool(value, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in ("true", "1", "yes", "on")


class ContentClassifier:
    _instance = None

    def __new__(cls, config=None):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init_classifier(config)
        return cls._instance

    def _init_classifier(self, config):
        # --- Skin-exposure signal settings ---
        # nudenet only reports named exposed parts; it cannot express "a large
        # area of bare skin is showing". We add a complementary OpenCV skin
        # measure so sex scenes / near-nudity / hard-to-detect genitalia (which
        # are mostly skin) still trigger a skip. See score() for how the two
        # signals combine.
        skin_detection = _DEFAULT_SKIN_DETECTION
        skin_trigger = _DEFAULT_SKIN_FRACTION_TRIGGER
        if config is not None:
            try:
                skin_detection = _as_bool(
                    config.scanner.skin_detection, _DEFAULT_SKIN_DETECTION
                )
            except AttributeError:
                pass
            try:
                skin_trigger = float(config.scanner.skin_fraction_trigger)
            except (AttributeError, ValueError):
                pass
        self._skin_detection = skin_detection
        self._skin_trigger = max(0.01, min(1.0, skin_trigger))

        # --- NSFW whole-frame classifier settings ---
        nsfw_enabled = _DEFAULT_NSFW_ENABLED
        nsfw_threshold = _DEFAULT_NSFW_THRESHOLD
        nsfw_input_size = _DEFAULT_NSFW_INPUT_SIZE
        nsfw_mean = _DEFAULT_NSFW_NORM_MEAN
        nsfw_std = _DEFAULT_NSFW_NORM_STD
        nsfw_index = _DEFAULT_NSFW_INDEX
        if config is not None:
            try:
                nsfw_enabled = _as_bool(config.nsfw.enabled, _DEFAULT_NSFW_ENABLED)
            except AttributeError:
                pass
            try:
                nsfw_threshold = float(config.nsfw.threshold)
            except (AttributeError, ValueError):
                pass
            try:
                nsfw_input_size = int(config.nsfw.input_size)
            except (AttributeError, ValueError):
                pass
            try:
                nsfw_mean = float(config.nsfw.norm_mean)
            except (AttributeError, ValueError):
                pass
            try:
                nsfw_std = float(config.nsfw.norm_std)
            except (AttributeError, ValueError):
                pass
            try:
                nsfw_index = int(config.nsfw.nsfw_index)
            except (AttributeError, ValueError):
                pass
        self._nsfw_threshold = max(0.01, min(1.0, nsfw_threshold))
        self._nsfw = None

        try:
            from nudenet import NudeDetector
            if _MODEL_640.exists():
                self._detector = NudeDetector(
                    model_path=str(_MODEL_640), inference_resolution=640
                )
                print(f"[CLASSIFIER] Using high-accuracy model: {_MODEL_640.name} (640px)")
            else:
                self._detector = NudeDetector()  # bundled 320n nano model
                print("[CLASSIFIER] Using bundled 320n nano model (place models/640m.onnx for better accuracy)")
        except Exception as e:
            raise RuntimeError(
                f"Failed to load NudeDetector. Ensure nudenet is installed and "
                f"internet is available for first-run model download (~90MB). Error: {e}"
            )

        if self._skin_detection:
            print(f"[CLASSIFIER] Skin-exposure signal ON (trigger at {self._skin_trigger:.0%} bare skin)")

        # Load the optional NSFW whole-frame classifier. Like the 640m model it
        # is a user-supplied drop-in: enabled in config + file present in models/.
        if nsfw_enabled:
            from .nsfw_classifier import NSFWClassifier
            if NSFWClassifier.model_available():
                try:
                    self._nsfw = NSFWClassifier(
                        input_size=nsfw_input_size,
                        norm_mean=nsfw_mean,
                        norm_std=nsfw_std,
                        nsfw_index=nsfw_index,
                    )
                    print(
                        f"[CLASSIFIER] NSFW classifier ON "
                        f"({nsfw_input_size}px, threshold {self._nsfw_threshold:.2f})"
                    )
                except Exception as e:
                    print(f"[WARNING] NSFW classifier failed to load, skipping it: {e}")
                    self._nsfw = None
            else:
                print("[CLASSIFIER] NSFW classifier enabled but models/nsfw.onnx not found — skipping (see README)")

    def _nsfw_score(self, image: Image.Image) -> float:
        """Map P(nsfw) to a 0..1 score with a knee at the threshold, matching
        the skin signal's scaling so the shared two-stage thresholds still apply."""
        if self._nsfw is None:
            return 0.0
        prob = self._nsfw.score(image)
        if prob >= self._nsfw_threshold:
            return 0.95
        return min(0.28, (prob / self._nsfw_threshold) * 0.28)

    def _skin_fraction(self, bgr: np.ndarray) -> float:
        """Fraction (0..1) of the frame that is bare skin.

        Uses an intersection of a YCrCb and an HSV skin mask, which is far more
        robust to warm backgrounds (sand, wood, lighting) than either alone.
        """
        ycrcb = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
        mask_ycrcb = cv2.inRange(
            ycrcb, np.array([0, 133, 77]), np.array([255, 173, 127])
        )

        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        # Skin hues wrap around red, so cover both ends of the H range.
        mask_hsv = cv2.bitwise_or(
            cv2.inRange(hsv, np.array([0, 15, 40]), np.array([25, 170, 255])),
            cv2.inRange(hsv, np.array([160, 15, 40]), np.array([180, 170, 255])),
        )

        mask = cv2.bitwise_and(mask_ycrcb, mask_hsv)
        return float(np.count_nonzero(mask)) / float(mask.size)

    def _skin_score(self, bgr: np.ndarray) -> float:
        """Map skin fraction to a 0..1 score with a sharp knee at the trigger.

        Below the trigger the score stays low so it can't flag normal scenes
        (faces, bare arms); at/above the trigger it jumps high so it clears the
        confirm threshold cleanly. This keeps the skin signal on the same scale
        as the nudenet score so the existing two-stage thresholds still apply.
        """
        frac = self._skin_fraction(bgr)
        if frac >= self._skin_trigger:
            return 0.95
        # Gentle ramp below the trigger (peaks just under the sweep threshold),
        # so the sweep only actually flags once real "lots of skin" is present.
        return min(0.28, (frac / self._skin_trigger) * 0.28)

    def score(self, image: Image.Image) -> float:
        try:
            # nudenet accepts numpy arrays directly and expects BGR channel order
            # (the same layout cv2.imread produces). PIL gives us RGB, so reverse
            # the channel axis. Passing the array avoids a lossy JPEG round-trip
            # and the disk I/O of a temp file per frame.
            rgb = np.asarray(image.convert("RGB"))
            bgr = np.ascontiguousarray(rgb[:, :, ::-1])

            # Signals are evaluated cheapest-first so we can short-circuit the
            # expensive NSFW ViT once a frame is already clearly flagged. Any
            # single signal firing is enough (OR / max logic).

            # Signal 2: large area of bare skin (near-free, milliseconds).
            skin_score = self._skin_score(bgr) if self._skin_detection else 0.0
            if skin_score >= 0.95:
                return skin_score

            # Signal 1: nudenet exposed-part detection (precise, ~100s of ms).
            detections = self._detector.detect(bgr)
            # Each detection: {"class": str, "score": float, "box": [...]}
            nude_score = 0.0
            for det in detections:
                if det.get("class") in _EXPLICIT_LABELS:
                    nude_score = max(nude_score, float(det.get("score", 0.0)))
            if nude_score >= 0.95:
                return nude_score

            # Signal 3: whole-frame NSFW classifier (the expensive one). Only
            # reached when the cheaper signals didn't already flag the frame.
            nsfw_score = self._nsfw_score(image)

            return max(nude_score, skin_score, nsfw_score)
        except Exception as e:
            print(f"[WARNING] Classification failed: {e}")
            return 0.0

    def score_batch(self, images: list[Image.Image]) -> list[float]:
        return [self.score(img) for img in images]
