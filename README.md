# Deepfake Image Forensic Screener

A desktop forensic screening tool for image-only deepfake detection. The app validates an image, checks metadata and C2PA Content Credentials, optionally checks SynthID, and uses a Hugging Face image-classification fallback model when provenance is inconclusive.

This is a screening tool, not a perfect detector. Results should be treated as forensic indicators, not proof.

## Features

- PyQt6 desktop UI with drag-and-drop image selection
- File validation for extension, MIME type, file size, dimensions, and readability
- EXIF/XMP/IPTC/PNG metadata analysis with AI-generator and editing-tool heuristics
- C2PA Content Credentials verification through the bundled `c2patool`
- Optional Google SynthID endpoint integration
- Hugging Face model fallback for inconclusive provenance
- SQLite scan history and JSON/TXT/PDF report export

## Requirements

- Python 3.10 or newer
- Windows, macOS, or Linux
- Internet access the first time the Hugging Face model is downloaded
- Optional: ExifTool installed and available as `exiftool`

The repository includes a Windows `c2patool` binary at `tools/c2patool/c2patool.exe`. On other operating systems, install `c2patool` separately and update `config.yaml`.

## Setup

Recommended Windows launcher:

```bat
launch_app.bat
```

Manual setup:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python main.py
```

On macOS/Linux, activate the environment with:

```bash
source .venv/bin/activate
```

## Configuration

Edit `config.yaml` for local settings:

- `provenance.c2pa_cli`: path to `c2patool`, defaults to the bundled Windows binary
- `metadata.exiftool_path`: path/name for ExifTool, defaults to `exiftool`
- `model.huggingface_model`: Hugging Face image-classification model
- `model.device`: `auto`, `cuda`, or `cpu`
- `synthid.enabled`: set to `true` only when a valid endpoint and auth are configured

Runtime outputs are written to:

- `reports/scan_report_*.json`
- `data/scan_history.db`

These runtime files are ignored by git.

## Run Checks

```bash
python -m compileall -q main.py core gui utils
python -m unittest discover -s tests
```

## Project Structure

- `main.py`: application entry point
- `gui/main_window.py`: PyQt6 UI and analysis worker
- `core/`: validation, metadata, provenance, SynthID, model, and decision logic
- `utils/`: report export and SQLite history
- `tools/`: bundled C2PA CLI files
- `config.yaml`: local configuration
- `requirements.txt`: Python dependencies
