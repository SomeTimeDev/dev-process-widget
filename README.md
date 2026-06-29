<p align="center">
  <img src="docs/preview.svg" alt="Dev Process Widget preview" width="820">
</p>

<h1 align="center">Dev Process Widget</h1>

<p align="center">
  <a href="https://www.python.org/"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white"></a>
  <img alt="Windows" src="https://img.shields.io/badge/Windows-supported-0078D4?style=for-the-badge&logo=windows&logoColor=white">
  <img alt="macOS" src="https://img.shields.io/badge/macOS-supported-111111?style=for-the-badge&logo=apple&logoColor=white">
  <img alt="Linux" src="https://img.shields.io/badge/Linux-supported-FCC624?style=for-the-badge&logo=linux&logoColor=111111">
  <img alt="MIT License" src="https://img.shields.io/badge/License-MIT-22C55E?style=for-the-badge">
</p>

Dev Process Widget is a small floating desktop panel for watching developer processes in real time. It was designed for vibe coding sessions where an LLM agent may quietly start Python, Node, TypeScript, Vite, test runners, local servers, or AI tooling in the background, and you want a calm little window that shows what is actually running.

It detects common development processes such as Python, Node, TypeScript, Bun, Deno, Vite, Next.js, uvicorn, pytest, Jupyter, and Ollama, then shows PID, type, CPU, memory, and command line details in one compact view.

## Highlights

| Feature | Status |
| --- | --- |
| Cross-platform process scanning | Uses `psutil` on Windows, macOS, and Linux. |
| Floating PySide6 interface | Frameless, translucent, draggable widget. |
| Developer process filters | Default filters for Python, Node, TypeScript, and common dev tools. |
| Copyable process report | Right-click the widget and copy the current table as plain text. |
| Native process manager shortcut | Opens Task Manager, Activity Monitor, or a Linux system monitor. |
| Privacy control | Set `show_command_line` to `false` to hide full command lines. |

## Platform Behavior

| Behavior | Windows | macOS | Linux |
| --- | --- | --- | --- |
| Process list | Supported | Supported | Supported |
| Floating widget | Supported | Supported | Supported |
| `desktop_mode` | Tries to stay behind normal windows | Qt best effort | Qt best effort |
| `pin_to_desktop_layer` | Experimental WorkerW desktop pinning | Not used | Not used |
| Config directory | `%APPDATA%\DevProcessWidget` | `~/Library/Application Support/DevProcessWidget` | `$XDG_CONFIG_HOME/dev-process-widget` or `~/.config/dev-process-widget` |

Note: real desktop-layer pinning is platform-dependent. The main monitoring experience is cross-platform, while the experimental WorkerW desktop pin is Windows-only.

## Quick Start

Windows:

```bat
run.bat
```

macOS or Linux:

```sh
chmod +x run.sh
./run.sh
```

Platform-neutral:

```sh
python run.py
```

Run in the foreground:

```sh
python run.py --foreground
```

## Manual Setup

```sh
python -m venv .venv
```

Windows:

```bat
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

macOS or Linux:

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

## Settings

If `settings.json` exists next to the source or executable, it is used as a portable config file. Otherwise, Dev Process Widget creates a config file in the platform-native user config directory.

```json
{
  "refresh_seconds": 3,
  "desktop_mode": true,
  "hide_from_taskbar": true,
  "pin_to_desktop_layer": false,
  "always_on_top": false,
  "opacity": 0.94,
  "max_rows": 12,
  "show_command_line": true,
  "exclude_self": true,
  "filters": ["python", "node", "tsx", "vite", "uvicorn", "pytest", "ollama"]
}
```

Important options:

| Option | Description |
| --- | --- |
| `refresh_seconds` | Refresh interval for the process list. |
| `desktop_mode` | Attempts to keep the widget behind normal app windows. |
| `hide_from_taskbar` | Reduces taskbar, dock, or window-switcher visibility. |
| `pin_to_desktop_layer` | Experimental real desktop-parent pinning on Windows only. |
| `always_on_top` | Keeps the widget above other windows; disables `desktop_mode` when enabled. |
| `show_command_line` | Shows full command lines. Turn it off if local paths or secrets may appear. |
| `filters` | Process names or command tokens to detect. |

## Testing

Scanner CLI:

```sh
python process_scanner.py --limit 20
```

JSON output:

```sh
python process_scanner.py --json --limit 20
```

GUI smoke test:

```sh
python run.py --smoke-test
```

Expected output:

```text
SMOKE_TEST_OK rows=3 config=...\settings.json
```

## Packaging

PyInstaller creates native artifacts for the platform it runs on. Build on Windows for a Windows `.exe`, on macOS for a macOS app, and on Linux for a Linux binary.

```sh
python build.py
```

Windows shortcut:

```bat
build.bat
```

Artifacts are written to `dist/`.

## Before Publishing

- Check `settings.json` for personal paths, window positions, or sensitive filters.
- Command lines can expose tokens, project names, or local paths; use `show_command_line: false` in sensitive environments.
- Test macOS and Linux packages on those platforms; PyInstaller does not cross-compile.

## License

Dev Process Widget is released under the [MIT License](LICENSE).
