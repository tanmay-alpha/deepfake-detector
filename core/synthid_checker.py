from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(slots=True)
class SynthIDResult:
    """Result of SynthID watermark verification."""

    status: str
    detected: bool
    confidence: float = 0.0
    source: str = "unavailable"
    details: Dict[str, Any] = field(default_factory=dict)
    message: str = ""


class SynthIDChecker:
    """Verify invisible SynthID watermark via configured Google endpoint."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.enabled = bool(config.get("enabled", False))
        self.endpoint = str(config.get("endpoint", "")).strip()
        self.timeout_seconds = int(config.get("timeout_seconds", 20))
        self.min_confidence = float(config.get("min_confidence", 0.55))

    def verify(self, image_path: Path) -> SynthIDResult:
        """Run SynthID verification when configured; otherwise return unavailable."""
        if not self.enabled:
            return SynthIDResult(
                status="disabled",
                detected=False,
                source="disabled",
                message="SynthID verifier is disabled in config.",
            )

        if not self.endpoint:
            return SynthIDResult(
                status="unavailable",
                detected=False,
                source="unavailable",
                message="SynthID endpoint is not configured.",
            )

        token = self._get_access_token()
        if not token:
            return SynthIDResult(
                status="unavailable",
                detected=False,
                source="unavailable",
                message=(
                    "No access token available for SynthID API. Set SYNTHID_ACCESS_TOKEN or install gcloud "
                    "and run 'gcloud auth application-default login'."
                ),
            )

        payload = self._build_payload(image_path)
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        try:
            response = self._post_json(self.endpoint, payload, headers)
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore") if hasattr(exc, "read") else ""
            return SynthIDResult(
                status="error",
                detected=False,
                source="api",
                message=f"SynthID API HTTP error {exc.code}: {body[:300]}",
            )
        except URLError as exc:
            return SynthIDResult(
                status="error",
                detected=False,
                source="network",
                message=f"SynthID API network error: {exc}",
            )
        except Exception as exc:  # pylint: disable=broad-except
            return SynthIDResult(
                status="error",
                detected=False,
                source="api",
                message=f"SynthID API call failed: {exc}",
            )

        return self._parse_response(response)

    def _build_payload(self, image_path: Path) -> Dict[str, Any]:
        image_bytes = image_path.read_bytes()
        encoded = base64.b64encode(image_bytes).decode("ascii")

        # Generic request body that matches common Vertex predict patterns.
        return {
            "instances": [
                {
                    "image": {
                        "bytesBase64Encoded": encoded,
                    }
                }
            ]
        }

    def _post_json(self, endpoint: str, payload: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        request = Request(endpoint, data=data, headers=headers, method="POST")
        with urlopen(request, timeout=self.timeout_seconds) as response:  # nosec B310
            raw = response.read().decode("utf-8", errors="ignore")
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("Unexpected SynthID response format.")
        return parsed

    def _parse_response(self, response: Dict[str, Any]) -> SynthIDResult:
        blob = json.dumps(response).lower()

        confidence = self._extract_first_float(
            response,
            ["confidence", "score", "probability", "detection_score", "watermark_score"],
        )

        explicit_detected = self._extract_first_bool(
            response,
            ["detected", "has_watermark", "watermark_detected", "synthid_detected"],
        )

        if explicit_detected is None:
            explicit_detected = any(token in blob for token in ["synthid", "watermark"]) and confidence >= self.min_confidence

        status = "detected" if explicit_detected else "not_detected"
        return SynthIDResult(
            status=status,
            detected=bool(explicit_detected),
            confidence=float(max(0.0, min(1.0, confidence))),
            source="api",
            details=response,
            message="SynthID verification completed." if explicit_detected else "SynthID not detected by configured API.",
        )

    @staticmethod
    def _extract_first_float(data: Dict[str, Any], keys: list[str]) -> float:
        candidates = [data]
        if isinstance(data.get("predictions"), list):
            candidates.extend([item for item in data["predictions"] if isinstance(item, dict)])

        for candidate in candidates:
            for key in keys:
                if key in candidate:
                    try:
                        value = float(candidate[key])
                        if value > 1.0:
                            value = value / 100.0
                        return value
                    except (TypeError, ValueError):
                        continue
        return 0.0

    @staticmethod
    def _extract_first_bool(data: Dict[str, Any], keys: list[str]) -> Optional[bool]:
        candidates = [data]
        if isinstance(data.get("predictions"), list):
            candidates.extend([item for item in data["predictions"] if isinstance(item, dict)])

        for candidate in candidates:
            for key in keys:
                if key in candidate:
                    value = candidate[key]
                    if isinstance(value, bool):
                        return value
                    if isinstance(value, str):
                        lowered = value.lower().strip()
                        if lowered in {"true", "yes", "detected"}:
                            return True
                        if lowered in {"false", "no", "not_detected", "not detected"}:
                            return False
        return None

    @staticmethod
    def _get_access_token() -> str:
        env_token = os.getenv("SYNTHID_ACCESS_TOKEN", "").strip()
        if env_token:
            return env_token

        if shutil.which("gcloud") is None:
            return ""

        commands = [
            ["gcloud", "auth", "application-default", "print-access-token"],
            ["gcloud", "auth", "print-access-token"],
        ]

        for command in commands:
            try:
                process = subprocess.run(command, capture_output=True, text=True, check=False)
            except Exception:
                continue
            token = (process.stdout or "").strip()
            if process.returncode == 0 and token:
                return token

        return ""
