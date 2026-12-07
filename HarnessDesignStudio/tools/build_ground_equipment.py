# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Write the ground equipment templates, `resources/ground_equipment/NAME.device.json` (design of
5.5.0, `docs/ait/DESIGN_5.5_GSE.md`, sections 5.2 and 10 row E).

Each template is a one-device file (`core/device_file.py`): a generic item with typical connectors
and pin names, chosen for the design page. It is not the pinout of any real product, and every
value is EXAMPLE data: no brand, no product, no standard value (no voltage, no current limit).
The pass-through pairs of the templates are in `core/ground_equipment.py` (`PASS_THROUGH`), since a
device file has no key for them; the notes of the device say them in words. A test fails if a committed file differs from what this tool
writes. Usage: python -m tools.build_ground_equipment"""

from pathlib import Path
from typing import Any

from harness_design_studio.core import device_library as dl
from harness_design_studio.core.ground_equipment import (
    NOTE,
    PART_PREFIX,
    PASS_THROUGH,
    TEMPLATE_IDS,
)
from harness_design_studio.core.io import canonical

TARGET = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "harness_design_studio"
    / "resources"
    / "ground_equipment"
)

# A pin: (signal or "", role, direction). "" leaves the field unset.
PinSpec = tuple[str, str, str]
SPARE: PinSpec = ("", "spare", "")


def _named(*names: str) -> list[PinSpec]:
    return [(n, "", "") for n in names]


def _numbered(count: int) -> list[PinSpec]:
    return [("", "", "") for _ in range(count)]


def _spare_to(pins: list[PinSpec], count: int) -> list[PinSpec]:
    return pins + [SPARE] * (count - len(pins))


def _supply_output(n: str) -> list[PinSpec]:
    return [
        (f"OUT{n}+", "power", "out"),
        (f"OUT{n}-", "return", ""),
        (f"SNS{n}+", "signal", "in"),
        (f"SNS{n}-", "signal", "in"),
        ("PE", "ground", ""),
    ]


REMOTE: list[PinSpec] = [SPARE] * 9

# ID letters -> (name, ground equipment or flight, subsystem, connectors: (tail, function, pins))
Connectors = list[tuple[str, str, list[PinSpec]]]
TEMPLATES: dict[str, tuple[str, bool, str, Connectors]] = {
    "CIT": (
        "Communication interface tester",
        True,
        "egse",
        [
            (
                "J1",
                "RS-422 / RS-485",
                _spare_to(
                    [
                        ("TX+", "", "out"),
                        ("TX-", "", "out"),
                        ("RX+", "", "in"),
                        ("RX-", "", "in"),
                        ("GND", "ground", ""),
                    ],
                    9,
                ),
            ),
            (
                "J2",
                "CAN",
                _spare_to(
                    [("CANH", "", "bidir"), ("CANL", "", "bidir"), ("CAN_GND", "ground", "")], 9
                ),
            ),
            (
                "J3",
                "SpaceWire",
                [
                    ("DIN+", "", "in"),
                    ("DIN-", "", "in"),
                    ("SIN+", "", "in"),
                    ("SIN-", "", "in"),
                    ("SHIELD", "shield", ""),
                    ("SOUT+", "", "out"),
                    ("SOUT-", "", "out"),
                    ("DOUT+", "", "out"),
                    ("DOUT-", "", "out"),
                ],
            ),
            ("J4", "MIL-STD-1553 bus A", _named("A_HI", "A_LO")),
            ("J5", "MIL-STD-1553 bus B", _named("B_HI", "B_LO")),
            ("J6", "UART", [("TX", "", "out"), ("RX", "", "in"), ("GND", "ground", "")]),
        ],
    ),
    "BOB": (
        "Breakout box",
        True,
        "egse",
        [
            ("J1", "device side", _numbered(37)),
            ("J2", "equipment side", _numbered(37)),
            ("TP", "test points, one jack each", _numbered(37)),
        ],
    ),
    "PIT": (
        "Power interface tester",
        True,
        "egse",
        [
            ("J1", "device side", _numbered(15)),
            ("J2", "supply side", _numbered(15)),
            ("TP", "test points, one jack each", _numbered(15)),
            ("SHUNT", "current measurement", _named("I1+", "I1-", "I2+", "I2-")),
        ],
    ),
    "PSU": (
        "Laboratory power supply",
        True,
        "egse",
        [
            ("J1", "output 1", _supply_output("1")),
            ("J2", "output 2", _supply_output("2")),
            ("J3", "remote control", REMOTE),
        ],
    ),
    "ELOAD": (
        "Electronic load",
        True,
        "egse",
        [
            (
                "J1",
                "input",
                [
                    ("IN+", "power", "in"),
                    ("IN-", "return", ""),
                    ("SNS+", "signal", "in"),
                    ("SNS-", "signal", "in"),
                    ("PE", "ground", ""),
                ],
            ),
            ("J2", "remote control", REMOTE),
        ],
    ),
    "BATSIM": (
        "Battery simulator",
        True,
        "egse",
        [
            ("J1", "output", [(s.replace("1", ""), r, d) for s, r, d in _supply_output("1")]),
            ("J2", "temperature sensor simulation", _named("T1_A", "T1_B", "T2_A", "T2_B")),
            ("J3", "remote control", REMOTE),
        ],
    ),
    "SASIM": (
        "Solar array simulator",
        True,
        "egse",
        [
            (
                "J1",
                "sections 1 to 4",
                [
                    pin
                    for n in range(1, 5)
                    for pin in ((f"SEC{n}+", "power", "out"), (f"SEC{n}-", "return", ""))
                ],
            ),
            ("J2", "remote control", REMOTE),
        ],
    ),
    "FL": (
        "TVAC chamber flange (connector sluice)",
        True,
        "egse",
        [
            (f"J{n}{side}", f"{where} of the chamber", _numbered(count))
            for n, count in ((1, 37), (2, 37), (3, 15), (4, 9))
            for side, where in (("O", "outside"), ("I", "inside"))
        ],
    ),
    "UMB": (
        "Umbilical connector",
        False,
        "umbilical",
        [("J1O", "outside face", _numbered(61)), ("J1I", "inside face", _numbered(61))],
    ),
    "SAVER": (
        "Connector saver",
        True,
        "egse",
        [("J1", "flight side", _numbered(37)), ("J2", "test side", _numbered(37))],
    ),
    "PP": (
        "EGSE rack patch panel",
        True,
        "egse",
        [(f"F{n}", "front", _numbered(25)) for n in range(1, 5)]
        + [(f"R{n}", "rear", _numbered(25)) for n in range(1, 5)],
    ),
    "SCOPE": (
        "Oscilloscope",
        True,
        "egse",
        [
            (f"CH{n}", f"channel {n}", [("SIG", "", "in"), ("COM", "ground", "")])
            for n in range(1, 5)
        ],
    ),
    "DMM": (
        "Multimeter",
        True,
        "egse",
        [("J1", "inputs", [("HI", "", "in"), ("LO", "", "in"), ("I", "", "in")])],
    ),
}


def _part(count: int) -> dict[str, Any]:
    return {
        "id": f"{PART_PREFIX}{count}",
        "category": "connector",
        "description": f"Generic {count}-pin connector of ground equipment (EXAMPLE)",
        "approval": "pending",
        "unverified": True,
        "pin_count": count,
        "notes": "EXAMPLE part: replace it with the connector of your equipment.",
    }


def _pin(i: int, spec: PinSpec) -> dict[str, Any]:
    signal, role, direction = spec
    pin: dict[str, Any] = {"id": str(i), "locked": False}
    if signal:
        pin["signal"] = signal
    if role:
        pin["role"] = role
    if direction:
        pin["direction"] = direction
    return pin


def _notes(tid: str) -> str:
    """The EXAMPLE note, and the connectors that pass through pin for pin (until a project
    can store a pass-through, design of 5.5.0 part C, the notes say it in words)."""
    pairs = PASS_THROUGH.get(tid, ())
    if not pairs:
        return NOTE
    return f"{NOTE} Passes through pin for pin: " + "; ".join(f"{a} = {b}" for a, b in pairs) + "."


def template(tid: str) -> dict[str, Any]:
    """The content of `tid.device.json`."""
    name, ground, subsystem, connectors = TEMPLATES[tid]
    unit = {
        "id": tid,
        "name": name,
        "subsystem": subsystem,
        "mass_relevant": not ground,
        "kind": "ground_support" if ground else "device",
        "notes": _notes(tid),
    }
    conns = [
        {
            "id": f"{tid}-{tail}",
            "name": tail,
            "role": "box",
            "unit_id": tid,
            "part_id": f"{PART_PREFIX}{len(pins)}",
            "notes": function,
            "pins": [_pin(i, p) for i, p in enumerate(pins, start=1)],
        }
        for tail, function, pins in connectors
    ]
    counts = sorted({len(pins) for _t, _f, pins in connectors})
    content: dict[str, Any] = {
        "format": dl.FORMAT,
        "devices": [{"unit": unit, "connectors": conns}],
        "parts": [_part(n) for n in counts],
        "interface_types": [],
    }
    content["version"] = dl.content_version(content)
    return content


def build() -> dict[str, bytes]:
    """File name -> content of every template."""
    assert tuple(TEMPLATES) == TEMPLATE_IDS, "the order of core.ground_equipment.TEMPLATE_IDS"
    return {f"{tid}.device.json": canonical.dumps(template(tid)) for tid in TEMPLATES}


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    files = build()
    for old in TARGET.glob("*.device.json"):
        if old.name not in files:
            old.unlink()
    for name, content in files.items():
        (TARGET / name).write_bytes(content)
    print(f"wrote {len(files)} templates to {TARGET}")


if __name__ == "__main__":
    main()
