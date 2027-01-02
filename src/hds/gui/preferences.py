# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The preferences of the person on this computer (Edit > Preferences…), kept in the settings
file of the Workbench (`hds.gui.recent.settings`), never in a project.

A preference changes how the Workbench looks and what it offers as a first value; it never
changes a drawing, a check or an exported file, so two people with different preferences still
make the same files from the same project:

- `colour_scheme`: follow the system (the default), light or dark;
- `text_scale`: the size of the text, 100 % (the default) to 200 %: the text size of Windows
  does not reach Qt (R123, A11Y-16), so this is the one way to larger text there without a
  larger display scaling;
- `your_name`: the first value of *By* of a new row of the change register and of *Waived by*
  of a waiver ("" by default: the row before, or the login name, as before).

The team standards folder (`hds.gui.standards_dialog`) and the row to learn of the start card
(`hds.gui.start_card`) are settings of the same file; the Preferences window shows them too.
`REMEMBERED` names the choices that other windows remember by themselves."""

from __future__ import annotations

import contextlib
import getpass

from PySide6.QtWidgets import QApplication

from hds.gui import recent
from hds.gui.theme import MODES, current_theme
from hds.gui.theme.manager import TEXT_SCALES

SCHEME_KEY = "preferences/colour_scheme"
TEXT_SCALE_KEY = "preferences/text_scale"
NAME_KEY = "preferences/your_name"
#: the longest name that is kept (a pasted paragraph is not a name)
NAME_MOST = 80

#: The choices that windows remember by themselves (the settings keys), that *Forget remembered
#: choices* clears: the PDF tick and paper of Export, the label list, the paper of the overview,
#: the pin face view and the templates of Import tool files.
REMEMBERED = (
    "export/pdf",
    "export/pdf_paper",
    "export/overview_paper",
    "export/labels",
    "pin_face/view",
    "tool_import/templates",
)


def colour_scheme() -> str:
    """ "system", "light" or "dark" (a value of the file that is none of them: "system")."""
    value = recent.settings().value(SCHEME_KEY, "system")
    return value if isinstance(value, str) and value in MODES else "system"


def text_scale() -> float:
    """The share of the base text size, one of `TEXT_SCALES` (1.0 when unset or unreadable)."""
    value = recent.settings().value(TEXT_SCALE_KEY, 1.0)
    try:
        scale = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 1.0
    return scale if scale in TEXT_SCALES else 1.0


def your_name() -> str:
    """The name the person typed ("" when none), on one line."""
    value = recent.settings().value(NAME_KEY, "")
    return one_line(value) if isinstance(value, str) else ""


def one_line(text: str) -> str:
    """`text` on one line, without control characters, at most `NAME_MOST` characters."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())[:NAME_MOST]


def login_name() -> str:
    """The login name of the person ("" when the system gives none)."""
    try:
        return getpass.getuser()
    except (OSError, KeyError, ImportError):
        return ""


def signer() -> str:
    """The first value of a *By* field: the name of the preferences, else the login name."""
    return your_name() or login_name()


def _store(key: str, value: object, default: object) -> None:
    """Keep `value` under `key` (the default removes the key, so the file stays short)."""
    s = recent.settings()
    if value == default:
        s.remove(key)
    else:
        s.setValue(key, value)
    s.sync()


def set_colour_scheme(mode: str, app: QApplication | None = None) -> None:
    """Keep the colour scheme `mode` and show it at once."""
    mode = mode if mode in MODES else "system"
    _store(SCHEME_KEY, mode, "system")
    app = app or _app()
    if app is not None:
        current_theme().apply(app, mode)


def set_text_scale(scale: float, app: QApplication | None = None) -> None:
    """Keep the text size `scale` (the nearest of `TEXT_SCALES`) and show it at once."""
    scale = min(TEXT_SCALES, key=lambda s: abs(s - scale))
    _store(TEXT_SCALE_KEY, scale, 1.0)
    app = app or _app()
    if app is not None:
        current_theme().set_text_scale(app, scale)


def set_your_name(name: str) -> str:
    """Keep the name `name` (on one line); the name kept."""
    name = one_line(name)
    _store(NAME_KEY, name, "")
    return name


def forget_remembered() -> list[str]:
    """Clear the choices of `REMEMBERED`; the keys that had a value."""
    s = recent.settings()
    had = [k for k in REMEMBERED if s.contains(k)]
    for key in had:
        s.remove(key)
    s.sync()
    return had


def apply_saved(app: QApplication) -> None:
    """Give the application the colour scheme and the text size of the preferences (at the
    start of the Workbench, before the window is built). A damaged settings file gives the
    defaults."""
    theme = current_theme()
    with contextlib.suppress(Exception):  # the look is a help, the start is not
        theme.text_scale = text_scale()
    mode = "system"
    with contextlib.suppress(Exception):
        mode = colour_scheme()
    theme.apply(app, mode)


def _app() -> QApplication | None:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else None
