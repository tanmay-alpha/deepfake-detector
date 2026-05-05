from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass(slots=True)
class C2PAResult:
    """Content Credentials validation result."""

    status: str
    manifest_present: bool
    issuer: Optional[str] = None
    claim_generator: Optional[str] = None
    indicates_ai_generated: bool = False
    indicates_ai_edited: bool = False
    assertions: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)
    messages: List[str] = field(default_factory=list)


class C2PAChecker:
    """Verify C2PA/Content Credentials using c2patool CLI."""

    def __init__(self, cli_command: str = "c2patool") -> None:
        self.cli_command = cli_command

    def verify(self, image_path: Path) -> C2PAResult:
        """Run C2PA verification and parse claims."""
        resolved_cli = self._resolve_cli()
        if resolved_cli is None:
            return C2PAResult(
                status="unavailable",
                manifest_present=False,
                messages=[f"c2patool CLI is unavailable: {self.cli_command!r}."],
            )

        # Current c2patool uses --crjson; older releases used --json.
        cmd = [resolved_cli, "--crjson", str(image_path)]
        process = subprocess.run(cmd, capture_output=True, text=True, check=False)

        stderr_lower = (process.stderr or "").lower()
        if process.returncode != 0 and ("--crjson" in stderr_lower or "unexpected argument '--crjson'" in stderr_lower):
            cmd = [resolved_cli, str(image_path), "--detailed", "--json"]
            process = subprocess.run(cmd, capture_output=True, text=True, check=False)

        payload = self._parse_json_output(process.stdout)

        if payload is None and process.returncode != 0:
            stderr = process.stderr.strip().lower()
            if "no claim" in stderr or "no manifest" in stderr or "not found" in stderr:
                return C2PAResult(
                    status="missing",
                    manifest_present=False,
                    messages=[process.stderr.strip() or "No C2PA manifest detected."],
                )
            return C2PAResult(
                status="invalid",
                manifest_present=True,  # Might have a manifest but signature is completely broken
                messages=[process.stderr.strip() or "C2PA verification failed."],
            )

        if payload is None:
            return C2PAResult(
                status="unknown",
                manifest_present=False,
                messages=["Unable to parse C2PA tool output."],
            )

        return self._build_result_from_payload(payload)

    def _resolve_cli(self) -> Optional[str]:
        configured = str(self.cli_command or "").strip()
        if not configured:
            return None

        configured_path = Path(configured).expanduser()
        if configured_path.is_file():
            return str(configured_path)

        if not configured_path.is_absolute():
            cwd_path = (Path.cwd() / configured_path).resolve()
            if cwd_path.is_file():
                return str(cwd_path)

        resolved = shutil.which(configured)
        return resolved

    def _parse_json_output(self, output: str) -> Optional[Dict[str, Any]]:
        try:
            return json.loads(output)
        except json.JSONDecodeError:
            lines = [line for line in output.splitlines() if line.strip()]
            for line in reversed(lines):
                try:
                    parsed = json.loads(line)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    continue
        return None

    def _build_result_from_payload(self, payload: Dict[str, Any]) -> C2PAResult:
        active_manifest = payload.get("active_manifest") or payload.get("activeManifest")
        manifests = payload.get("manifests") or {}

        manifest_data: Dict[str, Any] = {}
        if isinstance(manifests, dict) and active_manifest in manifests:
            manifest_data = manifests.get(active_manifest) or {}

        if not manifest_data and isinstance(payload.get("manifest"), dict):
            manifest_data = payload["manifest"]

        status = self._derive_status(payload, manifest_data)
        manifest_present = bool(manifest_data)

        assertions = self._collect_assertions(manifest_data)
        assertion_blob = " ".join(assertions).lower()

        indicates_generated = any(
            token in assertion_blob
            for token in [
                "generated", "synthetic", "ai_generated", "c2pa.actions.generated",
                "trainedalgorithmicmedia", "algorithmicmedia", "synthid watermark",
                "google"
            ]
        )
        indicates_edited = any(
            token in assertion_blob
            for token in ["edited", "composite", "retouched", "c2pa.actions.edited"]
        )

        issuer = manifest_data.get("issuer") or manifest_data.get("claim_generator")
        claim_generator = manifest_data.get("claim_generator") or manifest_data.get("generator")

        messages: List[str] = []
        if not manifest_present:
            messages.append("No active C2PA manifest found.")

        return C2PAResult(
            status=status,
            manifest_present=manifest_present,
            issuer=str(issuer) if issuer else None,
            claim_generator=str(claim_generator) if claim_generator else None,
            indicates_ai_generated=indicates_generated,
            indicates_ai_edited=indicates_edited,
            assertions=assertions,
            details=payload,
            messages=messages,
        )

    @staticmethod
    def _derive_status(payload: Dict[str, Any], manifest_data: Dict[str, Any]) -> str:
        validation = payload.get("validation_status") or payload.get("validationStatus") or []
        validation_text = json.dumps(validation).lower()

        if not manifest_data:
            return "missing"
        if "invalid" in validation_text or "failure" in validation_text:
            return "invalid"
        if "untrusted" in validation_text or "unknown" in validation_text:
            return "unknown"
        return "valid"

    @staticmethod
    def _collect_assertions(manifest_data: Dict[str, Any]) -> List[str]:
        raw_assertions = manifest_data.get("assertions") or []
        assertions_text: List[str] = []

        if isinstance(raw_assertions, list):
            for assertion in raw_assertions:
                if isinstance(assertion, dict):
                    label = assertion.get("label") or assertion.get("name") or "assertion"
                    data = assertion.get("data") or assertion.get("value") or ""
                    assertions_text.append(f"{label}: {data}")
                else:
                    assertions_text.append(str(assertion))

        return assertions_text
