from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

# For PyInstaller and static analysis tools to detect lazy dependencies:
if False:
    import reportlab
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas


class ReportExporter:
    """Export scan report as JSON, TXT, or PDF."""

    @staticmethod
    def export_json(report: Dict[str, Any], output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as report_file:
            json.dump(report, report_file, indent=2, ensure_ascii=False)

    @staticmethod
    def export_text(report: Dict[str, Any], output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        lines = ReportExporter._build_plain_text_lines(report)
        with output_path.open("w", encoding="utf-8") as report_file:
            report_file.write("\n".join(lines))

    @staticmethod
    def export_pdf(report: Dict[str, Any], output_path: Path) -> None:
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas
        except ImportError as exc:
            raise RuntimeError(
                "PDF export requires reportlab. Install dependencies with "
                "'python -m pip install -r requirements.txt'."
            ) from exc

        output_path.parent.mkdir(parents=True, exist_ok=True)

        pdf = canvas.Canvas(str(output_path), pagesize=A4)
        width, height = A4
        y = height - 40

        for line in ReportExporter._build_plain_text_lines(report):
            if y < 40:
                pdf.showPage()
                y = height - 40
            pdf.drawString(40, y, line[:120])
            y -= 14

        pdf.save()

    @staticmethod
    def _build_plain_text_lines(report: Dict[str, Any]) -> list[str]:
        decision = report.get("decision", {})
        metadata = report.get("metadata", {})
        c2pa = report.get("c2pa", {})
        synthid = report.get("synthid", {})
        model = report.get("model", {})

        lines = [
            "Deepfake Image Forensic Screening Report",
            "=" * 48,
            f"Timestamp: {report.get('timestamp', 'N/A')}",
            f"File: {report.get('file_path', 'N/A')}",
            "",
            f"Final verdict: {decision.get('verdict', 'N/A')}",
            f"Confidence: {ReportExporter._as_float(decision.get('confidence', 0)):.3f}",
            f"Decision source: {decision.get('source', 'N/A')}",
            f"Explanation: {decision.get('explanation', 'N/A')}",
            "",
            "Metadata findings:",
        ]

        for item in metadata.get("findings", []):
            lines.append(f"- {item}")
        if not metadata.get("findings"):
            lines.append("- No major metadata findings.")

        lines.extend(
            [
                "",
                "C2PA / Content Credentials:",
                f"- Status: {c2pa.get('status', 'N/A')}",
                f"- Manifest present: {c2pa.get('manifest_present', False)}",
                f"- Issuer: {c2pa.get('issuer', 'N/A')}",
                f"- Claim generator: {c2pa.get('claim_generator', 'N/A')}",
                f"- Indicates AI-generated: {c2pa.get('indicates_ai_generated', False)}",
                f"- Indicates AI-edited: {c2pa.get('indicates_ai_edited', False)}",
                "",
                "SynthID verification:",
                f"- Status: {synthid.get('status', 'N/A')}",
                f"- Detected: {synthid.get('detected', False)}",
                f"- Confidence: {synthid.get('confidence', 'N/A')}",
                f"- Source: {synthid.get('source', 'N/A')}",
                f"- Message: {synthid.get('message', 'N/A')}",
                "",
                "Model probabilities (EfficientNet-B4):",
                f"- Fake probability: {model.get('fake_probability', 'N/A')}",
                f"- Real probability: {model.get('real_probability', 'N/A')}",
                f"- Model confidence: {model.get('confidence', 'N/A')}",
            ]
        )
        return lines

    @staticmethod
    def _as_float(value: Any) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0
