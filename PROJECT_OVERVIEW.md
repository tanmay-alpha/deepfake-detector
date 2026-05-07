# AI Image Forensic Screener — Project Overview

## Problem

The rapid rise of AI-generated images (deepfakes, Stable Diffusion, Midjourney, DALL-E, etc.) makes it increasingly difficult to verify the authenticity of visual media. This project provides a **desktop forensic screening tool** for detecting AI-generated or AI-manipulated images.

---

## Why It Is Useful

- Journalists, researchers, and educators need a reliable first-pass tool to flag suspicious images.
- Colleges and universities can use it to verify submitted photographic evidence.
- Individuals can verify images shared on social media before resharing.

---

## Main Modules

| Module | Purpose |
|---|---|
| `core/file_validator.py` | Extension, MIME, size, and dimension checks |
| `core/metadata_analyzer.py` | EXIF/XMP/IPTC/PNG metadata extraction and AI-keyword heuristics |
| `core/c2pa_checker.py` | C2PA Content Credentials verification via `c2patool` |
| `core/synthid_checker.py` | Optional Google SynthID watermark check |
| `core/model_inference.py` | Hugging Face image classifier inference |
| `core/decision_engine.py` | ML-first multi-signal verdict logic |
| `gui/main_window.py` | PyQt6 desktop UI, drag-and-drop, pipeline view |
| `utils/report_exporter.py` | JSON / TXT / PDF report export |
| `utils/history_store.py` | SQLite scan history |
| `scripts/setup_project.py` | One-time folder setup and model download |
| `scripts/check_environment.py` | Pre-flight environment check |
| `scripts/evaluate_model.py` | Batch accuracy evaluation against labeled datasets |

---

## ML Model

- **Model**: `dima806/deepfake_vs_real_image_detection` (Hugging Face)
- **Architecture**: EfficientNet-based image classifier
- **Downloaded on first run** and cached locally at `models/huggingface/`
- **Device**: Auto-detected (CUDA if available, otherwise CPU)

---

## Forensic Checks (Optional Add-ons)

| Check | Tool | Fallback |
|---|---|---|
| EXIF / XMP metadata | ExifTool | Pillow EXIF |
| Content Credentials | c2patool | "Unavailable" note |
| SynthID watermark | Vertex AI endpoint | Disabled |

All forensic checks are **optional**. The app runs with only the ML model if external tools are missing.

---

## Setup Flow

1. Double-click `launch_app.bat`
2. `.venv` created automatically
3. Dependencies installed silently
4. `scripts/setup_project.py` downloads the model on first run
5. GUI launches

---

## Evaluation Flow

```bash
python scripts/evaluate_model.py --dataset path/to/dataset --threshold 0.70
```

Dataset format:
```
dataset/
  real/
  fake/
```

---

## Limitations

- Model accuracy depends on training data; novel generators may evade detection.
- Missing EXIF/C2PA alone does not prove an image is fake.
- This is a screening tool, not a certified authentication system.
- Results must be cross-verified for high-stakes decisions.

---

## Future Improvements

- Add video frame sampling support.
- Integrate additional SOTA models (CLIP-based, GAN-detector).
- Add ensemble voting across multiple classifiers.
- Add calibrated probability output.
