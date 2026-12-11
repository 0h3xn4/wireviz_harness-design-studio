# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Start the Workbench: `harness-design-studio-gui [file.yml]` or
`harness-design-studio gui [file.yml]` (short aliases: `hds-gui`, `hds gui`).

The window starts with an empty document. It opens a file only when one is given here.
This module imports Qt only inside its functions: without PySide6, `harness-design-studio-gui`
prints how to install it and stops with code 2, without a traceback."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from hds.gui import QT_MISSING

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication

    from hds.gui.main_window import MainWindow

USAGE = "usage: harness-design-studio-gui [file.yml]"


def application() -> QApplication:
    """The running QApplication, or a new one, with the theme (light or dark, as the system
    asks), the bundled fonts and the application icon."""
    from PySide6.QtWidgets import QApplication

    from hds.gui.appicon import app_icon
    from hds.gui.strings import APP_NAME
    from hds.gui.theme import apply_theme

    app = QApplication.instance()
    if isinstance(app, QApplication):
        return app
    app = QApplication([sys.argv[0] if sys.argv else "harness-design-studio-gui"])
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("harness-design-studio")
    app.setDesktopFileName("harness-design-studio")  # the .desktop file of the .deb
    app.setWindowIcon(app_icon())
    apply_theme(app)
    return app


def create_window(path: str | Path | None = None) -> MainWindow:
    """The main window, with the file `path` open when one is given."""
    from hds.gui.main_window import MainWindow

    window = MainWindow()
    window.resize(1280, 800)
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
    from hds.export import use_local_dot

    use_local_dot()  # WireViz starts this `dot`, never one of the current folder (AUD-43)
    app = application()
    window = create_window(args[0] if args else None)
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    sys.exit(main())
