# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Start the Workbench: `hds-gui [file.yml]` or `hds gui [file.yml]`.

The window starts with an empty document. It opens a file only when one is given here."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtWidgets import QApplication

from hds.gui.appicon import app_icon
from hds.gui.main_window import MainWindow
from hds.gui.theme import apply_theme

USAGE = "usage: hds-gui [file.yml]"


def application() -> QApplication:
    """The running QApplication, or a new one, with the theme (light or dark, as the system
    asks), the bundled fonts and the application icon."""
    app = QApplication.instance()
    if isinstance(app, QApplication):
        return app
    app = QApplication([sys.argv[0] if sys.argv else "hds-gui"])
    app.setApplicationName("hds")
    app.setOrganizationName("hds")
    app.setWindowIcon(app_icon())
    apply_theme(app)
    return app


def create_window(path: str | Path | None = None) -> MainWindow:
    """The main window, with the file `path` open when one is given."""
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
    app = application()
    window = create_window(args[0] if args else None)
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    sys.exit(main())
