# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The counts of the values to fill in kept between sessions in the user's cache folder (LAG3-05:
the count of a 400-harness project ran 17-28 s on Windows after each open, though nothing had
changed since the last session).

Each entry is a count under a key (and, for a view with values that only the printed plan can take,
their count under `paper_key`, HF10-03): the SHA-256 of the version of HDS, the newest change of
the code of HDS and WireViz, and the whole harness view that is counted with its config (`pickle`
of the view: its WireViz harness, the YAML it came from, the sidecar, the config of its kind, the
file names). The count reads nothing else (no file, no clock), so the same key gives the same
count; any change of the harness, its sidecar, its config or the program gives another key and a
new count. A view that cannot be pickled is counted and not kept. The file holds only keys and
counts: no name, path or value of a project.

The file is a cache: a missing, damaged, read-only or full cache folder only means that the
harnesses are counted again; it never stops the count and never says anything. It holds the
`MAX_ENTRIES` used last and can be deleted at any time (`cache_file`, docs/CONFIG.md)."""

from __future__ import annotations

import hashlib
import io
import json
import os
import pickle
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

from hds import __version__

APP_FOLDER = "harness-design-studio"  # as `hds.standards.APP_FOLDER`
FILE_NAME = "to-fill-in-counts.json"
FORMAT = 1  # of the file; another number: the file is not read (counted again)
MAX_ENTRIES = 20_000  # about 1 MB; the entries used longest ago go first
#: The cache file. None: `default_file()`. The tests set a file of their own.
CACHE_FILE: Path | None = None

_lock = threading.Lock()
_entries: OrderedDict[str, int] = OrderedDict()
_loaded_from: list[Path | None] = []  # the file the entries were read from (empty: not read)
_changed = [False]


def default_file() -> Path:
    """The cache file in the user's cache folder: `%LOCALAPPDATA%\\harness-design-studio\\cache`
    on Windows, `$XDG_CACHE_HOME/harness-design-studio` (default `~/.cache/...`) elsewhere."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / APP_FOLDER / "cache" / FILE_NAME
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / APP_FOLDER / FILE_NAME


def cache_file() -> Path:
    return CACHE_FILE if CACHE_FILE is not None else default_file()


def _code_stamp() -> str:
    """The newest change of a Python file of HDS or WireViz (a program run from its sources
    whose code changed counts again with the same version number)."""
    newest = 0
    for package in (Path(__file__).parent, Path(__file__).parent.parent / "wireviz"):
        for root, _dirs, files in os.walk(package):
            for name in files:
                if name.endswith(".py"):
                    try:
                        newest = max(newest, os.stat(os.path.join(root, name)).st_mtime_ns)
                    except OSError:
                        pass
    return str(newest)


_salt: list[bytes] = []


def _salt_now() -> bytes:
    if not _salt:
        _salt.append(f"hds-count-{FORMAT}|{__version__}|{_code_stamp()}|".encode())
    return _salt[0]


class _Pickler(pickle.Pickler):
    """`pickle` without the BOM that a WireViz `Harness` keeps once it was asked for it (made
    from the rest of the harness): a view counted, or read for a plan, keeps its key."""

    def reducer_override(self, obj: Any) -> Any:
        kind = type(obj)
        if kind.__name__ == "Harness" and kind.__module__.partition(".")[0] == "wireviz":
            state = {k: v for k, v in vars(obj).items() if k != "_bom"}
            return (object.__new__, (kind,), state)
        return NotImplemented


def key_of(view: Any) -> str | None:
    """The key of the count of `view` (a `HarnessView` with the config it is counted with), or
    None when it cannot be pickled (it is counted, not kept)."""
    out = io.BytesIO()
    try:
        _Pickler(out, protocol=5).dump(view)
    except Exception:  # noqa: BLE001 - anything that cannot be pickled is only counted
        return None
    return hashlib.sha256(_salt_now() + out.getvalue()).hexdigest()


def _file_now() -> Path:
    """The cache file, read into the entries when it is not the one read (in the lock)."""
    path = cache_file()
    if not _loaded_from or _loaded_from[0] != path:
        _entries.clear()
        _entries.update(_read(path))
        _loaded_from[:] = [path]
        _changed[0] = False
    return path


def _read(path: Path) -> dict[str, int]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict) or raw.get("format") != FORMAT:
        return {}
    counts = raw.get("counts")
    if not isinstance(counts, dict):
        return {}
    return {
        k: v
        for k, v in counts.items()
        if isinstance(k, str) and len(k) == 64 and type(v) is int and v >= 0
    }


def paper_key(key: str) -> str:
    """The key of the count of the values that only the printed plan can take (HF10-03) of the
    view whose whole count is kept under `key`; kept only when it is not 0. It is put after the
    whole count and read after it, so it is used later and the cache never drops it first."""
    return hashlib.sha256(f"{key}:on-paper".encode()).hexdigest()


def get(key: str) -> int | None:
    """The count kept under `key`, or None."""
    with _lock:
        _file_now()
        n = _entries.get(key)
        if n is not None:
            _entries.move_to_end(key)
        return n


def put(key: str, count: int) -> None:
    """Keep `count` under `key` (written by `save`)."""
    with _lock:
        _file_now()
        if _entries.get(key) != count:
            _changed[0] = True
        _entries[key] = count
        _entries.move_to_end(key)
        while len(_entries) > MAX_ENTRIES:
            _entries.popitem(last=False)
            _changed[0] = True


def save() -> None:
    """Write the entries when they changed. A folder that cannot be written is left alone."""
    with _lock:
        path = _file_now()
        if not _changed[0]:
            return
        text = json.dumps({"format": FORMAT, "counts": dict(_entries)}, separators=(",", ":"))
        _changed[0] = False
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
