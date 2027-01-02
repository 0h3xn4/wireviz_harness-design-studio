# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Safe file handling for the `.yml` and the `.meta.yaml` of a harness.

- `atomic_write`, `atomic_write_bytes`: write a temporary file in the same folder, then replace
  the file in one step. The old file stays as `<file>.bak` (one backup copy).
- `write_pair`: the `.yml` and the `.meta.yaml` as one step (both or, after a failure, neither).
- `write_files`: several files as one step (all or, after a failure, none), for a change that
  runs through a project (a rename of a block and the sidecars that name it, CHK-B02).
- `write_protected`, `WriteProtectedError`: a file that its mode marks as not writable (chmod
  444, the read-only attribute of Windows) is never replaced, although Linux would let a
  replace through a writable folder do it (CHK-B01).
- `leading_comments`: the comment lines at the top of a file, which a rewrite keeps.
- `FileLock`: the lock file `.<file>.lock` next to a file that a Workbench has open. A lock of a
  process that no longer runs on this computer is stale and is taken over.
- `disk_state`: the content hash of files, to see a change on disk.
- `autosave_paths`: the crash-recovery copies `<file>.autosave` of the Workbench, and
  `autosave_base_path`: the record `<file>.yml.base.autosave` of the file state that a copy was
  made from (E2E-H-02), so that a copy older than the file on disk can say so, with the copy that
  it belongs to (V645-U-03).
- `disk_message`: an `OSError` in plain words.
- `can_write`: whether a save can write a file and its sidecar (else the Workbench opens the file
  read-only).
- `check_new_file`: a name that Windows keeps for a device (`hds.file_names`) is refused for a
  new file on every computer, with a message that says why (a project is shared between Linux
  and Windows). A file of such a name that exists already (made on Linux before) still opens and
  saves.

Only the standard library (and `hds.file_names`); nothing here knows the harness."""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import stat
import sys
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from hds.file_names import device_name_message, windows_device

BACKUP_SUFFIX = ".bak"
AUTOSAVE_SUFFIX = ".autosave"


# ---- a new file whose name Windows keeps for a device --------------------------------------------
class DeviceNameError(OSError):
    """A new file whose name Windows keeps for a device (`device_name_message` is its text)."""

    def __init__(self, path: Path, message: str | None = None) -> None:
        self.path = Path(path)
        super().__init__(errno.EINVAL, message or device_name_message(self.path.name))


def check_new_file(path: Path) -> None:
    """Raise `DeviceNameError` when `path` is not a file yet and its name is a Windows device
    name. A file that exists (made on Linux) is left alone: it still opens and saves."""
    path = Path(path)
    if windows_device(path.name) is not None and not path.is_file():
        raise DeviceNameError(path)


# ---- a file that is write-protected -------------------------------------------------------------
class WriteProtectedError(PermissionError):
    """An existing file that is write-protected (CHK-B01): it is not replaced. Its text says so
    in plain words; `disk_message` gives the same."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        super().__init__(errno.EACCES, protected_message(self.path.name), str(self.path))

    def __str__(self) -> str:
        return protected_message(self.path.name)


def protected_message(name: str) -> str:
    return (
        f"{name} is write-protected, so it was not changed. Make it writable if it may change "
        "(its file properties, or chmod u+w), or choose another folder or file."
    )


def write_protected(path: Path) -> bool:
    """True when `path` is a file that its mode marks as not writable for its owner (chmod 444,
    the read-only attribute of Windows), or that this user may not write. On Linux `os.replace`
    through a writable folder would replace such a file without a word; Windows refuses it. A
    file that is not there is not write-protected."""
    try:
        st = os.stat(path)
    except OSError:
        return False
    if not stat.S_ISREG(st.st_mode):
        return False
    return not st.st_mode & stat.S_IWUSR or not os.access(path, os.W_OK)


def check_writable(path: Path) -> None:
    """Raise `WriteProtectedError` when `path` is a file that is write-protected."""
    if write_protected(path):
        raise WriteProtectedError(path)


def leading_comments(text: str) -> str:
    """The comment lines at the top of a file (blank lines between them included), so that a
    save keeps them. Empty when the file does not start with a comment."""
    lines: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith("#") or (lines and not line.strip()):
            lines.append(line.rstrip())
        else:
            break
    while lines and not lines[-1]:
        lines.pop()
    return "".join(f"{line}\n" for line in lines)


# ---- writing ------------------------------------------------------------------------------------
def backup_path(path: Path) -> Path:
    """`harness.yml` -> `harness.yml.bak` next to it."""
    return path.with_name(path.name + BACKUP_SUFFIX)


