# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Copy and paste of connectors and cables as a clipboard text.

`copy_items` writes the selected connectors, the wires between them and the selected cables of a
`HarnessDoc` as text: `CLIPBOARD_MARK`, then YAML with their WireViz data and their sidecar
records (no positions, no waivers). `read_clipboard` reads such a text back, strictly;
`paste_items` inserts it into a document with free names (`HarnessDoc.insert_items`), all or
nothing. The text is the format of the system clipboard of the Workbench; no file holds it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import yaml

from hds.adapter import check_sidecar, pin_key
from hds.meta import Meta, load_yaml, yaml_error
from hds.yaml_writer import (
    DocError,
    HarnessDoc,
    check_new_name,
    copy_data,
    dump_yaml,
    normalise,
)
from wireviz.wv_helper import is_arrow

# The first line of the clipboard text of `copy_items`; `paste_items` reads only such a text.
CLIPBOARD_MARK = "# hds clipboard 1"
CLIPBOARD_LIMIT = 5 * 1024 * 1024  # the largest clipboard text that `paste_items` reads
CLIPBOARD_KEYS = ("connectors", "cables", "connections", "meta")
_META_KEYS = ("connectors", "pins", "wires", "accessories")
_BAD_INPUT = (ValueError, TypeError, KeyError, AttributeError, IndexError)


# ---- copy ---------------------------------------------------------------------------------------
def _selection(
    doc: HarnessDoc, connectors: Sequence[str], cables: Sequence[str]
) -> tuple[list[str], list[str]]:
    """The connectors and the cables to copy, each once, in the order given. `DocError` for an
    unknown name or an empty selection."""
    chosen = list(dict.fromkeys(str(c) for c in connectors))
    for cid in chosen:
        if cid not in doc.connectors:
            raise DocError(f"There is no connector {cid}.")
    picked = list(dict.fromkeys(str(c) for c in cables))
    for cab in picked:
        if cab not in doc.cables:
            raise DocError(f"There is no cable {cab}.")
    if not chosen and not picked:
        raise DocError("Select a connector or a cable to copy.")
    return chosen, picked


def _connection_sets(
    doc: HarnessDoc, chosen: Sequence[str], picked: Sequence[str]
) -> tuple[list[Any], dict[str, set[str]]]:
    """Each connection set whose connectors are all in `chosen` (a copy), and the wires that
    they use of each cable: the cables of `picked` first, with no wire, then the others."""
    selected = set(chosen)
    sets: list[Any] = []
    used: dict[str, set[str]] = {cab: set() for cab in picked}
    for entry in doc.data["connections"]:
        if not isinstance(entry, list):
            continue
        names = [k for x in entry if isinstance(x, dict) for k in x]
        ends = [k for k in names if k in doc.connectors]
        if not ends or not set(ends) <= selected:
            continue
        sets.append(copy_data(entry))
        for x in entry:
            for k, via in x.items() if isinstance(x, dict) else ():
                if k in doc.cables:
                    items = via if isinstance(via, list) else [via]
                    used.setdefault(k, set()).update(pin_key(v) for v in items)
    return sets, used


def _sidecar_records(
    doc: HarnessDoc, chosen: Sequence[str], used: Mapping[str, set[str]]
) -> dict[str, Any]:
    """The sidecar records of the copied connectors, their pins, and the copied wires (with the
    shield record `s` of each cable), and the accessories of the copied connectors and cables."""
    meta = Meta()
    for name in [*chosen, *used]:
        if doc.meta.accessories.get(name):
            meta.accessories[name] = dict(doc.meta.accessories[name])
    for cid in chosen:
        if cid in doc.meta.connectors:
            meta.connectors[cid] = doc.meta.connectors[cid]
        if doc.meta.pins.get(cid):
            meta.pins[cid] = dict(doc.meta.pins[cid])
    for cab, numbers in used.items():
        records = doc.meta.wires.get(cab, {})
        recs = {w: r for w, r in records.items() if w in numbers or w == "s"}
        if recs:
            meta.wires[cab] = recs
    return meta.to_dict()


def copy_items(doc: HarnessDoc, connectors: Sequence[str], cables: Sequence[str] = ()) -> str:
    """The clipboard text of the connectors and cables of `doc`: `CLIPBOARD_MARK`, then YAML with
    `connectors` (their WireViz data), `cables`, `connections` and `meta` (the sidecar records
    of these objects). It holds each connection set whose connectors are all selected (the
    wires between selected connectors, a wire with an open end at a selected connector, a mate
    of two selected connectors), the cables of these wires, and the selected cables. No
    positions, no waivers. `DocError` for an unknown name."""
    chosen, picked = _selection(doc, connectors, cables)
    sets, used = _connection_sets(doc, chosen, picked)
    out: dict[str, Any] = {
        "connectors": {cid: copy_data(doc.connectors[cid]) for cid in chosen},
        "cables": {cab: copy_data(doc.cables[cab]) for cab in used},
        "connections": sets,
        "meta": _sidecar_records(doc, chosen, used),
    }
    out = {k: v for k, v in out.items() if v}
    return f"{CLIPBOARD_MARK}\n{dump_yaml(out)}"


# ---- paste --------------------------------------------------------------------------------------
def paste_items(doc: HarnessDoc, text: str) -> list[str]:
    """Insert the clipboard text of `copy_items` into `doc`. Each connector and cable keeps its
    name when the name is free, else it gets the next free name with the same letters (J3 ->
    J7); the wires and the sidecar records follow the new names. Returns the new connector
    names, then the new cable names, in the order of the text. All or nothing: a text without
    `CLIPBOARD_MARK`, larger than 5 MB, or with bad data is a `DocError` with the reason, and
    the document does not change."""
    clip, side = read_clipboard(text, doc)
    return doc.insert_items(clip, side)


