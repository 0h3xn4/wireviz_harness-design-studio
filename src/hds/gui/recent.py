# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The list of the files that the Workbench opened or saved last (File > Open recent and the
start card), kept with `QSettings`.

The list only names files: the Workbench opens none of them by itself (it always starts empty).
"Clear list" empties it. A file that is no longer on the disk is taken off the list when a person
chooses it."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal

#: The most files on the list.
MAX_RECENT = 8
KEY = "recent_files"
ORGANISATION = "harness-design-studio"
APPLICATION = "Workbench"
#: The settings file (an INI file). None: the user settings of the system. The tests set a file of
#: their own.
SETTINGS_FILE: Path | None = None


def settings() -> QSettings:
    if SETTINGS_FILE is not None:
        return QSettings(str(SETTINGS_FILE), QSettings.Format.IniFormat)
    return QSettings(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, ORGANISATION, APPLICATION
    )


class RecentFiles(QObject):
    """The recent files, newest first."""

    changed = Signal()

    def files(self) -> list[Path]:
        value = settings().value(KEY, [])
        if isinstance(value, str):  # QSettings gives one text for a list of one
            value = [value]
        out: list[Path] = []
        for item in value if isinstance(value, list) else []:
            if isinstance(item, str) and item and Path(item) not in out:
                out.append(Path(item))
        return out[:MAX_RECENT]

    def _store(self, files: list[Path]) -> None:
        s = settings()
        if files:
            s.setValue(KEY, [str(p) for p in files[:MAX_RECENT]])
        else:
            s.remove(KEY)
        s.sync()
        self.changed.emit()

    def add(self, path: Path) -> None:
        p = Path(path).resolve()
        self._store([p, *(f for f in self.files() if f != p)])

    def remove(self, path: Path) -> None:
        self._store([f for f in self.files() if f != Path(path)])

    def clear(self) -> None:
        self._store([])
