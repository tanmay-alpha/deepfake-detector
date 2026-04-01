from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional

from PIL import ExifTags, Image

try:
    from exiftool import ExifToolHelper
except Exception:  # pylint: disable=broad-except
    ExifToolHelper = None  # type: ignore[assignment]


AI_KEYWORDS = {
    "stable diffusion",
    "midjourney",
    "dall-e",
    "dalle",
    "firefly",
    "runway",
    "sora",
    "synthetic",
    "generative",
    "ai generated",
    "ai-generated",
    "gpt-image",
    "flux",
    "leonardo",
    "canva ai",
    "gemini",
    "synthid",
    "synth id",
    "imagen",
}

EDITING_SOFTWARE_KEYWORDS = {
    "photoshop",
    "lightroom",
    "gimp",
    "snapseed",
    "picsart",
    "affinity",
    "pixelmator",
    "adobe",
}

CAMERA_FIELDS = [
    "Make",
    "Model",
    "LensModel",
    "DateTimeOriginal",
    "GPSLatitude",
    "GPSLongitude",
    "Orientation",
]


@dataclass(slots=True)
class MetadataAnalysisResult:
    """Structured metadata and heuristic findings."""

    raw_tags: Dict[str, Any] = field(default_factory=dict)
    exif: Dict[str, Any] = field(default_factory=dict)
    xmp: Dict[str, Any] = field(default_factory=dict)
    iptc: Dict[str, Any] = field(default_factory=dict)
    png_text: Dict[str, str] = field(default_factory=dict)
    software_fields: Dict[str, Any] = field(default_factory=dict)
    camera_fields: Dict[str, Any] = field(default_factory=dict)
    findings: List[str] = field(default_factory=list)
    suspicious_flags: List[str] = field(default_factory=list)
    authenticity_support: List[str] = field(default_factory=list)
    stripped_metadata_pattern: bool = False


