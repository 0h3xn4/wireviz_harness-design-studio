# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Start the Workbench: `harness-design-studio-gui [file.yml]` or
`harness-design-studio gui [file.yml]` (short aliases: `hds-gui`, `hds gui`).

The window starts with an empty document. It opens a file only when one is given here.
This module imports Qt only inside its functions: without PySide6, `harness-design-studio-gui`
prints how to install it and stops with code 2, without a traceback.

An error that no part of the Workbench expected (a bug) goes to `install_error_handler`: its
traceback is added to the log file `workbench-errors.log` in the settings folder of the
Workbench, and one message box names the error and the log (AUD-83). The windowed Windows build
has no console, so without it such an error would leave no trace."""

from __future__ import annotations

import sys
import traceback
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING

from hds.gui import QT_MISSING

if TYPE_CHECKING:
    from PySide6.QtCore import QSize
    from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

    from hds.gui.main_window import MainWindow

USAGE = "usage: harness-design-studio-gui [file.yml | system.blocks.yaml]"
LOG_NAME = "workbench-errors.log"
LOG_LIMIT = 1_000_000  # bytes: a longer log starts again (the newest error is what helps)


def error_log() -> Path:
    """The log file of unexpected errors, in the settings folder of the Workbench."""
    from hds.gui.untitled import settings_folder

    return settings_folder() / LOG_NAME


def log_error(text: str) -> Path | None:
    """Add `text` (a traceback) to the error log. Returns the log, or None when it cannot be
    written."""
    path = error_log()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        mode = "w" if path.is_file() and path.stat().st_size > LOG_LIMIT else "a"
        with path.open(mode, encoding="utf-8") as f:
            f.write(f"---- {datetime.now().isoformat(timespec='seconds')}\n{text}\n")
    except OSError:
        return None
    return path


def install_error_handler(shown: Callable[[QMessageBox], object] | None = None) -> None:
    """Make `sys.excepthook` log an unexpected error and show it in one message box that does
    not block (a second error while it is open only goes into the log). `shown` gets each box
    (for the tests)."""
    from PySide6.QtWidgets import QApplication, QMessageBox

    from hds.gui import strings as S
    from hds.gui.a11y import name_controls

    open_boxes: list[QMessageBox] = []

    def hook(kind: type[BaseException], exc: BaseException, tb: TracebackType | None) -> None:
        text = "".join(traceback.format_exception(kind, exc, tb))
        path = log_error(text)
        if sys.stderr is not None:  # pythonw (the Start menu entry) has no stderr
            sys.stderr.write(text)
        if QApplication.instance() is None or any(b.isVisible() for b in open_boxes):
            return
        box = QMessageBox(QApplication.activeWindow())
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle(S.UNEXPECTED_TITLE)
        error = " ".join(f"{kind.__name__}: {exc}".split())
        box.setText(S.UNEXPECTED_TEXT.format(error=error))
        if path is not None:
            box.setInformativeText(S.UNEXPECTED_DETAILS.format(log=path))
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.setModal(False)
        name_controls(box)
        open_boxes[:] = [b for b in open_boxes if b.isVisible()] + [box]
        box.show()
        if shown is not None:
            shown(box)

    sys.excepthook = hook


def application() -> QApplication:
    """The running QApplication, or a new one, with the theme (light or dark, as the system
    asks or as Edit > Preferences chose, at its text size), the bundled fonts and the
    application icon."""
    from PySide6.QtWidgets import QApplication

    from hds.gui.appicon import app_icon
    from hds.gui.preferences import apply_saved
    from hds.gui.strings import APP_NAME

    app = QApplication.instance()
    if isinstance(app, QApplication):
        return app
    app = QApplication([sys.argv[0] if sys.argv else "harness-design-studio-gui"])
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("harness-design-studio")
    app.setDesktopFileName("harness-design-studio")  # the .desktop file of the .deb
    app.setWindowIcon(app_icon())
    apply_saved(app)
    return app


START_SHARE = 0.8  # a large screen: the window starts at this share of its free area …
START_MOST = (1800, 1100)  # … up to this size (logical pixels)


def start_size(window: QWidget, width: int, height: int) -> QSize:
    """`width` x `height`, made smaller to fit the free area of the screen of `window` (with its
    frame): 1280 x 800 was taller than a 1366 x 768 laptop screen (VIS-19). On a larger screen
    the window starts at `START_SHARE` of the free area, up to `START_MOST`: on a 4K screen at
    150 % it covered a quarter of the screen (VIS10-22)."""
    from PySide6.QtCore import QSize

    screen = window.screen()
    if screen is None:
        return QSize(width, height)
    room = screen.availableGeometry()
    frame = 40  # the title bar and the borders that the window manager adds
    wide = max(width, min(START_MOST[0], int(room.width() * START_SHARE)))
    high = max(height, min(START_MOST[1], int(room.height() * START_SHARE)))
    return QSize(min(wide, room.width()), min(high, room.height() - frame))


def create_window(path: str | Path | None = None) -> MainWindow:
    """The main window, with the file `path` open when one is given."""
    from hds.gui.main_window import MainWindow
    from hds.gui.recent import settings_problem

    damaged = settings_problem()  # before the window writes a setting; said once (VAL3-15)
    window = MainWindow()
    window.resize(start_size(window, 1280, 800))
    if damaged:
        window.show_message(damaged)
    if path is not None:
        window.open_file(path)
    return window


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help") for a in args):
        print(USAGE)
        return 0
    if len(args) > 1 or any(a.startswith("-") for a in args):
        print(USAGE, file=sys.stderr)
        return 2
    try:
        import PySide6.QtWidgets  # noqa: F401  (only to know that Qt is there)
    except ImportError as exc:
        if sys.stderr is not None:  # pythonw (the Start menu entry) has no stderr
            print(QT_MISSING.format(exc=exc), file=sys.stderr)
        return 2
    from PySide6.QtCore import QTimer

    from hds.export import use_local_dot

    use_local_dot()  # WireViz starts this `dot`, never one of the current folder (AUD-43)
    app = application()
    install_error_handler()
    window = create_window()
    # The window shows first, then the file opens: a question of the file (the autosave copy
    # after a session end, the YAML words) then has its window and taskbar button (WALKWIN-04).
    # It opens once the program runs, so that the window is painted and answers while the
    # project of the file is read (it stayed white for 3 to 10 s, LAG2-01).
    window.show()
    if args:
        QTimer.singleShot(0, lambda: open_first(window, args[0]))
    return int(app.exec())


def open_first(window: MainWindow, path: str | Path) -> None:
    """Open the file the Workbench starts with: the harnesses of its project are read beside
    the window, also a few (SPD-08: the window that had just shown did not answer for 0.6-1 s
    while the 14 harnesses of the example were read); the status follows when they are."""
    window.system.beside_once = True
    try:
        window.open_file(path)
    finally:
        window.system.beside_once = False


if __name__ == "__main__":
    sys.exit(main())
