# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A change of the block diagram made here, put on a file that another program changed since
(R175, CHKF-11).

Two Workbenches on one project folder (a network share, a synced folder: *Edit anyway*), or the
command line (`blocks rename`) beside a Workbench, write the same `system.blocks.yaml`. Each save
wrote the whole diagram of the editor, so every change of the other writer since the last read
was gone without a word. `merged` takes the three texts that `dump_blocks` writes: the diagram
as this editor read or wrote it last (`base`), as it is in the editor now (`mine`) and as it is
on the disk now (`theirs`), and gives the data of the file with both changes, key by key (a
block, a subsystem, a field of a block; an interface by its `id`): a key that only one side
changed takes that change. A key that both sides changed in different ways is a conflict:
nothing is merged, and the editor writes nothing over the newer file."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import yaml

_GONE: Any = object()  # a key that a side does not have


class MergeConflict(ValueError):
    """Both sides changed the same key in different ways; the message names it."""


def _pick(path: str, base: Any, mine: Any, theirs: Any) -> Any:
    if mine == base:
        return theirs
    if theirs == base or mine == theirs:
        return mine
    if all(isinstance(v, Mapping) for v in (base, mine, theirs)):
        return _merge_maps(path, base, mine, theirs)
    if path == "interfaces" and all(isinstance(v, list) for v in (base, mine, theirs)):
        return _merge_links(base, mine, theirs)
    raise MergeConflict(path or "the diagram")


def _merge_maps(
    path: str, base: Mapping[str, Any], mine: Mapping[str, Any], theirs: Mapping[str, Any]
) -> dict[str, Any]:
    keys = list(theirs) + [k for k in mine if k not in theirs]
    out: dict[str, Any] = {}
    for key in keys:
        where = f"{path}.{key}" if path else str(key)
        value = _pick(where, base.get(key, _GONE), mine.get(key, _GONE), theirs.get(key, _GONE))
        if value is not _GONE:
            out[key] = value
    return out


def _by_id(links: list[Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for link in links:
        if not isinstance(link, Mapping) or not isinstance(link.get("id"), str):
            raise MergeConflict("interfaces")  # an interface without an id: not merged
        out[link["id"]] = link
    return out


def _merge_links(base: list[Any], mine: list[Any], theirs: list[Any]) -> list[Any]:
    b, m, t = _by_id(base), _by_id(mine), _by_id(theirs)
    out = []
    for key in list(t) + [k for k in m if k not in t]:
        value = _pick(f"interfaces[{key}]", b.get(key, _GONE), m.get(key, _GONE), t.get(key, _GONE))
        if value is not _GONE:
            out.append(value)
    return out


def merged(base: str, mine: str, theirs: str) -> dict[str, Any]:
    """The data of the block diagram file with the change of `mine` against `base` put on
    `theirs` (three texts as `dump_blocks` writes them). Raises `MergeConflict` when both
    sides changed one key in different ways, or a text holds no diagram."""
    data = [yaml.safe_load(t) for t in (base, mine, theirs)]
    if not all(isinstance(d, Mapping) for d in data):
        raise MergeConflict("the diagram")
    return _merge_maps("", *data)


__all__ = ["MergeConflict", "merged"]
