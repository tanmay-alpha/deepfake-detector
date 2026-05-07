from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from core.c2pa_checker import C2PAResult
from core.metadata_analyzer import MetadataAnalysisResult
from core.model_inference import InferenceResult
from core.synthid_checker import SynthIDResult

VERDICT_FAKE = "Likely AI-generated or manipulated"
VERDICT_REAL = "Likely authentic"
VERDICT_UNSURE = "Inconclusive"
VERDICT_ERROR = "Error / unsupported file"


@dataclass(slots=True)
class DecisionResult:
    """Final forensic verdict and explanation."""

    verdict: str
    confidence: float
    source: str
    explanation: str
    rationale: List[str] = field(default_factory=list)
    ml_label: str = "uncertain"
    ml_confidence: float = 0.0
    forensic_signals: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)


_LIMITATIONS = [
    "ML model accuracy depends on training data; novel AI generators may evade detection.",
    "Missing EXIF/C2PA metadata alone does not prove an image is fake.",
    "This tool is a forensic screener, not a certified authentication system.",
    "Results should be cross-verified with other forensic methods for high-stakes decisions.",
]


class DecisionEngine:
    """ML-first decision logic with provenance as supporting signal."""

    def __init__(
        self,
        fake_threshold: float = 0.65,
        high_conf_threshold: float = 0.90,
        authentic_threshold: float = 0.70,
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
        rationale: List[str] = []
        forensic_signals: List[str] = []

        # --- Collect forensic signals (informational, not verdict-driving on their own) ---
        if c2pa.status == "valid" and (c2pa.indicates_ai_generated or c2pa.indicates_ai_edited):
            forensic_signals.append("C2PA Content Credentials confirm AI generation/editing.")
        elif c2pa.status in {"missing", "unavailable"}:
            forensic_signals.append(
                "No C2PA claim found. This is common and does not prove the image is fake."
            )
        elif c2pa.status == "invalid":
            forensic_signals.append("C2PA manifest present but signature invalid.")
        elif c2pa.status == "valid":
            forensic_signals.append("Valid C2PA manifest found (no AI flag).")

        ai_metadata = any("ai keyword hits:" in f.lower() for f in metadata.findings) or any(
            "ai-related" in s.lower() or "watermark-related ai" in s.lower()
            for s in metadata.suspicious_flags
        )
        if ai_metadata:
            forensic_signals.append("AI-related keyword found in image metadata.")
        if metadata.stripped_metadata_pattern:
            forensic_signals.append("Metadata appears stripped — weak suspicious signal.")
        if metadata.authenticity_support:
            forensic_signals.append(
                f"Camera authenticity signals present: {'; '.join(metadata.authenticity_support[:2])}"
            )
        exiftool_fallback = any("pillow" in f.lower() or "fallback" in f.lower() for f in metadata.findings)
        if exiftool_fallback:
            forensic_signals.append(
                "Advanced metadata tool unavailable; using basic Pillow metadata fallback."
            )
        if synthid is not None and synthid.detected:
            forensic_signals.append(f"SynthID watermark detected (confidence {synthid.confidence:.2f}).")
        elif synthid is not None and synthid.status == "disabled":
            forensic_signals.append("SynthID check disabled (optional).")

        # --- Definitive provenance overrides (highest priority) ---
        if c2pa.status == "valid" and (c2pa.indicates_ai_generated or c2pa.indicates_ai_edited):
            rationale.append("Valid C2PA credentials explicitly flag AI generation/editing.")
            return self._build(
                verdict=VERDICT_FAKE, confidence=0.96, source="provenance",
                rationale=rationale, forensic_signals=forensic_signals,
                ml_label="uncertain", ml_confidence=0.0,
            )

        if synthid is not None and synthid.detected:
            conf = max(0.85, synthid.confidence)
            rationale.append("SynthID watermark detected.")
            return self._build(
                verdict=VERDICT_FAKE, confidence=conf, source="synthid",
                rationale=rationale, forensic_signals=forensic_signals,
                ml_label="uncertain", ml_confidence=0.0,
            )

        # --- Resolve ML label ---
        ml_label = "uncertain"
        ml_confidence = 0.0
        if model is not None:
            ml_confidence = model.confidence
            if model.fake_probability >= self.high_conf_threshold:
                ml_label = "ai_generated"
            elif model.real_probability >= self.high_conf_threshold:
                ml_label = "real"
            elif model.fake_probability >= self.fake_threshold:
                ml_label = "ai_generated"
            elif model.real_probability >= self.authentic_threshold:
                ml_label = "real"

        # --- AI metadata signal overrides uncertain/weak ML real prediction ---
        if ai_metadata and (model is None or model.real_probability < self.high_conf_threshold):
            rationale.append("AI-related metadata markers detected; insufficient ML signal to override.")
            verdict = VERDICT_FAKE if (model and model.fake_probability >= self.fake_threshold) else VERDICT_FAKE
            return self._build(
                verdict=verdict, confidence=0.82, source="metadata",
                rationale=rationale, forensic_signals=forensic_signals,
                ml_label=ml_label, ml_confidence=ml_confidence,
            )

        # --- Model unavailable ---
        if model is None:
            rationale.append("ML model unavailable; provenance inconclusive.")
            return self._build(
                verdict=VERDICT_UNSURE, confidence=0.45, source="provenance",
                rationale=rationale, forensic_signals=forensic_signals,
                ml_label="uncertain", ml_confidence=0.0,
            )

        # --- ML-primary decisions ---
        fake_prob = model.fake_probability
        real_prob = model.real_probability

        rationale.append(f"ML model: fake={fake_prob:.4f}, real={real_prob:.4f}")

        if ml_label == "ai_generated":
            rationale.append(f"ML fake probability {fake_prob:.4f} meets threshold.")
            return self._build(
                verdict=VERDICT_FAKE, confidence=model.confidence, source="model",
                rationale=rationale, forensic_signals=forensic_signals,
                ml_label=ml_label, ml_confidence=ml_confidence,
            )

        if ml_label == "real":
            rationale.append(f"ML real probability {real_prob:.4f} meets threshold.")
            return self._build(
                verdict=VERDICT_REAL, confidence=model.confidence, source="model",
                rationale=rationale, forensic_signals=forensic_signals,
                ml_label=ml_label, ml_confidence=ml_confidence,
            )

        # Low-confidence or conflicting signals
        rationale.append("ML confidence below thresholds; evidence is insufficient for a clear verdict.")
        return self._build(
            verdict=VERDICT_UNSURE, confidence=model.confidence, source="model",
            rationale=rationale, forensic_signals=forensic_signals,
            ml_label=ml_label, ml_confidence=ml_confidence,
        )

    @staticmethod
    def _build(
        verdict: str,
        confidence: float,
        source: str,
        rationale: List[str],
        forensic_signals: List[str],
        ml_label: str,
        ml_confidence: float,
    ) -> DecisionResult:
        capped = float(max(0.0, min(0.99, confidence)))
        explanation = " | ".join(rationale) + (
            " — This result is a forensic screening estimate; real-world accuracy varies by image type."
        )
        return DecisionResult(
            verdict=verdict,
            confidence=capped,
            source=source,
            explanation=explanation,
            rationale=rationale,
            ml_label=ml_label,
            ml_confidence=float(ml_confidence),
            forensic_signals=forensic_signals,
            limitations=list(_LIMITATIONS),
        )
