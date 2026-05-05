from __future__ import annotations

import mimetypes
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, UnidentifiedImageError

try:
    import cv2
except ImportError:
    cv2 = None  # type: ignore[assignment]


@dataclass(slots=True)
class FileValidationResult:
    """Validation output for image file screening."""

    valid: bool
    errors: List[str]
    details: Dict[str, object]


class FileValidator:
    """Validate uploaded image files before analysis."""

    def __init__(self, config: Dict[str, object]) -> None:
        self.allowed_extensions = {
            ext.lower()
            for ext in config.get("allowed_extensions", [".jpg", ".jpeg", ".png", ".webp"])
        }
        self.allowed_mime_types = {
            mime.lower()
            for mime in config.get(
                "allowed_mime_types",
                ["image/jpeg", "image/png", "image/webp"],
            )
        }
        self.max_file_size_mb = float(config.get("max_file_size_mb", 15))
        self.min_dimensions: Tuple[int, int] = tuple(config.get("min_dimensions", [64, 64]))  # type: ignore[arg-type]
        self.max_dimensions: Tuple[int, int] = tuple(config.get("max_dimensions", [10000, 10000]))  # type: ignore[arg-type]

    def validate(self, file_path: Path) -> FileValidationResult:
        """Run extension, MIME, size, dimension, and readability checks."""
        errors: List[str] = []
        details: Dict[str, object] = {
            "path": str(file_path),
            "extension": file_path.suffix.lower(),
        }

        if not file_path.exists() or not file_path.is_file():
            return FileValidationResult(False, ["File does not exist or is not accessible."], details)

        extension = file_path.suffix.lower()
        if extension not in self.allowed_extensions:
            errors.append(
                f"Unsupported extension '{extension}'. Allowed: {', '.join(sorted(self.allowed_extensions))}."
            )

        size_bytes = file_path.stat().st_size
        size_mb = size_bytes / (1024 * 1024)
        details["size_bytes"] = size_bytes
        details["size_mb"] = round(size_mb, 3)

        if size_mb > self.max_file_size_mb:
            errors.append(f"File size {size_mb:.2f} MB exceeds limit of {self.max_file_size_mb:.2f} MB.")

        guessed_mime, _ = mimetypes.guess_type(str(file_path))
        details["mime_guess"] = guessed_mime

        width = 0
        height = 0
        pillow_mime = None

        try:
            with Image.open(file_path) as image:
                image.verify()
            with Image.open(file_path) as image_reopened:
                width, height = image_reopened.size
                pillow_mime = Image.MIME.get(image_reopened.format or "", None)
        except UnidentifiedImageError:
            errors.append("File is not a readable image or is corrupted.")
        except Exception as exc:  # pylint: disable=broad-except
            errors.append(f"Image validation failed: {exc}")

        details["width"] = width
        details["height"] = height
        details["pillow_mime"] = pillow_mime

        min_w, min_h = self.min_dimensions
        max_w, max_h = self.max_dimensions

        if width and height:
            if width < min_w or height < min_h:
                errors.append(f"Image dimensions {width}x{height} are below minimum {min_w}x{min_h}.")
            if width > max_w or height > max_h:
                errors.append(f"Image dimensions {width}x{height} exceed maximum {max_w}x{max_h}.")

        if guessed_mime and guessed_mime.lower() not in self.allowed_mime_types:
            errors.append(f"MIME type '{guessed_mime}' is not supported.")

        if pillow_mime and pillow_mime.lower() not in self.allowed_mime_types:
            errors.append(f"Detected image MIME '{pillow_mime}' is not supported.")

        if cv2 is None:
            details["readable_by_opencv"] = None
            details["opencv_note"] = "OpenCV is unavailable; decode validation used Pillow only."
        else:
            cv_image = cv2.imread(str(file_path))
            if cv_image is None:
                errors.append("OpenCV failed to decode the image (possibly corrupted or unsupported).")

            details["readable_by_opencv"] = cv_image is not None

        return FileValidationResult(valid=not errors, errors=errors, details=details)
