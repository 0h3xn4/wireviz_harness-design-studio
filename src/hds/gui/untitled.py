# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The autosave copy of a harness that has no file name yet (AUD-34, decision D16).

A harness with a file has its autosave copy next to the file (`hds.files`). A harness that was
never saved has no folder, so its copy goes into the folder `unsaved/` of the user's settings
folder (the folder of the settings file of `hds.gui.recent`: `~/.config/harness-design-studio`
on Linux, `%APPDATA%\\harness-design-studio` on Windows). Each Workbench writes its own copy,
`untitled-<time>-<process>.yml.autosave` (and `.meta.yaml.autosave`), and holds a lock file on
it (`hds.files.FileLock`) while it runs. A copy whose Workbench ended without removing it (a
crash, a power cut) has no live holder: the start card of the next Workbench offers it. The
window still starts with an empty document; it restores the copy only when the person asks.

The copy of work on a file whose copy cannot go next to it (a read-only file, a kept copy that
waits there) records that file in `<name>.origin` beside it (V645-E-04): the start card names
it, and a restore offers it to Save with the config of its folder."""

from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from hds.files import AUTOSAVE_SUFFIX, FileLock, autosave_paths, remove_autosave, write_autosave
from hds.gui import recent
from hds.yaml_writer import HarnessDoc

FOLDER_NAME = "unsaved"
PREFIX = "untitled-"
ORIGIN_SUFFIX = ".origin"  # beside the copy: the file that the work belongs to (V645-E-04)


def settings_folder() -> Path:
    """The folder of the settings file of the Workbench (also of its error log)."""
    return Path(recent.settings().fileName()).parent


def folder() -> Path:
    """The folder of the autosave copies of untitled harnesses."""
    return settings_folder() / FOLDER_NAME


@dataclass(frozen=True)
class Kept:
    """A copy that no running Workbench holds: `yml` and `meta` are the names of the harness
    (the copies are `autosave_paths(yml, meta)`); `when` is the time of the copy."""

    yml: Path
    meta: Path
    when: datetime
    origin: Path | None = None  # the file that the work belongs to, when it had one

    @property
    def copies(self) -> tuple[Path, Path]:
        return autosave_paths(self.yml, self.meta)

    def load(self) -> HarnessDoc:
        """The harness of the copy. Raises DocError, HarnessError, MetaError or OSError."""
        a_yml, a_meta = self.copies
        return HarnessDoc.load(a_yml, a_meta, name=a_yml.name)

    def remove(self) -> None:
        remove_autosave(self.yml, self.meta)
        with contextlib.suppress(OSError):
            origin_path(self.yml).unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            FileLock(self.yml).release()


def _names(stem: str) -> tuple[Path, Path]:
    base = folder()
    return base / f"{stem}.yml", base / f"{stem}.meta.yaml"


def origin_path(yml: Path) -> Path:
    """The record of the file that the copy of `yml` belongs to."""
    return yml.with_name(yml.name + ORIGIN_SUFFIX)


def read_origin(yml: Path) -> Path | None:
    """The file that the copy of `yml` belongs to, or None (no record, or one that cannot be
    read: the copy is offered all the same)."""
    try:
        text = origin_path(yml).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return None
    return Path(text) if text else None


def kept_copies() -> list[Kept]:
    """The copies that no running Workbench holds, newest first."""
    base = folder()
    if not base.is_dir():
        return []
    out: list[Kept] = []
    for copy in base.glob(f"{PREFIX}*.yml{AUTOSAVE_SUFFIX}"):
        stem = copy.name[: -len(f".yml{AUTOSAVE_SUFFIX}")]
        yml, meta = _names(stem)
        if FileLock(yml).holder() is not None:
            continue  # a Workbench that runs now writes it
        try:
            when = datetime.fromtimestamp(copy.stat().st_mtime)
        except OSError:
            continue
        out.append(Kept(yml, meta, when, read_origin(yml)))
    return sorted(out, key=lambda k: k.when, reverse=True)


class UntitledAutosave:
    """The copy of this Workbench. `write` makes it (and takes its lock), `drop` removes it."""

    def __init__(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.yml, self.meta = _names(f"{PREFIX}{stamp}-{os.getpid()}")
        self.lock = FileLock(self.yml)
        self.written = False

    def write(self, doc: HarnessDoc, origin: Path | None = None) -> None:
        """Write the copy of `doc`, with the file `origin` that the work belongs to (None: it
        has none). Raises `OSError`."""
        self.yml.parent.mkdir(parents=True, exist_ok=True)
        if not self.written:
            self.lock.acquire()
        write_autosave(self.yml, self.meta, doc.to_yaml(), doc.to_meta())
        record = origin_path(self.yml)
        if origin is None:
            record.unlink(missing_ok=True)
        else:
            record.write_text(str(origin), encoding="utf-8")
        self.written = True

    def release(self) -> None:
        """Let go of the copy without removing it (as a Workbench that stops at once)."""
        self.lock.release()
        self.written = False

    def drop(self) -> None:
        """Remove the copy: the work was saved under a name, or the person discarded it."""
        if self.written or any(p.exists() for p in autosave_paths(self.yml, self.meta)):
            remove_autosave(self.yml, self.meta)
            with contextlib.suppress(OSError):
                origin_path(self.yml).unlink(missing_ok=True)
            self.lock.release()
        self.written = False
