import os
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")

import numpy as np
from PIL import Image

# Default location for the drop-in NSFW classifier model. Save the downloaded
# ONNX file here (see README). Defaults below match AdamCodd/vit-base-nsfw-detector.
_MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "nsfw.onnx"


class NSFWClassifier:
    """Whole-frame NSFW classifier over an ONNX image-classification model.

    Runs on onnxruntime (CPU) with no PyTorch/transformers dependency. Fully
    parameterised so any of the common HuggingFace NSFW ViT models can be used
    by adjusting config — the defaults target AdamCodd/vit-base-nsfw-detector
    (384px input, mean/std 0.5, output index 1 = "nsfw").
    """

    def __init__(
        self,
        model_path: str = None,
        input_size: int = 384,
        norm_mean: float = 0.5,
        norm_std: float = 0.5,
        nsfw_index: int = 1,
    ):
        import onnxruntime as ort

        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        so.inter_op_num_threads = 1
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL

        self._sess = ort.InferenceSession(
            str(model_path or _MODEL_PATH),
            sess_options=so,
            providers=["CPUExecutionProvider"],
        )
        self._input_name = self._sess.get_inputs()[0].name
        self._size = int(input_size)
        self._mean = np.float32(norm_mean)
        self._std = np.float32(norm_std)
        self._nsfw_index = int(nsfw_index)

    @staticmethod
    def model_available(model_path: str = None) -> bool:
        return Path(model_path or _MODEL_PATH).exists()

    def score(self, image: Image.Image) -> float:
        """Return P(nsfw) in 0..1 for the frame."""
        img = image.convert("RGB").resize((self._size, self._size), Image.BILINEAR)
        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = (arr - self._mean) / self._std
        # HWC -> NCHW
        arr = np.ascontiguousarray(arr.transpose(2, 0, 1)[None])

        logits = self._sess.run(None, {self._input_name: arr})[0][0]
        logits = np.asarray(logits, dtype=np.float64)
        # softmax -> probability
        e = np.exp(logits - logits.max())
        probs = e / e.sum()
        return float(probs[self._nsfw_index])
