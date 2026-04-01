# Deepfake Image Forensic Screener (PyQt6 + EfficientNet-B4)

A desktop forensic screening tool for **image-only** deepfake detection using a strict two-stage pipeline:

1. Metadata + provenance (C2PA/Content Credentials) checks first.
2. EfficientNet-B4 inference only when provenance is missing, inconclusive, or suspicious.

The app outputs one of these verdicts:

- Likely authentic
- Likely AI-generated or manipulated
- Suspicious
- Inconclusive

> This is a screening tool, not a perfect detector. Benchmark-to-real-world generalization remains a known limitation.

## Stack

- Python 3.10+
- PyQt6
- OpenCV + Pillow
- ExifTool via `pyexiftool`
- C2PA via `c2patool` CLI integration
- PyTorch + EfficientNet-B4 (single model only)
- SQLite for local scan history

## Project Structure

- `main.py`
- `gui/main_window.py`
- `core/file_validator.py`
- `core/metadata_analyzer.py`
- `core/c2pa_checker.py`
- `core/synthid_checker.py`
- `core/model_inference.py`
- `core/decision_engine.py`
- `utils/report_exporter.py`
- `utils/history_store.py`
- `weights/`
- `reports/`
- `config.yaml`
- `requirements.txt`
- `README.md`

## Setup

1. Install Python dependencies:

```bash
pip install -r requirements.txt
```

2. Install **ExifTool** and make sure it is in PATH.

3. Install **c2patool** CLI and make sure it is in PATH.

4. Optional: Enable SynthID verification via Google endpoint.

- Set `synthid.enabled: true` in `config.yaml`
- Set `synthid.endpoint` to your Google/Vertex SynthID verification endpoint
- Provide auth token via `SYNTHID_ACCESS_TOKEN` environment variable, or use `gcloud auth application-default login`

5. Put pretrained EfficientNet-B4 checkpoint at:

- `weights/efficientnet_b4_deepfake.pth`

## Run

```bash
python main.py
```

Windows one-command launcher:

```bat
launch_app.bat
```

This launcher activates `.venv310`, installs required dependencies if missing, checks CUDA availability, and auto-attempts CUDA PyTorch installation when an NVIDIA GPU is detected.

## GPU Support (RTX 4060)

- `config.yaml` uses `model.device: "auto"`.
- If CUDA-enabled PyTorch is available, inference runs on GPU.
- If CUDA is unavailable, the app safely falls back to CPU.
- Manual CUDA install command (if needed):

```bash
python -m pip install --upgrade --force-reinstall torch torchvision --index-url https://download.pytorch.org/whl/cu121
```

## How Decisions Are Made

1. **File validation**
   - Extension, MIME, size, dimensions, readability.
2. **Metadata/provenance analysis**
   - EXIF, XMP, IPTC, PNG text chunks, software traces, camera chain consistency.
   - C2PA Content Credentials verification.
3. **Decision from provenance first**
   - If valid provenance explicitly says AI-generated/AI-edited → `Likely AI-generated or manipulated`.
   - If provenance + camera-origin metadata strongly supports authenticity with no inconsistencies → `Likely authentic`.
4. **EfficientNet-B4 inference fallback**
   - Used only when provenance is absent/inconclusive/suspicious.
5. **Final report**
   - Verdict, confidence, metadata findings, provenance findings, model probabilities, explanation.

## Outputs

For each scan, the app generates:

- Final verdict
- Confidence score
- Metadata findings
- C2PA/provenance findings
- SynthID verification findings (when enabled)
- Model probabilities
- Human-readable explanation
- JSON-ready report payload

Export options:

- TXT
- PDF
- JSON

Local history is stored in SQLite (`data/scan_history.db`).