def atomic_write(path: Path, text: str, *, backup: bool = True) -> bool:
    """Write `text` (UTF-8, `\\n` line ends) to `path` through a temporary file in the same folder
    and `os.replace`. With `backup`, the old content stays in `<file>.bak`. A file that already
    holds `text` is not written again (its backup stays). Returns True when the file was
    written. Raises `OSError` (`WriteProtectedError` for a file that is write-protected); the old
    file is then unchanged. A file that holds `text` with `\r\n` line ends (written on Windows
    or checked out by Git there) holds it too: only its line ends would change."""
    data = text.encode("utf-8")
    with contextlib.suppress(OSError):
        if Path(path).is_file() and same_text(Path(path).read_bytes(), data):
            return False
    return atomic_write_bytes(path, data, backup=backup)


def same_text(old: bytes | None, data: bytes | None) -> bool:
    """True when the file content `old` holds the text `data` (`\n` line ends) already, also
    with `\r\n` line ends: a save does not rewrite a file only for its line ends (CHK-B10)."""
    if old is None or data is None:
        return old is data
    return old == data or (b"\r\n" in old and old.replace(b"\r\n", b"\n") == data)


def atomic_write_bytes(path: Path, data: bytes, *, backup: bool = True) -> bool:
    """`atomic_write` for bytes: the one way the program replaces a file (the harness, its
    sidecar, the plan, the rule report, the provenance, a copied picture, a lock)."""
    path = Path(path)
    with contextlib.suppress(OSError):
        if path.is_file() and path.read_bytes() == data:
            return False
    check_new_file(path)
    check_writable(path)
    tmp = _temporary(path, data)
    try:
        _replace(tmp, path, backup)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()
    return True


def temporary_name() -> str:
    """The name of a temporary file of a safe write: `.~<8 hex>.tmp`, 14 characters whatever
    the name of the file. It held the file name before (`.<name>.<hex>.tmp`, 14 characters
    longer than the file): with Windows long paths off, a harness in a folder of about 225
    characters could then not be saved at all (R216 PATHS-05)."""
    return f".~{secrets.token_hex(4)}.tmp"


