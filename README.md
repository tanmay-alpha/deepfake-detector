# AI Image Forensic Screener

> A desktop tool for detecting AI-generated and deepfake images using machine learning and forensic metadata analysis.

---

## Features

- **One-click setup** — double-click `launch_app.bat`, the rest is automatic
- **ML-based detection** — Hugging Face EfficientNet classifier (`dima806/deepfake_vs_real_image_detection`)
- **Forensic metadata analysis** — EXIF, XMP, IPTC, PNG text chunk analysis for AI-generator keywords
- **C2PA Content Credentials** — verifies cryptographic image provenance (optional)
- **SynthID watermark detection** — optional Google AI watermark check
- **Batch evaluation** — measure model accuracy against labeled datasets
- **Export reports** — JSON, TXT, and PDF forensic reports
- **SQLite scan history** — keeps a local log of all scans

---

## Tech Stack

| Component | Technology |
|---|---|
| GUI | PyQt6 |
| ML Model | Hugging Face Transformers (EfficientNet) |
| Image Processing | Pillow, OpenCV |
| Metadata | pyexiftool / Pillow fallback |
| Provenance | c2patool CLI |
| Reports | reportlab |
| DB | SQLite (built-in) |
| Config | YAML |
| Setup | Python + Windows Batch |

---

## How It Works

1. User selects or drags in an image.
2. File is validated (extension, MIME type, size, dimensions).
3. EXIF/XMP/IPTC/PNG metadata is extracted and checked for AI-generator markers.
4. C2PA Content Credentials are verified (if `c2patool` is available).
5. Optional SynthID watermark check (if configured).
6. ML classifier runs inference and produces `fake_probability` and `real_probability`.
7. Decision engine applies ML-first verdict:
   - Strong real prediction → **Likely authentic**
   - Strong fake prediction → **Likely AI-generated or manipulated**
   - Low confidence or conflicting signals → **Inconclusive**
8. Full forensic report displayed and exportable.

---

## How to Run

**Option 1: One-Click (Windows)**

```
Double-click launch_app.bat
```

This automatically:
- Creates a Python virtual environment
- Installs all dependencies
- Downloads the AI model on first run (requires internet once)
- Launches the GUI

**Option 2: Manual**

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
python scripts/setup_project.py
python main.py
```

> **First run requires internet** to download the Hugging Face model (~200MB).  
> After that, the app works fully offline using the cached model in `models/huggingface/`.

---

## How to Build EXE (Windows)

```
Double-click build_exe.bat
```

This runs setup, tests, compiles, and packages into `dist/DeepfakeDetector/DeepfakeDetector.exe`.

If the model is already cached, it will be bundled into the EXE folder automatically.

---

## How to Evaluate Accuracy

```bash
python scripts/evaluate_model.py --dataset path/to/dataset --threshold 0.70
```

Dataset format:
```
dataset/
  real/   <- authentic images
  fake/   <- AI-generated images
```

Outputs: accuracy, precision, recall, F1, FPR, FNR, confusion matrix.

See `docs/EVALUATION.md` for full instructions and recommended datasets (CIFAKE, GenImage).

> **Honest accuracy note**: This project targets 85–90%+ accuracy on well-labeled datasets after threshold tuning.  
> Actual accuracy **must be measured** on your own dataset. Do not report accuracy without measurement.

---

## Optional Tools

| Tool | Purpose | Without It |
|---|---|---|
| ExifTool | Deep metadata forensics | Falls back to Pillow EXIF |
| c2patool | Content Credentials verification | "C2PA unavailable" note shown |
| SynthID API | Invisible watermark check | Disabled by default |

The app **works without all optional tools**.

---

## Troubleshooting

| Issue | Fix |
|---|---|
| `No module named 'cv2'` | Run `pip install opencv-python` or use `launch_app.bat` |
| `Model unavailable locally` | Run `python scripts/setup_project.py` with internet |
| `PyQt6 not found` | Run `pip install PyQt6` |
| App crashes on startup | Run `python scripts/check_environment.py` for diagnostics |

---

## Project Structure

```
core/           — Detection pipeline modules
gui/            — PyQt6 UI
utils/          — Report export and scan history
scripts/        — Setup, environment check, evaluation
docs/           — Architecture and evaluation documentation
tools/          — Bundled c2patool binary (Windows)
models/         — Model cache (auto-populated on first run)
reports/        — Auto-saved scan reports
sample_images/  — Place test images here
config.yaml     — All configurable settings
requirements.txt
launch_app.bat  — One-click launcher
build_exe.bat   — Build distributable EXE
```

---

## Limitations

- ML model may not detect images from AI generators not in its training set.
- Missing EXIF/C2PA metadata alone does not prove an image is fake.
- This is a forensic screening tool, not a certified authentication system.
- Results should be cross-verified for high-stakes use cases.

---

## LinkedIn Demo Note

> If you are showcasing this project on LinkedIn, run it against a labeled set of test images using `evaluate_model.py`, and report actual measured accuracy numbers. Describe the dataset you used and the threshold applied.
>
> Sample caption:
> *"Built an AI image forensic screener using Hugging Face EfficientNet + C2PA provenance verification + EXIF metadata analysis. Achieved X% accuracy on [dataset] at threshold 0.70. Full source on GitHub."*

---

## Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [Evaluation Guide](docs/EVALUATION.md)
- [Project Overview](PROJECT_OVERVIEW.md)
