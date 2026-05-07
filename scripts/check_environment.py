import sys
import os
import yaml
from pathlib import Path

def print_ok(msg):
    print(f"[OK] {msg}")

def print_warn(msg):
    print(f"[WARN] {msg}")

def print_err(msg):
    print(f"[ERROR] {msg}")

def main():
    root = Path(__file__).parent.parent
    
    # 1. Check Python version
    if sys.version_info < (3, 10):
        print_err(f"Python 3.10+ is recommended, found {sys.version_info.major}.{sys.version_info.minor}")
    else:
        print_ok(f"Python version {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")

    # 2. Check virtual environment
    if not (hasattr(sys, 'real_prefix') or (hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix)):
        print_warn("Not running inside a virtual environment.")
    else:
        print_ok("Virtual environment is active.")

    # 3. Check config.yaml
    config_path = root / "config.yaml"
    if not config_path.exists():
        print_err("config.yaml not found!")
        sys.exit(1)
    
    print_ok("config.yaml found.")
    
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
    except Exception as e:
        print_err(f"Failed to parse config.yaml: {e}")
        sys.exit(1)

    # 4. Check model cache
    model_config = config.get("model", {})
    cache_dir = root / model_config.get("cache_dir", "models/huggingface")
    
    if cache_dir.exists() and any(cache_dir.iterdir()):
        print_ok("Model cache available locally.")
    else:
        print_warn("Model cache missing. Setup required for first run.")

    # 5. Optional Tools
    import shutil
    metadata_cfg = config.get("metadata", {})
    exiftool_cmd = metadata_cfg.get("exiftool_path", "exiftool")
    if shutil.which(exiftool_cmd) or shutil.which("exiftool.exe"):
        print_ok("ExifTool is available.")
    else:
        print_warn("ExifTool missing, Pillow fallback will be used.")

    c2pa_cli = config.get("provenance", {}).get("c2pa_cli", "c2patool")
    if shutil.which(c2pa_cli) or shutil.which("c2patool.exe") or (root / c2pa_cli).exists() or (root / f"{c2pa_cli}.exe").exists():
        print_ok("c2patool is available.")
    else:
        print_warn("C2PA tool missing, provenance check disabled or will return unavailable.")

    synthid_cfg = config.get("synthid", {})
    if synthid_cfg.get("enabled", False):
        if synthid_cfg.get("endpoint"):
            print_ok("SynthID configured and enabled.")
        else:
            print_warn("SynthID enabled but missing endpoint.")
    else:
        print_warn("SynthID disabled in config.")

    # 6. Check permissions
    try:
        reports_dir = root / config.get("paths", {}).get("reports_dir", "reports")
        reports_dir.mkdir(parents=True, exist_ok=True)
        test_file = reports_dir / ".write_test"
        test_file.touch()
        test_file.unlink()
        print_ok("Write permissions for reports directory are valid.")
    except Exception as e:
        print_err(f"Write permission check failed: {e}")

    # 7. Check required packages
    missing_critical = []
    missing_optional = []
    for pkg, import_name, required in [
        ("PyQt6", "PyQt6", True),
        ("torch", "torch", True),
        ("transformers", "transformers", True),
        ("Pillow", "PIL", True),
        ("PyYAML", "yaml", True),
        ("opencv-python", "cv2", False),
        ("reportlab", "reportlab", False),
    ]:
        try:
            __import__(import_name)
        except ImportError:
            if required:
                missing_critical.append(pkg)
            else:
                missing_optional.append(pkg)

    if missing_critical:
        for pkg in missing_critical:
            print_err(f"Missing required package: {pkg}")
        sys.exit(1)
    else:
        print_ok("Required packages are installed.")

    for pkg in missing_optional:
        print_warn(f"Optional package missing: {pkg} (not required for startup)")

if __name__ == "__main__":
    main()