class MetadataAnalyzer:
    """Analyze EXIF/XMP/IPTC/PNG text metadata and flag suspicious patterns."""

    def __init__(self, exiftool_command: Optional[str] = None) -> None:
        self.exiftool_command = exiftool_command or "exiftool"

    def analyze(self, image_path: Path) -> MetadataAnalysisResult:
        """Extract and analyze metadata for forensic signals."""
        result = MetadataAnalysisResult()
        self._extract_with_exiftool(image_path, result)
        self._extract_with_pillow_exif(image_path, result)
        self._extract_png_text_chunks(image_path, result)
        self._derive_findings(result)
        return result

    def _extract_with_exiftool(self, image_path: Path, result: MetadataAnalysisResult) -> None:
        exiftool_exec = self._resolve_exiftool_executable()
        if ExifToolHelper is None:
            result.findings.append("ExifTool Python wrapper is unavailable; metadata extraction limited.")
            return
        if exiftool_exec is None:
            result.findings.append("ExifTool executable is unavailable; using fallback metadata extraction.")
            return

        try:
            with ExifToolHelper(executable=exiftool_exec) as helper:
                metadata_list = helper.get_metadata(str(image_path))
            if not metadata_list:
                result.findings.append("No metadata extracted by ExifTool.")
                return

            tags = metadata_list[0]
            result.raw_tags = tags

            for key, value in tags.items():
                if key.startswith("EXIF:"):
                    result.exif[key] = value
                elif key.startswith("XMP:"):
                    result.xmp[key] = value
                elif key.startswith("IPTC:"):
                    result.iptc[key] = value

                if "Software" in key or "CreatorTool" in key or "Processing" in key:
                    result.software_fields[key] = value

                if any(field in key for field in CAMERA_FIELDS):
                    result.camera_fields[key] = value

            if any("c2pa" in key.lower() for key in tags):
                result.findings.append("Embedded C2PA-related metadata tags detected.")

        except Exception as exc:  # pylint: disable=broad-except
            result.findings.append(f"ExifTool extraction failed: {exc}")

    def _extract_with_pillow_exif(self, image_path: Path, result: MetadataAnalysisResult) -> None:
        """Fallback metadata extraction path when ExifTool is missing or partial."""
        try:
            with Image.open(image_path) as image:
                exif_data = image.getexif()
                if not exif_data:
                    return

                for tag_id, value in exif_data.items():
                    tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                    key = f"EXIF:{tag_name}"
                    if key not in result.raw_tags:
                        result.raw_tags[key] = value
                    if key not in result.exif:
                        result.exif[key] = value

                    if "Software" in tag_name or "Creator" in tag_name or "Processing" in tag_name:
                        result.software_fields[key] = value
                    if any(field in tag_name for field in CAMERA_FIELDS):
                        result.camera_fields[key] = value

                if result.exif:
                    result.findings.append("Pillow EXIF fallback extracted metadata.")
        except Exception:
            return

    def _extract_png_text_chunks(self, image_path: Path, result: MetadataAnalysisResult) -> None:
        try:
            with Image.open(image_path) as image:
                info = image.info or {}
                for key, value in info.items():
                    if isinstance(value, str):
                        result.png_text[key] = value
                        if any(
                            marker in key.lower()
                            for marker in [
                                "software",
                                "generator",
                                "workflow",
                                "model",
                                "prompt",
                                "comment",
                                "description",
                                "watermark",
                            ]
                        ):
                            result.software_fields[f"PNG:{key}"] = value
        except Exception:
            return

    def _derive_findings(self, result: MetadataAnalysisResult) -> None:
        software_blob = " ".join(str(v).lower() for v in result.software_fields.values())
        tag_blob = " ".join(f"{k}:{v}".lower() for k, v in result.raw_tags.items())
        png_blob = " ".join(f"{k}:{v}".lower() for k, v in result.png_text.items())
        combined_blob = " ".join([software_blob, tag_blob, png_blob])

        ai_hits = sorted(keyword for keyword in AI_KEYWORDS if keyword in combined_blob)
        if ai_hits:
            result.suspicious_flags.append("AI-related generator markers found in metadata.")
            result.findings.append(f"AI keyword hits: {', '.join(ai_hits)}")

        if "watermark" in combined_blob and ("synthid" in combined_blob or "gemini" in combined_blob):
            result.suspicious_flags.append("Watermark-related AI marker found in metadata.")
            result.findings.append("Metadata suggests watermarking related to AI generation.")

        editing_hits = sorted(keyword for keyword in EDITING_SOFTWARE_KEYWORDS if keyword in software_blob)
        if editing_hits:
            result.findings.append(f"Editing software traces: {', '.join(editing_hits)}")

        make = self._first_matching_value(result.raw_tags, ["EXIF:Make", "EXIF:CameraMake"])
        model = self._first_matching_value(result.raw_tags, ["EXIF:Model", "EXIF:CameraModelName"])
        lens = self._first_matching_value(result.raw_tags, ["EXIF:LensModel", "EXIF:LensInfo"])
        date_original = self._first_matching_value(
            result.raw_tags,
            ["EXIF:DateTimeOriginal", "QuickTime:CreateDate", "XMP:CreateDate"],
        )

        if make and model:
            result.authenticity_support.append(f"Camera chain present: {make} {model}")
        if lens:
            result.authenticity_support.append("Lens information present.")
        if date_original:
            result.authenticity_support.append("Original capture timestamp present.")

        if editing_hits and not (make and model):
            result.suspicious_flags.append("Editing software detected without clear camera-origin chain.")

        if date_original:
            self._check_timestamp_consistency(result, date_original)

        camera_field_count = len(result.camera_fields)
        exif_count = len(result.exif)
        has_any_metadata = bool(result.raw_tags)

        if has_any_metadata and exif_count <= 2 and camera_field_count == 0:
            result.stripped_metadata_pattern = True
            result.suspicious_flags.append("Potential stripped metadata pattern detected.")

        if not has_any_metadata:
            result.findings.append("No usable metadata found. This alone is not proof of fakery.")

        if make and not model:
            result.suspicious_flags.append("Incomplete camera chain: Make present without Model.")

        if not result.suspicious_flags and result.authenticity_support:
            result.findings.append("Metadata has no obvious inconsistencies.")

    def _resolve_exiftool_executable(self) -> Optional[str]:
        candidates = [
            self.exiftool_command,
            "exiftool",
            "exiftool.exe",
            str(Path.home() / "AppData" / "Local" / "Programs" / "ExifTool" / "exiftool.exe"),
        ]

        for candidate in candidates:
            if not candidate:
                continue
            resolved = shutil.which(candidate) if Path(candidate).name == candidate else candidate
            if resolved and Path(resolved).exists():
                return resolved
        return None

    def _check_timestamp_consistency(self, result: MetadataAnalysisResult, date_original: Any) -> None:
        modify_date = self._first_matching_value(
            result.raw_tags,
            ["EXIF:ModifyDate", "XMP:ModifyDate", "File:FileModifyDate"],
        )

        dt_original = self._parse_exif_datetime(date_original)
        dt_modify = self._parse_exif_datetime(modify_date)

        if dt_original and dt_modify and dt_modify < dt_original:
            result.suspicious_flags.append("Timestamp inconsistency: modify date predates original capture.")

    @staticmethod
    def _parse_exif_datetime(value: Any) -> Optional[datetime]:
        if value is None:
            return None

        text = str(value).strip()
        for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
            try:
                return datetime.strptime(text[:19], fmt)
            except ValueError:
                continue
        return None

    @staticmethod
    def _first_matching_value(tags: Dict[str, Any], keys: List[str]) -> Optional[Any]:
        for key in keys:
            if key in tags and tags[key] not in (None, ""):
                return tags[key]
        return None