def _clip_table(raw: Mapping[str, Any], key: str) -> dict[str, Any]:
    """The mapping `key` of a clipboard text: names (text) to mappings of WireViz data."""
    table = raw.get(key) or {}
    if not isinstance(table, dict):
        raise DocError(f"The clipboard text: {key} must be a mapping.")
    for name, attrs in table.items():
        if not isinstance(name, str) or not isinstance(attrs, dict):
            raise DocError(f"The clipboard text: each of the {key} is a name with a mapping.")
    return table


def _clip_yaml(text: str) -> dict[Any, Any]:
    """The YAML mapping of a clipboard text: it starts with `CLIPBOARD_MARK` alone on its line,
    is at most `CLIPBOARD_LIMIT` long, and is safe YAML without aliases."""
    if not isinstance(text, str) or not text.startswith(CLIPBOARD_MARK):
        raise DocError("The clipboard holds no connectors or cables of Harness Design Studio.")
    if len(text) > CLIPBOARD_LIMIT:
        raise DocError("The clipboard text is larger than 5 MB. Copy fewer connectors.")
    if text[len(CLIPBOARD_MARK) :].split("\n", 1)[0].strip():
        raise DocError("The clipboard holds no connectors or cables of Harness Design Studio.")
    try:
        for event in yaml.parse(text, Loader=yaml.SafeLoader):
            if isinstance(event, yaml.AliasEvent):
                raise DocError("The clipboard text uses a YAML alias (*name). Paste plain data.")
        raw = load_yaml(text)
    except yaml.YAMLError as exc:
        raise DocError(yaml_error("clipboard", exc, text)) from exc
    if not isinstance(raw, dict):
        raise DocError("The clipboard text holds no connectors or cables.")
    unknown = sorted(str(k) for k in raw if k not in CLIPBOARD_KEYS)
    if unknown:
        raise DocError(
            f"The clipboard text has the unknown key {unknown[0]}; the keys are "
            f"{', '.join(CLIPBOARD_KEYS)}."
        )
    return raw


def _check_names(names: Sequence[str]) -> None:
    """Each name is one that a connector or a cable can have, and is there once."""
    seen: set[str] = set()
    for name in names:
        check_new_name(name, seen)
        seen.add(name)


def _clip_connections(raw: Mapping[str, Any], names: set[str]) -> list[Any]:
    """The connection sets of a clipboard text: lists of arrows and of one-key mappings that
    name only what the text holds (`names`)."""
    connections = raw.get("connections") or []
    if not isinstance(connections, list) or not all(isinstance(e, list) for e in connections):
        raise DocError("The clipboard text: connections must be a list of connection sets.")
    for entry in connections:
        for item in entry:
            if isinstance(item, str) and is_arrow(item):
                continue
            if not isinstance(item, dict) or len(item) != 1:
                raise DocError("The clipboard text: a connection set holds a bad value.")
            name = next(iter(item))
            if name not in names:
                raise DocError(
                    f"The clipboard text: a connection names {name}, which it does not hold."
                )
    return connections


def _clip_meta(raw: Mapping[str, Any]) -> dict[str, Any]:
    """The sidecar part (`meta`) of a clipboard text, with only the keys of `_META_KEYS`."""
    side_raw = raw.get("meta") or {}
    if not isinstance(side_raw, dict):
        raise DocError("The clipboard text: meta must be a mapping.")
    extra = sorted(str(k) for k in side_raw if k not in _META_KEYS)
    if extra:
        raise DocError(f"The clipboard text: meta has the unknown key {extra[0]}.")
    return side_raw


def read_clipboard(text: str, doc: HarnessDoc | None = None) -> tuple[dict[str, Any], Meta]:
    """The data of a clipboard text of `copy_items`, checked strictly: the WireViz data
    (connectors, cables, connections) in the normal form, and the sidecar records. The text
    starts with `CLIPBOARD_MARK`, is at most 5 MB, is safe YAML without aliases, has only the
    keys of `CLIPBOARD_KEYS`, names in its connections only what it holds, and WireViz reads it
    (with the pictures of `doc`, the document to paste into). Else `DocError` with the
    reason."""
    raw = _clip_yaml(text)
    connectors, cables = _clip_table(raw, "connectors"), _clip_table(raw, "cables")
    if not connectors and not cables:
        raise DocError("The clipboard text holds no connector and no cable.")
    _check_names([*connectors, *cables])
    connections = _clip_connections(raw, {*connectors, *cables})
    side_raw = _clip_meta(raw)
    data = {"connectors": connectors, "cables": cables, "connections": connections}
    try:
        side = Meta.from_dict(side_raw)
        here = doc if doc is not None else HarnessDoc()
        clip = normalise(copy_data(data), here.base, here.wireviz_data(data))
        check_sidecar(here.parse(clip), side, clip)
    except _BAD_INPUT as exc:  # MetaError, HarnessError, or a value of a wrong kind
        raise DocError(f"The clipboard text is not a valid harness: {exc}") from exc
    if set(clip["connectors"]) != set(connectors) or set(clip["cables"]) != set(cables):
        raise DocError("The clipboard text names objects that it does not hold.")
    clip["connectors"] = {k: clip["connectors"][k] for k in connectors}
    clip["cables"] = {k: clip["cables"][k] for k in cables}
    return clip, side


__all__ = [
    "CLIPBOARD_KEYS",
    "CLIPBOARD_LIMIT",
    "CLIPBOARD_MARK",
    "copy_items",
    "paste_items",
    "read_clipboard",
]
