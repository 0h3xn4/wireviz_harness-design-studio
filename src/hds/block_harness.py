# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A new harness from interfaces of the block diagram ("connect the dots", roadmap R26).

The AIT engineer selects one or more planned interfaces (data and power to the payload) and
asks for a new harness. The new harness holds **only its end connectors**, one set per block:

- the block has a library device (`Block.library`, else a device of the block's name): the
  connectors of the device whose sidecar `interface` is the name of a selected interface of the
  block (names compare as in `hds.block_verify.same_name`), added as `hds.library.add_device`
  adds them (the WireViz part, the sidecar data of the library, `mates_connector`), but named
  after the block, `<BLOCK>_<CONNECTOR>` (`connector_base`), with `mates_device` = the block: a
  renamed unit, a copy made by Add copies… or a name with an umlaut mates its block, not the
  device of another name (E2E-S-02; before, `<DEVICE>_<CONNECTOR>` and `mates_device` = the
  device). The person can choose other connectors of the device
  (`EndChoice.connectors`);
- else (no device, or no connector chosen): one connector named after the block, to fill in,
  with the sidecar `mates_device` (and `interface` when one interface ends at the block). It has
  one pin for each line of the types of the links that end there (`end_pins`: an RS422 type
  with the lines TX+, TX-, RX+, RX- gives the pins 1 to 4), or the pins typed in the window
  (`EndChoice.pins`); a type without lines gives the one pin `1`, as WireViz needs one
  (V645-B-01). Its pins get the names of those lines as signals (WireViz `pinlabels`,
  `name_pins`): a pin named as a line gets that line, the other lines go in order to the other
  pins, so pins typed `1-8` for five lines name pins 1 to 5, and pins 6 to 8 stay unnamed. The
  connectors of a library device keep the names of the library.

The ends stand apart (V645-B-03): the connectors of a block at which the chosen links only
start get the sidecar `plan_side: near`, of a block at which they only end `plan_side: far`, so
that the Harness tab shows the from-block left and the to-block right before the first wire, as
the plan and the connection overview do. A block at which one link starts and another ends
gets no side: its wires decide.

The sidecar gets `harness.kind` (the model the harness is for) and `harness.implements` (the
interface ids). No wire, no cable, no pin assignment: the AIT engineer builds the harness the
usual way, and the rule `interface-tie` checks the tie. This is the only place where the block
diagram writes into a harness, on a person's request, and it writes only end connectors and
sidecar fields (CLAUDE.md rule 1)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from hds.adapter import HarnessView
from hds.block_verify import Verification, same_name
from hds.blocks import Diagram, Interface, no_common_model_text
from hds.file_names import device_name_message, windows_device
from hds.harness_sides import FAR, NEAR
from hds.library import Device, Library, LibraryError, add_device, find_device
from hds.meta import ConnectorMeta, HarnessMeta, MetaError, interface_text, load_meta, meta_path_for
from hds.pins import PinSpecError
from hds.yaml_writer import DocError, HarnessDoc

PLACEHOLDER_PINS = "1"  # the one pin of a connector to fill in whose links name no lines


class NewHarnessError(ValueError):
    """The new harness cannot be made. The message says why."""


@dataclass(frozen=True)
class EndChoice:
    """The end connectors of one block: the connectors of its library device `device` to add
    (none: one connector to fill in)."""

    block: str
    device: str | None = None
    connectors: tuple[str, ...] = ()
    options: tuple[tuple[str, str | None], ...] = ()  # (connector, its interface) of the device
    # connectors that share the interface name with another one (redundant, daisy chain): not
    # ticked, the person chooses (HF2-23)
    choose: tuple[str, ...] = ()
    # the interfaces whose end at this block is a connector to fill in, one connector each,
    # beside the box connectors of the device here (Propose harnesses…, R222)
    fill_in: tuple[str, ...] = ()
    # the pins of the connector to fill in, typed as in Add connector (`1-4`, `A, B, GND`);
    # empty: one pin for each line of the links that end at the block (`end_pins`, V645-B-01)
    pins: str = ""


def interfaces_of(diagram: Diagram, ids: Sequence[str]) -> list[Interface]:
    """The interfaces `ids` of the diagram, in the order given. Raises `NewHarnessError` for an
    id that the diagram does not have, or for no ids."""
    if not ids:
        raise NewHarnessError("Select one or more interfaces of the block diagram.")
    out = []
    for iid in dict.fromkeys(ids):
        i = diagram.interface(iid)
        if i is None:
            raise NewHarnessError(f"The block diagram has no interface {iid}.")
        if i.from_block == i.to_block:
            raise NewHarnessError(f"{iid} joins {i.from_block} with itself.")
        out.append(i)
    return out


def blocks_of(interfaces: Sequence[Interface]) -> list[str]:
    """The blocks at the ends of the interfaces, each once, in order."""
    return list(dict.fromkeys(b for i in interfaces for b in i.ends))


def device_of(diagram: Diagram, block: str, library: Library | None) -> Device | None:
    """The library device of a block: its `library` device, else a device of its name."""
    if library is None:
        return None
    b = diagram.block(block)
    for name in dict.fromkeys(n for n in (b.library if b else None, block) if n):
        try:
            return find_device(library, name)
        except LibraryError:
            continue
    return None


def default_ends(
    diagram: Diagram, ids: Sequence[str], library: Library | None = None
) -> list[EndChoice]:
    """The ends of a new harness for the interfaces `ids`: per block, its library device and
    the connector of it whose interface name is that of a selected interface of the block.
    When more than one connector has that name (a redundant pair, a daisy chain), none of them
    is picked: they go into `choose` and the person picks one (HF2-23)."""
    chosen = interfaces_of(diagram, ids)
    out = []
    for block in blocks_of(chosen):
        device = device_of(diagram, block, library)
        if device is None:
            out.append(EndChoice(block))
            continue
        names = [i.name for i in chosen if block in i.ends and i.name]
        options = tuple(
            (e.connector, interface_text(e.connector_meta.interface)) for e in device.entries
        )
        picked: list[str] = []
        choose: list[str] = []
        for n in names:
            having = [
                e.connector for e in device.entries if same_name(e.connector_meta.interface, n)
            ]
            (picked if len(having) == 1 else choose).extend(having)
        picked = [c for c in dict.fromkeys(picked) if c not in choose]
        out.append(
            EndChoice(block, device.name, tuple(picked), options, tuple(dict.fromkeys(choose)))
        )
    return out


def end_lines(diagram: Diagram, interfaces: Sequence[Interface], block: str) -> list[str]:
    """The lines of the interface types of the links `interfaces` that end at `block` (R71
    `lines`), link after link: the signals of a connector to fill in there."""
    return [x for i in interfaces if block in i.ends for x in diagram.types.interface_lines(i.type)]


def end_pins(diagram: Diagram, interfaces: Sequence[Interface], block: str) -> int:
    """The pin count of a connector to fill in at `block` for `interfaces`: the lines of the
    interface types of those that end at the block, added up (R71 `lines`), at least 1
    (V645-B-01)."""
    return max(len(end_lines(diagram, interfaces, block)), 1)


def name_pins(doc: HarnessDoc, cid: str, lines: Sequence[str]) -> None:
    """Give the pins of `cid` that have no signal yet the names of `lines` that no pin has yet:
    a pin named as a line gets that line, the other lines go in order to the other pins; a pin
    left over stays unnamed, a line left over names no pin."""
    signals = doc.signals(cid)
    pins = [p for p in doc.pins(cid) if not signals.get(p)]
    left = list(lines)
    for given in signals.values():  # a signal typed with the pins (`TX+` as a pin name) keeps it
        if given in left:
            left.remove(given)
    named: dict[str, str] = {}
    for p in pins:
        if p in left:  # pins typed as the lines (`TX+, TX-`) keep their own line
            named[p] = p
            left.remove(p)
    rest = [p for p in pins if p not in named and p not in lines]
    named |= dict(zip(rest, left, strict=False))
    for p in pins:
        if p in named:
            doc.set_signal(cid, p, named[p])


def pins_text(count: int) -> str:
    """The pins `1` to `count` as Add connector takes them: `1`, `1-4`."""
    return PLACEHOLDER_PINS if count <= 1 else f"1-{count}"


def end_side(interfaces: Sequence[Interface], block: str) -> str | None:
    """The end of the harness at `block` (V645-B-03): `near` when the links `interfaces` that
    reach the block all start there, `far` when they all end there, else None."""
    starts = {i.from_block == block for i in interfaces if block in i.ends}
    if starts == {True}:
        return NEAR
    if starts == {False}:
        return FAR
    return None


def connector_base(block: str, fallback: str = "X") -> str:
    """The first part of the name of a connector that mates the block `block`: its name with
    `_` for each run of characters that a connector name cannot hold (letters, digits, _ + and
    -, accents dropped; `PCDU #2` -> `PCDU_2`, `Bordrechner Ä` -> `Bordrechner_A`); `fallback`
    when none is left.
    The diagram takes any block name, a connector name only these (E2E-S-06)."""
    plain = "".join(
        c for c in unicodedata.normalize("NFKD", block.strip()) if not unicodedata.combining(c)
    )  # Ä -> A
    return re.sub(r"[^A-Za-z0-9_+-]+", "_", plain).strip("_") or fallback


def _free(doc: HarnessDoc, name: str) -> str:
    base = connector_base(name)
    n, out = 1, base
    while out in doc.connectors or out in doc.cables:
        n += 1
        out = f"{base}_{n}"
    return out


def _add_placeholder(doc: HarnessDoc, block: str, pins: str) -> str:
    """Add a connector to fill in for the block `block` with the pins `pins` (as typed in Add
    connector); its name. A name that cannot be made names the block (E2E-S-06)."""
    cid = _free(doc, block)
    try:
        doc.add_connector(cid, pins or PLACEHOLDER_PINS)
    except (DocError, PinSpecError) as exc:  # pins typed in New harness… (V645-B-01)
        raise NewHarnessError(f"the block {block}: {exc}") from exc
    return cid


def new_harness(
    diagram: Diagram,
    ids: Sequence[str],
    kind: str | None,
    ends: Sequence[EndChoice] | None = None,
    library: Library | None = None,
) -> HarnessDoc:
    """A new harness document for the interfaces `ids` of `diagram`: only its end connectors
    (`ends`, default `default_ends`), the sidecar `harness.kind` `kind` and
    `harness.implements` (see the module). Raises `NewHarnessError`."""
    chosen = interfaces_of(diagram, ids)
    if ends is None:
        ends = default_ends(diagram, ids, library)
    doc = HarnessDoc()
    try:
        doc.meta.harness = HarnessMeta.read(
            "harness", {"kind": kind, "implements": [i.id for i in chosen]}
        )
    except ValueError as exc:
        raise NewHarnessError(str(exc)) from exc
    for end in ends:
        before = set(doc.connectors)
        _add_end(doc, diagram, chosen, end, library)
        side = end_side(chosen, end.block)
        if side is not None:  # the from-block left, the to-block right (V645-B-03)
            for cid in doc.connectors:
                if cid not in before:
                    doc.meta.connectors[cid] = replace(doc.meta.connector(cid), plan_side=side)
    return doc


def _add_end(
    doc: HarnessDoc,
    diagram: Diagram,
    chosen: Sequence[Interface],
    end: EndChoice,
    library: Library | None,
) -> None:
    """Add the connectors of the end `end` (see `new_harness`)."""
    device = None
    if end.device is not None and end.connectors and library is not None:
        try:
            device = find_device(library, end.device)
        except LibraryError as exc:
            raise NewHarnessError(str(exc)) from exc
    if device is not None:
        try:  # the connectors mate the block, also one not named as its device (E2E-S-02)
            add_device(
                doc,
                device,
                list(end.connectors),
                mates=end.block,
                prefix=None if end.block == device.name else connector_base(end.block),
            )
        except (LibraryError, DocError) as exc:
            raise NewHarnessError(f"{end.block}: {exc}") from exc
        if not end.fill_in:
            return
    mine = [i for i in chosen if end.block in i.ends]
    if end.fill_in:  # one connector to fill in for each of these links (Propose harnesses…)
        for i in mine:
            if i.id in end.fill_in:
                cid = _add_placeholder(doc, end.block, pins_text(end_pins(diagram, [i], end.block)))
                name_pins(doc, cid, end_lines(diagram, [i], end.block))
                doc.meta.connectors[cid] = ConnectorMeta(
                    mates_device=end.block, interface=i.name or None
                )
        return
    names = list(dict.fromkeys(i.name for i in mine if i.name))
    pins = end.pins.strip() or pins_text(end_pins(diagram, chosen, end.block))
    cid = _add_placeholder(doc, end.block, pins)
    name_pins(doc, cid, end_lines(diagram, chosen, end.block))
    meta = ConnectorMeta(mates_device=end.block)
    if len(names) == 1:
        meta = replace(meta, interface=names[0])
    doc.meta.connectors[cid] = meta


# ---- several links at once (roadmap R70) -------------------------------------------------------
NAME_FALLBACK = "harness"  # the base of a proposed name when no harness of the folder has a number
# the name that Save offers the first harness of a folder with no harness yet: the first of a
# numbered series, as the manual promises (V645-B-04)
FIRST_HARNESS_NAME = "W001"
_NUMBERED = re.compile(r"(.*?)(\d+)")


@dataclass(frozen=True)
class BatchRow:
    """One link of New harnesses…: the interface `interface`, the file name `name` (without
    `.yml`) and the kind `kind` of its new harness, the harnesses that build it already for that
    kind (`built`) and whether it is ticked (`tick`: made). `note` says why a row is not ticked
    (built, not needed for the model)."""

    interface: str
    label: str
    name: str
    kind: str | None
    built: tuple[str, ...] = ()
    tick: bool = True
    note: str = ""
    # a harness for several links (Propose harnesses…, R222): all its interfaces, the first one
    # being `interface`, and its ends as chosen there (None: `default_ends`)
    interfaces: tuple[str, ...] = ()
    ends: tuple[EndChoice, ...] | None = None

    @property
    def ids(self) -> list[str]:
        """The interfaces of the new harness."""
        return list(self.interfaces) or [self.interface]


def link_label(i: Interface) -> str:
    """A link in one line: `IF-4 PCDU - RW1 (28 V power wheel)`."""
    name = f" ({i.name})" if i.name else ""
    return f"{i.id} {i.from_block} - {i.to_block}{name}"


def kinds_of_harnesses(views: Sequence[tuple[str, HarnessView]]) -> dict[str, str | None]:
    """The harnesses of a folder (`hds.connection_list.load_views`) by name (file name without
    `.yml`), with their kind."""
    return {name.removesuffix(".yml"): view.meta.harness.kind for name, view in views}


def taken_names(folder: Path) -> set[str]:
    """The names that a new harness of the folder cannot have: those of a `.yml` or of a
    sidecar `.meta.yaml` there (case ignored: Windows does not tell them apart)."""
    if not folder.is_dir():
        return set()
    out = set()
    for p in folder.iterdir():
        n = p.name.lower()
        for suffix in (".meta.yaml", ".yml", ".yaml"):
            if n.endswith(suffix):
                out.add(n.removesuffix(suffix))
                break
    return out


def name_series(names: Sequence[str]) -> tuple[str, int, int] | None:
    """The numbered series of the names (W101, W102 …): its most common prefix, the highest
    number and the width of the numbers (None: no name ends in a number)."""
    found: dict[str, list[tuple[int, int]]] = {}
    for n in names:
        m = _NUMBERED.fullmatch(n)
        if m:
            found.setdefault(m.group(1), []).append((int(m.group(2)), len(m.group(2))))
    if not found:
        return None
    prefix = max(found, key=lambda p: (len(found[p]), max(x for x, _ in found[p])))
    top = max(found[prefix])
    return prefix, top[0], top[1]


def next_names(names: Sequence[str], taken: set[str], n: int) -> list[str]:
    """`n` free names after the numbered series of `names` (W208, W209 … after W101 to W207;
    `harness-1`, `harness-2` … when no name has a number). A name in `taken` (lower case) is
    skipped, so no file is overwritten, and so is a name that Windows keeps for a device (COM1
    after COM0)."""
    series = name_series(names)
    prefix, number, width = series if series is not None else (f"{NAME_FALLBACK}-", 0, 1)
    out: list[str] = []
    while len(out) < n:
        number += 1
        name = f"{prefix}{number:0{width}d}"
        if name.lower() not in taken and windows_device(name) is None:
            out.append(name)
    return out


def next_harness_name(names: Mapping[str, str | None], kind: str | None, taken: set[str]) -> str:
    """The name of a new harness of the kind `kind`: the next free name of the numbered series
    of the harnesses of that kind (`names`: name without `.yml` -> kind), of all of them when
    none has the kind (W108 after the Flatsat harnesses W101 to W107, also when Bench harnesses
    W201 to W207 are there). The one rule of New harnesses…, `blocks new-harness` and the name
    that Save offers a new harness (DOCS-66)."""
    same = [h for h, k in names.items() if k == kind] if kind is not None else []
    return next_names(same or list(names), taken, 1)[0]


def folder_kinds(folder: Path) -> dict[str, str | None]:
    """The harnesses of `folder` by name (file name without `.yml`) with the kind that their
    sidecar gives (None: no kind, no sidecar, or a sidecar that cannot be read); only the
    sidecars are read, no harness is parsed."""
    out: dict[str, str | None] = {}
    try:
        files = sorted(p for p in folder.glob("*.yml") if p.is_file())
    except OSError:
        return out
    for p in files:
        try:
            out[p.stem] = load_meta(meta_path_for(p)).harness.kind
        except (MetaError, OSError):
            out[p.stem] = None
    return out


def _built_for(result: Verification | None, iid: str, kind: str | None) -> tuple[str, ...]:
    """The harnesses that build the interface `iid` for the kind `kind` (a link to a non-flight
    block: any harness; `kind` None: any model)."""
    p = None if result is None else result.planned_of(iid)
    if p is None:
        return ()
    names: list[str] = []
    for st in p.shown(kind):
        names.extend(h for h in st.harnesses if h not in names)
    return tuple(names)


def batch_rows(
    diagram: Diagram,
    result: Verification | None,
    names: Mapping[str, str | None],
    taken: set[str],
    ids: Sequence[str] | None = None,
    model: str | None = None,
    kinds: Sequence[str] = (),
) -> list[BatchRow]:
    """The rows of New harnesses…: the interfaces `ids` (None: every interface of the diagram
    that `model` needs, or every one without `model`), each with a free harness name after the
    numbered series of the harnesses of its kind (`names`: the harnesses of the folder, name
    without `.yml` and kind, see `kinds_of_harnesses`; all of them when none has the kind; `taken`:
    see `taken_names`; the ticked rows get the next numbers first) and the kind
    `model` (without one: the one model the link needs, else the first of `kinds` it needs).
    A link that a harness of that kind builds already is listed, not ticked, with the harness
    named (`result`: `hds.block_verify.verify` of the folder; None: nothing is built)."""
    chosen = interfaces_of(diagram, ids) if ids is not None else list(diagram.interfaces)
    rows: list[tuple[Interface, str | None, tuple[str, ...], bool, str]] = []
    for i in chosen:
        if i.from_block == i.to_block:
            continue
        need = diagram.needed_models(i)
        kind = model
        note = ""
        if kind is None and need:
            open_ = [m for m in need if not _built_for(result, i.id, m)]
            kind = (open_ or list(need))[0]
        elif kind is None and need is None and kinds:
            kind = kinds[0]  # a link to a non-flight block: any kind builds it
        if need is not None and (kind not in need if kind is not None else not need):
            if ids is None and kind is not None:
                continue  # every link: only those that the model needs
            note = f"not needed for {kind}" if need else no_common_model_text(diagram, i)
        built = _built_for(result, i.id, kind)
        if built:
            note = "built by " + ", ".join(h.removesuffix(".yml") for h in built)
        rows.append((i, kind, built, not note, note))
    taken = set(taken)
    given: dict[int, str] = {}
    for want in (True, False):  # the ticked rows first, so that they get the next numbers
        for n, (_i, kind, _b, tick, _note) in enumerate(rows):
            if tick != want:
                continue
            name = next_harness_name(names, kind, taken)
            taken.add(name.lower())
            given[n] = name
    return [
        BatchRow(i.id, link_label(i), given[n], kind, built, tick, note)
        for n, (i, kind, built, tick, note) in enumerate(rows)
    ]


@dataclass(frozen=True)
class Made:
    """One harness of New harnesses…: the interface, the file written (or that would be
    written) and its kind."""

    interface: str
    path: Path
    kind: str | None


def check_names(folder: Path, rows: Sequence[BatchRow]) -> None:
    """Raise `NewHarnessError` when a ticked row has no name, a name that is not a plain file
    name, a name of a file of the folder or the name of another ticked row."""
    taken = taken_names(folder)
    seen: set[str] = set()
    for r in rows:
        if not r.tick:
            continue
        name = r.name.strip()
        if not name:
            raise NewHarnessError(f"{r.interface}: give the harness a name.")
        if name in (".", "..") or any(c in name for c in '/\\:*?"<>|') or name != name.rstrip("."):
            raise NewHarnessError(f"{r.interface}: {name} cannot be a file name.")
        key = name.lower().removesuffix(".yml")
        if windows_device(name) is not None and key not in taken:  # one made before still opens
            stem = name[:-4] if name.lower().endswith(".yml") else name
            message = device_name_message(stem, f"{stem}.yml")
            raise NewHarnessError(f"{r.interface}: {message}")
        if key in taken:
            raise NewHarnessError(
                f"{r.interface}: {folder.name or folder} has a harness {name} already; "
                "choose another name (no file is overwritten)."
            )
        if key in seen:
            raise NewHarnessError(f"{r.interface}: two new harnesses are named {name}.")
        seen.add(key)


def make_harnesses(
    diagram: Diagram,
    folder: Path,
    rows: Sequence[BatchRow],
    library: Library | None = None,
    dry_run: bool = False,
) -> list[Made]:
    """A new harness for each ticked row, made as `new_harness` makes one (end connectors from
    the library devices, `harness.kind`, `harness.implements`, no wire) and written to
    `folder/<name>.yml` with its sidecar. Every name is checked first (`check_names`), and every
    harness is made before the first one is written, so a problem writes nothing. `dry_run`:
    nothing is written. Raises `NewHarnessError`."""
    check_names(folder, rows)
    plan: list[tuple[BatchRow, HarnessDoc, Path]] = []
    for r in rows:
        if not r.tick:
            continue
        try:
            doc = new_harness(diagram, r.ids, r.kind, r.ends, library=library)
        except NewHarnessError as exc:
            raise NewHarnessError(f"{r.interface}: {exc}") from exc
        name = r.name.strip()
        stem = name[:-4] if name.lower().endswith(".yml") else name
        plan.append((r, doc, folder / f"{stem}.yml"))
    if not dry_run:
        for r, doc, path in plan:
            if path.exists():  # made since the check (another Workbench)
                raise NewHarnessError(f"{path.name} exists already; it is not overwritten.")
            try:
                doc.save(path)
            except DocError as exc:
                raise NewHarnessError(f"{r.interface}: {exc}") from exc
    return [Made(r.interface, path, r.kind) for r, _doc, path in plan]


def project_library(folder: Path, config: Path | None = None) -> Library | None:
    """The connector library of the project folder (its config folder `config`, else `config/`
    in the folder); None: none known or unreadable (the ends are then connectors to fill in)."""
    from hds.config import ConfigError, library_folder
    from hds.library import load_library

    config = config or (folder / "config")
    try:
        lib = library_folder(config) if config.is_dir() else None
        if lib is not None and lib.is_dir():
            return load_library(lib)
    except (ConfigError, LibraryError, OSError):
        return None
    return None
