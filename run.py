from __future__ import annotations

import subprocess
import sys
import venv
from pathlib import Path


ROOT = Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"


def _venv_python(gui: bool = False) -> Path:
    if sys.platform == "win32":
        name = "pythonw.exe" if gui else "python.exe"
        return VENV_DIR / "Scripts" / name
    return VENV_DIR / "bin" / "python"


def _ensure_venv() -> None:
    if not _venv_python().exists():
        print("Creating virtual environment...")
        venv.EnvBuilder(with_pip=True).create(VENV_DIR)


def _install_deps() -> None:
    python = _venv_python()
    print("Installing/updating dependencies...")
    subprocess.check_call([str(python), "-m", "pip", "install", "--upgrade", "pip"], cwd=ROOT)
    subprocess.check_call([str(python), "-m", "pip", "install", "-r", "requirements.txt"], cwd=ROOT)


def main() -> int:
    _ensure_venv()
    _install_deps()

    args = [arg for arg in sys.argv[1:] if arg != "--foreground"]
    foreground = "--foreground" in sys.argv[1:] or "--smoke-test" in args
    python = _venv_python(gui=(sys.platform == "win32" and not foreground))
    command = [str(python), str(ROOT / "app.py"), *args]

    if foreground:
        return subprocess.call(command, cwd=ROOT)

    print("Starting Dev Process Widget...")
    subprocess.Popen(command, cwd=ROOT, start_new_session=(sys.platform != "win32"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
