from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import psutil

DEFAULT_FILTERS = [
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
    "ollama",
]

PROCESS_ATTRS = ["pid", "name", "exe", "cmdline", "username", "memory_info", "create_time", "status"]


@dataclass(slots=True)
class ProcessInfo:
    pid: int
    name: str
    kind: str
    cpu_percent: float
    memory_mb: float
    command: str
    username: str | None
    status: str | None
    started_at: str | None


def _join_cmdline(cmdline: Any) -> str:
    if not cmdline:
        return ""
    if isinstance(cmdline, str):
        return cmdline
    try:
        if os.name != "nt":
            return shlex.join([str(part) for part in cmdline])
        return subprocess.list2cmdline([str(part) for part in cmdline])
    except Exception:
        return " ".join(str(part) for part in cmdline)


def _basename(value: str | None) -> str:
    if not value:
        return ""
    try:
        return Path(value).name
    except Exception:
        return value.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]


def _contains_any(haystack: str, needles: Iterable[str]) -> bool:
    return any(needle and needle in haystack for needle in needles)


def _tokenize_process_text(name: str, exe: str | None, command: str) -> list[str]:
    """Tokenize process metadata for safer filter matching.

    Naive substring matching creates noisy false positives: for example the
    `tsc` filter matches `Microsoft`. We split on non-command characters and
    match executable-ish tokens instead.
    """
    text = f"{name} {exe or ''} {command}".lower()
    return [token for token in re.split(r"[^a-z0-9_.-]+", text) if token]


def _token_matches_filter(token: str, filter_text: str) -> bool:
    filter_text = filter_text.strip().lower()
    if not filter_text:
        return False
    if token == filter_text:
        return True

    # Match executable names and common wrappers: node.exe, node_repl.exe,
    # pythonw.exe, npm.cmd, vite-node, etc. Avoid plain substring matching so
    # `tsc` does not match `microsoft`.
    if "." not in filter_text and token.startswith((filter_text + ".", filter_text + "-", filter_text + "_")):
        return True

    # Some command lines contain package/bin paths such as @vue/cli-service or
    # node_modules/.bin/ts-node; tokenization keeps those as exact tokens.
    return False


def _matches_filters(name: str, exe: str | None, command: str, filters: Iterable[str]) -> bool:
    tokens = _tokenize_process_text(name, exe, command)
    return any(_token_matches_filter(token, filter_text) for token in tokens for filter_text in filters)


def detect_kind(name: str, command: str) -> str:
    haystack = f"{name} {command}".lower()

    if _contains_any(haystack, ["ts-node", "tsx", "typescript", " tsc", ".ts", ".tsx", "vite", "next"]):
        return "TypeScript"
    if _contains_any(haystack, ["python", "pythonw", "py.exe", "uvicorn", "gunicorn", "celery", "pytest", "jupyter"]):
        return "Python"
    if _contains_any(haystack, ["node", "npm", "npx", "pnpm", "yarn", "webpack"]):
        return "Node"
    if _contains_any(haystack, ["bun"]):
        return "Bun"
    if _contains_any(haystack, ["deno"]):
        return "Deno"
    if _contains_any(haystack, ["ollama"]):
        return "AI"
    return "Dev"


def _started_at(timestamp: float | None) -> str | None:
    if not timestamp:
        return None
    try:
        return datetime.fromtimestamp(timestamp).strftime("%H:%M:%S")
    except Exception:
        return None


def _display_command(name: str, exe: str | None, command: str, show_command_line: bool) -> str:
    if show_command_line and command:
        return command
    if exe:
        return _basename(exe)
    return name


def prime_cpu_counters(delay: float = 0.20) -> None:
    """Prime psutil's non-blocking cpu_percent counters.

    psutil returns 0.0 the first time cpu_percent(interval=None) is called for a
    process. Priming once and waiting briefly makes the next scan meaningful.
    """
    for proc in psutil.process_iter():
        try:
            proc.cpu_percent(interval=None)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    if delay > 0:
        time.sleep(delay)


def scan_processes(settings: dict[str, Any] | None = None, limit: int | None = None) -> list[ProcessInfo]:
    settings = settings or {}
    filters = [str(item).lower() for item in settings.get("filters", DEFAULT_FILTERS)]
    show_command_line = bool(settings.get("show_command_line", True))
    exclude_self = bool(settings.get("exclude_self", True))
    exclude_pids = {int(pid) for pid in settings.get("exclude_pids", []) if str(pid).isdigit()}
    exclude_process_names = {
        str(name).strip().lower()
        for name in settings.get(
            "exclude_process_names",
            ["bash.exe", "sh.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe", "mintty.exe"],
        )
        if str(name).strip()
    }
    if exclude_self:
        exclude_pids.add(os.getpid())

    rows: list[ProcessInfo] = []

    for proc in psutil.process_iter(attrs=PROCESS_ATTRS, ad_value=None):
        try:
            info = proc.info
            pid = int(info.get("pid") or proc.pid)
            if pid in exclude_pids:
                continue

            name = str(info.get("name") or "")
            if name.lower() in exclude_process_names:
                continue
            exe = info.get("exe")
            command = _join_cmdline(info.get("cmdline"))
            if filters and not _matches_filters(name, str(exe) if exe else None, command, filters):
                continue

            memory_info = info.get("memory_info")
            rss = getattr(memory_info, "rss", 0) if memory_info is not None else 0
            memory_mb = rss / (1024 * 1024)

            try:
                cpu = float(proc.cpu_percent(interval=None))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                cpu = 0.0

            rows.append(
                ProcessInfo(
                    pid=pid,
                    name=name or _basename(str(exe) if exe else None) or "unknown",
                    kind=detect_kind(name, command),
                    cpu_percent=round(cpu, 1),
                    memory_mb=round(memory_mb, 1),
                    command=_display_command(name, str(exe) if exe else None, command, show_command_line),
                    username=info.get("username"),
                    status=info.get("status"),
                    started_at=_started_at(info.get("create_time")),
                )
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
        except Exception:
            # A widget should not crash because one process vanished or exposes odd metadata.
            continue

    rows.sort(key=lambda item: (item.cpu_percent, item.memory_mb), reverse=True)
    if limit is None:
        limit = settings.get("max_rows")
    if limit:
        rows = rows[: int(limit)]
    return rows


def format_report(processes: list[ProcessInfo]) -> str:
    if not processes:
        return "No matching developer processes found."

    lines = ["PID     TYPE        CPU     RAM       COMMAND"]
    lines.append("-" * 88)
    for proc in processes:
        command = proc.command.replace("\r", " ").replace("\n", " ")
        lines.append(
            f"{proc.pid:<7} {proc.kind:<10} {proc.cpu_percent:>5.1f}% {proc.memory_mb:>7.1f}MB  {command}"
        )
    return "\n".join(lines)


def _main() -> int:
    parser = argparse.ArgumentParser(description="List Python/Node/TypeScript developer processes.")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of a text table.")
    parser.add_argument("--limit", type=int, default=20, help="Maximum rows to print.")
    parser.add_argument("--no-prime", action="store_true", help="Skip CPU counter priming.")
    args = parser.parse_args()

    if not args.no_prime:
        prime_cpu_counters()
    rows = scan_processes(limit=args.limit)
    if args.json:
        print(json.dumps([asdict(row) for row in rows], indent=2, ensure_ascii=False))
    else:
        print(format_report(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
