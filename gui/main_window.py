from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from PyQt6.QtCore import QObject, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QPixmap
from PyQt6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.c2pa_checker import C2PAChecker
from core.decision_engine import DecisionResult
from core.decision_engine import DecisionEngine
from core.file_validator import FileValidator
from core.metadata_analyzer import MetadataAnalyzer
from core.model_inference import EfficientNetB4Inferencer
from core.synthid_checker import SynthIDChecker
from utils.history_store import HistoryStore
from utils.report_exporter import ReportExporter


class ImageDropLabel(QLabel):
    """Drag-and-drop target for image files."""

    file_dropped = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__("Drop image here or use Browse")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAcceptDrops(True)
        self.setStyleSheet("border: 2px dashed #7f8c8d; padding: 24px;")

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        urls = event.mimeData().urls()
        if not urls:
            event.ignore()
            return

        file_path = urls[0].toLocalFile()
        if file_path:
            self.file_dropped.emit(file_path)
            event.acceptProposedAction()
        else:
            event.ignore()


class AnalysisWorker(QObject):
    """Background worker for detection pipeline."""

    progress = pyqtSignal(str, str)
    finished = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, image_path: Path, config: Dict[str, Any], project_root: Path) -> None:
        super().__init__()
        self.image_path = image_path
        self.config = config
        self.project_root = project_root

    def run(self) -> None:
        """Execute strict two-stage pipeline."""
        try:
            self.progress.emit("File validation", "Running extension, MIME, size, and readability checks.")
            validator = FileValidator(self.config.get("validation", {}))
            validation_result = validator.validate(self.image_path)
            if not validation_result.valid:
                joined = "\n".join(validation_result.errors)
                raise ValueError(f"Validation failed:\n{joined}")

            self.progress.emit("Metadata extraction", "Extracting EXIF/XMP/IPTC/PNG text/software fields.")
            metadata_cfg = self.config.get("metadata", {})
            metadata_result = MetadataAnalyzer(
                exiftool_command=self._resolve_configured_command(metadata_cfg.get("exiftool_path", "exiftool"))
            ).analyze(self.image_path)

            self.progress.emit("Provenance/C2PA verification", "Verifying Content Credentials using C2PA.")
            c2pa_cli = self.config.get("provenance", {}).get("c2pa_cli", "c2patool")
            c2pa_result = C2PAChecker(cli_command=self._resolve_configured_command(c2pa_cli)).verify(
                self.image_path
            )

            self.progress.emit("SynthID verification", "Checking Google SynthID watermark evidence.")
            synthid_result = SynthIDChecker(self.config.get("synthid", {})).verify(self.image_path)

            if c2pa_result.status == "unavailable" or synthid_result.status in ("unavailable", "disabled") or "fallback" in " ".join(metadata_result.findings).lower():
                self.progress.emit("SynthID verification", "Optional forensic tool missing, continuing with ML model.")

            provenance_definitive_ai = c2pa_result.status == "valid" and (
                c2pa_result.indicates_ai_generated or c2pa_result.indicates_ai_edited
            )
            provenance_definitive_auth = (
                c2pa_result.status in {"valid", "missing", "unavailable"}
                and len(metadata_result.authenticity_support) >= 2
                and not metadata_result.suspicious_flags
                and not metadata_result.stripped_metadata_pattern
            )

            model_result = None
            model_error = ""
            if not (provenance_definitive_ai or provenance_definitive_auth):
                self.progress.emit("AI image classifier inference", "Model loading...")
                model_cfg = self.config.get("model", {})
                model_path = self.project_root / model_cfg.get(
                    "weights_path", "weights/efficientnet_b4_deepfake.pth"
                )

                cache_dir_str = model_cfg.get("cache_dir", "models/huggingface")
                cache_dir = str(self.project_root / cache_dir_str)
                local_files_only = model_cfg.get("local_files_only", False)

                if local_files_only:
                    self.progress.emit("AI image classifier inference", "Offline mode: using local cached model.")

                inferencer = EfficientNetB4Inferencer(
                    weights_path=model_path,
                    device=model_cfg.get("device", "cpu"),
                    fake_class_index=int(model_cfg.get("fake_class_index", 1)),
                    model_name=model_cfg.get("name", "dima806/deepfake_vs_real_image_detection"),
                    cache_dir=cache_dir,
                    local_files_only=local_files_only,
                )
                try:
                    model_result = inferencer.predict(self.image_path)
                    self.progress.emit("AI image classifier inference", "Prediction complete.")
                except Exception as exc:  # pylint: disable=broad-except
                    model_error = str(exc)
                    if "Model unavailable locally" in model_error:
                        self.progress.emit("AI image classifier inference", "Model unavailable. Run setup once with internet.")
                    else:
                        self.progress.emit(
                            "AI image classifier inference",
                            "Unavailable; continuing with provenance-only decision.",
                        )
            else:
                self.progress.emit(
                    "AI image classifier inference",
                    "Skipped because provenance already provides a definitive classification.",
                )

            self.progress.emit("Final report", "Combining evidence and writing report payload.")
            decision_cfg = self.config.get("decision", {})
            decision = DecisionEngine(
                fake_threshold=float(decision_cfg.get("fake_threshold", 0.65)),
                high_conf_threshold=float(decision_cfg.get("high_conf_threshold", 0.90)),
                authentic_threshold=float(decision_cfg.get("authentic_threshold", 0.70)),
            ).decide(metadata_result, c2pa_result, synthid_result, model_result)

            timestamp = datetime.now().isoformat(timespec="seconds")
            report_payload = {
                "timestamp": timestamp,
                "file_path": str(self.image_path),
                "validation": validation_result.details,
                "metadata": {
                    "findings": metadata_result.findings,
                    "suspicious_flags": metadata_result.suspicious_flags,
                    "authenticity_support": metadata_result.authenticity_support,
                    "stripped_metadata_pattern": metadata_result.stripped_metadata_pattern,
                    "software_fields": metadata_result.software_fields,
                    "camera_fields": metadata_result.camera_fields,
                    "xmp": metadata_result.xmp,
                    "iptc": metadata_result.iptc,
                    "png_text": metadata_result.png_text,
                },
                "c2pa": asdict(c2pa_result),
                "synthid": asdict(synthid_result),
                "model": asdict(model_result) if model_result else {},
                "model_error": model_error,
                "decision": asdict(decision),
            }

            self.finished.emit(report_payload)

        except Exception as exc:  # pylint: disable=broad-except
            self.failed.emit(str(exc))

    def _resolve_configured_command(self, command: Any) -> str:
        command_text = str(command or "").strip()
        if not command_text:
            return ""

        command_path = Path(command_text)
        if command_path.is_absolute() or len(command_path.parts) == 1:
            return command_text
        return str((self.project_root / command_path).resolve())


