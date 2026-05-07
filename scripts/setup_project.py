import sys
import os
import yaml
from pathlib import Path

def print_step(msg):
    print(f"\n---> {msg}")

def print_ok(msg):
    print(f"     [OK] {msg}")

def print_err(msg):
    print(f"     [ERROR] {msg}")

def main():
    root = Path(__file__).parent.parent
    
    print_step("Loading Configuration")
    config_path = root / "config.yaml"
    if not config_path.exists():
        print_err("config.yaml not found!")
        sys.exit(1)
        
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    print_ok("Configuration loaded.")

    print_step("Creating Required Directories")
    dirs_to_create = [
        "models",
        config.get("model", {}).get("cache_dir", "models/huggingface"),
        config.get("paths", {}).get("reports_dir", "reports"),
        config.get("paths", {}).get("history_dir", "data"),
        "sample_images",
        "evaluation_results",
    ]
    
    for d in dirs_to_create:
        d_path = root / d
        d_path.mkdir(parents=True, exist_ok=True)
        print_ok(f"Created/verified directory: {d_path.relative_to(root)}")

    setup_cfg = config.get("setup", {})
    if setup_cfg.get("auto_download_model", True):
        print_step("Downloading/Caching Hugging Face Model")
        
        try:
            import torch
            from transformers import AutoImageProcessor, AutoModelForImageClassification
            
            model_cfg = config.get("model", {})
            model_name = model_cfg.get("name", "dima806/deepfake_vs_real_image_detection")
            cache_dir = root / model_cfg.get("cache_dir", "models/huggingface")
            
            print(f"     Downloading/checking model: {model_name}")
            print(f"     Cache directory: {cache_dir.relative_to(root)}")
            
            # This will download and cache the model if it's not already cached.
            # On subsequent runs it will just load it from the cache.
            processor = AutoImageProcessor.from_pretrained(
                model_name, 
                cache_dir=str(cache_dir)
            )
            model = AutoModelForImageClassification.from_pretrained(
                model_name, 
                cache_dir=str(cache_dir)
            )
            print_ok("Model successfully downloaded and cached.")
            
        except Exception as e:
            print_err(f"Failed to download model: {e}")
            if setup_cfg.get("require_internet_first_run", True):
                print_err("Internet connection is required for the first run to download the model.")
                sys.exit(1)

    print_step("Setup Complete!")
    print("You can now run main.py to start the application.")

if __name__ == "__main__":
    main()
