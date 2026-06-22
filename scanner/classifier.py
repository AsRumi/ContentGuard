import os
import tempfile

os.environ["OMP_NUM_THREADS"] = "2"

from PIL import Image

# Labels from nudenet 3.4.2 that indicate explicit content worth skipping.
_EXPLICIT_LABELS = {
    "FEMALE_GENITALIA_EXPOSED",
    "MALE_GENITALIA_EXPOSED",
    "FEMALE_BREAST_EXPOSED",
    "BUTTOCKS_EXPOSED",
    "ANUS_EXPOSED",
}


class ContentClassifier:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init_classifier()
        return cls._instance

    def _init_classifier(self):
        try:
            from nudenet import NudeDetector
            self._detector = NudeDetector()
        except Exception as e:
            raise RuntimeError(
                f"Failed to load NudeDetector. Ensure nudenet is installed and "
                f"internet is available for first-run model download (~90MB). Error: {e}"
            )

    def score(self, image: Image.Image) -> float:
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
            tmp_path = tmp.name
        try:
            image.save(tmp_path, 'JPEG')
            detections = self._detector.detect(tmp_path)
            # Each detection: {"class": str, "score": float, "box": [...]}
            # Return the max score among explicit-label detections, 0.0 if none.
            max_score = 0.0
            for det in detections:
                if det.get("class") in _EXPLICIT_LABELS:
                    max_score = max(max_score, float(det.get("score", 0.0)))
            return max_score
        except Exception as e:
            print(f"[WARNING] Classification failed: {e}")
            return 0.0
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    def score_batch(self, images: list[Image.Image]) -> list[float]:
        return [self.score(img) for img in images]