def _temporary(path: Path, data: bytes) -> Path:
    """A new temporary file next to `path` that holds `data` (flushed to the disk). An error
    names the temporary file; `target` gives the file it was for (`output_message`)."""
    tmp = path.with_name(temporary_name())
    try:
        with open(tmp, "xb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:
        with contextlib.suppress(OSError):
            tmp.unlink()
        exc.target = path  # type: ignore[attr-defined]
        raise
    return tmp


# Windows: ERROR_ACCESS_DENIED and ERROR_SHARING_VIOLATION while another program (a virus
# scanner, a search indexer, a sync client) has a file open for a moment.
_BUSY_WINERRORS = (5, 32)
REPLACE_TRIES = 5
REPLACE_WAIT_S = 0.05  # the wait before the second try; it grows by this much each time


def replace_file(src: Path, dst: Path) -> None:
    """`os.replace(src, dst)`, tried again up to `REPLACE_TRIES` times when Windows says that
    another program has one of the files open (a virus scanner checks a new file). Raises the
    last `OSError`."""
    for attempt in range(1, REPLACE_TRIES + 1):
        try:
            os.replace(src, dst)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in _BUSY_WINERRORS or attempt == REPLACE_TRIES:
                raise
            time.sleep(REPLACE_WAIT_S * attempt)


def _replace(tmp: Path, path: Path, backup: bool) -> None:
    if path.is_file():
        shutil.copymode(path, tmp)
        if backup:
            shutil.copyfile(path, backup_path(path))
    replace_file(tmp, path)


class PairError(OSError):
    """A save of a file and its sidecar (`write_pair`), or of several files (`write_files`),
    that failed at `path`. `restored` is True when the files replaced before were put back as
    they were, False when that failed too (their old content is then in `<file>.bak`), None
    when nothing had been replaced yet."""

    def __init__(self, cause: OSError, path: Path, restored: bool | None) -> None:
        super().__init__(cause.errno, cause.strerror or str(cause) or type(cause).__name__)
        self.cause = cause
        self.path = Path(path)
        self.restored = restored


def write_pair(first: Path, first_text: str, second: Path, second_text: str | None) -> bool:
    """Write a file and its sidecar as one step (AUD-37): `second_text` None removes the
    sidecar (its content stays in `<file>.bak`). Both temporary files are written first; a
    failure there changes nothing. Then each file is replaced (its old content stays in
    `<file>.bak`). When the second replace fails, the first file is put back as it was. Raises
    `PairError`. Returns True when a file changed."""
    first, second = Path(first), Path(second)
    for path in (first, second) if second_text is not None else (first,):
        try:
            check_new_file(path)
            check_writable(path)
        except OSError as exc:
            raise PairError(exc, path, None) from exc
    data1 = first_text.encode("utf-8")
    data2 = None if second_text is None else second_text.encode("utf-8")
    old1 = _read(first)
    old2 = _read(second)
    change1 = not same_text(old1, data1)
    change2 = not same_text(old2, data2)
    temps: list[Path] = []
    tmp1 = tmp2 = None
    try:
        try:
            if change1:
                tmp1 = _temporary(first, data1)
                temps.append(tmp1)
            if change2 and data2 is not None:
                tmp2 = _temporary(second, data2)
                temps.append(tmp2)
        except OSError as exc:
            raise PairError(exc, second if tmp1 or not change1 else first, None) from exc
        if tmp1 is not None:
            try:
                _replace(tmp1, first, True)
            except OSError as exc:
                raise PairError(exc, first, None) from exc
        try:
            if tmp2 is not None:
                _replace(tmp2, second, True)
            elif change2:
                remove_with_backup(second)
        except OSError as exc:
            raise PairError(exc, second, _put_back(first, old1) if tmp1 else None) from exc
    finally:
        for tmp in temps:
            with contextlib.suppress(OSError):
                tmp.unlink()
    return change1 or change2


def write_files(writes: Mapping[Path, str]) -> list[Path]:
    """Write several files as one step (CHK-B02): each file is checked first (a new name that
    Windows keeps for a device, a file that is write-protected), then every temporary file is
    written; a failure there changes nothing. Then each file is replaced (its old content stays
    in `<file>.bak`). When a replace fails, the files replaced before are put back as they were.
    A file that holds its text already is not written. Raises `PairError` (its `path` is the
    file that failed). Returns the files written, in the order given."""
    items = [(Path(p), text.encode("utf-8")) for p, text in writes.items()]
    for path, _ in items:
        try:
            check_new_file(path)
            check_writable(path)
        except OSError as exc:
            raise PairError(exc, path, None) from exc
    old = {path: _read(path) for path, _ in items}
    todo = [(path, data) for path, data in items if not same_text(old[path], data)]
    temps: dict[Path, Path] = {}
    done: list[Path] = []
    try:
        for path, data in todo:
            try:
                temps[path] = _temporary(path, data)
            except OSError as exc:
                raise PairError(exc, path, None) from exc
        for path, _ in todo:
            try:
                _replace(temps[path], path, True)
            except OSError as exc:
                back = [_put_back(p, old[p]) for p in reversed(done)]
                raise PairError(exc, path, all(back) if done else None) from exc
            done.append(path)
    finally:
        for tmp in temps.values():
            with contextlib.suppress(OSError):
                tmp.unlink()
    return done


def files_message(exc: PairError) -> str:
    """A failed `write_files` in plain words: which file, why, and what is on the disk now."""
    text = disk_message(exc, exc.path)
    if exc.restored is False:
        return (
            f"{text} The files written before it could not all be put back: their old "
            "content is in <file>.bak."
        )
    return f"{text} Nothing was changed."


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise PairError(exc, path, None) from exc


def _put_back(path: Path, old: bytes | None) -> bool:
    """Put `path` back to `old` (None: remove it). True when that worked."""
    try:
        if old is None:
            path.unlink()
        else:
            tmp = _temporary(path, old)
            try:
                replace_file(tmp, path)
            finally:
                with contextlib.suppress(OSError):
                    tmp.unlink()
    except OSError:
        return False
    return True


def remove_with_backup(path: Path) -> None:
    """Remove `path`; its content stays in `<file>.bak`."""
    if path.is_file():
        replace_file(path, backup_path(path))


def disk_message(exc: OSError, path: Path, *, writing: bool = True) -> str:
    """One sentence in plain words for an error of the disk."""
    name = Path(path).name
    verb = "write" if writing else "read"
    cause = exc.cause if isinstance(exc, PairError) else exc
    if isinstance(cause, DeviceNameError):
        return cause.strerror or device_name_message(cause.path.name)
    if isinstance(cause, WriteProtectedError):
        return protected_message(cause.path.name)
    code = exc.errno
    if isinstance(exc, PermissionError) or code in (errno.EACCES, errno.EPERM):
        return f"You have no permission to {verb} {name}. Choose another folder or file."
    if isinstance(exc, FileNotFoundError):
        too_long = path_too_long(exc, path)
        if too_long:
            return too_long
        if writing and Path(path).parent.is_dir():  # the folder is there: say what failed
            return f"The computer cannot write {name}: {exc.strerror or exc}."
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


# Windows without long paths: a full path takes at most 259 characters (MAX_PATH, 260 with the
# end mark). Windows then answers a longer path with "file not found" (R216 PATHS-05).
WINDOWS = sys.platform == "win32"
MAX_PATH = 259


def path_too_long(exc: OSError, path: Path) -> str:
    """The words for a path that Windows refused for its length ("" when that is not the cause):
    `exc` names the path that failed (the temporary file of a safe write is 14 characters
    longer than its folder), `path` the file that the person knows."""
    if not WINDOWS:
        return ""
    failed = os.path.abspath(str(exc.filename or path))
    if len(failed) <= MAX_PATH:
        return ""
    return (
        f"Windows refused the path of {Path(path).name}: it has {len(failed)} characters, and "
        f"Windows takes at most {MAX_PATH} while long paths are off. Use a shorter folder or "
        "file name, or turn on long paths in Windows."
    )


# errors of the disk, never of the content that was written
_DISK_ERRNOS = (errno.EACCES, errno.EPERM, errno.EROFS, errno.ENOSPC)
# a temporary file of a safe write: `.~<hex>.tmp`, and `.<name>.<hex>.tmp` of HDS before 6.38
_TEMPORARY = re.compile(r"\.~[0-9a-f]{8}\.tmp")
_OLD_TEMPORARY = re.compile(r"\.(.+)\.[0-9a-f]{8}\.tmp")


def is_disk_error(exc: OSError) -> bool:
    """True for an error of the disk (no permission, a read-only disk, a full disk)."""
    return isinstance(exc, PermissionError) or exc.errno in _DISK_ERRNOS


def output_message(exc: OSError, folder: Path) -> str:
    """CHK-B09: an output that could not be written into `folder`, in plain words: a folder
    that takes no file is named as the folder, a temporary file (`.<name>.<hex>.tmp`) as the
    file it was for. Never the errno text of a hidden file."""
    folder = Path(folder)
    if isinstance(exc, WriteProtectedError):
        return protected_message(exc.path.name)
    if not is_disk_error(exc) and not exc.filename:  # names no file: its own words
        return str(exc) or type(exc).__name__
    closed = not os.access(folder, os.W_OK | os.X_OK)
    if closed and is_disk_error(exc) and exc.errno != errno.ENOSPC:
        return (
            f"You have no permission to write in the folder {folder}. Choose another output "
            "folder. Nothing in it was changed."
        )
    name = Path(str(exc.filename)).name if exc.filename else ""
    real = name
    if _TEMPORARY.fullmatch(name):  # the file it was for: `_temporary`, or `os.replace`
        target = getattr(exc, "target", None) or exc.filename2
        real = Path(str(target)).name if target else ""
    elif match := _OLD_TEMPORARY.fullmatch(name):
        real = match.group(1)
    return disk_message(exc, folder / real if real else folder)


# ---- a change on disk ---------------------------------------------------------------------------
def can_write(path: Path, *others: Path) -> bool:
    """True when a save can replace `path` (and each of `others` that exists): the folder takes
    new files (the temporary file and the `.bak` copy) and no file is read-only
    (`write_protected`)."""
    folder = path.parent if str(path.parent) else Path(".")
    if not os.access(folder, os.W_OK | os.X_OK):
        return False
    files = (path, *others)
    return all(not p.exists() or (os.access(p, os.W_OK) and not write_protected(p)) for p in files)


def disk_state(paths: Iterable[Path]) -> tuple[str | None, ...]:
    """The SHA-256 of each file (None for a file that is not there)."""
    out: list[str | None] = []
    for p in paths:
        try:
            out.append(hashlib.sha256(Path(p).read_bytes()).hexdigest())
        except OSError:
            out.append(None)
    return tuple(out)


def same_file(a: Path, b: Path) -> bool:
    """True when `a` and `b` name the same file, also by other spellings (`x/../x/h.yml`, a
    link to it, other case on Windows): as Open sees it, not as the text reads (E2E-H-13)."""
    if a == b:
        return True
    try:
        return Path(a).resolve() == Path(b).resolve() or os.path.samefile(a, b)
    except OSError:
        return False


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

        dll = ctypes.WinDLL  # type: ignore[attr-defined,unused-ignore]
        kernel32 = dll("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            # ERROR_ACCESS_DENIED: the process runs, as another user (AUD-82)
            return ctypes.get_last_error() == 5  # type: ignore[attr-defined,unused-ignore]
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
    lock (also from the holder that `holder()` named, when the person says so); `release()`
    removes it when it is still this lock.

    The lock file is created with `O_CREAT | O_EXCL`, so two Workbenches cannot both create it
    (AUD-82). An existing lock is replaced only when it is stale, unreadable, this lock, or the
    lock that the last `holder()` named: a lock that another Workbench took in between is kept,
    and `acquire()` returns False."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.token = secrets.token_hex(8)
        self._seen: str | None = None  # the token of the holder that holder() named

    def holder(self) -> LockInfo | None:
        """The live holder of the lock, or None (no lock, this lock, or a stale lock)."""
        info = self._live()
        if info is not None:
            self._seen = info.token
        return info

    def _live(self) -> LockInfo | None:
        info = read_lock(self.path)
        if info is None or info.token == self.token:
            return None
        if info.host == _host() and not _alive(info.pid):
            return None  # a process of this computer that ended without removing its lock
        return info

    def acquire(self) -> bool:
        """Write the lock. Returns False when the folder takes no lock file (read-only), or when
        another Workbench took the lock after `holder()` looked."""
        since = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        data = f"pid={os.getpid()}\nhost={_host()}\nsince={since}\ntoken={self.token}\n"
        target = lock_path(self.path)
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            info = read_lock(self.path)
            mine = info is not None and info.token in (self.token, self._seen)
            if info is not None and not mine and self._live() is not None:
                return False
            try:
                atomic_write(target, data, backup=False)
            except OSError:
                return False
            return True
        except OSError:
            return False
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(data)
        except OSError:
            with contextlib.suppress(OSError):
                target.unlink()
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


def autosave_base_path(yml: Path) -> Path:
    """`harness.yml.base.autosave`: the record of the file state that the autosave copy of
    `harness.yml` was made from (the SHA-256 of the `.yml` and of the sidecar, `disk_state`)."""
    return yml.with_name(yml.name + ".base" + AUTOSAVE_SUFFIX)


def write_autosave(
    yml: Path,
    meta: Path,
    yml_text: str,
    meta_text: str | None,
    base: tuple[str | None, ...] | None = None,
) -> None:
    """Write the autosave copies (no backups). `base`: the `disk_state` of the `.yml` and the
    sidecar that the work was read from or last saved as; it goes into the record
    `autosave_base_path` (None: no record). Raises `OSError`."""
    a_yml, a_meta = autosave_paths(yml, meta)
    atomic_write(a_yml, yml_text, backup=False)
    if meta_text is None:
        with contextlib.suppress(FileNotFoundError):
            a_meta.unlink()
    else:
        atomic_write(a_meta, meta_text, backup=False)
    record = autosave_base_path(yml)
    if base is None or len(base) != 2:
        with contextlib.suppress(FileNotFoundError):
            record.unlink()
    else:
        # the copy that the record belongs to: an older HDS writes a copy and leaves the record
        # of this one beside it, which then describes no copy (V645-U-03)
        copy = disk_state([a_yml])[0]
        text = json.dumps({"yml": base[0], "meta": base[1], "copy": copy}, sort_keys=True)
        atomic_write(record, text + "\n", backup=False)


def read_autosave_base(yml: Path) -> tuple[str | None, str | None] | None:
    """The file state (`disk_state` of the `.yml` and the sidecar) that the autosave copy of
    `yml` was made from; None when the copy has no record (a copy of HDS 6.43 or older), the
    record cannot be read, or it is not the record of the copy that is there now: an older HDS
    wrote that copy over the one of the record, or the record of HDS 6.45.0 names no copy
    (V645-U-03). The caller then goes by the times of the files. A record with no copy beside it
    is removed."""
    record = autosave_base_path(yml)
    copy = autosave_paths(yml, yml)[0]
    try:
        data = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if not copy.exists():
        with contextlib.suppress(OSError):
            record.unlink()
        return None
    if not isinstance(data, dict):
        return None
    y, m = data.get("yml"), data.get("meta")
    if not isinstance(y, str) or not (m is None or isinstance(m, str)):
        return None
    if data.get("copy") is None or data.get("copy") != disk_state([copy])[0]:
        return None
    return y, m


def remove_autosave(yml: Path, meta: Path) -> None:
    for p in (*autosave_paths(yml, meta), autosave_base_path(yml)):
        with contextlib.suppress(OSError):
            p.unlink()