class MainWindow(QMainWindow):
    """Main application window for deepfake forensic screening."""

    PIPELINE_STEPS = [
        "File validation",
        "Metadata extraction",
        "Provenance/C2PA verification",
        "SynthID verification",
        "AI image classifier inference",
        "Final report",
    ]

    def __init__(self, config: Dict[str, Any], project_root: Path) -> None:
        super().__init__()
        self.config = config
        self.project_root = project_root

        self.current_image_path: Optional[Path] = None
        self.last_report: Optional[Dict[str, Any]] = None
        self.worker_thread: Optional[QThread] = None
        self.worker: Optional[AnalysisWorker] = None

        history_dir = project_root / config.get("paths", {}).get("history_dir", "data")
        history_db = history_dir / config.get("paths", {}).get("history_db", "scan_history.db")
        self.history_store = HistoryStore(history_db)

        self.setWindowTitle("Deepfake Image Forensic Screener")
        self.resize(1200, 760)

        self._build_ui()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)

        self.drop_label = ImageDropLabel()
        self.drop_label.file_dropped.connect(self._on_file_selected)
        left_layout.addWidget(self.drop_label)

        self.preview_label = QLabel("No image loaded")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumHeight(320)
        self.preview_label.setFrameShape(QFrame.Shape.Box)
        left_layout.addWidget(self.preview_label)

        action_row = QHBoxLayout()
        self.browse_button = QPushButton("Browse Image")
        self.browse_button.clicked.connect(self._browse_image)
        action_row.addWidget(self.browse_button)

        self.analyze_button = QPushButton("Analyze Image")
        self.analyze_button.clicked.connect(self._analyze_image)
        self.analyze_button.setEnabled(False)
        action_row.addWidget(self.analyze_button)
        left_layout.addLayout(action_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, len(self.PIPELINE_STEPS))
        self.progress_bar.setValue(0)
        left_layout.addWidget(self.progress_bar)

        self.step_list = QListWidget()
        for step in self.PIPELINE_STEPS:
            QListWidgetItem(f"[ ] {step}", self.step_list)
        left_layout.addWidget(self.step_list)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)

        self.simple_result_label = QLabel("UNSURE")
        self.simple_result_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.simple_result_label.setStyleSheet(
            "font-size: 36px; font-weight: 800; padding: 14px; border-radius: 8px; "
            "background-color: #424242; color: #f5f5f5;"
        )
        right_layout.addWidget(self.simple_result_label)

        form = QFormLayout()
        self.verdict_label = QLabel("-")
        self.confidence_label = QLabel("-")
        self.source_label = QLabel("-")
        self.ml_prediction_label = QLabel("-")
        form.addRow("Final Verdict:", self.verdict_label)
        form.addRow("Overall Confidence:", self.confidence_label)
        form.addRow("Decision Source:", self.source_label)
        form.addRow("ML Model Prediction:", self.ml_prediction_label)
        right_layout.addLayout(form)

        self.summary_text = QTextEdit()
        self.summary_text.setReadOnly(True)
        self.summary_text.setPlaceholderText("Metadata/provenance summary and explanation will appear here.")
        right_layout.addWidget(self.summary_text)

        export_row = QHBoxLayout()
        self.export_txt_btn = QPushButton("Export TXT")
        self.export_txt_btn.clicked.connect(self._export_txt)
        self.export_txt_btn.setEnabled(False)
        export_row.addWidget(self.export_txt_btn)

        self.export_pdf_btn = QPushButton("Export PDF")
        self.export_pdf_btn.clicked.connect(self._export_pdf)
        self.export_pdf_btn.setEnabled(False)
        export_row.addWidget(self.export_pdf_btn)

        self.export_json_btn = QPushButton("Export JSON")
        self.export_json_btn.clicked.connect(self._export_json)
        self.export_json_btn.setEnabled(False)
        export_row.addWidget(self.export_json_btn)

        right_layout.addLayout(export_row)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)

    def _browse_image(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Image",
            "",
            "Images (*.jpg *.jpeg *.png *.webp)",
        )
        if file_path:
            self._on_file_selected(file_path)

    def _on_file_selected(self, file_path: str) -> None:
        path = Path(file_path)
        if not path.exists():
            self._show_error("Selected file does not exist.")
            return

        self.current_image_path = path
        self.analyze_button.setEnabled(True)
        self.last_report = None
        self._set_export_enabled(False)
        self._reset_progress()

        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self.preview_label.setText("Preview unavailable")
        else:
            self.preview_label.setPixmap(
                pixmap.scaled(
                    self.preview_label.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def _analyze_image(self) -> None:
        if self.current_image_path is None:
            self._show_error("Please upload an image first.")
            return

        self._set_busy(True)
        self._reset_progress()
        self.summary_text.clear()
        self._apply_simple_result("Inconclusive")

        self.worker_thread = QThread(self)
        self.worker = AnalysisWorker(self.current_image_path, self.config, self.project_root)
        self.worker.moveToThread(self.worker_thread)

        self.worker_thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_step_progress)
        self.worker.finished.connect(self._on_analysis_finished)
        self.worker.failed.connect(self._on_analysis_failed)

        self.worker.finished.connect(self.worker_thread.quit)
        self.worker.failed.connect(self.worker_thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.failed.connect(self.worker.deleteLater)
        self.worker_thread.finished.connect(self.worker_thread.deleteLater)
        self.worker_thread.finished.connect(self._on_worker_finished)

        self.worker_thread.start()

    def _on_step_progress(self, step: str, detail: str) -> None:
        if step in self.PIPELINE_STEPS:
            step_index = self.PIPELINE_STEPS.index(step)
            for index in range(len(self.PIPELINE_STEPS)):
                item = self.step_list.item(index)
                step_name = self.PIPELINE_STEPS[index]
                if index < step_index:
                    item.setText(f"[x] {step_name}")
                elif index == step_index:
                    item.setText(f"[*] {step_name} - {detail}")
                else:
                    item.setText(f"[ ] {step_name}")

            self.progress_bar.setValue(step_index + 1)

    def _on_analysis_finished(self, report_payload: Dict[str, Any]) -> None:
        self.last_report = report_payload
        decision = report_payload.get("decision", {})
        model = report_payload.get("model", {})
        model_error = report_payload.get("model_error", "")

        self.verdict_label.setText(decision.get("verdict", "-"))
        self.confidence_label.setText(f"{float(decision.get('confidence', 0)):.1%}")
        self.source_label.setText(decision.get("source", "-"))
        self._apply_simple_result(decision.get("verdict", "Inconclusive"))

        ml_label = decision.get("ml_label", "uncertain")
        ml_conf = float(decision.get("ml_confidence", 0.0))
        if model and not model_error:
            fake_p = float(model.get('fake_probability', 0))
            real_p = float(model.get('real_probability', 0))
            self.ml_prediction_label.setText(
                f"{ml_label.upper()} (conf={ml_conf:.1%}) | fake={fake_p:.4f}, real={real_p:.4f}"
            )
        elif model_error:
            self.ml_prediction_label.setText(f"Unavailable — {model_error[:120]}")
        else:
            self.ml_prediction_label.setText("Not used (provenance was definitive)")

        forensic_signals = decision.get("forensic_signals", [])
        limitations = decision.get("limitations", [])

        summary_lines = [
            "=== FINAL VERDICT ===",
            f"{decision.get('verdict', '-')} (confidence: {float(decision.get('confidence', 0)):.1%})",
            "",
            "=== ML MODEL PREDICTION ===",
        ]
        if model and not model_error:
            summary_lines.append(
                f"Label: {ml_label.upper()} | Confidence: {ml_conf:.1%}"
            )
            summary_lines.append(
                f"Raw scores — fake: {float(model.get('fake_probability', 0)):.4f}, real: {float(model.get('real_probability', 0)):.4f}"
            )
            summary_lines.append("Note: Raw scores are uncalibrated model outputs, not percentage accuracy.")
        elif model_error:
            summary_lines.append(f"Unavailable: {model_error[:200]}")
        else:
            summary_lines.append("Not used — provenance check was definitive.")

        summary_lines += ["", "=== FORENSIC / PROVENANCE SIGNALS ==="]
        for sig in forensic_signals:
            summary_lines.append(f"• {sig}")
        if not forensic_signals:
            summary_lines.append("No forensic signals collected.")

        summary_lines += ["", "=== EXPLANATION ==="]
        for r in decision.get("rationale", []):
            summary_lines.append(f"• {r}")

        summary_lines += ["", "=== LIMITATIONS ==="]
        for lim in limitations:
            summary_lines.append(f"• {lim}")

        self.summary_text.setPlainText("\n".join(summary_lines))

        try:
            decision_obj = DecisionResult(
                verdict=decision.get("verdict", "Inconclusive"),
                confidence=float(decision.get("confidence", 0.0)),
                source=decision.get("source", "combined"),
                explanation=decision.get("explanation", ""),
                rationale=decision.get("rationale", []),
                ml_label=decision.get("ml_label", "uncertain"),
                ml_confidence=float(decision.get("ml_confidence", 0.0)),
                forensic_signals=decision.get("forensic_signals", []),
                limitations=decision.get("limitations", []),
            )
            self.history_store.add_scan(
                timestamp=report_payload.get("timestamp", datetime.now().isoformat(timespec="seconds")),
                file_path=report_payload.get("file_path", ""),
                decision=decision_obj,
                report_payload=report_payload,
            )
        except Exception:
            pass

        try:
            reports_dir = self.project_root / self.config.get("paths", {}).get("reports_dir", "reports")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            auto_report = reports_dir / f"scan_report_{timestamp}.json"
            ReportExporter.export_json(report_payload, auto_report)
        except Exception:
            pass

        self._set_export_enabled(True)
        self._set_busy(False)

    def _on_analysis_failed(self, message: str) -> None:
        self._set_busy(False)
        self._show_error(message)

    def _export_txt(self) -> None:
        if not self.last_report:
            return
        default_name = self._default_report_name("txt")
        file_path, _ = QFileDialog.getSaveFileName(self, "Export TXT Report", default_name, "Text (*.txt)")
        if file_path:
            ReportExporter.export_text(self.last_report, Path(file_path))

    def _export_pdf(self) -> None:
        if not self.last_report:
            return
        default_name = self._default_report_name("pdf")
        file_path, _ = QFileDialog.getSaveFileName(self, "Export PDF Report", default_name, "PDF (*.pdf)")
        if file_path:
            ReportExporter.export_pdf(self.last_report, Path(file_path))

    def _export_json(self) -> None:
        if not self.last_report:
            return
        default_name = self._default_report_name("json")
        file_path, _ = QFileDialog.getSaveFileName(self, "Export JSON Report", default_name, "JSON (*.json)")
        if file_path:
            ReportExporter.export_json(self.last_report, Path(file_path))

    def _default_report_name(self, extension: str) -> str:
        reports_dir = self.project_root / self.config.get("paths", {}).get("reports_dir", "reports")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return str(reports_dir / f"scan_report_{timestamp}.{extension}")

    def _set_busy(self, busy: bool) -> None:
        self.browse_button.setEnabled(not busy)
        self.analyze_button.setEnabled(not busy and self.current_image_path is not None)

    def _apply_simple_result(self, verdict: str) -> None:
        mapping = {
            "Likely AI-generated or manipulated": ("FAKE", "#8e1c1c", "#ffd6d6"),
            "Likely authentic": ("REAL", "#0f5132", "#d1ffe7"),
            "Inconclusive": ("UNSURE", "#3f3f46", "#f4f4f5"),
            "Error / unsupported file": ("ERROR", "#2d2d2d", "#f0f0f0"),
        }
        text, bg, fg = mapping.get(verdict, ("UNSURE", "#3f3f46", "#f4f4f5"))
        self.simple_result_label.setText(text)
        self.simple_result_label.setStyleSheet(
            "font-size: 36px; font-weight: 800; padding: 14px; border-radius: 8px; "
            f"background-color: {bg}; color: {fg};"
        )

    def _on_worker_finished(self) -> None:
        self.worker = None
        self.worker_thread = None

    def _set_export_enabled(self, enabled: bool) -> None:
        self.export_txt_btn.setEnabled(enabled)
        self.export_pdf_btn.setEnabled(enabled)
        self.export_json_btn.setEnabled(enabled)

    def _reset_progress(self) -> None:
        self.progress_bar.setValue(0)
        for index, step in enumerate(self.PIPELINE_STEPS):
            self.step_list.item(index).setText(f"[ ] {step}")

    def _show_error(self, message: str) -> None:
        QMessageBox.critical(self, "Error", message)
