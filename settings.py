from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any, Mapping

from platform_support import user_config_dir

APP_NAME = "DevProcessWidget"
UNIX_APP_NAME = "dev-process-widget"

DEFAULT_SETTINGS: dict[str, Any] = {
    "refresh_seconds": 3,
    "desktop_mode": True,
    "hide_from_taskbar": True,
    "pin_to_desktop_layer": False,
    "always_on_top": False,
    "opacity": 0.94,
    "max_rows": 12,
    "show_command_line": True,
    "exclude_self": True,
    "exclude_process_names": [
        "bash",
        "bash.exe",
        "cmd",
        "cmd.exe",
        "conhost",
        "conhost.exe",
        "fish",
        "login",
        "mintty",
        "mintty.exe",
        "powershell",
        "powershell.exe",
        "pwsh",
        "pwsh.exe",
        "sh",
        "sh.exe",
        "zsh"
    ],
    "filters": [
        "python",
        "pythonw",
        "py.exe",
        "node",
        "npm",
        "npx",
        "pnpm",
        "yarn",
        "bun",
        "deno",
        "tsx",
        "ts-node",
        "tsc",
        "vite",
        "next",
        "webpack",
        "uvicorn",
        "gunicorn",
        "celery",
        "pytest",
        "jupyter",
        "ollama"
    ],
    "window": {
        "x": 48,
        "y": 72,
        "width": 820,
        "height": 380
    },
    "ui": {
        "title": "Dev Processes",
        "theme": "dark"
    }
}


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _appdata_dir() -> Path:
    return user_config_dir(APP_NAME, UNIX_APP_NAME)


def settings_path() -> Path:
    """Return the active config file path.

    Priority:
    1. DEV_PROCESS_WIDGET_CONFIG env var
    2. Portable settings.json next to source/exe, if it exists
    3. Platform-native user config directory
    """
    env_path = os.environ.get("DEV_PROCESS_WIDGET_CONFIG")
    if env_path:
        return Path(env_path).expanduser()

    portable = _app_dir() / "settings.json"
    if portable.exists():
        return portable

    return _appdata_dir() / "settings.json"


def _deep_merge(base: dict[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_settings() -> dict[str, Any]:
    path = settings_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        save_settings(DEFAULT_SETTINGS, path)
        return copy.deepcopy(DEFAULT_SETTINGS)

    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError("settings root must be an object")
        return _deep_merge(DEFAULT_SETTINGS, loaded)
    except Exception as exc:
        backup = path.with_suffix(path.suffix + ".broken")
        try:
            path.replace(backup)
        except Exception:
            pass
        save_settings(DEFAULT_SETTINGS, path)
        print(f"Settings could not be read ({exc}). Reset to defaults at {path}")
        return copy.deepcopy(DEFAULT_SETTINGS)


def save_settings(settings: dict[str, Any], path: Path | None = None) -> None:
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
