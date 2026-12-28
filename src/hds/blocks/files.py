# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram file of a project: where it is (`blocks_path`), the types of its config
folder (`project_types`), reading it (`load_blocks`, `blocks_from_text`, `find_blocks`) and
writing it (`dump_blocks`, `save_blocks`: the same diagram always gives the same text;
`blocks_text` keeps the comment lines at the top of the file, CHK-B04)."""

from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import yaml

from hds.blocks.base import FILE_NAME, BlocksError
from hds.blocks.model import Diagram
from hds.files import atomic_write, leading_comments
from hds.meta import load_yaml, located, read_utf8, yaml_error
from hds.vocabulary import Types, TypesError, load_types


# ---- the file -----------------------------------------------------------------------------------
def blocks_path(folder: str | Path) -> Path:
    """The block diagram file of the project folder `folder`."""
    return Path(folder) / FILE_NAME


def project_types(config_dir: str | Path | None) -> Types:
    """The types of the config folder (`config/types.json`, `hds.vocabulary`); a file that
    cannot be read is a `BlocksError` that names it."""
    try:
        return load_types(config_dir)
    except TypesError as exc:
        raise BlocksError(f"config/{exc}") from None


def load_blocks(path: str | Path, types: Types | None = None) -> Diagram:
    """The block diagram in the file `path`. Every error names the file, the line and the column
    and never quotes a value of the file. `types`: the block types, models and interface types
    of the project (None: those of the folder `config` next to the file, `project_types`).
    Raises `BlocksError` (and `OSError`)."""
    path = Path(path)
    if types is None:
        types = project_types(path.parent / "config")
    return replace(blocks_from_text(path, read_utf8(path, BlocksError)), types=types)


# The last diagram read, by the name of its file and its text: a diagram is made of tuples and
# frozen items, so the same text gives the same diagram. When a harness file opens, the Inspector
# and the System tab each read the block diagram of its project (90 ms each for 400 links in a
# Linux container, LAG4-03); the second read takes the first one's diagram.
_last_read: tuple[str, str, Diagram] | None = None


def blocks_from_text(path: Path, text: str) -> Diagram:
    """The block diagram of the file `path` whose text is `text`, with the shipped types (as
    `load_blocks` reads it, before it gives it the types of the project)."""
    global _last_read
    last = _last_read
    if last is not None and last[0] == path.name and last[1] == text:
        return last[2]
    try:
        data = load_yaml(text)
    except yaml.YAMLError as exc:
        raise BlocksError(yaml_error(path, exc, text)) from exc
    try:
        diagram = Diagram.from_dict(data)
    except BlocksError as exc:
        unknown = ": unknown " in str(exc)
        raise BlocksError(located(path.name, text, str(exc), key=unknown)) from exc
    _last_read = (path.name, text, diagram)
    return diagram


def find_blocks(folder: str | Path, types: Types | None = None) -> Diagram | None:
    """The block diagram of the project folder, or None when the folder has none."""
    path = blocks_path(folder)
    return load_blocks(path, types) if path.is_file() else None


class _Flow(list):  # type: ignore[type-arg]
    """A list written in flow style: `[FM, EM]`, `[10, 20]`."""


class _FlowMap(dict):  # type: ignore[type-arg]
    """A mapping written in flow style: one block, subsystem or interface on one line."""


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(
    _Flow, lambda d, v: d.represent_sequence("tag:yaml.org,2002:seq", v, flow_style=True)
)
_Dumper.add_representer(
    _FlowMap, lambda d, v: d.represent_mapping("tag:yaml.org,2002:map", v, flow_style=True)
)


def _flow(data: Any) -> Any:
    """A value of the file with each list of plain values (the models, a point of a route) in
    flow style, and each list inside it too."""
    if isinstance(data, list):
        return _Flow(_flow(v) for v in data)
    return data


def _entries(data: dict[str, Any]) -> dict[str, Any]:
    """The file data with each block, subsystem and interface in flow style (one line each)."""
    out = dict(data)
    for key in ("subsystems", "blocks"):
        if key in out:
            out[key] = {
                k: _FlowMap({f: _flow(v) for f, v in e.items()}) for k, e in out[key].items()
            }
    if "interfaces" in out:
        out["interfaces"] = [
            _FlowMap({f: _flow(v) for f, v in e.items()}) for e in out["interfaces"]
        ]
    return out


_DUMPED: list[tuple[Diagram, str]] = []  # the last diagram written as text, with its text
_DUMPED_LOCK = threading.Lock()


def dump_blocks(diagram: Diagram) -> str:
    """The text of the block diagram file: the same diagram always gives the same text. The
    text of the last diagram is kept: each change on the System tab asked for it three times
    (is it written already, the text to write, the text written; LAG-01)."""
    with _DUMPED_LOCK:
        last = _DUMPED[0] if _DUMPED else None
    if last is not None and (last[0] is diagram or last[0] == diagram):
        return last[1]
    text = _dump(diagram)
    with _DUMPED_LOCK:
        _DUMPED[:] = [(diagram, text)]
    return text


def _yaml(data: Any) -> str:
    text: str = yaml.dump(
        data,
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        width=1000,
        default_flow_style=False,
    )
    return text


def _dump_whole(diagram: Diagram) -> str:
    """The text of the file written in one go (what `_dump` gives, piece by piece)."""
    return _yaml(_entries(diagram.to_dict()))


# the text of each subsystem, block and interface line of the file, by its section, name and
# value: a change writes the lines of the entries that changed again, not all (LAG-01: writing a
# 400-link diagram took about 0.15 s on each change)
_LINES: dict[tuple[str, str, str], str] = {}
_LINES_KEEP = 20000


def _dump(diagram: Diagram) -> str:
    """The text of the block diagram file, as `_dump_whole` writes it: each top-level key
    starts a line of its own at the left, and each entry of the subsystems, blocks and
    interfaces is one line of its own (a flow mapping) whose text depends on the entry alone,
    so the text is the text of each part on its own, one after the other."""
    out: list[str] = []
    for key, value in _entries(diagram.to_dict()).items():
        if key in ("subsystems", "blocks") and isinstance(value, dict) and value:
            out.append(f"{key}:\n")
            out += (_line(key, name, {name: entry}) for name, entry in value.items())
        elif key == "interfaces" and isinstance(value, list) and value:
            out.append(f"{key}:\n")
            out += (_line(key, "", [entry]) for entry in value)
        else:
            out.append(_yaml({key: value}))
    return "".join(out)


def _line(section: str, name: str, entry: Any) -> str:
    """The line of one entry of `section` (a mapping of one name, or a list of one entry), as
    the whole file writes it."""
    key = (section, name, repr(entry))
    with _DUMPED_LOCK:
        known = _LINES.get(key)
    if known is not None:
        return known
    text = _yaml({section: entry})
    head = f"{section}:\n"
    assert text.startswith(head)
    text = text[len(head) :]
    with _DUMPED_LOCK:
        if len(_LINES) >= _LINES_KEEP:
            _LINES.clear()
        _LINES[key] = text
    return text


def blocks_text(diagram: Diagram, path: str | Path) -> str:
    """The text to write for `diagram` into the file `path`: the comment lines at the top of
    the file as it is now (a note written by hand, the EXAMPLE line of a shipped example), then
    `dump_blocks` (CHK-B04). Comments further down are not kept."""
    try:
        head = leading_comments(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        head = ""
    return head + dump_blocks(diagram)


def save_blocks(path: str | Path, diagram: Diagram) -> bool:
    """Write the diagram to `path` (the old file stays in `<file>.bak`; the comment lines at its
    top stay, `blocks_text`). Returns True when the file was written (False: it already held
    this diagram)."""
    return atomic_write(Path(path), blocks_text(diagram, path))
