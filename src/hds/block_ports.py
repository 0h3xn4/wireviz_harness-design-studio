# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The ports of the blocks of a block diagram: the box connectors that the links fit into.

A block shows the connectors of its device as ports on its edges, like the pieces of a puzzle,
so that a link and the harness built for it visibly fit the device. Nothing of it is stored in
`system.blocks.yaml` (CLAUDE.md rule 1: the diagram holds no connectors); the ports are derived
each time from what the project already holds:

- the connectors of the library device of the block (`hds.block_harness.device_of`: its
  `library` device, else a device of its name), each with the interface name of its library
  entry (`interface` of the connector sidecar);
- the box connectors that built harnesses mate at the ends of a link (`mates_connector`, the
  states of `hds.block_verify`), also when the library does not know them.

A port **serves** the planned links of its block that a harness builds through it, and the links
whose name is the interface name of the port (the same name without case, spaces, `-` and `_`,
as `blocks verify` compares them). A port that serves no link is **free**. A block without a
device and without built harnesses has no ports and works as before.

`fitting(diagram, ports, a, b)` says which port pairs of two blocks fit a link, best first: a
link drawn from one port to another block takes the port of the other block whose interface name
is the same. It never refuses a pair: the person may link any port to any block."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from hds.block_harness import device_of
from hds.block_verify import DONE, LINES_MISSING, STARTED, Verification, same_name
from hds.blocks import Diagram, Interface
from hds.library import Library
from hds.meta import interface_text


@dataclass(frozen=True)
class Port:
    """One box connector of a block. `interface`: the interface name of its library entry (None:
    not given or not in the library); `links`: the planned interfaces of the block it serves;
    `built`: those that a harness builds through it (for the model shown), with `harnesses`;
    `device`: True when the library device of the block has it."""

    block: str
    connector: str
    interface: str | None = None
    links: tuple[str, ...] = ()
    built: tuple[str, ...] = ()
    harnesses: tuple[str, ...] = ()
    device: bool = True

    @property
    def free(self) -> bool:
        return not self.links


def _built(
    diagram: Diagram, verification: Verification | None, model: str | None
) -> dict[tuple[str, str], tuple[list[str], list[str]]]:
    """(block, connector) -> (interface ids, harness files) that harnesses build through it."""
    out: dict[tuple[str, str], tuple[list[str], list[str]]] = {}
    if verification is None:
        return out
    for i in diagram.interfaces:
        planned = verification.planned_of(i.id)
        if planned is None:
            continue
        for st in planned.shown(model):
            if st.state not in (DONE, STARTED, LINES_MISSING):  # these harnesses mate it too
                continue
            for end, block in enumerate((i.from_block, i.to_block)):
                for c in st.connectors[end]:
                    if not c:
                        continue
                    ids, files = out.setdefault((block, c), ([], []))
                    if i.id not in ids:
                        ids.append(i.id)
                    files += [h for h in st.harnesses if h not in files]
    return out


def block_ports(
    diagram: Diagram,
    library: Library | None = None,
    verification: Verification | None = None,
    model: str | None = None,
) -> dict[str, tuple[Port, ...]]:
    """The ports of each block that has some: the connectors of its library device in their
    order, then the other connectors that built harnesses mate (by name)."""
    built = _built(diagram, verification, model)
    # the built connectors and the links of each block, each in its order (SPD-06: every block
    # went through every link and every built connector, 0.05 s per change at 400 blocks)
    built_of: dict[str, list[str]] = {}
    for blk, c in built:
        built_of.setdefault(blk, []).append(c)
    links_of: dict[str, list[Interface]] = {}
    for i in diagram.interfaces:
        links_of.setdefault(i.from_block, []).append(i)
        if i.to_block != i.from_block:
            links_of.setdefault(i.to_block, []).append(i)
    out: dict[str, tuple[Port, ...]] = {}
    for b in diagram.blocks:
        names: list[tuple[str, str | None, bool]] = []
        device = device_of(diagram, b.name, library)
        if device is not None:
            names = [
                (e.connector, interface_text(e.connector_meta.interface), True)
                for e in device.entries
            ]
        known = {n for n, _, _ in names}
        names += sorted((c, None, False) for c in built_of.get(b.name, ()) if c not in known)
        if not names:
            continue
        mine = links_of.get(b.name, [])
        ports = []
        for connector, iface, on_device in names:
            ids, files = built.get((b.name, connector), ([], []))
            by_name = [i.id for i in mine if same_name(iface, i.name)]
            links = tuple(dict.fromkeys([*ids, *by_name]))
            ports.append(Port(b.name, connector, iface, links, tuple(ids), tuple(files), on_device))
        out[b.name] = tuple(ports)
    return out


def ports_not_on_device(
    diagram: Diagram, library: Library | None, ports: Mapping[str, Sequence[Port]]
) -> list[tuple[Port, str]]:
    """The ports (with the device name) that a built harness plugs into but that the library
    device of their block does not have: the harness names a connector of the device that is
    not there (renamed or removed on the device only, HF3-23)."""
    out = []
    for b in diagram.blocks:
        device = device_of(diagram, b.name, library)
        if device is None:
            continue
        out += [(p, b.library or b.name) for p in ports.get(b.name, ()) if not p.device]
    return out


def port_of(ports: Mapping[str, Sequence[Port]], block: str, connector: str) -> Port | None:
    for p in ports.get(block, ()):
        if p.connector == connector:
            return p
    return None


def ports_of_link(
    ports: Mapping[str, Sequence[Port]], i: Interface
) -> tuple[tuple[Port, ...], tuple[Port, ...]]:
    """The ports at the from end and at the to end that serve the interface `i` (built ones
    first)."""

    def at(block: str) -> tuple[Port, ...]:
        mine = [p for p in ports.get(block, ()) if i.id in p.links]
        return tuple(sorted(mine, key=lambda p: i.id not in p.built))

    return at(i.from_block), at(i.to_block)


def fitting(
    ports: Mapping[str, Sequence[Port]],
    a: str,
    b: str,
    port: str | None = None,
) -> list[tuple[Port | None, Port | None]]:
    """The port pairs of the blocks `a` and `b` that fit one link, best first: the same
    interface name at both ends. `port`: the connector of `a` that the link starts at (only
    pairs with it). A pair may hold None for a block without a matching port: a link never
    needs ports."""
    mine = [p for p in ports.get(a, ()) if port is None or p.connector == port]
    theirs = list(ports.get(b, ()))
    pairs: list[tuple[Port | None, Port | None]] = []
    for p in mine:
        match = [q for q in theirs if same_name(p.interface, q.interface)]
        pairs += [(p, q) for q in sorted(match, key=lambda q: not q.free)]
    for p in mine:
        if not any(x is p for x, _ in pairs):
            pairs.append((p, None))
    if not pairs:
        pairs.append((None, None))
    return pairs
