from __future__ import annotations

import os
import sys
from datetime import datetime

if os.name == "nt":
    import ctypes
    from ctypes import wintypes
else:  # pragma: no cover - exercised on non-Windows platforms
    ctypes = None  # type: ignore[assignment]
    wintypes = None  # type: ignore[assignment]

try:
    from PySide6.QtCore import QPoint, Qt, QTimer
    from PySide6.QtGui import QAction, QColor, QBrush
    from PySide6.QtWidgets import (
        QApplication,
        QAbstractItemView,
        QFrame,
        QGraphicsDropShadowEffect,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QMenu,
        QPushButton,
        QTableWidget,
        QTableWidgetItem,
        QVBoxLayout,
        QWidget,
    )
except ImportError as exc:  # pragma: no cover - exercised manually when deps are absent
    print("PySide6 is not installed. Run: python -m pip install -r requirements.txt")
    raise

from process_scanner import ProcessInfo, format_report, prime_cpu_counters, scan_processes
from platform_support import open_config_file, open_process_manager, process_manager_label
from settings import load_settings, save_settings, settings_path


KIND_COLORS = {
    "Python": "#7dd3fc",
    "Node": "#86efac",
    "TypeScript": "#93c5fd",
    "Bun": "#facc15",
    "Deno": "#e5e7eb",
    "AI": "#c084fc",
    "Dev": "#f9a8d4",
}


HWND_BOTTOM = 1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SMTO_NORMAL = 0x0000


def _find_desktop_workerw() -> int | None:
    """Return the Windows desktop WorkerW/Progman HWND, if available.

    This is the same general layer used by Rainmeter-style desktop widgets:
    the window becomes a child of the desktop instead of staying above normal
    app windows. If Windows changes its shell layout, callers can gracefully
    fall back to a normal non-topmost window.
    """
    if os.name != "nt" or ctypes is None or wintypes is None:
        return None

    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowExW.restype = wintypes.HWND
    user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    user32.SendMessageTimeoutW.restype = wintypes.LPARAM

    progman = user32.FindWindowW("Progman", None)
    if not progman:
        return None

    # Ask Explorer to create the extra WorkerW layer when it is not present.
    result = ctypes.c_void_p()
    user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, SMTO_NORMAL, 1000, ctypes.byref(result))

    workerw = ctypes.c_void_p()
    enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [enum_proc_type, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL

    @enum_proc_type
    def enum_windows(hwnd, _lparam):  # noqa: ANN001 - Win32 callback type
        shell_view = user32.FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None)
        if shell_view:
            # Prefer the WorkerW behind the icon layer. If it does not exist,
            # use the window that owns SHELLDLL_DefView, then Progman fallback.
            next_worker = user32.FindWindowExW(0, hwnd, "WorkerW", None)
            workerw.value = next_worker or hwnd
            return False
        return True

    user32.EnumWindows(enum_windows, 0)
    return int(workerw.value or progman)


def _pin_hwnd_to_desktop(hwnd: int) -> bool:
    if os.name != "nt" or ctypes is None or wintypes is None or not hwnd:
        return False
    desktop_hwnd = _find_desktop_workerw()
    if not desktop_hwnd:
        return False
    user32 = ctypes.windll.user32
    user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
    user32.SetParent.restype = wintypes.HWND
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.SetParent(hwnd, desktop_hwnd)
    return bool(user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))


class DevProcessWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.settings = load_settings()
        self.processes: list[ProcessInfo] = []
        self._drag_offset: QPoint | None = None
        self._desktop_pinned = False

        self.setWindowTitle("Dev Process Widget")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowOpacity(float(self.settings.get("opacity", 0.94)))
        self._apply_window_flags()
        self._build_ui()
        self._restore_geometry()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        refresh_ms = max(1, int(self.settings.get("refresh_seconds", 3))) * 1000
        self.timer.start(refresh_ms)

        prime_cpu_counters(delay=0.05)
        self.refresh()

    def _apply_window_flags(self) -> None:
        # Desktop mode should behave like a real desktop widget: visible on the
        # wallpaper/desktop, hidden behind normal app windows. Taskbar visibility
        # is controlled separately by hide_from_taskbar.
        flags = Qt.WindowType.FramelessWindowHint
        if bool(self.settings.get("hide_from_taskbar", True)):
            # Qt.Tool hides the window from the taskbar/Alt-Tab on Windows and
            # behaves like a small utility window on most desktop environments.
            flags |= Qt.WindowType.Tool
        if bool(self.settings.get("desktop_mode", True)) and not bool(self.settings.get("always_on_top", False)):
            flags |= Qt.WindowType.WindowStaysOnBottomHint
        if bool(self.settings.get("always_on_top", False)):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def _apply_desktop_mode(self) -> None:
        if bool(self.settings.get("always_on_top", False)):
            return
        if bool(self.settings.get("desktop_mode", True)):
            if bool(self.settings.get("pin_to_desktop_layer", False)):
                self._desktop_pinned = _pin_hwnd_to_desktop(int(self.winId()))
            else:
                self._desktop_pinned = False
            self.lower()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        self.panel = QFrame(self)
        self.panel.setObjectName("Panel")
        self.panel.setStyleSheet(
            """
            QFrame#Panel {
                background: rgba(15, 23, 42, 235);
                border: 1px solid rgba(148, 163, 184, 90);
                border-radius: 18px;
            }
            QLabel { color: #e5e7eb; font-family: Segoe UI, Arial; }
            QTableWidget {
                background: rgba(2, 6, 23, 120);
                color: #e5e7eb;
                border: 1px solid rgba(51, 65, 85, 160);
                border-radius: 10px;
                gridline-color: rgba(51, 65, 85, 120);
                selection-background-color: rgba(37, 99, 235, 145);
                selection-color: #ffffff;
                font-family: Consolas, Cascadia Mono, monospace;
                font-size: 11px;
            }
            QHeaderView::section {
                background: rgba(30, 41, 59, 240);
                color: #cbd5e1;
                border: 0;
                border-right: 1px solid rgba(51, 65, 85, 160);
                padding: 6px;
                font-family: Segoe UI, Arial;
                font-weight: 600;
            }
            QPushButton {
                background: rgba(30, 41, 59, 230);
                color: #e5e7eb;
                border: 1px solid rgba(71, 85, 105, 180);
                border-radius: 8px;
                padding: 4px 9px;
                font-family: Segoe UI, Arial;
            }
            QPushButton:hover { background: rgba(51, 65, 85, 240); }
            QMenu {
                background: #0f172a;
                color: #e5e7eb;
                border: 1px solid #334155;
            }
            QMenu::item:selected { background: #2563eb; }
            """
        )

        shadow = QGraphicsDropShadowEffect(self.panel)
        shadow.setBlurRadius(28)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 10)
        self.panel.setGraphicsEffect(shadow)
        outer.addWidget(self.panel)

        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(16, 13, 16, 12)
        layout.setSpacing(10)

        header = QHBoxLayout()
        self.title_label = QLabel(str(self.settings.get("ui", {}).get("title", "Dev Processes")))
        self.title_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #f8fafc;")
        self.count_label = QLabel("—")
        self.count_label.setStyleSheet("font-size: 12px; color: #94a3b8;")
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        self.close_button = QPushButton("×")
        self.close_button.setFixedWidth(34)
        self.close_button.clicked.connect(QApplication.instance().quit)

        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.count_label)
        header.addWidget(self.refresh_button)
        header.addWidget(self.close_button)
        layout.addLayout(header)

        self.table = QTableWidget(0, 5, self.panel)
        self.table.setHorizontalHeaderLabels(["PID", "Type", "CPU", "RAM", "Command"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(False)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, stretch=1)

        self.footer_label = QLabel(f"Right click: copy report • {process_manager_label().lower()} • edit config")
        self.footer_label.setStyleSheet("font-size: 11px; color: #94a3b8;")
        layout.addWidget(self.footer_label)

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)

    def _restore_geometry(self) -> None:
        window = self.settings.get("window", {})
        self.resize(int(window.get("width", 820)), int(window.get("height", 380)))
        self.move(int(window.get("x", 48)), int(window.get("y", 72)))

    def _save_geometry(self) -> None:
        self.settings.setdefault("window", {})
        self.settings["window"].update(
            {
                "x": int(self.x()),
                "y": int(self.y()),
                "width": int(self.width()),
                "height": int(self.height()),
            }
        )
        save_settings(self.settings)

    def refresh(self) -> None:
        max_rows = int(self.settings.get("max_rows", 12))
        self.processes = scan_processes(self.settings, limit=max_rows)
        self._populate_table()
        now = datetime.now().strftime("%H:%M:%S")
        self.count_label.setText(f"{len(self.processes)} shown • {now}")
        if self.processes:
            total_mem = sum(proc.memory_mb for proc in self.processes)
            top = self.processes[0]
            self.footer_label.setText(
                f"Top: {top.kind} PID {top.pid} • {top.cpu_percent:.1f}% CPU • shown RAM {total_mem:.0f} MB"
            )
        else:
            self.footer_label.setText("No matching Python / Node / TypeScript processes found.")

    def _populate_table(self) -> None:
        self.table.setRowCount(len(self.processes))
        for row, proc in enumerate(self.processes):
            values = [
                str(proc.pid),
                proc.kind,
                f"{proc.cpu_percent:.1f}%",
                f"{proc.memory_mb:.1f} MB",
                proc.command,
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(proc.command)
                if col in (0, 2, 3):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                else:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                if col == 1:
                    item.setForeground(QBrush(QColor(KIND_COLORS.get(proc.kind, "#e5e7eb"))))
                self.table.setItem(row, col, item)
        self.table.resizeRowsToContents()

    def _show_context_menu(self, pos) -> None:  # noqa: ANN001 - Qt passes QPoint-like object
        menu = QMenu(self)

        refresh_action = QAction("Refresh now", self)
        refresh_action.triggered.connect(self.refresh)
        menu.addAction(refresh_action)

        copy_action = QAction("Copy process report", self)
        copy_action.triggered.connect(self._copy_report)
        menu.addAction(copy_action)

        desktop_action = QAction("Desktop mode (hide behind windows)", self)
        desktop_action.setCheckable(True)
        desktop_action.setChecked(bool(self.settings.get("desktop_mode", True)))
        desktop_action.triggered.connect(self._toggle_desktop_mode)
        menu.addAction(desktop_action)

        top_action = QAction("Always on top", self)
        top_action.setCheckable(True)
        top_action.setChecked(bool(self.settings.get("always_on_top", False)))
        top_action.triggered.connect(self._toggle_always_on_top)
        menu.addAction(top_action)

        menu.addSeparator()

        process_manager_action = QAction(process_manager_label(), self)
        process_manager_action.triggered.connect(self._open_process_manager)
        menu.addAction(process_manager_action)

        config_action = QAction("Edit settings.json", self)
        config_action.triggered.connect(self._open_config)
        menu.addAction(config_action)

        menu.addSeparator()

        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)

        global_pos = self.mapToGlobal(pos) if hasattr(pos, "x") else self.cursor().pos()
        menu.exec(global_pos)

    def _copy_report(self) -> None:
        QApplication.clipboard().setText(format_report(self.processes))
        self.footer_label.setText("Copied process report to clipboard.")

    def _toggle_desktop_mode(self, checked: bool) -> None:
        self.settings["desktop_mode"] = bool(checked)
        if checked:
            self.settings["always_on_top"] = False
        self._save_geometry()
        self._apply_window_flags()
        self.show()
        QTimer.singleShot(0, self._apply_desktop_mode)

    def _toggle_always_on_top(self, checked: bool) -> None:
        self.settings["always_on_top"] = bool(checked)
        if checked:
            self.settings["desktop_mode"] = False
        self._save_geometry()
        self._apply_window_flags()
        self.show()
        QTimer.singleShot(0, self._apply_desktop_mode)

    def _open_process_manager(self) -> None:
        try:
            open_process_manager()
        except Exception as exc:
            self.footer_label.setText(f"Could not open process manager: {exc}")

    def _open_config(self) -> None:
        self._save_geometry()
        path = settings_path()
        try:
            open_config_file(path)
        except Exception as exc:
            self.footer_label.setText(f"Could not open settings: {exc}")

    def mousePressEvent(self, event) -> None:  # noqa: ANN001 - Qt event type
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: ANN001 - Qt event type
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001 - Qt event type
        self._drag_offset = None
        self._save_geometry()
        event.accept()

    def showEvent(self, event) -> None:  # noqa: ANN001 - Qt event type
        super().showEvent(event)
        QTimer.singleShot(0, self._apply_desktop_mode)

    def closeEvent(self, event) -> None:  # noqa: ANN001 - Qt event type
        self._save_geometry()
        super().closeEvent(event)


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv
    smoke_test = "--smoke-test" in argv
    app = QApplication([arg for arg in argv if arg != "--smoke-test"])
    app.setApplicationName("Dev Process Widget")
    widget = DevProcessWidget()

    if smoke_test:
        widget.refresh()
        print(f"SMOKE_TEST_OK rows={len(widget.processes)} config={settings_path()}")
        return 0

    widget.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
