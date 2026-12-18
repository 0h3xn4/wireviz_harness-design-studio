# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A new harness from interfaces of the block diagram ("connect the dots", roadmap R26).

The AIT engineer selects one or more planned interfaces (data and power to the payload) and
asks for a new harness. The new harness holds **only its end connectors**, one set per block:

- the block has a library device (`Block.library`, else a device of the block's name): the
  connectors of the device whose sidecar `interface` is the name of a selected interface of the
  block (names compare as in `hds.block_verify.same_name`), added as `hds.library.add_device`
  adds them (`<DEVICE>_<CONNECTOR>`, the WireViz part, the sidecar data of the library,
  `mates_device` and `mates_connector`). The person can choose other connectors of the device
  (`EndChoice.connectors`);
- else (no device, or no connector chosen): one connector named after the block, to fill in,
  with the sidecar `mates_device` (and `interface` when one interface ends at the block). WireViz
  needs at least one pin: it has the one pin `1`, which the person replaces.

The sidecar gets `harness.kind` (the model the harness is for) and `harness.implements` (the
interface ids). No wire, no cable, no pin assignment: the AIT engineer builds the harness the
usual way, and the rule `interface-tie` checks the tie. This is the only place where the block
diagram writes into a harness, on a person's request, and it writes only end connectors and
sidecar fields (CLAUDE.md rule 1)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from hds.block_verify import same_name
from hds.blocks import Diagram, Interface
from hds.library import Device, Library, LibraryError, add_device, find_device
from hds.meta import ConnectorMeta, HarnessMeta
from hds.yaml_writer import DocError, HarnessDoc

PLACEHOLDER_PINS = "1"  # the one pin of a connector to fill in (WireViz needs one)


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
        options = tuple((e.connector, e.connector_meta.interface) for e in device.entries)
        picked: list[str] = []
        choose: list[str] = []
        for n in names:
            having = [c for c, iface in options if same_name(iface, n)]
            (picked if len(having) == 1 else choose).extend(having)
        picked = [c for c in dict.fromkeys(picked) if c not in choose]
        out.append(
            EndChoice(block, device.name, tuple(picked), options, tuple(dict.fromkeys(choose)))
        )
    return out


def _free(doc: HarnessDoc, name: str) -> str:
    base = re.sub(r"\s+", "_", name.strip()) or "X"
    n, out = 1, base
    while out in doc.connectors or out in doc.cables:
        n += 1
        out = f"{base}_{n}"
    return out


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
        device = None
        if end.device is not None and end.connectors and library is not None:
            try:
                device = find_device(library, end.device)
            except LibraryError as exc:
                raise NewHarnessError(str(exc)) from exc
        if device is not None:
            try:
                add_device(doc, device, list(end.connectors))
            except (LibraryError, DocError) as exc:
                raise NewHarnessError(f"{end.block}: {exc}") from exc
            continue
        mine = [i for i in chosen if end.block in i.ends]
        names = list(dict.fromkeys(i.name for i in mine if i.name))
        cid = _free(doc, end.block)
        doc.add_connector(cid, PLACEHOLDER_PINS)
        meta = ConnectorMeta(mates_device=end.block)
        if len(names) == 1:
            meta = replace(meta, interface=names[0])
        doc.meta.connectors[cid] = meta
    return doc
