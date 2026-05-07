from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict

import yaml


def load_config(config_path: Path) -> Dict[str, Any]:
    """Load YAML configuration from disk."""
    if not config_path.exists():
        raise FileNotFoundError(f"Missing configuration file: {config_path}")

    with config_path.open("r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file) or {}

    return config


def ensure_directories(config: Dict[str, Any], project_root: Path) -> None:
    """Create runtime directories if they do not exist."""
    reports_dir = project_root / config.get("paths", {}).get("reports_dir", "reports")
    history_dir = project_root / config.get("paths", {}).get("history_dir", "data")

    reports_dir.mkdir(parents=True, exist_ok=True)
    history_dir.mkdir(parents=True, exist_ok=True)


def main() -> int:
    """Application entry point."""
    try:
        from PyQt6.QtWidgets import QApplication

        from gui.main_window import MainWindow
    except ImportError as exc:
        print(
            "Missing GUI dependency. Install project dependencies first:\n"
            "  python -m pip install -r requirements.txt",
            file=sys.stderr,
        )
        print(f"Import error: {exc}", file=sys.stderr)
        return 1

    if getattr(sys, "frozen", False):
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        # But if config.yaml is meant to be editable, it sits next to the exe
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass and (Path(meipass) / "config.yaml").exists():
            project_root = Path(meipass)
        else:
            project_root = Path(sys.executable).parent
    else:
        project_root = Path(__file__).resolve().parent
    config = load_config(project_root / "config.yaml")
    ensure_directories(config, project_root)

    app = QApplication(sys.argv)
    app.setApplicationName("Deepfake Image Forensic Screener")

    window = MainWindow(config=config, project_root=project_root)
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
