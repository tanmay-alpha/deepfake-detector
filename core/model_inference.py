from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from PIL import Image


@dataclass(slots=True)
class InferenceResult:
    """Model inference output probabilities and confidence."""

    fake_probability: float
    real_probability: float
    confidence: float
    predicted_label: str


class EfficientNetB4Inferencer:
    """
    Load a pretrained SOTA HuggingFace Deepfake model.
    (Kept name EfficientNetB4Inferencer for backwards API compatibility with main_window.py).
    """

    def __init__(
        self,
        weights_path: Path,
        device: str = "auto",
        fake_class_index: int = 1,
    ) -> None:
        self.weights_path = weights_path
        self.requested_device = device
        
        self.model: Optional[Any] = None
        self.processor: Optional[Any] = None
        self.torch_device: Optional[Any] = None
        self._torch: Optional[Any] = None

    def _ensure_runtime(self) -> None:
        if self._torch is not None and self.model is not None:
            return

        try:
            import torch  # type: ignore
            from transformers import AutoImageProcessor, AutoModelForImageClassification  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "PyTorch or Transformers runtime is unavailable. Ensure transformers is installed."
            ) from exc

        self._torch = torch
        
        requested = str(self.requested_device).lower().strip()
        if requested in ("auto", "cuda") and torch.cuda.is_available():
            self.torch_device = torch.device("cuda")
            torch.backends.cudnn.benchmark = True
        else:
            self.torch_device = torch.device("cpu")

        # Load SOTA HuggingFace Deepfake model instead of broken EfficientNet weights
        # We use dima806/deepfake_vs_real_image_detection which is highly accurate.
        model_name = "dima806/deepfake_vs_real_image_detection"
        self.processor = AutoImageProcessor.from_pretrained(model_name)
        self.model = AutoModelForImageClassification.from_pretrained(model_name).to(self.torch_device)
        self.model.eval()

    def predict(self, image_path: Path) -> InferenceResult:
        """Return fake/real probabilities and confidence."""
        self._ensure_runtime()

        assert self._torch is not None
        assert self.model is not None
        assert self.processor is not None
        assert self.torch_device is not None

        try:
            with Image.open(image_path) as image:
                rgb_image = image.convert("RGB")
        except Exception as e:
            return InferenceResult(0.0, 0.0, 0.0, f"error: {e}")

        inputs = self.processor(images=rgb_image, return_tensors="pt").to(self.torch_device)

        with self._torch.no_grad():
            if self.torch_device.type == "cuda":
                with self._torch.autocast(device_type="cuda", dtype=self._torch.float16):
                    outputs = self.model(**inputs)
            else:
                outputs = self.model(**inputs)
        
        # dima806 model output mapping: {0: 'Real', 1: 'Fake'}
        logits = outputs.logits
        probabilities = self._torch.softmax(logits, dim=-1).squeeze().tolist()
        
        real_prob = probabilities[0]
        fake_prob = probabilities[1]
        
        confidence = max(fake_prob, real_prob)
        predicted_label = "fake" if fake_prob >= real_prob else "real"

        return InferenceResult(
            fake_probability=float(fake_prob),
            real_probability=float(real_prob),
            confidence=float(confidence),
            predicted_label=predicted_label,
        )
