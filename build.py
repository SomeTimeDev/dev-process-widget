from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
APP_NAME = "DevProcessWidget"


def main() -> int:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], cwd=ROOT)
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"], cwd=ROOT)

    subprocess.check_call(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--windowed",
            "--onefile",
            "--name",
            APP_NAME,
            "app.py",
        ],
        cwd=ROOT,
    )

    settings = ROOT / "settings.json"
    if settings.exists():
        shutil.copy2(settings, ROOT / "dist" / "settings.json")

    print(f"Built artifacts in: {ROOT / 'dist'}")
    print("PyInstaller builds are platform-native; run this on each OS you want to publish.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
