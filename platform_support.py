from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def platform_key() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("linux"):
        return "linux"
    return "other"


def user_config_dir(app_name: str, unix_name: str | None = None) -> Path:
    """Return a platform-native per-user config directory."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / app_name

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / app_name

    xdg_config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config_home).expanduser() if xdg_config_home else Path.home() / ".config"
    return base / (unix_name or app_name)


def process_manager_label() -> str:
    platform = platform_key()
    if platform == "windows":
        return "Open Task Manager"
    if platform == "macos":
        return "Open Activity Monitor"
    return "Open System Monitor"


def open_process_manager() -> None:
    platform = platform_key()
    if platform == "windows":
        subprocess.Popen(["taskmgr.exe"])
        return

    if platform == "macos":
        subprocess.Popen(["open", "-a", "Activity Monitor"])
        return

    for candidate in [
        "gnome-system-monitor",
        "plasma-systemmonitor",
        "xfce4-taskmanager",
        "mate-system-monitor",
        "lxqt-taskmanager",
        "qps",
        "ksysguard",
    ]:
        executable = shutil.which(candidate)
        if executable:
            subprocess.Popen([executable])
            return

    raise RuntimeError("No supported Linux system monitor was found on PATH.")


def open_config_file(path: Path) -> None:
    platform = platform_key()
    if platform == "windows":
        subprocess.Popen(["notepad.exe", str(path)])
        return

    if platform == "macos":
        subprocess.Popen(["open", str(path)])
        return

    opener = shutil.which("xdg-open")
    if opener:
        subprocess.Popen([opener, str(path)])
        return

    raise RuntimeError("xdg-open was not found on PATH.")
