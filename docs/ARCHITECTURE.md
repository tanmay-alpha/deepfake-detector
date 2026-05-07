# Architecture: AI Image Forensic Screener

## App Flow

```
User drops/selects image
        ↓
FileValidator         — extension, MIME, size, dimensions
        ↓
MetadataAnalyzer      — EXIF/XMP/IPTC/PNG text (ExifTool → Pillow fallback)
        ↓
C2PAChecker           — Content Credentials via c2patool (optional)
        ↓
SynthIDChecker        — Google SynthID watermark API (optional, disabled by default)
        ↓
EfficientNetB4Inferencer — Hugging Face image classifier (cached locally)
        ↓
DecisionEngine        — ML-first verdict with provenance as supporting signal
        ↓
GUI display + Report export (JSON / TXT / PDF)
```

---

## Module Details

### FileValidator (`core/file_validator.py`)
- Checks: extension whitelist, MIME sniffing, file size limit, image dimensions
- Returns `ValidationResult` with `valid: bool` and `errors: list`

### MetadataAnalyzer (`core/metadata_analyzer.py`)
- Uses ExifTool via `pyexiftool` if available; falls back to Pillow EXIF
- Extracts: EXIF, XMP, IPTC, PNG text chunks
- Flags: AI generator keywords, editing software traces, stripped metadata pattern
- Returns `MetadataAnalysisResult`

### C2PAChecker (`core/c2pa_checker.py`)
- Calls `c2patool` CLI if present
- Parses JSON output for manifest, issuer, AI flags
- Returns `C2PAResult` with `status: "valid" | "missing" | "invalid" | "unavailable"`
- Missing C2PA is **neutral** — not evidence of fakery

### SynthIDChecker (`core/synthid_checker.py`)
- Calls configured Vertex AI endpoint (disabled by default)
- Returns `SynthIDResult` with `detected: bool`

### EfficientNetB4Inferencer (`core/model_inference.py`)
- Lazy-loads `dima806/deepfake_vs_real_image_detection` from Hugging Face
- Caches to `models/huggingface/` on first run
- Returns `InferenceResult` with `fake_probability`, `real_probability`, `confidence`

### DecisionEngine (`core/decision_engine.py`)
**Priority rules:**
1. Valid C2PA AI flag → FAKE (confidence 0.96)
2. SynthID detected → FAKE
3. AI metadata keyword + weak/no ML real signal → FAKE
4. ML fake prob ≥ `high_conf_threshold` (0.90) → FAKE
5. ML real prob ≥ `authentic_threshold` (0.70) → REAL
6. ML fake prob ≥ `fake_threshold` (0.65) → FAKE
7. Otherwise → INCONCLUSIVE
- Missing C2PA/EXIF is informational, not suspicious by itself

### ReportExporter (`utils/report_exporter.py`)
- Exports: JSON (machine-readable), TXT (plain text), PDF (reportlab)

### Setup Scripts
- `scripts/setup_project.py`: creates directories, downloads model
- `scripts/check_environment.py`: validates Python, venv, packages, model cache, tools
- `scripts/evaluate_model.py`: batch accuracy evaluation
