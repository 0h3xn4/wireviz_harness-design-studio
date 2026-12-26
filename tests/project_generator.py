# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Write a big generated project for the timed project test (roadmap R55, R-PERF-03 to 08;
R190, R-PERF-13 to 24).

The project is a folder as a person keeps it:

- `system.blocks.yaml`: `blocks` flight blocks of model EM in `subsystems` subsystems, and
  `harnesses - pairs + open` planned interfaces between them (power and data, in turn), with
  requirement IDs on some blocks and on each interface.
- one pure WireViz `.yml` file per harness, each with its sidecar `.meta.yaml` (kind EM,
  `implements`, requirement IDs, `mates_device`, `mates_connector`, `interface`). A harness has
  two end connectors and 20 to 200 wires in bundles of up to 20; each wire end has its own pin
  and each pin a signal name. Pin 1 of every fifth interface carries the one signal `SHARED`
  (30 harnesses, with the inline pairs), so that a signal rename has many harnesses to change.
  Each connector and each bundle has a part number (`mpn`, WireViz keys): the connectors
  `EX-CIRC-<pins>`, the bundles `EX-BUNDLE-<wires>`, so that a part is used in many harnesses.
- `pairs` inline pairs: two harnesses that build one interface together and mate each other at
  an inline connector (`mates_harness`).
- `open` interfaces that no harness builds yet (work to do).
- `config/requirements.csv`: the requirement list that the IDs come from.

The interface IF-(k+1) joins the blocks `U(k mod blocks)` and `U((7k + 13) mod blocks)` (never
the same block); the first `pairs` interfaces are built by inline pairs, the last `open` by no
harness. Each end connector mates its own box connector
(`J<k+1>`), so no box pin is reached by two harnesses. All names and values are EXAMPLE data for
the timing only; they are not a design and not engineering values.

The output is deterministic: the same arguments give the same bytes. Standard library and PyYAML
only; no network.

Usage: python tests/project_generator.py FOLDER [--blocks N] [--subsystems N] [--harnesses N]
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

BLOCKS, SUBSYSTEMS, HARNESSES, PAIRS, OPEN = 80, 8, 150, 10, 10
MIN_WIRES, MAX_WIRES, BUNDLE = 20, 200, 20
REQS = 40  # requirement IDs REQ-P-001 to REQ-P-040
SHARED = "BUS_28V_MAIN"  # the signal of pin 1 of every SHARED_EVERY-th interface
SHARED_EVERY = 5
MANUFACTURER = "EXAMPLE"
COLOURS = ("BK", "RD", "OG", "YE", "GN", "BU", "VT", "GY", "WH", "BN")
DUMP: dict[str, Any] = {"sort_keys": False, "allow_unicode": True, "width": 100}
NOTE = "EXAMPLE data for the timing of a big project; it is not a design."


@dataclass(frozen=True)
class Size:
    """The size of a generated project (see the module)."""

    blocks: int = BLOCKS
    subsystems: int = SUBSYSTEMS
    harnesses: int = HARNESSES
    pairs: int = PAIRS
    open: int = OPEN

    def __post_init__(self) -> None:
        if self.blocks < 2 or self.subsystems < 1 or self.subsystems > self.blocks:
            raise ValueError("give at least 2 blocks and 1 to `blocks` subsystems")
        if self.pairs < 0 or self.open < 0 or self.harnesses < 2 * self.pairs + 1:
            raise ValueError("give more harnesses than two per inline pair")

    @property
    def interfaces(self) -> int:
        """The planned interfaces: one per single harness, one per pair, and the open ones."""
        return self.harnesses - self.pairs + self.open


def block(n: int) -> str:
    return f"U{n + 1:02d}"


def ends(k: int, blocks: int) -> tuple[str, str]:
    """The two blocks of the interface k (from 0)."""
    a = k % blocks
    b = (7 * k + 13) % blocks
    if b == a:
        b = (a + 1) % blocks
    return block(a), block(b)


def wires_of(k: int) -> int:
    """The wires of the harness of interface k: 20 to 200, spread over the project."""
    return MIN_WIRES + (37 * k) % (MAX_WIRES - MIN_WIRES + 1)


def req(n: int) -> str:
    return f"REQ-P-{n % REQS + 1:03d}"


def iface_name(k: int) -> str:
    return f"{'28 V power' if k % 2 == 0 else 'RS422 data'} {k + 1}"


