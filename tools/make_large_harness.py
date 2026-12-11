# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Write a large generated harness for the performance test (REQ-PERF-01).

The harness is pure WireViz YAML: `units` connectors (the units), `cables` cables (the
interfaces) of `wires` wires each, so `cables * wires` wires in all. Each wire end has its own
pin, so a connector has `2 * cables * wires / units` pins. Cable k runs from the connector
`2k mod units` to the connector `2k + 1 mod units`, so the two ends of a cable are never on the
same connector. The default is 200 units, 2,000 interfaces and 20,000 wires.

With `--meta`, a small sidecar comes next to it: `length_to` and `depth_mm` for some connectors
and an EMC class for some wires. All values are EXAMPLE data for the timing only; they are not
engineering values.

The output is deterministic: the same arguments give the same bytes. Standard library and PyYAML
only; no network.

Usage: python tools/make_large_harness.py OUT.yml [--units N] [--cables N] [--wires N] [--meta]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

UNITS, CABLES, WIRES = 200, 2000, 10
COLOURS = ("BK", "RD", "OG", "YE", "GN", "BU", "VT", "GY", "WH", "BN")


def pins_per_unit(units: int, cables: int, wires: int) -> int:
    """The pins of each connector: one per wire end, spread evenly (rounded up)."""
    return -(-2 * cables * wires // units)


def harness(units: int = UNITS, cables: int = CABLES, wires: int = WIRES) -> dict[str, Any]:
    """The WireViz harness as a dict."""
    if units < 2 or cables < 1 or wires < 1:
        raise ValueError("give at least 2 units, 1 cable and 1 wire")
    pins = pins_per_unit(units, cables, wires)
    connectors = {
        f"X{u}": {"type": "EXAMPLE unit connector", "pincount": pins} for u in range(1, units + 1)
    }
    used = [0] * units  # the pins used so far on each connector
    cable_map: dict[str, Any] = {}
    connections: list[Any] = []
    for k in range(cables):
        a, b = (2 * k) % units, (2 * k + 1) % units
        name = f"W{k + 1}"
        cable_map[name] = {
            "wirecount": wires,
            "length": 1 + (k % 9) / 4,
            "gauge": "0.5 mm2",
            "colors": [COLOURS[n % len(COLOURS)] for n in range(wires)],
        }
        a_pins = list(range(used[a] + 1, used[a] + wires + 1))
        b_pins = list(range(used[b] + 1, used[b] + wires + 1))
        used[a] += wires
        used[b] += wires
        connections.append(
            [
                {f"X{a + 1}": a_pins},
                {name: list(range(1, wires + 1))},
                {f"X{b + 1}": b_pins},
            ]
        )
    return {"connectors": connectors, "cables": cable_map, "connections": connections}


def sidecar(units: int = UNITS, cables: int = CABLES) -> dict[str, Any]:
    """A small sidecar of EXAMPLE values: the length point of every connector (face for each
    fourth, with an EXAMPLE depth), and an EMC class on the wires of every tenth cable."""
    conns: dict[str, Any] = {}
    for u in range(1, units + 1):
        conns[f"X{u}"] = (
            {"length_to": "face", "depth_mm": 12.5} if u % 4 == 0 else {"length_to": "rear"}
        )
    wires = {f"W{k}": {"1": {"emc_class": "EXAMPLE-A"}} for k in range(1, cables + 1, 10)}
    return {"connectors": conns, "wires": wires}


def write(
    out: Path, units: int = UNITS, cables: int = CABLES, wires: int = WIRES, meta: bool = False
) -> list[Path]:
    """Write `out` (and `<stem>.meta.yaml` with `meta`) and return the files written."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    dump: dict[str, Any] = {"sort_keys": False, "allow_unicode": True, "width": 100}
    out.write_text(yaml.safe_dump(harness(units, cables, wires), **dump), encoding="utf-8")
    written = [out]
    if meta:
        side = out.with_name(f"{out.stem}.meta.yaml")
        side.write_text(yaml.safe_dump(sidecar(units, cables), **dump), encoding="utf-8")
        written.append(side)
    return written


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("out", type=Path, help="the .yml file to write")
    p.add_argument("--units", type=int, default=UNITS, help=f"connectors (default {UNITS})")
    p.add_argument("--cables", type=int, default=CABLES, help=f"cables (default {CABLES})")
    p.add_argument("--wires", type=int, default=WIRES, help=f"wires per cable (default {WIRES})")
    p.add_argument("--meta", action="store_true", help="also write a sidecar of EXAMPLE values")
    args = p.parse_args(argv)
    try:
        files = write(args.out, args.units, args.cables, args.wires, args.meta)
    except ValueError as exc:
        print(f"make_large_harness: {exc}", file=sys.stderr)
        return 2
    for f in files:
        print(f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
