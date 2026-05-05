from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from core.c2pa_checker import C2PAChecker
from core.decision_engine import DecisionEngine
from core.file_validator import FileValidator
from core.metadata_analyzer import MetadataAnalysisResult
from core.synthid_checker import SynthIDResult
from utils.report_exporter import ReportExporter


class CoreSmokeTests(unittest.TestCase):
    def test_file_validator_accepts_basic_png_without_opencv(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "sample.png"
            Image.new("RGB", (128, 128), color=(20, 120, 200)).save(image_path)

            result = FileValidator({}).validate(image_path)

        self.assertTrue(result.valid, result.errors)
        self.assertEqual(result.details["width"], 128)
        self.assertEqual(result.details["height"], 128)

    def test_missing_c2pa_tool_returns_unavailable(self) -> None:
        result = C2PAChecker("__missing_c2patool__").verify(Path("missing.png"))

        self.assertEqual(result.status, "unavailable")
        self.assertFalse(result.manifest_present)

    def test_decision_is_inconclusive_when_model_is_unavailable(self) -> None:
        metadata = MetadataAnalysisResult()
        c2pa = C2PAChecker("__missing_c2patool__").verify(Path("missing.png"))
        synthid = SynthIDResult(status="disabled", detected=False)

        decision = DecisionEngine().decide(metadata, c2pa, synthid, model=None)

        self.assertEqual(decision.verdict, "Inconclusive")
        self.assertLessEqual(decision.confidence, 0.75)

    def test_text_export_handles_string_confidence(self) -> None:
        report = {
            "decision": {
                "verdict": "Inconclusive",
                "confidence": "0.42",
                "source": "test",
                "explanation": "test",
            }
        }

        lines = ReportExporter._build_plain_text_lines(report)

        self.assertIn("Confidence: 0.420", lines)


if __name__ == "__main__":
    unittest.main()