def diagram(size: Size) -> dict[str, Any]:
    """The block diagram as a dict (format 1 of `system.blocks.yaml`)."""
    per = -(-size.blocks // size.subsystems)  # blocks per subsystem, rounded up
    subsystems: dict[str, Any] = {}
    for s in range(size.subsystems):
        x, y = (s % 4) * 900, (s // 4) * 700
        subsystems[f"Subsystem {s + 1}"] = {
            "notes": NOTE, "x": x, "y": y, "width": 860, "height": 660,
        }  # fmt: skip
    blocks: dict[str, Any] = {}
    for n in range(size.blocks):
        s = min(n // per, size.subsystems - 1)
        i = n - s * per
        sx, sy = (s % 4) * 900, (s // 4) * 700
        entry: dict[str, Any] = {
            "type": "flight",
            "models": ["EM"],
            "subsystem": f"Subsystem {s + 1}",
            "x": sx + 40 + (i % 3) * 270,
            "y": sy + 60 + (i // 3) * 140,
            "width": 150,
            "height": 70,
        }
        if n % 4 == 0:
            entry["reqs"] = [req(n)]
        blocks[block(n)] = entry
    interfaces = []
    for k in range(size.interfaces):
        a, b = ends(k, size.blocks)
        interfaces.append(
            {
                "id": f"IF-{k + 1}",
                "from": a,
                "to": b,
                "name": iface_name(k),
                "type": "power" if k % 2 == 0 else "data",
                "reqs": [req(k)],
            }
        )
    return {
        "format": 1,
        "title": f"Big project of {size.blocks} blocks (EXAMPLE)",
        "subsystems": subsystems,
        "blocks": blocks,
        "interfaces": interfaces,
    }


def _connector(name: str, pins: int, signals: list[str]) -> dict[str, Any]:
    return {
        "type": "EXAMPLE circular",
        "subtype": "female",
        "manufacturer": MANUFACTURER,
        "mpn": f"EX-CIRC-{pins}",
        "pins": list(range(1, pins + 1)),
        "pinlabels": signals,
    }


def harness_yaml(stem: str, k: int, wires: int, left: str, right: str) -> dict[str, Any]:
    """A pure WireViz harness of `wires` wires from the connector `left` to `right`, pin n to
    pin n, in bundles of up to 20 wires; pin 1 carries `SHARED` on every `SHARED_EVERY`-th
    interface."""
    signals = [f"S{k + 1}_{n}" for n in range(1, wires + 1)]
    if k % SHARED_EVERY == 0:
        signals[0] = SHARED
    cables: dict[str, Any] = {}
    connections: list[Any] = []
    first = 1
    for c in range(-(-wires // BUNDLE)):
        count = min(BUNDLE, wires - c * BUNDLE)
        name = f"W{c + 1}"
        cables[name] = {
            "category": "bundle",
            "manufacturer": MANUFACTURER,
            "mpn": f"EX-BUNDLE-{count}",
            "wirecount": count,
            "colors": [COLOURS[n % len(COLOURS)] for n in range(count)],
            "gauge": "0.5 mm2",
            "length": round(0.5 + (k % 9) / 4, 2),
            "length_unit": "m",
        }
        pins = list(range(first, first + count))
        connections.append(
            [{left: pins}, {name: list(range(1, count + 1))}, {right: pins}]
        )  # fmt: skip
        first += count
    return {
        "metadata": {"title": f"{stem} (EXAMPLE)", "pn": stem, "notes": NOTE},
        "connectors": {
            left: _connector(left, wires, signals),
            right: _connector(right, wires, signals),
        },
        "cables": cables,
        "connections": connections,
    }


def _end(device: str, k: int) -> dict[str, Any]:
    return {"mates_device": device, "mates_connector": f"J{k + 1}", "interface": iface_name(k)}


def sidecar(stem: str, k: int, connectors: dict[str, Any]) -> dict[str, Any]:
    return {
        "harness": {
            "label": f"{stem} (EXAMPLE)",
            "kind": "EM",
            "implements": [f"IF-{k + 1}"],
            "reqs": [req(k)],
        },
        "connectors": connectors,
    }


def files(size: Size | None = None) -> dict[str, Any]:
    """Each file of the project by its path in the folder: a dict for a YAML file, a str for a
    text file. Default: the size of the roadmap (`Size()`)."""
    size = size or Size()
    out: dict[str, Any] = {"system.blocks.yaml": diagram(size)}
    n = 0  # the number of the harness file
    for k in range(size.interfaces - size.open):
        a, b = ends(k, size.blocks)
        wires = wires_of(k)
        if k < size.pairs:  # an inline pair: a to the inline connector, the inline connector to b
            first, second = f"H{n + 1:03d}", f"H{n + 2:03d}"
            out[f"{first}.yml"] = harness_yaml(first, k, wires, "X1", "P2")
            out[f"{first}.meta.yaml"] = sidecar(
                first, k,
                {"X1": _end(a, k), "P2": {"mates_harness": second, "mates_connector": "J1"}},
            )  # fmt: skip
            out[f"{second}.yml"] = harness_yaml(second, k, wires, "J1", "X2")
            out[f"{second}.meta.yaml"] = sidecar(
                second, k,
                {"J1": {"mates_harness": first, "mates_connector": "P2"}, "X2": _end(b, k)},
            )  # fmt: skip
            n += 2
        else:
            stem = f"H{n + 1:03d}"
            out[f"{stem}.yml"] = harness_yaml(stem, k, wires, "X1", "X2")
            out[f"{stem}.meta.yaml"] = sidecar(stem, k, {"X1": _end(a, k), "X2": _end(b, k)})
            n += 1
    lines = ["id,title"]
    lines += [f"{req(i)},Requirement {i + 1} of the big project (EXAMPLE)" for i in range(REQS)]
    out["config/requirements.csv"] = "\n".join(lines) + "\n"
    return out


def write(folder: Path, size: Size | None = None) -> list[Path]:
    """Write the project into `folder` and return the files written, in order."""
    folder = Path(folder)
    written = []
    for name, content in files(size).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = content if isinstance(content, str) else yaml.safe_dump(content, **DUMP)
        if name.endswith((".yml", ".yaml")):
            text = f"# {NOTE}\n{text}"
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("folder", type=Path, help="the project folder to write")
    p.add_argument("--blocks", type=int, default=BLOCKS, help=f"blocks (default {BLOCKS})")
    p.add_argument("--subsystems", type=int, default=SUBSYSTEMS, help=f"(default {SUBSYSTEMS})")
    p.add_argument("--harnesses", type=int, default=HARNESSES, help=f"(default {HARNESSES})")
    args = p.parse_args(argv)
    try:
        pairs = min(PAIRS, max(0, (args.harnesses - 1) // 2))
        size = Size(args.blocks, args.subsystems, args.harnesses, pairs)
        written = write(args.folder, size)
    except ValueError as exc:
        print(f"project_generator: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {len(written)} files into {args.folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
