# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Safe file handling for the `.yml` and the `.meta.yaml` of a harness.

- `atomic_write`: write a temporary file in the same folder, then replace the file in one step.
  The old file stays as `<file>.bak` (one backup copy).
- `FileLock`: the lock file `.<file>.lock` next to a file that a Workbench has open. A lock of a
  process that no longer runs on this computer is stale and is taken over.
- `disk_state`: the content hash of files, to see a change on disk.
- `autosave_paths`: the crash-recovery copies `<file>.autosave` of the Workbench.
- `disk_message`: an `OSError` in plain words.
- `can_write`: whether a save can write a file and its sidecar (else the Workbench opens the file
  read-only).

Only the standard library; nothing here knows the harness."""

from __future__ import annotations

import contextlib
import errno
import hashlib
import os
import platform
import secrets
import shutil
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

BACKUP_SUFFIX = ".bak"
AUTOSAVE_SUFFIX = ".autosave"


# ---- writing ------------------------------------------------------------------------------------
def backup_path(path: Path) -> Path:
    """`harness.yml` -> `harness.yml.bak` next to it."""
    return path.with_name(path.name + BACKUP_SUFFIX)


def atomic_write(path: Path, text: str, *, backup: bool = True) -> bool:
    """Write `text` (UTF-8, `\\n` line ends) to `path` through a temporary file in the same folder
    and `os.replace`. With `backup`, the old content stays in `<file>.bak`. A file that already
    holds `text` is not written again (its backup stays). Returns True when the file was
    written. Raises `OSError`; the old file is then unchanged."""
    path = Path(path)
    data = text.encode("utf-8")
    with contextlib.suppress(OSError):
        if path.is_file() and path.read_bytes() == data:
            return False
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    try:
        with open(tmp, "xb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if path.is_file():
            shutil.copymode(path, tmp)
            if backup:
                shutil.copyfile(path, backup_path(path))
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()
    return True


def remove_with_backup(path: Path) -> None:
    """Remove `path`; its content stays in `<file>.bak`."""
    if path.is_file():
        os.replace(path, backup_path(path))


def disk_message(exc: OSError, path: Path, *, writing: bool = True) -> str:
    """One sentence in plain words for an error of the disk."""
    name = Path(path).name
    verb = "write" if writing else "read"
    code = exc.errno
    if isinstance(exc, PermissionError) or code in (errno.EACCES, errno.EPERM):
        return f"You have no permission to {verb} {name}. Choose another folder or file."
    if isinstance(exc, FileNotFoundError):
        if writing:
            return f"The folder of {name} does not exist. Choose another folder."
        return f"There is no file {name}."
    if isinstance(exc, IsADirectoryError):
        return f"{name} is a folder, not a file."
    if code == errno.ENOSPC:
        return f"The disk is full. Free some space, then {verb} {name} again."
    if code == errno.EROFS:
        return f"The disk of {name} is read-only. Choose another folder."
    reason = exc.strerror or str(exc) or type(exc).__name__
    return f"The computer cannot {verb} {name}: {reason}."


# ---- a change on disk ---------------------------------------------------------------------------
def can_write(path: Path, *others: Path) -> bool:
    """True when a save can replace `path` (and each of `others` that exists): the folder takes
    new files (the temporary file and the `.bak` copy) and no file is read-only."""
    folder = path.parent if str(path.parent) else Path(".")
    if not os.access(folder, os.W_OK | os.X_OK):
        return False
    return all(not p.exists() or os.access(p, os.W_OK) for p in (path, *others))


def disk_state(paths: Iterable[Path]) -> tuple[str | None, ...]:
    """The SHA-256 of each file (None for a file that is not there)."""
    out: list[str | None] = []
    for p in paths:
        try:
            out.append(hashlib.sha256(Path(p).read_bytes()).hexdigest())
        except OSError:
            out.append(None)
    return tuple(out)


# ---- lock files ---------------------------------------------------------------------------------
def lock_path(path: Path) -> Path:
    """`harness.yml` -> `.harness.yml.lock` next to it."""
    return path.with_name(f".{path.name}.lock")


def _host() -> str:
    return platform.node() or os.environ.get("COMPUTERNAME", "")


def _alive(pid: int) -> bool:
    """True when a process `pid` runs on this computer."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined,unused-ignore]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@dataclass(frozen=True)
class LockInfo:
    """Who holds a lock: a process on a computer, since a time (text as written)."""

    pid: int
    host: str
    since: str
    token: str

    def describe(self) -> str:
        where = f" on {self.host}" if self.host else ""
        return f"process {self.pid}{where}, since {self.since}"


def read_lock(path: Path) -> LockInfo | None:
    """The lock of `path`, or None when there is none or it cannot be read."""
    try:
        text = lock_path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    fields = dict(line.partition("=")[::2] for line in text.splitlines() if "=" in line)
    try:
        pid = int(fields.get("pid", ""))
    except ValueError:
        return None
    return LockInfo(pid, fields.get("host", ""), fields.get("since", ""), fields.get("token", ""))


class FileLock:
    """The lock of one open file. `holder()` tells who else has it open; `acquire()` takes the
    lock (also from another holder, when the person says so); `release()` removes it when it is
    still this lock."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.token = secrets.token_hex(8)

    def holder(self) -> LockInfo | None:
        """The live holder of the lock, or None (no lock, this lock, or a stale lock)."""
        info = read_lock(self.path)
        if info is None or info.token == self.token:
            return None
        if info.host == _host() and not _alive(info.pid):
            return None  # a process of this computer that ended without removing its lock
        return info

    def acquire(self) -> bool:
        """Write the lock. Returns False when the folder takes no lock file (read-only)."""
        since = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        text = f"pid={os.getpid()}\nhost={_host()}\nsince={since}\ntoken={self.token}\n"
        try:
            atomic_write(lock_path(self.path), text, backup=False)
        except OSError:
            return False
        return True

    def release(self) -> None:
        info = read_lock(self.path)
        if info is not None and info.token == self.token:
            with contextlib.suppress(OSError):
                lock_path(self.path).unlink()


# ---- autosave copies ----------------------------------------------------------------------------
def autosave_paths(yml: Path, meta: Path) -> tuple[Path, Path]:
    """`harness.yml.autosave` and `harness.meta.yaml.autosave` next to the files."""
    return yml.with_name(yml.name + AUTOSAVE_SUFFIX), meta.with_name(meta.name + AUTOSAVE_SUFFIX)


def write_autosave(yml: Path, meta: Path, yml_text: str, meta_text: str | None) -> None:
    """Write the autosave copies (no backups). Raises `OSError`."""
    a_yml, a_meta = autosave_paths(yml, meta)
    atomic_write(a_yml, yml_text, backup=False)
    if meta_text is None:
        with contextlib.suppress(FileNotFoundError):
            a_meta.unlink()
    else:
        atomic_write(a_meta, meta_text, backup=False)


def remove_autosave(yml: Path, meta: Path) -> None:
    for p in autosave_paths(yml, meta):
        with contextlib.suppress(OSError):
            p.unlink()
