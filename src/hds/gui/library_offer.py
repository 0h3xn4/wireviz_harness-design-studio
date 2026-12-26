# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A library folder chosen in Insert > Devices… or in the Connector library window becomes the
library of the project when the person says so (WALK-04): one question, then `library.folder`
in `library.json` of the config folder of the project (the folder the rules use, else `config/`
in the project folder), written as a path relative to that folder, as the rules read it.

Before this, the choice lasted until the window closed: the devices imported there were in the
folder, but the System tab, New harnesses… and the start card knew no library."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QWidget

from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.dialogs import MessageBox


def config_target(config: Path | None, project: Path | None) -> Path | None:
    """The config folder whose `library.json` names the library of the project: the folder the
    rules use, else `config/` in the project folder (None: no project known)."""
    if config is not None:
        return config
    return project / "config" if project is not None else None


def relative_value(folder: Path, config: Path) -> str:
    """`folder` as the value of `library.folder` in `config`: relative to the config folder
    (`../library`), absolute when there is no relative way (another drive on Windows)."""
    try:
        return Path(os.path.relpath(folder.resolve(), config.resolve())).as_posix()
    except ValueError:
        return str(folder.resolve())


def project_library_now(config: Path) -> Path | None:
    """The library folder that `library.json` of `config` names now (None: none, or the file
    cannot be read)."""
    from hds.config import ConfigError, library_folder

    if not config.is_dir():
        return None
    try:
        return library_folder(config)
    except ConfigError:
        return None


def ask_use_library(parent: QWidget, text: str) -> bool:
    """True when the person makes the chosen folder the library of the project (the default is
    Only in this window: the file is shared, so a write is asked for, as in Config)."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(S.USE_LIBRARY_TITLE)
    box.setText(text)
    yes = box.addButton(S.USE_LIBRARY_YES, QMessageBox.ButtonRole.AcceptRole)
    only = box.addButton(S.USE_LIBRARY_ONLY_HERE, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(only)
    name_controls(box)
    box.exec()
    return box.clickedButton() is yes


def offer_library(
    parent: QWidget,
    folder: Path,
    config: Path | None,
    project: Path | None,
    ask: object = None,
) -> tuple[str, Path | None]:
    """Ask whether the chosen library `folder` becomes the library of the project and write it
    when the person says so. Returns the outcome line ("" when nothing was asked: no project
    known, the folder is not there, or it is the library of the project already) and the config
    folder written (None: nothing written). `ask` (text -> bool) replaces the question in a
    test."""
    target = config_target(config, project)
    if target is None or not folder.is_dir():
        return "", None
    now = project_library_now(target)
    if now is not None and now.resolve() == folder.resolve():
        return "", None
    value = relative_value(folder, target)
    file = target / "library.json"
    text = S.USE_LIBRARY_TEXT.format(folder=folder, value=value, file=file)
    if now is not None:
        text += " " + S.USE_LIBRARY_REPLACES.format(old=now)
    asker = ask if callable(ask) else lambda t: ask_use_library(parent, t)
    if not asker(text):
        return S.USE_LIBRARY_NOT_WRITTEN, None
    from hds.config import plan_edits

    try:
        target.mkdir(parents=True, exist_ok=True)
        plan_edits(target, [("library.folder", value)]).write()
    except (OSError, ValueError) as exc:
        return S.NOT_CHANGED.format(error=exc), None
    return S.USE_LIBRARY_WRITTEN.format(value=value, file=file), target
