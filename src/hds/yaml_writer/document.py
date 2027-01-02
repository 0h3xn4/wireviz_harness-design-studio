# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The document of a harness without its edits: read (`load`, `from_yaml`), write (`save`,
`to_yaml`, `to_meta`), check with WireViz (`check`, `parse`) and the views of its connectors,
cables and wires. The edits are the layers on top of it (`hds.yaml_writer.wires`,
`hds.yaml_writer.connectors`); `hds.yaml_writer.HarnessDoc` is the whole document."""

from __future__ import annotations

import copy
import os
import threading
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, Self

import yaml

from hds.adapter import (
    HarnessError,
    check_sidecar,
    join_ends,
    locate_harness_error,
    parse_harness,
    pin_key,
    tool_format_error,
)
from hds.drawn_texts import held_texts, unheld_problems
from hds.files import PairError, atomic_write, disk_message, remove_with_backup, write_pair
from hds.meta import (
    Meta,
    dump_meta,
    load_meta,
    load_yaml,
    meta_path_for,
    read_utf8,
    safe_load,
    yaml_error,
)
from hds.yaml_words import MisreadWord, written_again
from hds.yaml_writer.values import (
    CABLE_PART_KEYS,
    WIRE_PART_KEYS,
    DocError,
    GroupedPart,
    PinUse,
    T,
    UngroupedPart,
    Wire,
    _end_of,
    _one_wire,
    _pair_message,
    check_new_name,
    copy_data,
    copy_picture,
    dump_yaml,
    leading_comments,
    normalise,
    normalise_parsed,
    picture_paths,
    same_picture,
    with_picture_files,
)


def grouped_part_data(
    doc: DocBase, wires: Sequence[tuple[str, int]], *, bundle: bool = False
) -> GroupedPart:
    """The part data that grouping `wires` (in the order of the new cable) into one cable
    carries (HF2-14). The new cable is a bundle with `bundle`, or when every wire comes from a
    bundle. The part of a wire is the item of a list (a bundle: one per wire) or the value of
    its cable. A bundle gets the list of the parts of its wires when every wire has one; a
    cable gets a value that all wires share; `type` (it names the cable) when all old cables
    share it. Every other key that a wire had is `dropped`. Raises `DocError` for an unknown
    wire."""
    found = [doc.wire(c, n) for c, n in wires]
    cables = [doc.cables.get(w.cable, {}) for w in found]
    as_bundle = bundle or (bool(found) and all(c.get("category") == "bundle" for c in cables))
    attrs: dict[str, Any] = {}
    dropped: list[str] = []
    for key in CABLE_PART_KEYS:
        values = [c.get(key) for c in cables]
        if values and all(v is not None and v == values[0] for v in values):
            attrs[key] = copy_data(values[0])
        elif any(v is not None for v in values):
            dropped.append(key)
    for key in WIRE_PART_KEYS:
        per_wire: list[Any] = []
        for w, c in zip(found, cables, strict=True):
            value = c.get(key)
            if isinstance(value, list):
                value = value[w.wire - 1] if 0 < w.wire <= len(value) else None
            per_wire.append(value)
        if all(v is None or v == "" for v in per_wire):
            continue
        if all(v is not None and v != "" for v in per_wire):
            if as_bundle:
                attrs[key] = copy_data(per_wire)
                continue
            if all(v == per_wire[0] for v in per_wire):
                attrs[key] = copy_data(per_wire[0])
                continue
        dropped.append(key)
    return GroupedPart(attrs, tuple(dropped), as_bundle)


def ungrouped_part_data(doc: DocBase, cable: str) -> UngroupedPart:
    """The part data that each wire of `cable` keeps when Ungroup makes it a one-wire cable
    (HF3-10), the reverse of `grouped_part_data`. A list (one item per wire) gives each wire its
    own item, as a list of one in a bundle. In a bundle a single value is the part of each wire:
    each new cable keeps it, and `type` and `category: bundle` stay. In a cable that is not a
    bundle, a single value (`type`, `pn`, ...) names the whole cable, so no single wire gets it:
    it is `dropped`. Raises `DocError` for an unknown cable."""
    c = doc.cables.get(cable)
    if c is None:
        raise DocError(f"There is no cable {cable}.")
    found = sorted((w for w in doc.wires() if w.cable == cable), key=lambda w: w.wire)
    bundle = c.get("category") == "bundle"
    out: list[dict[str, Any]] = [{} for _ in found]
    dropped: list[str] = []
    for key in (*CABLE_PART_KEYS, *WIRE_PART_KEYS):
        value = c.get(key)
        if value is None or value == "":
            continue
        if isinstance(value, list):
            for attrs, w in zip(out, found, strict=True):
                item = value[w.wire - 1] if 0 < w.wire <= len(value) else None
                if item is not None and item != "":
                    attrs[key] = [copy_data(item)] if bundle else copy_data(item)
        elif bundle:
            for attrs in out:
                attrs[key] = copy_data(value)
        else:
            dropped.append(key)
    if bundle:
        for attrs in out:
            attrs["category"] = "bundle"
    return UngroupedPart(tuple(out), tuple(dropped), bundle)


def rename_reqs(doc: DocBase, ids: Mapping[str, str]) -> bool:
    """Give each requirement ID of `ids` (old -> new) its new name in the sidecar `reqs` of the
    harness, its connectors and its wires (Design > Requirements… renamed it, HF2-15). An ID
    that a list holds already is not written twice. True when a value changed."""

    def renamed(rec: Any) -> Any:
        reqs = getattr(rec, "reqs", None)
        if not reqs or not any(r in ids for r in reqs):
            return rec
        out = list(dict.fromkeys(ids.get(r, r) for r in reqs))
        return replace(rec, reqs=tuple(out))

    meta = doc.meta
    before = (meta.harness, dict(meta.connectors), {c: dict(w) for c, w in meta.wires.items()})
    meta.harness = renamed(meta.harness)
    meta.connectors = {c: renamed(r) for c, r in meta.connectors.items()}
    meta.wires = {c: {n: renamed(r) for n, r in w.items()} for c, w in meta.wires.items()}
    return before != (meta.harness, meta.connectors, meta.wires)


def loaded_harness(doc: DocBase, raw: dict[str, Any], read: Any) -> Any:
    """The WireViz `Harness` of the document `doc` that `HarnessDoc.load` made of the file data
    `raw`, for which WireViz read `read`: that one when the file is in the normal form (as the
    Workbench writes it) and has no picture, as WireViz read the same data with the same folder
    (LAG3-03: 0.1 s of a harness of 1,244 wires); else `doc.parse()`."""
    if doc.data == raw and not picture_paths(doc.data):
        return read
    return doc.parse()


class DocBase:
    #: the comment lines at the top of the .yml and of the sidecar; a save writes them again
    header_yml = ""

    header_meta = ""

    #: (section, text) of the texts that Graphviz cannot draw which the file held when it was
    #: read (`hds.drawn_texts.held_texts`): `save` writes them again, and refuses any other
    #: such text (a new document holds none)
    held_texts: frozenset[tuple[str, str]] = frozenset()

    def __init__(
        self,
        data: dict[str, Any] | None = None,
        meta: Meta | None = None,
        *,
        base: str | Path | None = None,
        pictures: Mapping[str, Path] | None = None,
    ) -> None:
        self.data: dict[str, Any] = data if data is not None else {}
        self.data.setdefault("connectors", {})
        self.data.setdefault("cables", {})
        self.data.setdefault("connections", [])
        self.meta = meta or Meta()
        #: the folder of the file: it holds the pictures of the relative `image.src` paths
        self.base: Path | None = Path(os.path.abspath(base)) if base is not None else None
        #: picture path of the `.yml` -> its file, for a picture that is not in `base` yet
        self.pictures: dict[str, Path] = dict(pictures or {})
        self.copied: list[Path] = []  # the pictures that the last `save` copied

    # ---- reading ----------------------------------------------------------------------------
    @classmethod
    def load(
        cls,
        yaml_path: str | Path,
        meta_path: str | Path | None = None,
        name: str | None = None,
        checked: bool = False,
    ) -> Self:
        """Read a `.yml` and its sidecar. Every key of the sidecar must name a connector, pin,
        cable or wire of the `.yml`. `name` is the file name in messages (default: the name of
        `yaml_path`). Raises DocError, HarnessError or MetaError with the line and column.
        `checked`: also `check` the document, with the harness WireViz read here (R232: WireViz
        read a harness of 1,244 wires once more for it, 0.2 s of the opening)."""
        path = Path(yaml_path)
        name = name or path.name
        text = read_utf8(path, DocError)
        try:
            raw = load_yaml(text) or {}
        except yaml.YAMLError as exc:
            tool = tool_format_error(path.with_name(name), text)
            raise (tool or DocError(yaml_error(name, exc, text))) from exc
        if not isinstance(raw, dict):
            raise DocError(f"{name}: the file holds no WireViz harness.")
        tool = tool_format_error(path.with_name(name), text, raw)
        if tool is not None:  # a harness of the tool format: the Workbench offers the import
            raise tool
        mp = Path(meta_path) if meta_path else meta_path_for(path)
        meta = load_meta(mp)
        try:
            data, read = normalise_parsed(raw, path.parent)
        except HarnessError as exc:
            raise HarnessError(locate_harness_error(name, text, str(exc))) from exc
        doc = cls(data, meta, base=path.parent)
        harness = loaded_harness(doc, raw, read)
        check_sidecar(harness, meta, data, mp, name)
        if checked:
            doc.check(harness)
        doc.header_yml = leading_comments(text)
        doc.held_texts = held_texts(text, doc.data)
        if mp.is_file():
            doc.header_meta = leading_comments(read_utf8(mp, DocError))
        return doc

    @classmethod
    def from_yaml(cls, text: str, base: str | Path | None = None) -> Self:
        """The document of a WireViz text; `base` is the folder of its pictures (`base`)."""
        try:
            raw = load_yaml(text) or {}
        except yaml.YAMLError as exc:
            raise DocError(yaml_error("the text", exc, text)) from exc
        if not isinstance(raw, dict):
            raise DocError("The text holds no WireViz harness.")
        folder = Path(base) if base is not None else None
        doc = cls(normalise(raw, folder), base=folder)
        doc.held_texts = held_texts(text, doc.data)
        return doc

    # ---- writing ----------------------------------------------------------------------------
    def to_yaml(self) -> str:
        out = {k: v for k, v in self.data.items() if v not in ({}, [])}
        return self.header_yml + dump_yaml(out)

    def to_meta(self) -> str | None:
        return None if self.meta.is_empty() else self.header_meta + dump_meta(self.meta)

    def save(
        self,
        yaml_path: str | Path,
        keep: Sequence[MisreadWord] = (),
        numbers: Collection[str] = (),
    ) -> tuple[Path, Path | None]:
        """Write the `.yml` and, when it holds a value, the `.meta.yaml` (an old sidecar with no
        values left is removed). WireViz checks it first: a file WireViz refuses is not written.
        The pictures that the `.yml` uses and that are not in the folder of `yaml_path` yet are
        copied there first (`copied`; see the module). The two files are one step
        (`hds.files.write_pair`): both temporary files are written first, then each file is
        replaced (the old file stays as `<file>.bak`); when the sidecar cannot be replaced, the
        `.yml` is put back, so the pair on disk always opens (AUD-37). A disk error is a
        `DocError` in plain words. Then the folder of `yaml_path` is the `base` of the
        document. `keep` are the words of the files read before that YAML reads as something
        else (`hds.yaml_words`): where a value is still the one read, it is written as the file
        wrote it, in quotes (`written_again`; `numbers` are the own fields of the harness of the
        kind number, which the sidecar words leave out). A text that Graphviz cannot draw
        (`Smith & Sons`, VAL2-01) and that the file did not hold when it was read stops the save
        with a `DocError`: neither upstream WireViz nor HDS could draw the harness any more. The
        Workbench refuses such an edit before; this is the check for every other writer."""
        self.check()
        yml = self.to_yaml()
        problems = unheld_problems(self.data, self.held_texts, yml)
        if problems:
            raise DocError(f"{problems[0].message()}. Nothing was written.")
        path = Path(yaml_path)
        folder = path.parent
        plan, found = self._picture_plan(folder)
        mp = meta_path_for(path)
        meta = self.to_meta()
        if keep:
            yml = written_again(yml, [w for w in keep if w.file == path.name])
            if meta is not None:
                own = [w for w in keep if w.file == mp.name]
                meta = written_again(meta, own, sidecar=True, numbers=numbers)
        self.copied = []
        try:
            for source, target in plan:
                copy_picture(source, target)
                self.copied.append(target)
        except OSError as exc:
            raise DocError(f"The picture cannot be copied: {disk_message(exc, target)}") from exc
        try:  # a file whose data did not change keeps its layout and is not written (CHK-B10)
            write_pair(
                path,
                same_data_text(path, yml),
                mp,
                None if meta is None else same_data_text(mp, meta, exact=False),
            )
        except PairError as exc:
            raise DocError(_pair_message(exc, path)) from exc
        self.base = Path(os.path.abspath(folder))
        for src in found:  # in the folder now
            self.pictures.pop(src, None)
        return path, (None if meta is None else mp)

    def save_sidecar(self, yaml_path: str | Path) -> Path | None:
        """Write only the `.meta.yaml` of the harness `yaml_path`; the `.yml` stays on the disk
        byte for byte as it is (`harness-design-studio changes --add`, roadmap R122: a row of
        the change register is no change of the WireViz file, so its Git history stays clean).
        The document must be the one read from `yaml_path` (`load`): it is checked as `save`
        checks it, then the sidecar is replaced through a temporary file (the old one stays as
        `<file>.bak`); a sidecar with no values left is removed (kept as `.bak`). Returns the
        sidecar written, or None when there is none. A disk error is a `DocError` in plain
        words; the sidecar on disk is then as it was."""
        self.check()
        mp = meta_path_for(Path(yaml_path))
        meta = self.to_meta()
        try:
            if meta is not None:
                atomic_write(mp, same_data_text(mp, meta, exact=False))
            elif mp.exists():
                remove_with_backup(mp)
        except OSError as exc:
            raise DocError(f"{disk_message(exc, mp)} Nothing was saved.") from exc
        return None if meta is None else mp

    def _picture_plan(self, folder: Path) -> tuple[list[tuple[Path, Path]], list[str]]:
        """The pictures to copy into `folder` (source, target), and the picture paths that
        `folder` holds after the copy. `DocError` when a picture cannot go there."""
        plan: list[tuple[Path, Path]] = []
        found: list[str] = []
        for src in sorted(picture_paths(self.data)):
            source = self.picture_file(src)
            if source is None:  # `check` passed: WireViz finds it in the folder
                continue
            target = folder / src
            found.append(src)
            if same_picture(source, target):
                continue
            if not target.absolute().resolve().is_relative_to(folder.absolute().resolve()):
                raise DocError(
                    f"The picture {src} is out of the folder {folder}, and a save does not "
                    "write there. Give the picture a path in the folder of the harness."
                )
            if target.exists():
                raise DocError(
                    f"{target} is a different picture. Move it, or write the harness to "
                    "another folder."
                )
            plan.append((source, target))
        return plan, found

    def check(self, harness: Any = None) -> None:
        """Raise `hds.adapter.HarnessError` when WireViz refuses the document, and
        `hds.meta.MetaError` when a sidecar key names no object of the document. First the
        sidecar records of accessories that are gone (with their connector or cable, or by an
        edit of the list outside the accessories table) are dropped: they belong to nothing.
        `harness`: what `parse` gives for the document as it is now, when the caller has it."""
        self._tidy_accessories()
        check_sidecar(self.parse() if harness is None else harness, self.meta, self.data)

    def _tidy_accessories(self) -> None:
        counts = {}
        for table in (self.connectors, self.cables):
            for name, attrs in table.items():
                items = attrs.get("additional_components") if isinstance(attrs, dict) else None
                counts[name] = sum(isinstance(a, dict) for a in items or ()) if isinstance(
                    items, list) else 0  # fmt: skip
        for owner in list(self.meta.accessories):
            rows = {k: r for k, r in self.meta.accessories[owner].items()
                    if int(k) <= counts.get(owner, 0)}  # fmt: skip
            if rows:
                self.meta.accessories[owner] = rows
            else:
                del self.meta.accessories[owner]

    # ---- pictures ---------------------------------------------------------------------------
    def picture_file(self, src: str) -> Path | None:
        """The file of the relative picture path `src`: its file in `pictures`, else the file in
        the folder `base`; None when there is none."""
        if src in self.pictures:
            return self.pictures[src]
        if self.base is not None and (self.base / src).is_file():
            return self.base / src
        return None

    def wireviz_data(
        self, data: dict[str, Any] | None = None, more: Mapping[str, Path] | None = None
    ) -> dict[str, Any]:
        """`data` (default: the document) for WireViz in memory: each relative picture path
        that the document finds (`more`, then `picture_file`) is the path of its file. Only the
        parts with a picture are copied: read the result, do not change it."""
        data = self.data if data is None else data
        files: dict[str, Path] = {}
        for src in picture_paths(data):
            file = (more or {}).get(src) or self.picture_file(src)
            if file is not None:
                files[src] = file
        return with_picture_files(data, files)

    def parse(
        self, data: dict[str, Any] | None = None, more: Mapping[str, Path] | None = None
    ) -> Any:
        """The WireViz `Harness` of `data` (default: the document), read with the pictures of
        the document (`wireviz_data`). Raises `HarnessError`."""
        return parse_harness(self.wireviz_data(data, more), self.base)

    def new_pictures(self, data: Mapping[str, Any], base: str | Path | None) -> dict[str, Path]:
        """The pictures of the parts `data` (WireViz connectors and cables, for example a
        library entry) whose relative paths `base` (their folder) holds and the document does
        not have yet: path -> file. A picture of the same path that differs from the one of the
        document is a `DocError`. The document does not change."""
        if base is None:
            return {}
        out: dict[str, Path] = {}
        for src in sorted(picture_paths(data)):
            source = Path(os.path.abspath(base)) / src
            if not source.is_file():
                continue  # WireViz reports it, or the document has it
            have = self.picture_file(src)
            if have is None:
                out[src] = source
            elif not same_picture(source, have):
                raise DocError(
                    f"The harness has another picture {src}. Give one of the two pictures "
                    "another name."
                )
        return out

    # ---- look-up ----------------------------------------------------------------------------
    @property
    def connectors(self) -> dict[str, dict[str, Any]]:
        return self.data["connectors"]  # type: ignore[no-any-return]

    @property
    def cables(self) -> dict[str, dict[str, Any]]:
        return self.data["cables"]  # type: ignore[no-any-return]

    def pins(self, cid: str) -> list[str]:
        c = self._connector(cid)
        if c.get("style") == "simple":
            return ["1"]
        if "pins" in c:
            return [pin_key(p) for p in c["pins"]]
        return [str(n) for n in range(1, int(c.get("pincount", 0)) + 1)]

    def signals(self, cid: str) -> dict[str, str]:
        c = self._connector(cid)
        return {
            p: str(lab)
            for p, lab in zip(self.pins(cid), c.get("pinlabels", []), strict=False)
            if lab
        }

    def wires(self) -> list[Wire]:
        out = []
        for i, entry in enumerate(self.data["connections"]):
            w = _one_wire(entry, self.cables)
            if w is not None:
                out.append(Wire(i, *w))
        return out

    def joined_wires(self) -> list[Wire]:
        """The wires as `wires`, but a wire written in two connection sets (`J1 -> W1`, then
        `W1 -> J2`: one end in each) is one `Wire` with both ends, at the place of its first set
        (AUD-01, as `hds.adapter` reads it). The file keeps its sets (D1). A wire with more than
        two ends stays in its parts here; the adapter refuses it."""
        wires = self.wires()
        groups: dict[tuple[str, int], list[Wire]] = {}
        for w in wires:
            groups.setdefault((w.cable, w.wire), []).append(w)
        out: list[Wire] = []
        for w in wires:
            group = groups[(w.cable, w.wire)]
            if len(group) == 1:
                out.append(w)
                continue
            if w is not group[0]:
                continue
            parts = [
                (_end_of(x.from_connector, x.from_pin), _end_of(x.to_connector, x.to_pin))
                for x in group
            ]
            try:
                joined = join_ends(w.id, parts)
            except HarnessError:
                out += group
                continue
            for a, b, members in joined:
                first = group[members[0]]
                out.append(
                    replace(
                        first,
                        from_connector=None if a is None else a[0],
                        from_pin=None if a is None else a[1],
                        to_connector=None if b is None else b[0],
                        to_pin=None if b is None else b[1],
                    )
                )
        return out

    def wire_colours(self, cable: str) -> list[str]:
        """The colour of each wire of a cable as WireViz draws it (from `colors`, a shorter
        `colors` list that WireViz repeats, or a `color_code`); "" for a wire without one."""
        c = self.cables[cable]
        colours = [str(x or "") for x in c.get("colors", [])]
        count = int(c.get("wirecount") or len(colours))
        if "color_code" not in c and (not colours or len(colours) >= count):
            return colours + [""] * (count - len(colours))
        try:
            harness = self.parse({"cables": {cable: copy.deepcopy(c)}, "connections": [[cable]]})
        except HarnessError:  # the document is checked on each edit: only a broken input
            return colours + [""] * (count - len(colours))
        return [str(x or "") for x in harness.cables[cable].colors]

    def wire(self, cable: str, wire: int) -> Wire:
        cables = self.cables
        for i, entry in enumerate(self.data["connections"]):
            # only a set that names the cable can hold the wire: test that first (fast)
            if not isinstance(entry, list) or not any(
                isinstance(x, dict) and cable in x for x in entry
            ):
                continue
            w = _one_wire(entry, cables)
            if w is not None and (w[0], w[1]) == (cable, wire):
                return Wire(i, *w)
        raise DocError(f"There is no wire {cable}:{wire}.")

    def wire_fields(self, cable: str, wire: int) -> dict[str, Any]:
        """The values of one wire: signal, colour, gauge, length and the sidecar fields."""
        c = self.cables[cable]
        n = wire - 1
        colours = self.wire_colours(cable)
        labels = c.get("wirelabels", [])
        out: dict[str, Any] = {
            "signal": labels[n] if n < len(labels) and labels[n] else None,
            "colour": colours[n] if n < len(colours) and colours[n] else None,
            "gauge": c.get("gauge"),
            "length": c.get("length"),
        }
        out.update(self.meta.wire(cable, wire).to_dict())
        return out

    # ---- connectors -------------------------------------------------------------------------
    def _connector(self, cid: str) -> dict[str, Any]:
        try:
            return self.connectors[cid]
        except KeyError:
            raise DocError(f"There is no connector {cid}.") from None

    def next_id(self, prefix: str) -> str:
        """The first free name `<prefix><n>`: free also in other case (no `sj1` beside `SJ1`,
        HF8-10)."""
        taken = {str(k).casefold() for k in (*self.connectors, *self.cables)}
        n = 1
        while f"{prefix}{n}".casefold() in taken:
            n += 1
        return f"{prefix}{n}"

    def _new_id(self, cid: str) -> None:
        check_new_name(cid, self.connectors, self.cables)

    # ---- wires ------------------------------------------------------------------------------
    def _end(self, end: tuple[str, str] | None, what: str) -> tuple[str, str] | None:
        if end is None:
            return None
        cid, pin = end[0], pin_key(end[1])
        if cid not in self.connectors:
            raise DocError(f"{what}: there is no connector {cid}.")
        if pin not in self.pins(cid):
            raise DocError(f"{what}: {cid} has no pin {pin}.")
        return cid, pin

    @staticmethod
    def _slot(c: dict[str, Any], key: str, n: int, value: str) -> None:
        values = list(c.get(key, []))
        values += [""] * (n + 1 - len(values))
        values[n] = value
        while values and not values[-1]:
            values.pop()
        if values:
            c[key] = values
        else:
            c.pop(key, None)

    def wires_at(self, cid: str, pin: str) -> list[Wire]:
        return [
            w
            for w in self.wires()
            if (w.from_connector, w.from_pin) == (cid, pin)
            or (w.to_connector, w.to_pin) == (cid, pin)
        ]

    def pin_users(self, cid: str, pin: str) -> list[PinUse]:
        """Everything of the harness on pin `pin` of `cid`, as WireViz reads the document (CHKK-01:
        `wires_at` reads only the one-wire sets): each wire (`wire`, `W1:2`), each shield
        (`shield`, `W1`: a WireViz connection of its `s`, or the sidecar `shield_pin_a` or
        `shield_pin_b` at an end of the cable that is on `cid`), each pin mate (`mate`, the other
        end `X2:3`) and each loop of the connector (`loop`, the other pin `X1:5`): the wires and
        shields in the order of the cables, then the mates and the loops, each once. Raises
        `HarnessError` when WireViz cannot read the document."""
        harness = self.parse()
        label = self.signals(cid).get(pin)
        out: list[PinUse] = []

        def add(kind: str, name: str) -> None:
            if PinUse(kind, name) not in out:
                out.append(PinUse(kind, name))

        def here(name: object, at: object) -> bool:
            return str(name) == cid and at is not None and pin_key(at) == pin

        for cable in harness.cables.values():
            for c in cable.connections:
                if here(c.from_name, c.from_pin) or here(c.to_name, c.to_pin):
                    if c.via_port == "s":
                        add("shield", cable.name)
                    else:
                        add("wire", f"{cable.name}:{c.via_port}")
        for cable, _end in self._sidecar_shield_ends(cid, pin):
            add("shield", cable)
        for m in harness.mates:
            if not hasattr(m, "from_pin"):  # a mate of whole connectors (MateComponent)
                continue
            for name, at, other, its in (
                (m.from_name, m.from_pin, m.to_name, m.to_pin),
                (m.to_name, m.to_pin, m.from_name, m.from_pin),
            ):
                if str(name) == cid and str(at) in (pin, label):
                    add("mate", f"{other}:{pin_key(its)}")
        connector = harness.connectors.get(cid)
        for loop in getattr(connector, "loops", None) or []:
            ends = [pin_key(p) for p in loop]
            if pin in ends and len(ends) == 2:
                add("loop", f"{cid}:{ends[1] if ends[0] == pin else ends[0]}")
        return out

    def _sidecar_shield_ends(self, cid: str, pin: str) -> list[tuple[str, str]]:
        """(cable, end) of each shield end that the sidecar lands on pin `pin` of `cid`: its
        `shield_pin_a` (`shield_pin_b`) is `pin`, and a wire of the cable has its From (To) on
        `cid`."""
        out = []
        for cable, records in self.meta.wires.items():
            for end, side in (("a", "from_connector"), ("b", "to_connector")):
                if not any(getattr(r, f"shield_pin_{end}", None) == pin for r in records.values()):
                    continue
                if any(w.cable == cable and getattr(w, side) == cid for w in self.joined_wires()):
                    out.append((cable, end))
        return out

    # ---- joints, groups of wires, the clipboard (wave 10) -----------------------------------
    def _all_or_nothing(self, what: str, edit: Callable[[], T]) -> T:
        """Run `edit`, then let WireViz check the document. On an error the document does not
        change: a `DocError` comes through as it is, any other error becomes a `DocError` that
        starts with `what`."""
        before = copy_data(self.data), copy.deepcopy(self.meta)
        try:
            out = edit()
            self.check()
        except (ValueError, KeyError) as exc:  # DocError, HarnessError, MetaError
            self.data, self.meta = before
            if isinstance(exc, DocError):
                raise
            raise DocError(f"{what}: {exc}") from exc
        return out

    def is_joint(self, cid: str) -> bool:
        """True for a joint: the sidecar marks the connector `joint: true`."""
        return self.meta.connector(cid).joint is True

    def _named(self, cable: str) -> bool:
        """True when a connection set names `cable` (a wire or its shield)."""
        return any(
            isinstance(entry, list) and any(isinstance(x, dict) and cable in x for x in entry)
            for entry in self.data["connections"]
        )


def same_data_text(path: Path, text: str, *, exact: bool = True) -> str:
    """`text`, or the text of the file `path` when that holds the same data and only its layout
    differs (a sidecar written by hand in flow style, `reqs: [REQ-1]`): then a save does not
    write the file, makes no `.bak` of it and does not show it as changed on disk to another
    Workbench (CHK-B10, "a file that did not change is not written"). The comment lines at the
    top count as data: a changed header is written. Only a plain file is read: on Windows a
    name such as `CON.yml` is a device, and reading it would wait on the console. `exact`: see
    `same_data`; False for a sidecar, whose writer sorts the keys and writes `1.0` as `1`."""
    if not path.is_file():
        return text
    try:
        old = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return text
    if old == text or leading_comments(old) != leading_comments(text):
        return text
    try:  # read as `yaml.safe_load` reads, with the C parser where it reads the same (LAG3-02)
        same = same_data(_read_text(old), _read_text(text), exact=exact)
    except yaml.YAMLError:
        return text
    return old if same else text


# The last texts that `same_data_text` read, with what they hold: the file before a save is the
# text that the save before wrote and read already (SPD-10: a save of a harness of 1,244 wires
# read it again, 35-50 ms). The data is only compared, never changed.
_READ: dict[str, Any] = {}
_READ_KEEP = 4
_READ_LOCK = threading.Lock()


def _read_text(text: str) -> Any:
    """`safe_load(text)`, kept for the last `_READ_KEEP` texts. Raises `yaml.YAMLError`."""
    with _READ_LOCK:
        if text in _READ:
            return _READ[text]
    data = safe_load(text)
    with _READ_LOCK:
        while len(_READ) >= _READ_KEEP:
            del _READ[next(iter(_READ))]
        _READ[text] = data
    return data


def same_data(a: object, b: object, *, exact: bool = True) -> bool:
    """True when `a` and `b` are the same data as a file holds it. `true` is never `1`, though
    Python finds them equal. `exact` (a harness, which WireViz reads as it is): also `1` and
    `1.0` differ, and the keys of each mapping are in the same order (the connectors are drawn
    in the order of the file). A save that changed only these wrote nothing, and the edit was
    lost (WA-03). Not `exact` (a sidecar, whose writer sorts the keys and writes `1.0` as `1`):
    the keys in any order, and numbers by their value."""
    if not exact and _kind(a) == _kind(b) == "number":
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        assert isinstance(b, dict)
        if len(a) != len(b):
            return False
        if not exact:
            keyed = {_loose_key(k): v for k, v in b.items()}
            return len(keyed) == len(b) and all(
                _loose_key(k) in keyed and same_data(v, keyed[_loose_key(k)], exact=False)
                for k, v in a.items()
            )
        return all(
            ka == kb and type(ka) is type(kb) and same_data(va, vb)
            for (ka, va), (kb, vb) in zip(a.items(), b.items(), strict=True)
        )
    if isinstance(a, list):
        assert isinstance(b, list)
        return len(a) == len(b) and all(
            same_data(x, y, exact=exact) for x, y in zip(a, b, strict=True)
        )
    return a == b


def _kind(value: object) -> str:
    """`bool` apart from the numbers, though Python counts `True` as `1`."""
    if isinstance(value, bool):
        return "bool"
    return "number" if isinstance(value, int | float) else type(value).__name__


def _loose_key(key: object) -> tuple[str, object]:
    """A key of a mapping for `same_data` when not exact: `true` is not the key `1`, `1.0` is."""
    return (_kind(key), key)
