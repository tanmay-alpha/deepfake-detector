"""
Evaluate the deepfake detection model against a labeled dataset.

Dataset folder format:
  dataset/
    real/   <- images known to be authentic
    fake/   <- images known to be AI-generated

Usage:
  python scripts/evaluate_model.py --dataset path/to/dataset --threshold 0.70
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

SUPPORTED = {".jpg", ".jpeg", ".png", ".webp"}


def run_evaluation(dataset_dir: Path, threshold: float, cache_dir: str, model_name: str) -> None:
    try:
        import torch
        from transformers import AutoImageProcessor, AutoModelForImageClassification
        from PIL import Image
    except ImportError as e:
        print(f"[ERROR] Missing dependency: {e}")
        sys.exit(1)

    real_dir = dataset_dir / "real"
    fake_dir = dataset_dir / "fake"

    if not real_dir.is_dir() or not fake_dir.is_dir():
        print("[ERROR] Dataset must have 'real/' and 'fake/' subdirectories.")
        sys.exit(1)

    real_images = [p for p in real_dir.iterdir() if p.suffix.lower() in SUPPORTED]
    fake_images = [p for p in fake_dir.iterdir() if p.suffix.lower() in SUPPORTED]
    total = len(real_images) + len(fake_images)
    print(f"Dataset: {len(real_images)} real, {len(fake_images)} fake  ({total} total)")

    if total == 0:
        print("[ERROR] No images found.")
        sys.exit(1)

    print(f"Loading model: {model_name} from cache: {cache_dir}")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    processor = AutoImageProcessor.from_pretrained(model_name, cache_dir=cache_dir)
    model = AutoModelForImageClassification.from_pretrained(model_name, cache_dir=cache_dir).to(device)
    model.eval()

    # Resolve label indices
    id2label = getattr(getattr(model, "config", None), "id2label", {}) or {}
    fake_idx, real_idx = 1, 0
    for idx, label in id2label.items():
        if "fake" in str(label).lower():
            fake_idx = int(idx)
        elif "real" in str(label).lower():
            real_idx = int(idx)

    tp = fp = tn = fn = 0

    def predict(image_path: Path) -> str:
        with Image.open(image_path) as img:
            rgb = img.convert("RGB")
        inputs = processor(images=rgb, return_tensors="pt").to(device)
        with torch.no_grad():
            logits = model(**inputs).logits
        probs = torch.softmax(logits, dim=-1).flatten().tolist()
        fake_prob = probs[fake_idx] if fake_idx < len(probs) else 0.0
        return "fake" if fake_prob >= threshold else "real"

    print("Evaluating real images...")
    for img_path in real_images:
        try:
            pred = predict(img_path)
            if pred == "real":
                tn += 1
            else:
                fp += 1
        except Exception as e:
            print(f"  [SKIP] {img_path.name}: {e}")

    print("Evaluating fake images...")
    for img_path in fake_images:
        try:
            pred = predict(img_path)
            if pred == "fake":
                tp += 1
            else:
                fn += 1
        except Exception as e:
            print(f"  [SKIP] {img_path.name}: {e}")

    evaluated = tp + fp + tn + fn
    accuracy = (tp + tn) / evaluated if evaluated else 0
    precision = tp / (tp + fp) if (tp + fp) else 0
    recall = tp / (tp + fn) if (tp + fn) else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0
    fpr = fp / (fp + tn) if (fp + tn) else 0
    fnr = fn / (fn + tp) if (fn + tp) else 0

    print("\n=== EVALUATION RESULTS ===")
    print(f"Threshold:   {threshold}")
    print(f"Evaluated:   {evaluated} / {total}")
    print(f"Accuracy:    {accuracy:.4f} ({accuracy:.1%})")
    print(f"Precision:   {precision:.4f}")
    print(f"Recall:      {recall:.4f}")
    print(f"F1 Score:    {f1:.4f}")
    print(f"FPR (false alarm rate): {fpr:.4f}")
    print(f"FNR (missed fakes):     {fnr:.4f}")
    print(f"\nConfusion Matrix:")
    print(f"  True Positive  (fake  → fake):  {tp}")
    print(f"  False Positive (real  → fake):  {fp}")
    print(f"  True Negative  (real  → real):  {tn}")
    print(f"  False Negative (fake  → real):  {fn}")
    print(
        "\n[WARNING] Do not report accuracy without specifying the dataset, threshold, and image types used."
        "\nAccuracy varies significantly depending on image source and model distribution."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate deepfake detection model accuracy.")
    parser.add_argument("--dataset", required=True, help="Path to dataset folder with real/ and fake/ subdirs.")
    parser.add_argument("--threshold", type=float, default=0.70, help="Fake probability threshold (default: 0.70)")
    parser.add_argument("--cache-dir", default="models/huggingface", help="Hugging Face model cache dir.")
    parser.add_argument(
        "--model",
        default="dima806/deepfake_vs_real_image_detection",
        help="Hugging Face model name.",
    )
    args = parser.parse_args()

    dataset_dir = Path(args.dataset).expanduser().resolve()
    if not dataset_dir.is_dir():
        print(f"[ERROR] Dataset directory not found: {dataset_dir}")
        sys.exit(1)

    cache_dir = str(Path(args.cache_dir).resolve())
    run_evaluation(dataset_dir, args.threshold, cache_dir, args.model)


if __name__ == "__main__":
    main()
