# Model Evaluation Guide

## Dataset Format

Organize your dataset as:

```
dataset/
  real/      ← images known to be authentic (from cameras, trusted sources)
  fake/      ← images known to be AI-generated (Stable Diffusion, Midjourney, DALL-E, etc.)
```

Supported image formats: `.jpg`, `.jpeg`, `.png`, `.webp`

### Recommended Datasets

| Dataset | Source | Notes |
|---|---|---|
| CIFAKE | https://huggingface.co/datasets/gcm75/CIFAKE | 60,000 real + 60,000 fake |
| GenImage | https://github.com/GenImage-Dataset/GenImage | Multiple generators |
| FaceForensics++ | https://github.com/ondyari/FaceForensics | Face-focused |

> You can also collect your own dataset. Make sure labels are trustworthy.

---

## Running Evaluation

```bash
python scripts/evaluate_model.py --dataset path/to/dataset --threshold 0.70
```

Options:

| Flag | Default | Description |
|---|---|---|
| `--dataset` | (required) | Path to dataset folder |
| `--threshold` | 0.70 | Fake probability threshold |
| `--cache-dir` | `models/huggingface` | Local model cache path |
| `--model` | `dima806/deepfake_vs_real_image_detection` | HF model name |

---

## Metrics Generated

| Metric | Description |
|---|---|
| Accuracy | (TP + TN) / Total |
| Precision | TP / (TP + FP) — of images flagged as fake, how many truly are |
| Recall | TP / (TP + FN) — of all fakes, how many were caught |
| F1 Score | Harmonic mean of Precision and Recall |
| FPR | False Positive Rate — real images wrongly flagged as fake |
| FNR | False Negative Rate — fake images missed |
| Confusion Matrix | TP / FP / TN / FN breakdown |

---

## Sample Output

```
Dataset: 500 real, 500 fake  (1000 total)
Threshold:   0.70
Accuracy:    0.8740 (87.4%)
Precision:   0.8901
Recall:      0.8520
F1 Score:    0.8706
FPR:         0.1040
FNR:         0.1480

Confusion Matrix:
  True Positive  (fake  → fake):  426
  False Positive (real  → fake):   52
  True Negative  (real  → real):  448
  False Negative (fake  → real):   74
```

---

## Important Warnings

> **Do not claim guaranteed accuracy without measurement.**
>
> - Accuracy varies heavily by dataset type, image resolution, and generator style.
> - The model may underperform on generators not present in its training set.
> - Run evaluation on your specific dataset before publishing any accuracy claims.
> - Report the dataset name, size, threshold, and conditions alongside any accuracy figure.

---

## Tuning Threshold

- Higher threshold (e.g., 0.85): fewer fake detections, lower FPR, higher FNR
- Lower threshold (e.g., 0.55): more fake detections, higher FPR, lower FNR
- Recommended default: **0.70** for balanced precision/recall
