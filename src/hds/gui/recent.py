# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The list of the files that the Workbench opened or saved last (File > Open recent and the
start card), kept with `QSettings`.

The list only names files: the Workbench opens none of them by itself (it always starts empty).
A pinned file stays at the top of the list and never falls off it (the start card pins and unpins);
"Clear list" empties the list but keeps the pinned files. A file that is no longer on the disk is
taken off the list when a person chooses it."""

from __future__ import annotations

import configparser
import os
from pathlib import Path, PurePath, PureWindowsPath

from PySide6.QtCore import QObject, QSettings, Signal

from hds.gui import strings as S

#: The most files on the list (the pinned files come on top of these).
MAX_RECENT = 8
KEY = "recent_files"
PINNED_KEY = "pinned_files"
ORGANISATION = "harness-design-studio"
APPLICATION = "Workbench"
#: The settings file (an INI file). None: the user settings of the system. The tests set a file of
#: their own.
SETTINGS_FILE: Path | None = None


def on_drive(opened: PurePath, resolved: PurePath, drive_root: PurePath) -> PurePath:
    """`resolved` (a share path, `\\\\server\\share\\...`) on the drive letter of `opened`
    (`P:\\...`) when `drive_root` (that drive resolved) is the start of it; else `resolved`.
    Windows resolves a mapped drive to its share (R216 PATHS-06)."""
    win = PureWindowsPath
    if not win(opened).drive.endswith(":") or not win(resolved).drive.startswith("\\\\"):
        return resolved
    try:  # Windows paths compare without case
        rest = win(resolved).relative_to(win(drive_root))
    except ValueError:
        return resolved
    return type(resolved)(win(opened).drive + "\\", *rest.parts)


def short_folder(folder: PurePath) -> str:
    """The last two folders of `folder` (`R216/Prüfstand`; on Windows `R216\\Prüfstand`), as the
    window title names them: a status line that read a path of 300 characters lost its end to a
    screen reader user (R216 PATHS-07)."""
    parts = [p for p in folder.parts[-2:] if p not in (folder.anchor, "")]
    return str(type(folder)(*parts)) if parts else str(folder)


def kept_path(path: str | Path) -> Path:
    """`path` resolved, but on a mapped drive kept on its letter as the person opened it
    (`P:\\Projekte\\W101.yml`, not `\\\\server\\projekte\\W101.yml`): for the recent list and
    the texts of the Workbench (R216 PATHS-06). Elsewhere it is `Path.resolve()`."""
    resolved = Path(path).resolve()
    opened = Path(os.path.abspath(path))
    if os.name != "nt" or not opened.drive.endswith(":"):
        return resolved
    try:
        root = Path(opened.drive + "\\").resolve()
    except OSError:
        return resolved
    return Path(on_drive(opened, resolved, root))


def settings() -> QSettings:
    if SETTINGS_FILE is not None:
        return QSettings(str(SETTINGS_FILE), QSettings.Format.IniFormat)
    return QSettings(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, ORGANISATION, APPLICATION
    )


def settings_problem() -> str:
    """Why the settings file cannot be read, for the status bar when the Workbench starts ("":
    it can, or there is none yet): the values of a damaged file (a crash, a full disk) fell
    back to their defaults without a word (VAL3-15)."""
    s = settings()
    s.allKeys()  # (read)
    if s.status() == QSettings.Status.NoError and _readable(Path(s.fileName())):
        return ""
    return S.SETTINGS_DAMAGED.format(file=Path(s.fileName()))  # in the form of the system


def _readable(path: Path) -> bool:
    """True when the INI file `path` reads as one (or is not there). QSettings says so only to
    the first reader of a file in the process, so the text is read here too."""
    try:
        text = path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return True
    except (OSError, UnicodeDecodeError):
        return False
    if "\x00" in text:
        return False
    try:
        configparser.RawConfigParser(strict=False, interpolation=None).read_string(text)
    except configparser.Error:
        return False
    return True


def _is_path(item: object) -> bool:
    """True for a text that can be a file of the list: a whole path with no control character
    (a damaged settings file gave a row "@Invalid(" on the start card, VAL3-15)."""
    if not isinstance(item, str) or not item or any(ord(c) < 32 for c in item):
        return False
    return Path(item).is_absolute() or PureWindowsPath(item).is_absolute()


def _paths(key: str) -> list[Path]:
    """The paths of the settings key `key`, without repeats; a value that is no path is left
    out (and so dropped at the next write of the list)."""
    value = settings().value(key, [])
    if isinstance(value, str):  # QSettings gives one text for a list of one
        value = [value]
    out: list[Path] = []
    for item in value if isinstance(value, list) else []:
        if _is_path(item) and Path(item) not in out:
            out.append(Path(item))
    return out


class RecentFiles(QObject):
    """The recent files: the pinned ones first (in the order they were pinned), then the others,
    newest first."""

    changed = Signal()

    def pinned(self) -> list[Path]:
        return _paths(PINNED_KEY)

    def _recent(self) -> list[Path]:
        pins = self.pinned()
        return [p for p in _paths(KEY) if p not in pins][:MAX_RECENT]

    def files(self) -> list[Path]:
        return [*self.pinned(), *self._recent()]

    def _store(self, files: list[Path], pinned: list[Path] | None = None) -> None:
        s = settings()
        for key, paths in ((KEY, files[:MAX_RECENT]), (PINNED_KEY, pinned)):
            if paths is None:
                continue
            if paths:
                s.setValue(key, [str(p) for p in paths])
            else:
                s.remove(key)
        s.sync()
        self.changed.emit()

    def add(self, path: Path) -> None:
        """Put `path` first among the files that are not pinned (a pinned file keeps its place)."""
        p = kept_path(path)
        if p in self.pinned():
            self.changed.emit()  # its date changed
            return
        self._store([p, *(f for f in self._recent() if f != p)])

    def pin(self, path: Path, on: bool = True) -> None:
        """Pin `path` to the top of the list (`on` False: unpin it; it goes back among the
        others, first)."""
        p = Path(path)
        pins = [f for f in self.pinned() if f != p]
        rest = [f for f in self._recent() if f != p]
        if on:
            self._store(rest, [*pins, p])
        else:
            self._store([p, *rest], pins)

    def remove(self, path: Path) -> None:
        p = Path(path)
        self._store([f for f in self._recent() if f != p], [f for f in self.pinned() if f != p])

    def clear(self) -> None:
        """Empty the list; the pinned files stay."""
        self._store([])
