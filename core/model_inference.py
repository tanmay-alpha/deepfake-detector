from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from PIL import Image

# For PyInstaller and static analysis tools to detect lazy dependencies:
if False:
    import torch
    from transformers import AutoImageProcessor, AutoModelForImageClassification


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
        model_name: str = "dima806/deepfake_vs_real_image_detection",
        cache_dir: Optional[str] = None,
        local_files_only: bool = False,
    ) -> None:
        self.weights_path = weights_path
        self.requested_device = device
        self.fake_class_index = fake_class_index
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.local_files_only = local_files_only
        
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

        kwargs = {}
        if self.cache_dir:
            kwargs["cache_dir"] = self.cache_dir
        if self.local_files_only:
            kwargs["local_files_only"] = True

        try:
            self.processor = AutoImageProcessor.from_pretrained(self.model_name, **kwargs)
            self.model = AutoModelForImageClassification.from_pretrained(self.model_name, **kwargs).to(self.torch_device)
        except Exception as exc:
            raise RuntimeError("Model unavailable locally. Run setup once with internet.") from exc
            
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
        
        logits = outputs.logits
        probabilities = self._torch.softmax(logits, dim=-1).detach().cpu().flatten().tolist()

        fake_index = self._resolve_label_index("fake", default=self.fake_class_index)
        real_index = self._resolve_label_index("real", default=0)
        if fake_index >= len(probabilities):
            fake_index = min(1, len(probabilities) - 1)
        if real_index >= len(probabilities):
            real_index = 0

        fake_prob = probabilities[fake_index]
        real_prob = probabilities[real_index]
        
        confidence = max(fake_prob, real_prob)
        predicted_label = "fake" if fake_prob >= real_prob else "real"

        return InferenceResult(
            fake_probability=float(fake_prob),
            real_probability=float(real_prob),
            confidence=float(confidence),
            predicted_label=predicted_label,
        )

    def _resolve_label_index(self, label_text: str, default: int) -> int:
        if self.model is None:
            return default

        id2label = getattr(getattr(self.model, "config", None), "id2label", {}) or {}
        for index, label in id2label.items():
            if label_text in str(label).lower():
                try:
                    return int(index)
                except (TypeError, ValueError):
                    continue
        return default
