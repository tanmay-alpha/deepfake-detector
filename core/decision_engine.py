from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from core.c2pa_checker import C2PAResult
from core.metadata_analyzer import MetadataAnalysisResult
from core.model_inference import InferenceResult
from core.synthid_checker import SynthIDResult


@dataclass(slots=True)
class DecisionResult:
    """Final forensic verdict and explanation."""

    verdict: str
    confidence: float
    source: str
    explanation: str
    rationale: List[str] = field(default_factory=list)


class DecisionEngine:
    """Apply strict decision rules across provenance and model evidence."""

    def __init__(
        self,
        fake_threshold: float = 0.65,
        high_conf_threshold: float = 0.85,
        authentic_threshold: float = 0.80,
    ) -> None:
        self.fake_threshold = fake_threshold
        self.high_conf_threshold = high_conf_threshold
        self.authentic_threshold = authentic_threshold

    def decide(
        self,
        metadata: MetadataAnalysisResult,
        c2pa: C2PAResult,
        synthid: Optional[SynthIDResult],
        model: Optional[InferenceResult],
    ) -> DecisionResult:
        """Return final verdict following required precedence and strict rules."""
        rationale: List[str] = []
        ai_metadata_signal = any("ai keyword hits:" in finding.lower() for finding in metadata.findings) or any(
            "ai-related generator markers" in flag.lower() or "watermark-related ai marker" in flag.lower()
            for flag in metadata.suspicious_flags
        )
        strong_metadata_auth = (
            len(metadata.authenticity_support) >= 2
            and not metadata.suspicious_flags
            and not metadata.stripped_metadata_pattern
        )

        if c2pa.status == "valid" and (c2pa.indicates_ai_generated or c2pa.indicates_ai_edited):
            rationale.append("Valid Content Credentials explicitly indicate AI generation/editing.")
            return self._build(
                verdict="Likely AI-generated or manipulated",
                confidence=0.96,
                source="provenance",
                rationale=rationale,
            )

        if synthid is not None and synthid.detected:
            synth_conf = synthid.confidence if synthid.confidence > 0 else 0.85
            rationale.append("Google SynthID verification indicates watermark presence.")
            return self._build(
                verdict="Likely AI-generated or manipulated",
                confidence=max(0.85, synth_conf),
                source="synthid",
                rationale=rationale,
            )

        if ai_metadata_signal:
            rationale.append(
                "AI-related metadata tag/marker detected. Strict policy marks this as AI-generated or manipulated."
            )
            return self._build(
                verdict="Likely AI-generated or manipulated",
                confidence=0.93,
                source="metadata",
                rationale=rationale,
            )

        if (
            strong_metadata_auth
            and c2pa.status in {"valid", "missing", "unavailable"}
            and not (c2pa.indicates_ai_generated or c2pa.indicates_ai_edited)
        ):
            rationale.append("Provenance metadata strongly supports authentic camera origin with no inconsistencies.")
            return self._build(
                verdict="Likely authentic",
                confidence=0.90,
                source="provenance",
                rationale=rationale,
            )

        provenance_inconclusive = c2pa.status in {"missing", "invalid", "unknown", "unavailable"}
        provenance_suspicious = c2pa.status in {"invalid", "unknown"} or metadata.stripped_metadata_pattern
        provenance_suspicious = provenance_suspicious or ai_metadata_signal

        if model is None:
            rationale.append("Model inference unavailable while provenance is inconclusive.")
            return self._build(
                verdict="Inconclusive",
                confidence=0.45,
                source="provenance",
                rationale=rationale,
            )

        rationale.append(
            f"Model inference used because provenance status is '{c2pa.status}' or metadata was weak/suspicious."
        )

        fake_prob = model.fake_probability
        real_prob = model.real_probability

        if provenance_suspicious and fake_prob >= self.high_conf_threshold:
            rationale.append("Suspicious provenance aligns with high-confidence fake model prediction.")
            verdict = "Likely AI-generated or manipulated" if fake_prob >= 0.92 else "Suspicious"
            return self._build(
                verdict=verdict,
                confidence=max(model.confidence, 0.82),
                source="combined",
                rationale=rationale,
            )

        if provenance_inconclusive:
            if ai_metadata_signal and fake_prob >= self.fake_threshold:
                rationale.append(
                    "Explicit AI generator metadata markers align with model fake tendency."
                )
                return self._build(
                    verdict="Likely AI-generated or manipulated",
                    confidence=max(0.86, model.confidence),
                    source="combined",
                    rationale=rationale,
                )

            if ai_metadata_signal:
                rationale.append(
                    "Explicit AI generator metadata markers were found; conservative policy escalates to Suspicious "
                    "even when model predicts real."
                )
                return self._build(
                    verdict="Suspicious",
                    confidence=max(0.78, min(model.confidence, 0.88)),
                    source="metadata",
                    rationale=rationale,
                )

            if fake_prob >= self.high_conf_threshold:
                rationale.append("Inconclusive provenance with high fake probability from model.")
                return self._build(
                    verdict="Likely AI-generated or manipulated",
                    confidence=model.confidence,
                    source="model",
                    rationale=rationale,
                )

            if real_prob >= self.authentic_threshold and not metadata.suspicious_flags:
                rationale.append(
                    "Model predicts real, but provenance is inconclusive; conservative policy avoids model-only "
                    "authentic verdict."
                )
                return self._build(
                    verdict="Inconclusive",
                    confidence=min(model.confidence, 0.65),
                    source="combined",
                    rationale=rationale,
                )

            if fake_prob >= self.fake_threshold and metadata.suspicious_flags:
                rationale.append("Moderate fake probability with suspicious metadata signals.")
                return self._build(
                    verdict="Suspicious",
                    confidence=model.confidence,
                    source="combined",
                    rationale=rationale,
                )

            rationale.append("Evidence is mixed or weak across provenance and model inference.")
            return self._build(
                verdict="Inconclusive",
                confidence=min(model.confidence, 0.70),
                source="combined",
                rationale=rationale,
            )

        rationale.append("Provenance is present but not definitive, and model signal remains mixed.")
        return self._build(
            verdict="Inconclusive",
            confidence=min(model.confidence, 0.72),
            source="combined",
            rationale=rationale,
        )

    @staticmethod
    def _build(verdict: str, confidence: float, source: str, rationale: List[str]) -> DecisionResult:
        capped_confidence = float(max(0.0, min(0.99, confidence)))
        if verdict == "Inconclusive":
            capped_confidence = min(capped_confidence, 0.75)

        explanation = (
            " ; ".join(rationale)
            + " This result is a forensic screening estimate and does not imply perfect detection; "
            "benchmark-to-real-world generalization limits still apply."
        )
        return DecisionResult(
            verdict=verdict,
            confidence=capped_confidence,
            source=source,
            explanation=explanation,
            rationale=rationale,
        )
