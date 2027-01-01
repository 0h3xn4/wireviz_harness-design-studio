"""The generator of the flatsat example project (src/hds/examples/flatsat).

The committed files are the deliverable, and each of them can be made in the Workbench
(docs/example_coverage.csv names the way for each element). This script only keeps the many
files consistent while the example changes: the library devices, the harnesses and their
sidecars (with the check records of the box connectors), config/parts.json (made by the import of
inputs/parts-list.csv, as Import parts… makes it) and the inputs of the import commands. The
block diagram and the other config files are written by hand. tests/test_flatsat_example.py
checks that this script writes the committed files again, byte for byte.

This is a build tool, not a part of the product.

Usage: python tools/flatsat_example.py [REPO] [--check]
       (writes the files; with --check it writes into a copy and exits 1 when a file differs)
"""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "hds" / "examples" / "flatsat"
LIB = OUT / "library"
CFG = OUT / "config"
INPUTS = OUT / "inputs"
CHECKED_ON = "2026-12-14"
# entry name -> its short hash, as an add from the library records it (sidecar library_hash)
LIB_HASHES: dict[str, str] = {}
# entry name -> the hash of each section of it, as the add records it (sidecar library_sections)
LIB_SECTIONS: dict[str, dict[str, str]] = {}
CHECKED_BY = "EXAMPLE"


class Dumper(yaml.SafeDumper):
    pass


def _str(dumper: yaml.SafeDumper, data: str) -> yaml.Node:
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


def _float(dumper: yaml.SafeDumper, data: float) -> yaml.Node:
    """A whole number without `.0`, as the Workbench writes a typed value (REC-18)."""
    if data.is_integer():
        return dumper.represent_int(int(data))
    return dumper.represent_float(data)


Dumper.add_representer(str, _str)
Dumper.add_representer(float, _float)


def dump(data: object) -> str:
    return yaml.dump(
        data,
        Dumper=Dumper,
        sort_keys=False,
        default_flow_style=None,
        allow_unicode=True,
        width=100,
    )


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


# ---- parts (all fictitious, EXAMPLE) ------------------------------------------------------------

CONN_RATINGS = {
    "rated_voltage_v": 300,
    "dielectric_withstand_v": 1000,
    "max_temp_c": 125,
    "mating_cycles": 500,
    "conductive_finish": 1,
}
PARTS: dict[str, dict[Any, Any]] = {}


def part(
    pid: str,
    category: str,
    description: str,
    mpn: str,
    mass: dict[Any, Any],
    ratings: dict[Any, Any],
    **extra: Any,
) -> None:
    rec = {
        "category": category,
        "description": f"{description} (EXAMPLE)",
        "manufacturer": "EXAMPLE",
        "part_number": mpn,
        "approval": "approved",
        "link": f"datasheets/{pid}.pdf (EXAMPLE)",
        **extra,
        **mass,
        "ratings": ratings,
    }
    PARTS[pid] = rec


# connectors: the harness side, which mates the box connector
for pid, desc, mpn, mass, extra_r, kw in [
    ("FS-DS09-F", "D-sub 9 socket connector with backshell", "EX-DS09S-BS", 14.0, {}, {}),
    ("FS-DS09-M", "D-sub 9 pin connector with backshell", "EX-DS09P-BS", 14.0, {}, {}),
    (
        "FS-DS15-F",
        "D-sub 15 socket connector with backshell",
        "EX-DS15S-BS",
        18.5,
        {},
        {"mates_with": "FS-DS15-M"},
    ),
    (
        "FS-DS15-M",
        "D-sub 15 pin connector with backshell",
        "EX-DS15P-BS",
        18.5,
        {},
        {"mates_with": "FS-DS15-F"},
    ),
    ("FS-DS25-M", "D-sub 25 pin connector with backshell", "EX-DS25P-BS", 26.0, {}, {}),
    ("FS-3W3-F", "D-sub 3W3 socket connector for power contacts", "EX-3W3S-BS", 16.0, {}, {}),
    ("FS-3W3-M", "D-sub 3W3 pin connector for power contacts", "EX-3W3P-BS", 16.0, {}, {}),
    (
        "FS-MD09-F",
        "Micro-D 9 socket connector, pre-wired",
        "EX-MD09S",
        4.2,
        {"contact_current_a": 3},
        {},
    ),
    (
        "FS-MD09-M",
        "Micro-D 9 pin connector, pre-wired",
        "EX-MD09P",
        4.2,
        {"contact_current_a": 3},
        {},
    ),
    (
        "FS-MD15-F",
        "Micro-D 15 socket connector, pre-wired",
        "EX-MD15S",
        5.6,
        {"contact_current_a": 3},
        {},
    ),
    (
        "FS-SPW-M",
        "SpaceWire Micro-D 9 pin connector with backshell",
        "EX-SPW9P",
        6.8,
        {"contact_current_a": 3},
        {},
    ),
    ("FS-SMA-M", "SMA plug for RG316", "EX-SMA-316", 3.1, {"contact_current_a": 1}, {}),
    ("FS-N-M", "N plug for RG316", "EX-N-316", 11.0, {"contact_current_a": 1}, {}),
    (
        "FS-TB-LUGS",
        "Ferrule set for a 3-way screw terminal",
        "EX-TB3-FER",
        2.4,
        {"contact_current_a": 10},
        {},
    ),
    (
        "FS-TB4-LUGS",
        "Ferrule set for a 4-way screw terminal",
        "EX-TB4-FER",
        3.2,
        {"contact_current_a": 10},
        {},
    ),
    ("FS-IDC10-F", "IDC 10 socket, 1.27 mm pitch", "EX-IDC10", 1.2, {"contact_current_a": 1}, {}),
]:
    part(pid, "connector", desc, mpn, {"mass_g": mass}, {**CONN_RATINGS, **extra_r}, **kw)

# accessories of a cable (WireViz additional_components; their sidecar part_id, R146)
part(
    "FS-HS-MARK",
    "accessory",
    "Heat-shrink marker sleeve for a cable label",
    "EX-M-HS-MARK",
    {"mass_g": 0.3},
    {},
)

# contacts
part(
    "FS-CT20",
    "contact",
    "Crimp socket contact, size 20, for D-sub",
    "EX-CT20S",
    {"mass_g": 0.25},
    {"contact_current_a": 5, "max_temp_c": 125},
    crimp_tool="EX-CRIMP-20 with positioner EX-POS-20",
)
part(
    "FS-CT20P",
    "contact",
    "Crimp pin contact, size 20, for D-sub",
    "EX-CT20P",
    {"mass_g": 0.25},
    {"contact_current_a": 5, "max_temp_c": 125},
    crimp_tool="EX-CRIMP-20 with positioner EX-POS-20",
)
part(
    "FS-CTPWR",
    "contact",
    "Crimp power contact, 20 A, for D-sub W-series",
    "EX-CTPWR20",
    {"mass_g": 1.6},
    {"contact_current_a": 20, "max_temp_c": 125},
    crimp_tool="EX-CRIMP-PWR with die EX-DIE-12",
)
part(
    "FS-CTMD",
    "contact",
    "Crimp contact for Micro-D and SpaceWire connectors",
    "EX-CTMD26",
    {"mass_g": 0.05},
    {"max_temp_c": 125},  # the contact current comes from the family FAMILY_MICRO_D (R95)
    crimp_tool="EX-CRIMP-MD with positioner EX-POS-MD",
)
part(
    "FS-CTRF",
    "contact",
    "Centre contact of an RF plug, soldered",
    "EX-CTRF316",
    {"mass_g": 0.1},
    {"contact_current_a": 1, "max_temp_c": 125},
)
part(
    "FS-CTIDC",
    "contact",
    "Insulation displacement contact of an IDC socket",
    "EX-CTIDC",
    {"mass_g": 0.02},
    {"contact_current_a": 1, "max_temp_c": 105},
)
part(
    "FS-FER075",
    "contact",
    "Wire ferrule 0.75 mm2 with collar",
    "EX-FER075",
    {"mass_g": 0.3},
    {"contact_current_a": 10, "max_temp_c": 125},
    crimp_tool="EX-FERRULE-CRIMPER square 0.5-2.5 mm2",
)
part(
    "FS-FER1",
    "contact",
    "Wire ferrule 1 mm2 with collar",
    "EX-FER100",
    {"mass_g": 0.35},
    {"contact_current_a": 12, "max_temp_c": 125},
    crimp_tool="EX-FERRULE-CRIMPER square 0.5-2.5 mm2",
)

# the splice and the solder sleeve of the joint
part(
    "FS-SPLICE",
    "splice",
    "Crimp splice sleeve for 3 to 4 wires of 24 to 28 AWG",
    "EX-SPL-2826",
    {"mass_g": 0.4},
    {"contact_current_a": 5, "max_temp_c": 150},
    crimp_tool="EX-CRIMP-SPL with die EX-DIE-SPL",
)
part(
    "FS-SJ",
    "splice",
    "Solder sleeve with heat-shrink for a joint of up to 3 wires",
    "EX-SJ-3",
    {"mass_g": 0.6},
    {"contact_current_a": 10, "max_temp_c": 150},
)

# wires and cables
WIRE_R = {"rated_voltage_v": 600, "max_temp_c": 200}
for pid, desc, mpn, gpm, ohm, spec, extra in [
    ("FS-W18", "Single wire 18 AWG, PTFE", "EX-W18", 9.0, 21.0, "EX-SPEC-W18", {}),
    ("FS-W20", "Single wire 20 AWG, PTFE", "EX-W20", 6.0, 33.3, "EX-SPEC-W20", {}),
    ("FS-W22", "Single wire 22 AWG, PTFE", "EX-W22", 4.0, 52.9, "EX-SPEC-W22", {}),
    ("FS-W26", "Single wire 26 AWG, PTFE", "EX-W26", 1.6, 136.0, "EX-SPEC-W26", {}),
    ("FS-W075", "Single wire 0.75 mm2, PTFE", "EX-W075", 8.5, 26.0, "EX-SPEC-W075", {}),
    (
        "FS-STP24",
        "Wire of a shielded twisted cable, 24 AWG",
        "EX-STP24-W",
        2.6,
        84.2,
        "EX-SPEC-STP24",
        {"shield_insulated": 1},
    ),
    (
        "FS-SPW26",
        "Wire of a SpaceWire cable, 26 AWG",
        "EX-SPW26-W",
        1.9,
        136.0,
        "EX-SPEC-SPW",
        {"shield_insulated": 1},
    ),
    (
        "FS-RG316",
        "Inner conductor of RG316 coax",
        "EX-RG316-C",
        9.5,
        280.0,
        "EX-SPEC-RG316",
        {"shield_insulated": 1},
    ),
    (
        "FS-RIB28",
        "Wire of a flat ribbon cable, 28 AWG",
        "EX-RIB28-W",
        0.9,
        214.0,
        "EX-SPEC-RIB28",
        {},
    ),
]:
    part(
        pid,
        "wire",
        desc,
        mpn,
        {"mass_g_per_m": gpm},
        {**WIRE_R, "resistance_ohm_per_km": ohm, **extra},
        specification=f"{spec} (EXAMPLE)",
    )
# the Cable / Type numbers that the team gives its single wires by hand (R104 TPL-30, parts.json
# plan_no; Import parts… reads the column Plan No.): the other wire parts are numbered after them
for pid, no in (("FS-W22", 1), ("FS-W18", 2), ("FS-W20", 3)):
    PARTS[pid]["plan_no"] = no
for pid, desc, mpn, gpm in [
    ("FS-STP24-S", "Overall braid shield of a shielded twisted cable", "EX-STP24-S", 6.5),
    ("FS-SPW-S", "Overall shield of a SpaceWire cable", "EX-SPW-S", 8.0),
    ("FS-RG316-S", "Braid and jacket of RG316 coax", "EX-RG316-S", 12.0),
]:
    part(
        pid,
        "shield",
        desc,
        mpn,
        {"mass_g_per_m": gpm},
        {"rated_voltage_v": 600, "max_temp_c": 200, "shield_insulated": 1},
        specification=f"{mpn.replace('EX-', 'EX-SPEC-')} (EXAMPLE)",
    )


# ---- connector types ----------------------------------------------------------------------------

TYPES: dict[str, tuple[Any, ...]] = {
    # key: (WireViz type, subtype, pin count, rows, part, contact part, termination)
    "DS09F": ("D-sub 9", "female", 9, "1:5 / 6:9", "FS-DS09-F", "FS-CT20", "crimp"),
    "DS09M": ("D-sub 9", "male", 9, "1:5 / 6:9", "FS-DS09-M", "FS-CT20P", "crimp"),
    "DS15F": ("D-sub 15", "female", 15, "1:8 / 9:15", "FS-DS15-F", "FS-CT20", "crimp"),
    "DS15M": ("D-sub 15", "male", 15, "1:8 / 9:15", "FS-DS15-M", "FS-CT20P", "crimp"),
    "DS25M": ("D-sub 25", "male", 25, "1:13 / 14:25", "FS-DS25-M", "FS-CT20P", "crimp"),
    "3W3F": ("D-sub 3W3", "female", 3, "1:3", "FS-3W3-F", "FS-CTPWR", "crimp"),
    "3W3M": ("D-sub 3W3", "male", 3, "1:3", "FS-3W3-M", "FS-CTPWR", "crimp"),
    "MD09F": ("Micro-D 9", "female", 9, "1:5 / 6:9", "FS-MD09-F", "FS-CTMD", "crimp"),
    "MD09M": ("Micro-D 9", "male", 9, "1:5 / 6:9", "FS-MD09-M", "FS-CTMD", "crimp"),
    "MD15F": ("Micro-D 15", "female", 15, "1:8 / 9:15", "FS-MD15-F", "FS-CTMD", "crimp"),
    "SPW": ("SpaceWire Micro-D 9", "male", 9, "1:5 / 6:9", "FS-SPW-M", "FS-CTMD", "crimp"),
    "SMA": ("SMA", "male", 1, "1", "FS-SMA-M", "FS-CTRF", "solder"),
    "N": ("N", "male", 1, "1", "FS-N-M", "FS-CTRF", "solder"),
    "TB3": ("Screw terminal 3-way", None, 3, "1:3", "FS-TB-LUGS", "FS-FER1", "ferrule"),
    "TB4": ("Screw terminal 4-way", None, 4, "1:4", "FS-TB4-LUGS", "FS-FER1", "ferrule"),
    "IDC10": ("IDC 10", "female", 10, "1 3 5 7 9 / 2 4 6 8 10", "FS-IDC10-F", "FS-CTIDC", "IDC"),
    # the nodes of a harness: a solder joint (2 inputs and 2 outputs, Insert > Add solder joint…)
    # and a WireViz splice (Insert > Add splice)
    "SJ2x2": ("Solder joint", None, 4, None, "FS-SJ", None, "solder"),
    "SPL": ("Crimp splice", None, 1, None, "FS-SPLICE", None, "crimp"),
}
JOINT_PINS = ["IN1", "IN2", "OUT1", "OUT2"]


# A signal: (label, role, level, direction at the box, function)
def sig(
    label: str,
    role: str,
    level: str,
    direction: str | None = None,
    function: str | None = None,
    **more: Any,
) -> dict[Any, Any]:
    return {
        "label": label,
        "role": role,
        "level": level,
        "direction": direction,
        "function": function,
        **more,  # description, notes: the words of the ICD of the device
    }


def pwr_out(name: str, unit: str) -> dict[Any, Any]:
    return sig(f"+28V_{name}", "power", "28V", "out", f"Switched 28 V to the {unit}")


def rtn_in(name: str, unit: str) -> dict[Any, Any]:
    return sig(f"RTN_{name}", "return", "0V", "in", f"Return of the {unit}")


def pwr_in(name: str) -> dict[Any, Any]:
    return sig(f"+28V_{name}", "power", "28V", "in", "28 V supply input")


def rtn_out(name: str) -> dict[Any, Any]:
    return sig(f"RTN_{name}", "return", "0V", "out", "28 V return")


GND = sig("GND", "ground", "0V", "bidir", "Signal ground")


def can(side: str) -> dict[Any, Any]:
    return {
        2: sig("CAN_L", "signal", "CAN", "bidir", f"CAN bus low ({side})"),
        3: GND,
        7: sig("CAN_H", "signal", "CAN", "bidir", f"CAN bus high ({side})"),
    }


def rs422(prefix_tx: str, prefix_rx: str, what: str) -> dict[Any, Any]:
    tx = f"{prefix_tx}_TX" if prefix_tx else "TX"
    rx = f"{prefix_rx}_RX" if prefix_rx else "RX"
    return {
        1: sig(f"{tx}+", "signal", "RS422", "out", f"{what} transmit +"),
        2: sig(f"{tx}-", "signal", "RS422", "out", f"{what} transmit -"),
        3: sig(f"{rx}+", "signal", "RS422", "in", f"{what} receive +"),
        4: sig(f"{rx}-", "signal", "RS422", "in", f"{what} receive -"),
        5: GND,
    }


SPW = {
    1: sig("DATA_RX+", "signal", "LVDS", "in", "SpaceWire data in +"),
    6: sig("DATA_RX-", "signal", "LVDS", "in", "SpaceWire data in -"),
    2: sig("STROBE_RX+", "signal", "LVDS", "in", "SpaceWire strobe in +"),
    7: sig("STROBE_RX-", "signal", "LVDS", "in", "SpaceWire strobe in -"),
    # passive (R104 TPL-14): a shield never drives
    3: sig("INNER_SHIELD", "shield", "0V", "passive", "Inner shields of the pairs"),
    8: sig("STROBE_TX+", "signal", "LVDS", "out", "SpaceWire strobe out +"),
    4: sig("STROBE_TX-", "signal", "LVDS", "out", "SpaceWire strobe out -"),
    9: sig("DATA_TX+", "signal", "LVDS", "out", "SpaceWire data out +"),
    5: sig("DATA_TX-", "signal", "LVDS", "out", "SpaceWire data out -"),
}


def box(
    ctype: str,
    interface: str | list[str],
    icd: Any,
    signals: Any,
    reqs: Any = None,
    pigtail: str | None = None,
) -> dict[Any, Any]:
    """A box connector of a device. `pigtail`: the harness connector that mates it is bought with
    a factory pigtail of that colour code (R94): the library entry and each harness carry it."""
    return {
        "ctype": ctype,
        "interface": interface,
        "icd": icd,
        "signals": signals,
        "reqs": reqs,
        "pigtail": pigtail,
    }


# ---- devices (library entries = blocks of the diagram) -------------------------------------------

DEVICES: dict[str, dict[Any, Any]] = {
    "OBC": {
        "about": "On-board computer, engineering model on the flatsat",
        "connectors": {
            "J1": box(
                "DS09F", "28 V power OBC", "ICD-FS-OBC", {1: pwr_in("OBC"), 3: rtn_out("OBC")}
            ),
            # the harness side of J2 is a micro-D 9 with a MIL-STD-681 factory pigtail (R94)
            "J2": box("MD09F", "CAN bus", "ICD-FS-OBC", can("OBC"), pigtail="MIL-STD-681"),
            "J3": box("DS09M", "RS422 TM/TC", "ICD-FS-OBC", rs422("TC", "TM", "TM/TC")),
            "J4": box("SPW", "SpaceWire", "ICD-FS-OBC", SPW),
            "J5": box(
                "DS15M",
                "Umbilical",
                "ICD-FS-OBC",
                {
                    1: sig("UMB_TM_OUT+", "signal", "RS422", "out", "Umbilical TM transmit +"),
                    2: sig("UMB_TM_OUT-", "signal", "RS422", "out", "Umbilical TM transmit -"),
                    3: sig("UMB_TC_IN+", "signal", "RS422", "in", "Umbilical TC receive +"),
                    4: sig("UMB_TC_IN-", "signal", "RS422", "in", "Umbilical TC receive -"),
                    6: sig("OBC_RESET", "signal", "3V3", "in", "Hardware reset from the EGSE"),
                    7: GND,
                    8: GND,
                    15: sig("SHIELD", "shield", "0V", "bidir", "Drain of the cable shield"),
                },
            ),
            "DBG": box(
                "MD15F",
                "JTAG debug",
                "ICD-FS-OBC",
                {
                    1: sig("JTAG_TCK", "signal", "3V3", "in", "JTAG clock"),
                    2: sig("JTAG_TMS", "signal", "3V3", "in", "JTAG mode select"),
                    3: sig("JTAG_TDI", "signal", "3V3", "in", "JTAG data in"),
                    4: sig("JTAG_TDO", "signal", "3V3", "out", "JTAG data out"),
                    5: sig("JTAG_NRST", "signal", "3V3", "in", "Debug reset"),
                    6: sig("JTAG_VREF", "signal", "3V3", "out", "Target reference voltage"),
                    8: GND,
                },
            ),
        },
    },
    "TRX": {
        "about": "S-band transceiver, engineering model on the flatsat",
        "connectors": {
            "J1": box(
                "DS09F", "28 V power TRX", "ICD-FS-TRX", {1: pwr_in("TRX"), 3: rtn_out("TRX")}
            ),
            "J2": box("DS09M", "RS422 TM/TC", "ICD-FS-TRX", rs422("TM", "TC", "TM/TC")),
            "J3": box(
                "SMA",
                "S-band RF",
                "ICD-FS-TRX",
                {1: sig("RF", "signal", "RF", "bidir", "S-band antenna port")},
            ),
        },
    },
    "PCDU": {
        "about": "Power conditioning and distribution unit, engineering model on the flatsat",
        "connectors": {
            "J2": box(
                "DS15F",
                ["28 V power OBC", "28 V power TRX"],
                "ICD-FS-PCDU",
                {
                    1: pwr_out("OBC", "OBC"),
                    3: rtn_in("OBC", "OBC"),
                    5: pwr_out("TRX", "transceiver"),
                    7: rtn_in("TRX", "transceiver"),
                },
            ),
            "J3": box(
                "DS15M",
                ["28 V power ADCS", "28 V power wheel"],
                "ICD-FS-PCDU",
                {
                    1: pwr_out("ADCS", "ADCS"),
                    3: rtn_in("ADCS", "ADCS"),
                    5: pwr_out("RW1", "reaction wheel"),
                    7: rtn_in("RW1", "reaction wheel"),
                },
            ),
            "J4": box(
                "DS09F",
                "28 V power camera",
                "ICD-FS-PCDU",
                {1: pwr_out("CAM", "camera"), 3: rtn_in("CAM", "camera")},
            ),
            "J5": box("MD09M", "CAN bus", "ICD-FS-PCDU", can("PCDU in")),
            "J6": box("MD09F", "CAN bus", "ICD-FS-PCDU", can("PCDU out")),
            "J7": box(
                "DS09M",
                "Solar array input",
                "ICD-FS-PCDU",
                {
                    1: sig("+SA", "power", "32V", "in", "Solar array section input"),
                    3: sig("RTN_SA", "return", "0V", "out", "Solar array section return"),
                    5: sig("+SA", "power", "32V", "in", "Solar array section input, contact 2"),
                },
            ),
            "J8": box(
                "3W3M",
                "Battery line",
                "ICD-FS-PCDU",
                {
                    1: sig("+BAT", "power", "33V", "bidir", "Battery charge and discharge"),
                    3: sig("RTN_BAT", "return", "0V", "bidir", "Battery return"),
                },
            ),
        },
    },
    "ADCS": {
        "about": "Attitude determination and control unit, engineering model",
        "connectors": {
            "J1": box(
                "DS09F", "28 V power ADCS", "ICD-FS-ADCS", {1: pwr_in("ADCS"), 3: rtn_out("ADCS")}
            ),
            # a MIL-STD-681 pigtail too; W104 splices its leads to the harness wires (TPL-04)
            "J2": box("MD09F", "CAN bus", "ICD-FS-ADCS", can("ADCS"), pigtail="MIL-STD-681"),
            "J3": box("DS09M", "RS422 wheel data", "ICD-FS-ADCS", rs422("", "", "Wheel")),
        },
    },
    "RW1": {
        "about": "Reaction wheel 1, engineering model",
        "connectors": {
            "J1": box(
                "DS09F", "28 V power wheel", "ICD-FS-RW", {1: pwr_in("RW1"), 3: rtn_out("RW1")}
            ),
            "J2": box(
                "DS09M",
                "RS422 wheel data",
                "ICD-FS-RW",
                {  # the wheel maker's style: RS422_TXA for TX+ (naming.json same_endings, prefixes)
                    1: sig("RS422_TXA", "signal", "RS422", "out", "Wheel transmit A (+)"),
                    2: sig("RS422_TXB", "signal", "RS422", "out", "Wheel transmit B (-)"),
                    3: sig("RS422_RXA", "signal", "RS422", "in", "Wheel receive A (+)"),
                    4: sig("RS422_RXB", "signal", "RS422", "in", "Wheel receive B (-)"),
                    5: GND,
                },
            ),
        },
    },
    "CAMERA": {
        "about": "Payload camera, engineering model",
        "connectors": {
            "J1": box(
                "DS09F", "28 V power camera", "ICD-FS-CAM", {1: pwr_in("CAM"), 3: rtn_out("CAM")}
            ),
            "J2": box("SPW", "SpaceWire", "ICD-FS-CAM", SPW),
        },
    },
    "SAS": {
        "about": "Solar array simulator (EGSE)",
        "connectors": {
            "OUT": box(
                "TB4",
                "Solar array input",
                "ICD-FS-EGSE",
                {
                    1: sig("+SA", "power", "32V", "out", "Simulated solar array output"),
                    2: sig(
                        "SENSE_SA",
                        "sense",
                        "32V",
                        "in",
                        "Remote sense input",
                        description="Senses the voltage at the PCDU input (EXAMPLE)",
                        notes="Join it to +SA as near to the PCDU as possible (EXAMPLE)",
                    ),
                    4: sig("RTN_SA", "return", "0V", "in", "Simulated solar array return"),
                },
            ),
        },
    },
    "BATSIM": {
        "about": "Battery simulator (EGSE)",
        "connectors": {
            "OUT": box(
                "TB3",
                "Battery line",
                "ICD-FS-EGSE",
                {
                    1: sig("+BAT", "power", "33V", "bidir", "Simulated battery"),
                    3: sig("RTN_BAT", "return", "0V", "bidir", "Simulated battery return"),
                },
            ),
        },
    },
    "BOB": {
        "about": "Breakout box on the battery line, with 4 mm test sockets",
        "connectors": {
            "J1": box(
                "3W3F",
                "Battery line",
                "ICD-FS-EGSE",
                {
                    1: sig("+BAT", "power", "33V", "bidir", "Battery line, simulator side"),
                    3: sig("RTN_BAT", "return", "0V", "bidir", "Battery return, simulator side"),
                },
            ),
            "J2": box(
                "3W3M",
                "Battery line",
                "ICD-FS-EGSE",
                {
                    1: sig("+BAT", "power", "33V", "bidir", "Battery line, PCDU side"),
                    3: sig("RTN_BAT", "return", "0V", "bidir", "Battery return, PCDU side"),
                },
            ),
        },
    },
    "SCOE": {
        "about": "Check-out EGSE (special check-out equipment) with RS422 and discrete cards",
        "connectors": {
            "J1": box(
                "DS25M",
                "Umbilical",
                "ICD-FS-EGSE",
                {
                    1: sig("UMB_TM_IN+", "signal", "RS422", "in", "Umbilical TM receive +"),
                    14: sig("UMB_TM_IN-", "signal", "RS422", "in", "Umbilical TM receive -"),
                    3: sig("UMB_TC_OUT+", "signal", "RS422", "out", "Umbilical TC transmit +"),
                    16: sig("UMB_TC_OUT-", "signal", "RS422", "out", "Umbilical TC transmit -"),
                    5: sig("OBC_RESET", "signal", "3V3", "out", "Hardware reset of the OBC"),
                    7: GND,
                    13: sig("SHIELD", "shield", "0V", "bidir", "Drain of the cable shield"),
                },
            ),
        },
    },
    "RF-TESTER": {
        "about": "RF test set (comms tester) with an S-band port",
        "connectors": {
            "RF1": box(
                "N",
                "S-band RF",
                "ICD-FS-EGSE",
                {1: sig("RF", "signal", "RF", "bidir", "S-band test port")},
            ),
        },
    },
    "JTAG-PROBE": {
        "about": "JTAG debug probe on the developer PC",
        "connectors": {
            "J1": box(
                "IDC10",
                "JTAG debug",
                "ICD-FS-EGSE",
                {
                    1: sig("JTAG_VREF", "signal", "3V3", "in", "Target reference sense"),
                    2: sig("JTAG_TMS", "signal", "3V3", "out", "JTAG mode select"),
                    3: GND,
                    4: sig("JTAG_TCK", "signal", "3V3", "out", "JTAG clock"),
                    5: GND,
                    6: sig("JTAG_TDO", "signal", "3V3", "in", "JTAG data out of the target"),
                    8: sig("JTAG_TDI", "signal", "3V3", "out", "JTAG data into the target"),
                    9: GND,
                    10: sig("JTAG_NRST", "signal", "3V3", "out", "Debug reset"),
                },
            ),
        },
    },
}


def wv_connector(ctype: str, signals: dict[Any, Any]) -> dict[Any, Any]:
    t, sub, n, _rows, pid, _contact, _term = TYPES[ctype]
    c: dict[Any, Any] = {"type": t}
    if sub:
        c["subtype"] = sub
    c["pn"] = pid
    c["manufacturer"] = "EXAMPLE"
    c["mpn"] = PARTS[pid]["part_number"]
    c["pins"] = list(range(1, n + 1))
    c["pinlabels"] = [signals[p]["label"] if p in signals else "" for p in range(1, n + 1)]
    return c


def pin_entry(s: dict[Any, Any]) -> dict[Any, Any]:
    d = {}
    if s["direction"]:
        d["direction"] = s["direction"]
    d["level"] = s["level"]
    d["role"] = s["role"]
    d["function"] = s["function"]
    for key in ("description", "notes"):
        if s.get(key):
            d[key] = s[key]
    return d


# The connector of the device itself (the box side): its type and gender, the mate of the
# harness connector. The team's own words; "not gendered" for screw terminals.
BOX_SIDE = {
    "IDC10": ("Box header 2x5", "male"),
    "TB3": ("Screw terminal block 3-way", "not gendered"),
    "TB4": ("Screw terminal block 4-way", "not gendered"),
}
OPPOSITE = {"male": "female", "female": "male"}


def box_side(ctype: str) -> tuple[str, str]:
    if ctype in BOX_SIDE:
        return BOX_SIDE[ctype]
    t, sub = TYPES[ctype][0], TYPES[ctype][1]
    return t, OPPOSITE[sub]


def box_meta(ctype: str, b: dict[Any, Any]) -> dict[Any, Any]:
    btype, bgender = box_side(ctype)
    return {
        "interface": b["interface"],
        "icd_doc": f"{b['icd']} (EXAMPLE)",
        "icd_version": "3",
        "icd_link": f"icd/{b['icd']}-3.pdf (EXAMPLE)",
        "box_type": btype,
        "box_gender": bgender,
        **part_fields(ctype),
        **({"pigtail": b["pigtail"]} if b.get("pigtail") else {}),
    }


DEPTH = {
    "DS09F": 9.5,
    "DS09M": 9.5,
    "DS15F": 9.5,
    "DS15M": 9.5,
    "DS25M": 9.5,
    "3W3F": 12.0,
    "3W3M": 12.0,
    "MD09F": 6.0,
    "MD09M": 6.0,
    "MD15F": 6.0,
    "SPW": 6.0,
    "SMA": 8.0,
    "N": 15.0,
    "TB3": 10.0,
    "TB4": 10.0,
    "IDC10": 4.5,
}


def part_fields(ctype: str) -> dict[Any, Any]:
    """The part fields of a connector of this type (the same in the library and the harness)."""
    rows, pid = TYPES[ctype][3], TYPES[ctype][4]
    return {
        "part_id": pid,
        "manufacturer": "EXAMPLE",
        "depth_mm": DEPTH[ctype],
        "length_to": "rear",
        "max_mating_cycles": 500,
        "rows": rows,
    }


def write_library() -> None:
    for name, dev in DEVICES.items():
        conns = {}
        metas = {}
        pins = {}
        for cid, b in dev["connectors"].items():
            conns[cid] = wv_connector(b["ctype"], b["signals"])
            metas[cid] = box_meta(b["ctype"], b)
            pins[cid] = {str(p): pin_entry(s) for p, s in sorted(b["signals"].items())}
        yml = {"connectors": conns, "connections": [[c] for c in conns]}
        write(
            LIB / f"{name}.yml",
            f"# EXAMPLE: the box connectors of the device {name}: {dev['about']}. "
            "It is not a real design.\n" + dump(yml),
        )
        write(
            LIB / f"{name}.meta.yaml",
            "# EXAMPLE data only. It is not a real design.\n"
            + dump_meta({"connectors": metas, "pins": pins}),
        )


# ---- harnesses ----------------------------------------------------------------------------------

HARNESSES: list[dict[Any, Any]] = []


# The measured mass of each bench cable (EXAMPLE values; harness field "Mass measured", R74).
MEASURED_G = {
    "W201": 96.5,
    "W202": 88.0,
    "W203": 61.5,
    "W204": 54.0,
    "W205": 47.5,
    "W206": 112.0,
    "W207": 39.5,
}


def harness_fields(h: dict[str, Any]) -> dict[str, Any]:
    """The own fields of a harness (`harness_fields` of config/types.json, roadmap R74): a
    serial number for each, the cable maker of a flatsat harness, the measured mass of a bench
    cable."""
    out: dict[str, Any] = {"Serial number": f"FS-{h['name']}-001 (EXAMPLE)"}
    if h["kind"] == "Flatsat":
        out["Cable maker"] = "EXAMPLE cable shop"
    if h["kind"] == "Bench":
        out["Mass measured"] = MEASURED_G[h["name"]]
    return out


def harness(**h: Any) -> None:
    HARNESSES.append(h)


# end: ("box", device, connector), ("inline", id, ctype, signals, mates_harness, mates_connector)
#      or ("node", id, "SJ2x2" | "SPL"): a solder joint or a splice in the harness
# cable: id, type, gauge, length, wires [(colour, part, emc, twisted)], shield part, category,
#        sets [(from end, from pins, to end, to pins)]


def dev_end(device: str, cid: str) -> tuple[str, str, str]:
    return ("box", device, cid)


def cable(
    cid: str,
    ctype: str,
    gauge: str,
    length: float,
    wires: list[tuple[str, str]],
    sets: list[tuple[Any, ...]],
    shield: str | None = None,
    bundle: bool = False,
    pn: str | None = None,
    wire_reqs: list[int] | None = None,
    twisted: dict[int, str] | None = None,
    emc: str = "PWR",
    notes: dict[int, str] | None = None,
    shield_pins: dict[str, str] | None = None,
    accessories: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "notes": notes or {},
        "shield_pins": shield_pins or {},
        "accessories": accessories or [],
        "id": cid,
        "type": ctype,
        "gauge": gauge,
        "length": length,
        "wires": wires,
        "sets": sets,
        "shield": shield,
        "bundle": bundle,
        "pn": pn,
        "wire_reqs": wire_reqs or [],
        "twisted": twisted or {},
        "emc": emc,
    }


def pw(n_pairs: int, part: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for _ in range(n_pairs):
        out += [("RD", part), ("BK", part)]
    return out


def ends(device: str, cid: str) -> str:
    return f"{device}_{cid}"


# Flatsat harnesses (kind Flatsat)
harness(
    name="W101",
    title="W101 power out A: PCDU to OBC and transceiver",
    kind="Flatsat",
    implements=["IF-1", "IF-2"],
    reqs=["REQ-FS-010", "REQ-FS-011"],
    ends=[dev_end("PCDU", "J2"), dev_end("OBC", "J1"), dev_end("TRX", "J1")],
    # the CON sheet as the ICD of the PCDU gives it (R104 TPL-23; Inspector: ICD pin order, CON
    # sheet note, Box connector name/part number): the power pins first, as its pin table
    icd_details={
        "PCDU_J2": {
            "icd_order": ["1", "3", "5", "7"],
            "icd_note": "The ICD names the connector J2 only; the label adds the harness (EXAMPLE)",
            "box_name": "EX-DS15P-BS (EXAMPLE)",
        }
    },
    currents={
        ("PCDU_J2", 1): 0.8,
        ("PCDU_J2", 3): 0.8,
        ("OBC_J1", 1): 0.8,
        ("OBC_J1", 3): 0.8,
        ("PCDU_J2", 5): 1.6,
        ("PCDU_J2", 7): 1.6,
        ("TRX_J1", 1): 1.6,
        ("TRX_J1", 3): 1.6,
    },
    cables=[
        cable(
            "W1",
            "Wire bundle",
            "22 AWG",
            0.6,
            pw(1, "FS-W22"),
            [("PCDU_J2", [1, 3], "OBC_J1", [1, 3])],
            bundle=True,
            twisted={1: "TP1", 2: "TP1"},
        ),
        cable(
            "W2",
            "Wire bundle",
            "22 AWG",
            0.9,
            pw(1, "FS-W22"),
            [("PCDU_J2", [5, 7], "TRX_J1", [1, 3])],
            bundle=True,
            twisted={1: "TP2", 2: "TP2"},
        ),
    ],
)
harness(
    name="W102",
    title="W102 power out B: PCDU to ADCS and reaction wheel",
    kind="Flatsat",
    implements=["IF-3", "IF-4"],
    reqs=["REQ-FS-010", "REQ-FS-011"],
    ends=[dev_end("PCDU", "J3"), dev_end("ADCS", "J1"), dev_end("RW1", "J1")],
    currents={
        ("PCDU_J3", 1): 0.5,
        ("PCDU_J3", 3): 0.5,
        ("ADCS_J1", 1): 0.5,
        ("ADCS_J1", 3): 0.5,
        ("PCDU_J3", 5): 1.8,
        ("PCDU_J3", 7): 1.8,
        ("RW1_J1", 1): 1.8,
        ("RW1_J1", 3): 1.8,
    },
    cables=[
        cable(
            "W1",
            "Wire bundle",
            "22 AWG",
            1.1,
            pw(1, "FS-W22"),
            [("PCDU_J3", [1, 3], "ADCS_J1", [1, 3])],
            bundle=True,
            twisted={1: "TP1", 2: "TP1"},
        ),
        cable(
            "W2",
            "Wire bundle",
            "22 AWG",
            1.3,
            pw(1, "FS-W22"),
            [("PCDU_J3", [5, 7], "RW1_J1", [1, 3])],
            bundle=True,
            twisted={1: "TP2", 2: "TP2"},
        ),
    ],
)
harness(
    name="W103",
    title="W103 power: PCDU to camera",
    kind="Flatsat",
    implements=["IF-5"],
    reqs=["REQ-FS-010", "REQ-FS-011"],
    ends=[dev_end("PCDU", "J4"), dev_end("CAMERA", "J1")],
    currents={
        ("PCDU_J4", 1): 1.2,
        ("PCDU_J4", 3): 1.2,
        ("CAMERA_J1", 1): 1.2,
        ("CAMERA_J1", 3): 1.2,
    },
    cables=[
        cable(
            "W1",
            "Wire bundle",
            "22 AWG",
            1.4,
            pw(1, "FS-W22"),
            [("PCDU_J4", [1, 3], "CAMERA_J1", [1, 3])],
            bundle=True,
            twisted={1: "TP1", 2: "TP1"},
        )
    ],
)
STP3 = [("WH", "FS-STP24"), ("BU", "FS-STP24"), ("BK", "FS-STP24")]
# C1 starts at the factory pigtail of OBC_J2 (R94): the leads of its pins 7, 2 and 3 are blue,
# brown and red by MIL-STD-681 (Apply pigtail colours on OBC_J2 makes them so)
PIGTAIL3 = [("BU", "FS-STP24"), ("BN", "FS-STP24"), ("RD", "FS-STP24")]
harness(
    name="W104",
    title="W104 CAN bus: OBC to PCDU to ADCS (daisy chain)",
    kind="Flatsat",
    implements=["IF-6", "IF-7"],
    reqs=["REQ-FS-020"],
    # the bench splices the factory leads of the ADCS pigtail to C2: the wires keep the colours
    # of the team, and the harness sheet prints the lead colours next to them (TPL-04)
    pigtail_splices=["ADCS_J2"],
    # and cuts those leads to this length first (R111; an EXAMPLE value, typed in the Inspector)
    pigtail_lengths={"ADCS_J2": "150 mm"},
    ends=[
        dev_end("OBC", "J2"),
        dev_end("PCDU", "J5"),
        dev_end("PCDU", "J6"),
        dev_end("ADCS", "J2"),
    ],
    cables=[
        cable(
            "C1",
            "Shielded twisted pair + ground",
            "24 AWG",
            0.7,
            PIGTAIL3,
            [("OBC_J2", [7, 2, 3], "PCDU_J5", [7, 2, 3])],
            shield="FS-STP24-S",
            pn="EX-CBL-STP24-3",
            wire_reqs=[1, 2],
            twisted={1: "TP1", 2: "TP1"},
            emc="DATA",
        ),
        cable(
            "C2",
            "Shielded twisted pair + ground",
            "24 AWG",
            0.9,
            STP3,
            [("PCDU_J6", [7, 2, 3], "ADCS_J2", [7, 2, 3])],
            shield="FS-STP24-S",
            pn="EX-CBL-STP24-3",
            wire_reqs=[1, 2],
            twisted={1: "TP1", 2: "TP1"},
            emc="DATA",
        ),
    ],
)
STP5 = [
    ("WH", "FS-STP24"),
    ("BU", "FS-STP24"),
    ("WH", "FS-STP24"),
    ("BU", "FS-STP24"),
    ("BK", "FS-STP24"),
]
harness(
    name="W105",
    title="W105 RS422 TM/TC: OBC to transceiver",
    kind="Flatsat",
    implements=["IF-8"],
    reqs=["REQ-FS-030"],
    ends=[dev_end("OBC", "J3"), dev_end("TRX", "J2")],
    cables=[
        cable(
            "C1",
            "Shielded twisted pairs + ground",
            "24 AWG",
            0.8,
            STP5,
            [("OBC_J3", [1, 2, 3, 4, 5], "TRX_J2", [3, 4, 1, 2, 5])],
            shield="FS-STP24-S",
            pn="EX-CBL-STP24-5",
            twisted={1: "TP1", 2: "TP1", 3: "TP2", 4: "TP2"},
            emc="DATA",
        )
    ],
)
harness(
    name="W106",
    title="W106 RS422 wheel data: ADCS to reaction wheel",
    kind="Flatsat",
    implements=["IF-9"],
    reqs=["REQ-FS-031"],
    ends=[dev_end("ADCS", "J3"), dev_end("RW1", "J2")],
    cables=[
        cable(
            "C1",
            "Shielded twisted pairs + ground",
            "24 AWG",
            0.5,
            STP5,
            [("ADCS_J3", [1, 2, 3, 4, 5], "RW1_J2", [3, 4, 1, 2, 5])],
            shield="FS-STP24-S",
            pn="EX-CBL-STP24-5",
            twisted={1: "TP1", 2: "TP1", 3: "TP2", 4: "TP2"},
            emc="DATA",
        )
    ],
)
SPWW = [
    ("WH", "FS-SPW26"),
    ("BU", "FS-SPW26"),
    ("WH", "FS-SPW26"),
    ("BU", "FS-SPW26"),
    ("WH", "FS-SPW26"),
    ("BU", "FS-SPW26"),
    ("WH", "FS-SPW26"),
    ("BU", "FS-SPW26"),
    ("GY", "FS-SPW26"),
]
harness(
    name="W107",
    title="W107 SpaceWire: OBC to camera",
    kind="Flatsat",
    implements=["IF-10"],
    reqs=["REQ-FS-040"],
    ends=[dev_end("OBC", "J4"), dev_end("CAMERA", "J2")],
    cables=[
        cable(
            "C1",
            "SpaceWire cable",
            "26 AWG",
            1.2,
            SPWW,
            # OBC DOUT -> CAMERA DIN, SOUT -> SIN and back, inner shields 3 - 3
            [("OBC_J4", [9, 5, 8, 4, 1, 6, 2, 7, 3], "CAMERA_J2", [1, 6, 2, 7, 9, 5, 8, 4, 3])],
            shield="FS-SPW-S",
            pn="EX-CBL-SPW",
            twisted={
                1: "TP1",
                2: "TP1",
                3: "TP2",
                4: "TP2",
                5: "TP3",
                6: "TP3",
                7: "TP4",
                8: "TP4",
            },
            emc="DATA",
        )
    ],
)

# Bench cables (kind Bench, the project's own harness kind)
harness(
    name="W201",
    title="W201 bench: solar array simulator to PCDU, with remote sense",
    kind="Bench",
    implements=["IF-12"],
    reqs=["REQ-FS-060", "REQ-FS-090"],
    ends=[dev_end("SAS", "OUT"), ("node", "S1", "SJ2x2"), dev_end("PCDU", "J7")],
    currents={
        ("SAS_OUT", 1): 2.0,
        ("SAS_OUT", 2): 0.0,  # a sense input carries no load current
        ("SAS_OUT", 4): 2.0,
        ("S1", "IN1"): 2.0,
        ("S1", "IN2"): 0.0,
        ("S1", "OUT1"): 1.0,  # +SA on two contacts of J7
        ("S1", "OUT2"): 1.0,
        ("PCDU_J7", 1): 1.0,
        ("PCDU_J7", 5): 1.0,
        ("PCDU_J7", 3): 2.0,
    },
    cables=[
        cable(
            "W1",
            "Wire bundle",
            "0.75 mm2",
            2.5,
            [("RD", "FS-W075"), ("OG", "FS-W075"), ("BK", "FS-W075")],
            [("SAS_OUT", [1, 2], "S1", ["IN1", "IN2"]), ("SAS_OUT", [4], "PCDU_J7", [3])],
            bundle=True,
            twisted={1: "TP1", 3: "TP1"},
            notes={2: "Remote sense: joined to +SA at the solder joint S1 (EXAMPLE)"},
        ),
        cable(
            "W2",
            "Wire bundle",
            "0.75 mm2",
            0.1,
            [("RD", "FS-W075"), ("RD", "FS-W075")],
            [("S1", ["OUT1", "OUT2"], "PCDU_J7", [1, 5])],
            bundle=True,
        ),
    ],
    contact_override={"SAS_OUT": "FS-FER075"},
    # the bench plans this cable from the simulator: its end is near, as the inputs of S1 say
    plan_sides={"SAS_OUT": "near"},
    waivers=[
        (
            "wire-signal-mismatch",
            "S1",
            "The remote sense line is joined to +SA at the solder joint S1 on purpose (EXAMPLE)",
        ),
    ],
    # the change register of the harness (R110): Design > Change register…
    changes=[
        {
            "version": "SV001",
            "date": "2026-12-15",
            "by": "EXAMPLE AIT lead",
            "text": "First issue for the flatsat (EXAMPLE)",
            "revision": "A",
            "sheets": "all",
        },
        {
            "version": "SV002",
            "date": "2026-12-19",
            "by": "EXAMPLE AIT lead",
            "text": "Remote sense line joined to +SA at the solder joint S1 (EXAMPLE)",
            "revision": "A",
        },
    ],
    layout={"SAS_OUT": (40, 80), "S1": (420, 60), "PCDU_J7": (700, 80)},
)
harness(
    name="W202",
    title="W202 bench: battery simulator to breakout box",
    kind="Bench",
    implements=["IF-13"],
    reqs=["REQ-FS-061", "REQ-FS-090"],
    ends=[dev_end("BATSIM", "OUT"), dev_end("BOB", "J1")],
    currents={
        ("BATSIM_OUT", 1): 4.0,
        ("BATSIM_OUT", 3): 4.0,
        ("BOB_J1", 1): 4.0,
        ("BOB_J1", 3): 4.0,
    },
    cables=[
        cable(
            "W1",
            "Wire bundle",
            "18 AWG",
            2.0,
            pw(1, "FS-W18"),
            [("BATSIM_OUT", [1, 3], "BOB_J1", [1, 3])],
            bundle=True,
            twisted={1: "TP1", 2: "TP1"},
        )
    ],
)
harness(
    name="W203",
    title="W203 bench: breakout box to PCDU battery input",
    kind="Bench",
    implements=["IF-14"],
    reqs=["REQ-FS-061", "REQ-FS-090"],
    ends=[dev_end("BOB", "J2"), dev_end("PCDU", "J8")],
    currents={("BOB_J2", 1): 4.0, ("BOB_J2", 3): 4.0, ("PCDU_J8", 1): 4.0, ("PCDU_J8", 3): 4.0},
    cables=[
        cable(
            "W1",
            "Wire bundle",
            "18 AWG",
            1.5,
            pw(1, "FS-W18"),
            [("BOB_J2", [1, 3], "PCDU_J8", [1, 3])],
            bundle=True,
            twisted={1: "TP1", 2: "TP1"},
        )
    ],
)

# The umbilical pair at the table bracket (inline connectors W204 P2 <-> W205 J1): the pin names
# of the OBC's ICD.
UMB = {
    1: sig("UMB_TM_OUT+", "signal", "RS422", None, "Umbilical TM +"),
    2: sig("UMB_TM_OUT-", "signal", "RS422", None, "Umbilical TM -"),
    3: sig("UMB_TC_IN+", "signal", "RS422", None, "Umbilical TC +"),
    4: sig("UMB_TC_IN-", "signal", "RS422", None, "Umbilical TC -"),
    6: sig("OBC_RESET", "signal", "3V3", None, "OBC reset"),
    7: GND,
    8: GND,
}
# the direction of each inline pin, seen from the harness that holds it (a pass-through)
UMB_DIR_EGSE_SIDE = {1: "out", 2: "out", 3: "in", 4: "in", 6: "in"}  # W204 P2: toward the SCOE
UMB_DIR_OBC_SIDE = {1: "in", 2: "in", 3: "out", 4: "out", 6: "out"}  # W205 J1: toward the OBC
STP7 = STP5[:4] + [("BK", "FS-STP24"), ("BK", "FS-STP24"), ("YE", "FS-STP24")]
harness(
    name="W204",
    title="W204 bench umbilical: check-out EGSE to table bracket",
    kind="Bench",
    implements=["IF-15"],
    reqs=["REQ-FS-070", "REQ-FS-090"],
    ends=[dev_end("SCOE", "J1"), ("inline", "P2", "DS15M", UMB, UMB_DIR_EGSE_SIDE, "W205", "J1")],
    cables=[
        cable(
            "C1",
            "Shielded twisted pairs + 3 wires",
            "24 AWG",
            3.0,
            STP7,
            # the one GND pin of the SCOE feeds both GND pins of the bracket (shared: true)
            [("SCOE_J1", [1, 14, 3, 16, 7, 7, 5], "P2", [1, 2, 3, 4, 7, 8, 6])],
            shield="FS-STP24-S",
            pn="EX-CBL-STP24-7",
            twisted={1: "TP1", 2: "TP1", 3: "TP2", 4: "TP2"},
            emc="DATA",
            shield_pins={"a": "13"},
        )
    ],
    shared={("SCOE_J1", 7)},
    currents={("SCOE_J1", 7): 0.04},
    conn_reqs={"P2": ["REQ-FS-070"]},
    conn_notes={"P2": "Mounted on the table bracket; mates W205 J1 (EXAMPLE)"},
)
harness(
    name="W205",
    title="W205 umbilical: table bracket to OBC",
    kind="Bench",
    implements=["IF-15"],
    reqs=["REQ-FS-070"],
    ends=[("inline", "J1", "DS15F", UMB, UMB_DIR_OBC_SIDE, "W204", "P2"), dev_end("OBC", "J5")],
    cables=[
        cable(
            "C1",
            "Shielded twisted pairs + 3 wires",
            "24 AWG",
            0.8,
            STP7,
            [("J1", [1, 2, 3, 4, 7, 8, 6], "OBC_J5", [1, 2, 3, 4, 7, 8, 6])],
            shield="FS-STP24-S",
            pn="EX-CBL-STP24-7",
            twisted={1: "TP1", 2: "TP1", 3: "TP2", 4: "TP2"},
            emc="DATA",
            shield_pins={"b": "15"},
        )
    ],
    conn_reqs={"J1": ["REQ-FS-070"]},
)
RIB = [("GY", "FS-RIB28")] * 5 + [("GY", "FS-RIB28")] + [("BK", "FS-RIB28")] * 3
harness(
    name="W206",
    title="W206 bench: JTAG probe to OBC debug port",
    kind="Bench",
    implements=["IF-16"],
    reqs=["REQ-FS-080", "REQ-FS-090"],
    ends=[dev_end("JTAG-PROBE", "J1"), ("node", "SP1", "SPL"), dev_end("OBC", "DBG")],
    currents={("SP1", 1): 0.03, ("OBC_DBG", 8): 0.03},
    cables=[
        cable(
            "W1",
            "Flat ribbon cable 9-way",
            "28 AWG",
            0.3,
            RIB,
            [
                ("JTAG-PROBE_J1", [4, 2, 8, 6, 10, 1], "OBC_DBG", [1, 2, 3, 4, 5, 6]),
                ("JTAG-PROBE_J1", [3, 5, 9], "SP1", [1, 1, 1]),  # the three grounds of the probe
            ],
            pn="EX-RIB28-9",
            emc="DATA",
        ),
        cable(
            "W2",
            "Single wire",
            "26 AWG",
            0.05,
            [("BK", "FS-W26")],
            [("SP1", [1], "OBC_DBG", [8])],
            bundle=True,
            emc="DATA",
        ),
    ],
    waivers=[
        ("FS-RIB28", "The ribbon cable is for the lab bench only; it never flies (EXAMPLE)"),
        ("FS-IDC10-F", "The IDC socket of the debug probe is lab equipment (EXAMPLE)"),
    ],
    layout={"JTAG-PROBE_J1": (40, 60), "SP1": (420, 300), "OBC_DBG": (700, 60)},
)
harness(
    name="W207",
    title="W207 bench: transceiver RF port to RF test set",
    kind="Bench",
    implements=["IF-11"],
    reqs=["REQ-FS-050", "REQ-FS-090"],
    ends=[dev_end("TRX", "J3"), dev_end("RF-TESTER", "RF1")],
    cables=[
        cable(
            "C1",
            "Coax RG316",
            "26 AWG",
            1.5,
            [("BN", "FS-RG316")],
            [("TRX_J3", [1], "RF-TESTER_RF1", [1])],
            shield="FS-RG316-S",
            pn="EX-RG316",
            emc="RF",
            accessories=[
                {
                    "type": "Heat-shrink marker sleeve",
                    "qty": 2,
                    "pn": "EX-HS-MARK",
                    "manufacturer": "EXAMPLE",
                    "mpn": "EX-M-HS-MARK",
                    "part_id": "FS-HS-MARK",  # the sidecar: Part of the Accessories table
                }
            ],
        )
    ],
)


# The current of a signal pin by its level (fictitious EXAMPLE values), and the strip length of a
# wire end by the termination of its pin.
SIGNAL_CURRENT = {"RS422": 0.02, "CAN": 0.06, "LVDS": 0.004, "3V3": 0.01, "RF": 0.15}
STRIP = {"crimp": 4.0, "solder": 3.0, "ferrule": 10.0, "IDC": 0.0}
STRIP_BY_TYPE = {"MD09F": 3.0, "MD09M": 3.0, "MD15F": 3.0, "SPW": 3.0, "3W3F": 6.5, "3W3M": 6.5}


def strip_of(ctype: str) -> float:
    return STRIP_BY_TYPE.get(ctype, STRIP[TYPES[ctype][6]])


LOGO = "logo/example-logo.png"  # an invented placeholder logo, never a real company logo
METADATA = {
    "company": f'<img src="{LOGO}" height="40" alt="logo"> EXAMPLE Flatsat Team',
    "description": "A harness of the flatsat example project of Harness Design Studio",
    "notes": "EXAMPLE data only: fictitious parts and values. Not a real design.",
    "authors": {
        "Created": {"name": "EXAMPLE harness designer", "date": "2026-12-15"},
        "Checked": {"name": "EXAMPLE AIT lead", "date": "2026-12-16"},
    },
    "template": {"name": "din-6771", "sheetsize": "A3"},
}


def _end_id(e: tuple[Any, ...]) -> str:
    return ends(e[1], e[2]) if e[0] == "box" else str(e[1])


def _end_type(e: tuple[Any, ...]) -> str:
    return str(DEVICES[e[1]]["connectors"][e[2]]["ctype"] if e[0] == "box" else e[2])


def _pin_current(
    h: dict[Any, Any], hid: str, p: Any, s: dict[Any, Any] | None, signals: dict[Any, Any]
) -> float | None:
    cur: float | None = h.get("currents", {}).get((hid, p))
    if cur is not None or s is None:
        return cur
    cur = SIGNAL_CURRENT.get(s["level"])
    if cur is None and s["role"] in ("ground", "shield"):
        # the return of the signals of the connector, or no current (a shield)
        others = [
            SIGNAL_CURRENT.get(x["level"], 0) for x in signals.values() if x["role"] == "signal"
        ]
        cur = 0.0 if s["role"] == "shield" else max(others)
    return cur


def _connector(
    h: dict[Any, Any], e: tuple[Any, ...], wired: set[Any]
) -> tuple[dict[Any, Any], dict[Any, Any], dict[Any, Any]]:
    """The WireViz connector, its sidecar record and its pin records."""
    hid, ctype = _end_id(e), _end_type(e)
    t, sub, _n, _rows, pid, contact, term = TYPES[ctype]
    if e[0] == "node":  # a joint or a splice: the part of Insert > Add solder joint / Add splice
        if ctype == "SPL":
            conn: dict[Any, Any] = {"style": "simple", "type": t}
            pins: list[Any] = [1]
            m: dict[Any, Any] = {}
        else:
            conn = {"type": t, "pins": JOINT_PINS}
            pins = JOINT_PINS
            m = {"joint": True}
        conn.update(pn=pid, manufacturer="EXAMPLE", mpn=PARTS[pid]["part_number"])
        m["part_id"] = pid
        m["length_to"] = "rear"  # the wire lengths run to the joint itself
        pmeta = {}
        for p in pins:
            d = {"current_a": _pin_current(h, hid, p, None, {}), "termination": term}
            pmeta[str(p)] = d
        return conn, m, pmeta
    if e[0] == "box":
        device, cid = e[1], e[2]
        b = DEVICES[device]["connectors"][cid]
        conn = wv_connector(ctype, b["signals"])
        entry = device if len(DEVICES[device]["connectors"]) == 1 else f"{device}:{cid}"
        m = {"mates_device": device, "mates_connector": cid, "library": entry}
        if entry in LIB_HASHES:
            m["library_hash"] = LIB_HASHES[entry]
            m["library_sections"] = LIB_SECTIONS[entry]
        m.update(box_meta(ctype, b))
        # the header of the CON sheet of the plan (R103): where its pinout was copied from and
        # when it was last brought up to date (Inspector: CON sheet copied from, last update)
        m["icd_copied_from"] = f"{b['icd']} pinout table (EXAMPLE)"
        m["icd_updated"] = CHECKED_ON
        m.update(h.get("icd_details", {}).get(hid, {}))
        signals, dirs = b["signals"], None
    else:
        _, _hid, _ct, signals, dirs, mh, mc = e
        conn = wv_connector(ctype, signals)
        m = {
            "mates_harness": mh,
            "mates_connector": mc,
            "icd_doc": "ICD-FS-UMB (EXAMPLE)",
            "icd_version": "3",
            "icd_link": "icd/ICD-FS-UMB-3.pdf (EXAMPLE)",
            **part_fields(ctype),
        }
    if hid in h.get("conn_reqs", {}):
        m["reqs"] = h["conn_reqs"][hid]
    if hid in h.get("conn_notes", {}):
        conn["notes"] = h["conn_notes"][hid]
    if hid in h.get("plan_sides", {}):  # the end in the plan and the overview (TPL-01)
        m["plan_side"] = h["plan_sides"][hid]
    if hid in h.get("pigtail_splices", ()):  # the factory leads spliced to the wires (TPL-04)
        m["pigtail_splice"] = True
    if hid in h.get("pigtail_lengths", {}):  # the length the leads are cut to (R111)
        m["pigtail_length"] = h["pigtail_lengths"][hid]
    contact = h.get("contact_override", {}).get(hid, contact)
    pmeta = {}
    for p, s in sorted(signals.items()):
        d = pin_entry(s)
        if dirs is not None and p in dirs:
            d = {"direction": dirs[p], **d}
        if p in wired:
            cur = _pin_current(h, hid, p, s, signals)
            if cur is not None:
                d["current_a"] = cur
            d["termination"] = term
            if contact:
                d["contact_part"] = contact
        if (hid, p) in h.get("shared", ()):
            d["shared"] = True
        pmeta[str(p)] = d
    return conn, m, pmeta


def harness_files(h: dict[Any, Any]) -> tuple[str, dict[Any, Any]]:
    bench = h["kind"] == "Bench"
    wired = {
        (end, p)
        for c in h["cables"]
        for s in c["sets"]
        for (end, ps) in ((s[0], s[1]), (s[2], s[3]))
        for p in ps
    }
    conns: dict[Any, Any] = {}
    cmeta: dict[Any, Any] = {}
    pmeta: dict[Any, Any] = {}
    for e in h["ends"]:
        hid = _end_id(e)
        conn, m, pins = _connector(h, e, {p for (end, p) in wired if end == hid})
        if bench:  # the labels of the bench cables are written in the sidecar (kinds/Bench)
            where = f"{e[1]}/{e[2]}" if e[0] == "box" else hid
            m = {"label": f"EGSE {h['name']}/{where}", **m}
        conns[hid] = conn
        cmeta[hid] = m
        pmeta[hid] = pins
    ctypes = {_end_id(e): _end_type(e) for e in h["ends"]}
    cables: dict[Any, Any] = {}
    wmeta: dict[Any, Any] = {}
    ameta: dict[Any, Any] = {}  # the sidecar records of the accessories (R146)
    connections = []
    for c in h["cables"]:
        n = len(c["wires"])
        cab: dict[Any, Any] = {}
        if c["bundle"]:
            cab["category"] = "bundle"
        cab["type"] = c["type"]
        if c["pn"]:
            cab["pn"] = c["pn"]
            cab["manufacturer"] = "EXAMPLE"
            cab["mpn"] = c["pn"].replace("EX-", "EX-M-")
        elif c["bundle"] and n == 1:  # one wire: one value each, as the Inspector writes it
            cab["pn"] = c["wires"][0][1]
            cab["manufacturer"] = "EXAMPLE"
            cab["mpn"] = PARTS[c["wires"][0][1]]["part_number"]
        elif c["bundle"]:  # a bundle: each wire is a part of its own in the BOM
            cab["pn"] = [w[1] for w in c["wires"]]
            cab["manufacturer"] = ["EXAMPLE"] * len(c["wires"])
            cab["mpn"] = [PARTS[w[1]]["part_number"] for w in c["wires"]]
        cab["wirecount"] = n
        colours = [w[0] for w in c["wires"]]
        if all(colours):
            cab["colors"] = colours
        cab["gauge"] = c["gauge"]
        cab["length"] = c["length"]
        cab["length_unit"] = "m"
        if c["shield"]:
            cab["shield"] = True
        if c["accessories"]:
            cab["additional_components"] = [
                {k: v for k, v in a.items() if k != "part_id"} for a in c["accessories"]
            ]
            rows = {
                str(i): {"part_id": a["part_id"]}
                for i, a in enumerate(c["accessories"], start=1)
                if a.get("part_id")
            }
            if rows:
                ameta[c["id"]] = rows
        cables[c["id"]] = cab
        wires = {}
        wire_no = 0
        strips = {}
        for frm, fps, to, tps in c["sets"]:
            nums = list(range(wire_no + 1, wire_no + 1 + len(fps)))
            wire_no += len(fps)
            connections.append([{frm: fps}, {c["id"]: nums}, {to: tps}])
            for k in nums:
                strips[k] = (strip_of(ctypes[frm]), strip_of(ctypes[to]))
        assert wire_no == n, (h["name"], c["id"])
        for i, (_col, pid) in enumerate(c["wires"], start=1):
            w = {
                "part_id": pid,
                "label": f"{h['name']}-{c['id']}-{i}",
                "emc_class": c["emc"],
                "strip_a_mm": strips[i][0],
                "strip_b_mm": strips[i][1],
            }
            if i in c["twisted"]:
                w["twisted_group"] = c["twisted"][i]
            if i in c["wire_reqs"]:
                w["reqs"] = ["REQ-FS-021"]
            if i in c["notes"]:
                w["note"] = c["notes"][i]
            wires[str(i)] = w
        if c["shield"]:
            s = {
                "part_id": c["shield"],
                "shield_end_a": "backshell_360",
                "shield_end_b": "backshell_360",
            }
            for end, pin in sorted(c["shield_pins"].items()):
                s[f"shield_pin_{end}"] = pin
            wires["s"] = s
        wmeta[c["id"]] = wires
    yml = {
        "metadata": {
            "title": f"{h['title']} (EXAMPLE)",
            "pn": h["name"],
            **METADATA,
            "revisions": {
                "A": {
                    "date": "2026-12-15",
                    "name": "EXAMPLE",
                    "changelog": "First issue for the flatsat (EXAMPLE)",
                }
            },
        },
        "connectors": conns,
        "cables": cables,
        "connections": connections,
    }
    meta: dict[Any, Any] = {
        "harness": {
            "label": f"{h['name']} (EXAMPLE)",
            "kind": h["kind"],
            "implements": h["implements"],
            "reqs": h["reqs"],
            "fields": harness_fields(h),
        },
        "connectors": cmeta,
        "pins": pmeta,
        "wires": wmeta,
    }
    if ameta:
        meta["accessories"] = ameta
    if h.get("waivers"):
        meta["waivers"] = [
            {
                "rule_id": rule,
                "target": target,
                "reason": reason,
                "finding": FINDINGS.get((h["name"], rule, target)),
                "waived_by": "EXAMPLE AIT lead",
                "waived_on": "2026-12-16",
            }
            for rule, target, reason in waiver_rows(h)
        ]
        for w in meta["waivers"]:
            if w["finding"] is None:
                del w["finding"]
    if h.get("changes"):
        meta["changes"] = [dict(c) for c in h["changes"]]
    if h.get("layout"):
        meta["layout"] = {k: {"x": x, "y": y} for k, (x, y) in h["layout"].items()}
    return dump(yml), meta


FINDINGS: dict[
    Any, Any
] = {}  # (harness, rule, target) -> the text of the waived finding (filled in by a first run)


def waiver_rows(h: dict[str, Any]) -> list[tuple[str, str, str]]:
    """The waivers of a harness as (rule, target, reason): an entry (part, reason) waives
    part-unapproved of the part; an entry (rule, target, reason) any warning."""
    return [
        ("part-unapproved", w[0], w[1]) if len(w) == 2 else (w[0], w[1], w[2])
        for w in h.get("waivers") or []
    ]


PIN_ORDER = (
    "direction", "level", "current_a", "role", "termination", "contact_part", "function",
    "description", "shared", "notes",
)  # fmt: skip


def dump_meta(meta: dict[Any, Any]) -> str:
    """The sidecar: the harness and the connectors in block style, one line per pin and wire."""
    out = ""
    for key, value in meta.items():
        if key in ("pins", "wires"):
            if key == "pins":
                value = {
                    c: {p: {k: d[k] for k in PIN_ORDER if k in d} for p, d in ps.items()}
                    for c, ps in value.items()
                }
            out += yaml.dump(
                {key: value},
                Dumper=Dumper,
                sort_keys=False,
                default_flow_style=None,
                allow_unicode=True,
                width=4096,
            )
        else:  # the harness record (lists in flow style), each connector record in block style
            out += yaml.dump(
                {key: value},
                Dumper=Dumper,
                sort_keys=False,
                default_flow_style=None if key == "harness" else False,
                allow_unicode=True,
                width=100,
            )
    # the pin rows in quotes, as docs/META_FORMAT.md writes them
    return re.sub(r"^(\s+rows: )([^'].*)$", r"\1'\2'", out, flags=re.M)


def write_harnesses(hashes: dict[Any, Any]) -> None:
    for h in HARNESSES:
        yml, meta = harness_files(h)
        for hid, m in meta["connectors"].items():
            if "library" in m and (h["name"], hid) in hashes:
                m["checked_by"] = CHECKED_BY
                m["checked_on"] = CHECKED_ON
                m["checked_sha256"] = hashes[(h["name"], hid)]
        write(
            OUT / f"{h['name']}.yml", f"# EXAMPLE: {h['title']}. It is not a real design.\n" + yml
        )
        write(
            OUT / f"{h['name']}.meta.yaml",
            "# EXAMPLE data only. It is not a real design.\n" + dump_meta(meta),
        )


def compute_hashes() -> dict[Any, Any]:
    from hds.adapter import load_harness
    from hds.drc.build_rules import connector_hash

    out = {}
    for h in HARNESSES:
        view = load_harness(OUT / f"{h['name']}.yml", None, CFG)
        for e in h["ends"]:
            if e[0] == "box":
                hid = ends(e[1], e[2])
                out[(h["name"], hid)] = connector_hash(view, hid)
    return out


def write_json(path: Path, data: dict[Any, Any]) -> None:
    write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


# ---- the parts list, imported as Import parts… does it -------------------------------------------

# The parts that a person marks in the parts list (the approval as written, unverified):
# the debug lead of the bench (W206) uses them, and its sidecar waives the findings.
PARTS["FS-RIB28"]["approval"] = "lab use only"
PARTS["FS-IDC10-F"]["unverified"] = True
PART_COLUMNS = [
    ("Part", "id"),
    ("Category", "category"),
    ("Manufacturer", "manufacturer"),
    ("Part number", "part_number"),
    ("Description", "description"),
    ("Specification", "specification"),
    ("Approval", "approval"),
    ("Mates with", "mates_with"),
    ("Link", "link"),
    ("Crimp tool", "crimp_tool"),
    ("Mass [g]", "mass_g"),
    ("Mass [g/m]", "mass_g_per_m"),
    *[(k, k) for k in (
        "contact_current_a", "rated_voltage_v", "dielectric_withstand_v", "max_temp_c",
        "mating_cycles", "shield_insulated", "conductive_finish", "resistance_ohm_per_km",
    )],
    ("Plan No.", "plan_no"),
    ("Unverified", "unverified"),
]  # fmt: skip


def _cell(v: Any) -> str:
    if v is None:
        return ""
    if v is True:
        return "yes"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


# A connector family of parts.json (R95): the contact rating of every Micro-D connector of the
# flatsat by its MPN, instead of a rating for each contact part (FS-CTMD has none). Design >
# Config and parts…: the key parts.families, the value as JSON, Set.
FAMILY_MICRO_D = {
    "Micro-D (EXAMPLE)": {
        "match": ["EX-MD*", "EX-SPW*"],
        "ratings": {"contact_current_a": 3},
        "description": "EXAMPLE: the Micro-D and SpaceWire Micro-D connectors of the flatsat",
    }
}


# The team's materials list (R98): the default parts that a designer picks before the actual
# part numbers are chosen, marked in its column Default. Invented headings (the real list was
# not available): Item, Type, Description, Default are read, Remark is left out.
MATERIALS_HEADER = ["Item", "Type", "Description", "Default", "Remark"]
MATERIALS = [
    ["FS-GEN-MD09-F", "connector", "Micro-D 9 socket, generic (EXAMPLE)", "yes", "pick first"],
    ["FS-GEN-MD15-F", "connector", "Micro-D 15 socket, generic (EXAMPLE)", "yes", ""],
    ["FS-GEN-W24-RD", "wire", "Wire AWG24 red, generic (EXAMPLE)", "yes", "any approved make"],
    ["FS-GEN-W24-BK", "wire", "Wire AWG24 black, generic (EXAMPLE)", "yes", ""],
]


def write_materials() -> Path:
    """inputs/materials-list.ods: the first visible sheet holds the list. Written with a fixed
    generator text, so that its bytes (and its record in `_imports`) do not change with the
    version of the tool."""
    from hds.ods.odf import Workbook, write_ods
    from hds.ods.table import table_sheet

    sheet = table_sheet(
        "Materials to be used (EXAMPLE)",
        "Materials",
        MATERIALS_HEADER,
        MATERIALS,
        [32.0, 24.0, 80.0, 18.0, 40.0],
    )
    book = Workbook("Materials to be used (EXAMPLE)", (sheet,), generator="EXAMPLE")
    path = INPUTS / "materials-list.ods"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(write_ods(book))
    return path


def write_parts() -> None:
    """inputs/parts-list.csv, then config/parts.json from it with the import of the Workbench
    (Import parts…), then the materials list (inputs/materials-list.ods, its generic parts),
    then the record of the list and the sources typed in the Config window."""
    from hds.config import plan_edits
    from hds.drc.parts import import_parts

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([h for h, _k in PART_COLUMNS])
    for pid, rec in sorted(PARTS.items()):
        flat = {**rec, **rec["ratings"], "id": pid}
        w.writerow([_cell(flat.get(k)) for _h, k in PART_COLUMNS])
    write(INPUTS / "parts-list.csv", buf.getvalue())
    (CFG / "parts.json").unlink(missing_ok=True)
    result = import_parts(INPUTS / "parts-list.csv", CFG)
    assert result.ok, result.problems
    result = import_parts(write_materials(), CFG)
    assert result.ok and result.left_out == ["Remark"], (result.problems, result.left_out)
    plan_edits(
        CFG,
        [
            ("parts._library.name", "Flatsat parts (EXAMPLE)"),
            ("parts._library.version", "1"),
            ("parts._library.source", "EXAMPLE parts list inputs/parts-list.csv"),
            ("parts._library.date", "2026-12-15"),
            ("parts.families", json.dumps(FAMILY_MICRO_D)),
            ("parts.generic_without_part_number", "true"),
            ("parts._sources.FS-RIB28", "EXAMPLE: the lab parts list of the flatsat bench"),
            (
                "parts._sources.FS-IDC10-F",
                "EXAMPLE: the data sheet of the probe maker, not checked",
            ),
        ],
    ).write()


# ---- workmanship references (R97) ----------------------------------------------------------------

# The references of the flatsat bench beyond the profile: its own terminations (config/types.json)
# and the team's limit of wires in one splice or joint. Design > Config and parts…: Write profile
# with nasa-std-8739.4a chosen, then the keys below with their sources, then placeholder false.
WORKMANSHIP_EDITS = [
    ("workmanship.references.IDC", "EXAMPLE WI-07: insulation displacement of the debug leads"),
    ("workmanship._sources.references.IDC", "EXAMPLE: work instruction of the flatsat bench"),
    ("workmanship.references.ferrule", "EXAMPLE WI-08: ferrules in screw terminals"),
    ("workmanship._sources.references.ferrule", "EXAMPLE: work instruction of the flatsat bench"),
    ("workmanship.max_wires_per_joint", "4"),
    ("workmanship._sources.max_wires_per_joint", "EXAMPLE: team practice of the flatsat bench"),
    ("workmanship.placeholder", "false"),
]


def write_workmanship() -> None:
    """config/workmanship.json: the profile nasa-std-8739.4a, written as `config
    --apply-profile` writes it, then the references and the limit of the team."""
    import contextlib

    from hds.cli import main
    from hds.config import plan_edits

    (CFG / "workmanship.json").unlink(missing_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):
        assert main(["config", str(CFG), "--apply-profile", "nasa-std-8739.4a"]) == 0
    plan_edits(CFG, WORKMANSHIP_EDITS).write()


# ---- the other inputs: what the team got from elsewhere and imported ---------------------------


# the letters of the placeholder logo, 5 x 7 cells each ("#" inked): drawn here, so that the
# picture is the same on every machine (a font drawn by FreeType differs between versions)
LOGO_GLYPHS = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".####"),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    " ": (".....",) * 7,
}
LOGO_SIZE = (576, 160)  # pixels; the HTML page shows it 40 high (height="40"), the PDF sharp
# the palette (2 bits a pixel): paper, a light grey, the slate of the words, a muted blue
LOGO_PALETTE = ((255, 255, 255), (214, 218, 225), (52, 62, 80), (46, 110, 170))


def _logo_pixels() -> list[list[int]]:
    """The placeholder logo as palette indexes, row by row: on the left an invented mark (the
    face of a round connector: a ring with a key gap at the top and three pins), on the right
    the words EXAMPLE and PLACEHOLDER LOGO. It reads as a logo on the title frame of a PDF and
    says that it is none (visual audit 10, VIS10-25: the grey box looked like a picture that
    failed to load). Never a real company logo."""
    import math

    w, h = LOGO_SIZE
    px = [[0] * w for _ in range(h)]
    cx, cy, outer, inner = 80.0, 80.0, 62.0, 48.0
    pins = [
        (cx + 24 * math.cos(a), cy + 24 * math.sin(a))
        for a in (-math.pi / 2, math.pi / 6, 5 * math.pi / 6)
    ]
    for y in range(h):
        for x in range(w // 4):
            # four samples a pixel: the colour of the most of them (no shade in between)
            votes = [0, 0, 0, 0]
            for sy in (0.25, 0.75):
                for sx in (0.25, 0.75):
                    fx, fy = x + sx, y + sy
                    r = math.hypot(fx - cx, fy - cy)
                    gap = abs(fx - cx) < 9 and fy < cy  # the key at the top of the ring
                    if inner <= r <= outer and not gap:
                        votes[2] += 1
                    elif any(math.hypot(fx - a, fy - b) <= 10 for a, b in pins):
                        votes[3] += 1
                    elif r < inner:
                        votes[1] += 1
                    else:
                        votes[0] += 1
            px[y][x] = max(range(4), key=lambda i: (votes[i], i))

    def words(text: str, left: int, top: int, cell: int, ink: int) -> None:
        for n, ch in enumerate(text):
            for row, line in enumerate(LOGO_GLYPHS[ch]):
                for col, mark in enumerate(line):
                    if mark != "#":
                        continue
                    x0, y0 = left + (n * 6 + col) * cell, top + row * cell
                    for y in range(y0, y0 + cell):
                        px[y][x0 : x0 + cell] = [ink] * cell

    words("EXAMPLE", 172, 30, 8, 2)  # 56 pixels high
    words("PLACEHOLDER LOGO", 172, 102, 4, 3)  # 28 pixels high
    return px


def write_logo() -> None:
    """The placeholder logo (never a real company logo, `_logo_pixels`): Inspector > Logo... The
    HTML page shows it in its title block and the PDF for print (`export --pdf`, R91) in its
    title frame. The PNG (a palette of four colours, 2 bits a pixel) is written byte by byte
    with stored (uncompressed) deflate blocks, so every zlib gives the same file."""
    import struct
    import zlib

    w, h = LOGO_SIZE
    rows = bytearray()
    for line in _logo_pixels():
        rows += b"\x00"  # no filter
        for x in range(0, w, 4):
            a, b, c, d = line[x : x + 4]
            rows.append(a << 6 | b << 4 | c << 2 | d)
    raw = bytes(rows)
    blocks = bytearray(b"\x78\x01")
    for at in range(0, len(raw), 65535):
        part = raw[at : at + 65535]
        last = 1 if at + 65535 >= len(raw) else 0
        blocks += struct.pack("<BHH", last, len(part), len(part) ^ 0xFFFF) + part
    blocks += struct.pack(">I", zlib.adler32(raw))

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    palette = b"".join(bytes(c) for c in LOGO_PALETTE)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 2, 3, 0, 0, 0))
        + chunk(b"PLTE", palette)
        + chunk(b"IDAT", bytes(blocks))
        + chunk(b"IEND", b"")
    )
    (OUT / "logo" / "example-logo.svg").unlink(missing_ok=True)  # the picture before R91
    (OUT / LOGO).parent.mkdir(parents=True, exist_ok=True)
    (OUT / LOGO).write_bytes(png)


def _label(end: str, pin: Any) -> str:
    for e in next(h for h in HARNESSES if h["name"] == "W104")["ends"]:
        if e[0] == "box" and ends(e[1], e[2]) == end:
            return str(DEVICES[e[1]]["connectors"][e[2]]["signals"][pin]["label"])
    raise KeyError(end)


TEAM_NAMES = {"CAN_H": "CANH", "CAN_L": "CANL"}  # naming.json signal_map, the other way round


def write_icd() -> None:
    """inputs/W104-icd.csv: the CAN bus wire list as the team that drew it names the signals
    (CANH, CANL): Design > Check against ICD… renames them with naming.json."""
    h = next(h for h in HARNESSES if h["name"] == "W104")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["From", "To", "Signal"])
    for c in h["cables"]:
        for frm, fps, to, tps in c["sets"]:
            for a, b in zip(fps, tps, strict=True):
                name = _label(frm, a)
                w.writerow([f"{frm}:{a}", f"{to}:{b}", TEAM_NAMES.get(name, name)])
    write(INPUTS / "W104-icd.csv", buf.getvalue())


def write_block_list() -> None:
    """inputs/blocks-list.csv: rows of Export list as the systems engineer added them in a
    spreadsheet (a second reaction wheel with its power and data links), for Import list… on
    the System tab and blocks import-list (R62). Only the new rows: what the file does not list
    stays, as Remove what the file does not list is off by default."""
    from hds.block_outputs import LIST_COLUMNS

    power = ("Flatsat table > Power", "Flatsat table > AOCS")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(LIST_COLUMNS)
    w.writerow(
        ["", "PCDU", "power unit", power[0], "RW2", "reaction wheel", power[1],
         "28 V power wheel 2", "power", "", "REQ-FS-010", "EXAMPLE second wheel of the SE list"]
    )  # fmt: skip
    w.writerow(
        ["", "ADCS", "attitude control", power[1], "RW2", "reaction wheel", power[1],
         "RS422 wheel 2 data", "data", "", "", ""]
    )  # fmt: skip
    write(INPUTS / "blocks-list.csv", buf.getvalue())


def write_device_table() -> None:
    """inputs/BOB-pinout.csv: the pin table of the breakout box, as Library > Import device…
    reads it (one row per pin). The signal names go under `signal` (the WireViz pin label, which
    Rename signal, the plan and Pins of a link read), the function text under `function`
    (WALKWIN-02: the names under `function` were no signals)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(
        ["connector", "interface", "type", "pin", "signal", "function", "direction", "level"]
    )
    for cid, b in DEVICES["BOB"]["connectors"].items():
        btype, bgender = box_side(b["ctype"])
        for n, (pin, s) in enumerate(sorted(b["signals"].items())):
            first = [cid, b["interface"], f"{btype} {bgender}"] if n == 0 else ["", "", ""]
            row = [pin, s["label"], s["function"] or "", s["direction"] or "", s["level"]]
            w.writerow([*first, *row])
    write(INPUTS / "BOB-pinout.csv", buf.getvalue())


def write_netlist() -> None:
    """inputs/OBC-board.net: a KiCad netlist (version E) of the OBC board, as Library > Import
    from KiCad… reads it with the settings of config/library.json (kicad)."""
    obc = DEVICES["OBC"]["connectors"]
    refs = {cid: (cid if cid.startswith("J") else "J6") for cid in obc}
    comps = []
    nets: dict[str, list[tuple[str, int]]] = {}
    for cid, b in obc.items():
        ref = refs[cid]
        btype, bgender = box_side(b["ctype"])
        comps.append(
            f'    (comp (ref "{ref}")\n'
            f'      (value "{btype} {bgender}")\n'
            f'      (footprint "EXAMPLE:{btype.replace(" ", "_")}_{bgender}")\n'
            f"      (fields\n"
            f'        (field (name "Interface") "{b["interface"]}")\n'
            f'        (field (name "PN") "EX-BOX-{cid}")\n'
            f'        (field (name "Offboard") "yes"))\n'
            f'      (libsource (lib "EXAMPLE") (part "Conn") (description "Connector, EXAMPLE"))\n'
            f'      (sheetpath (names "/") (tstamps "/")))'
        )
        for pin, s in sorted(b["signals"].items()):
            nets.setdefault(s["label"], []).append((ref, pin))
    comps.append(
        '    (comp (ref "J9")\n'
        '      (value "Test points 1x04 (EXAMPLE)")\n'
        '      (footprint "EXAMPLE:TestPoint_1x04")\n'
        "      (fields\n"
        '        (field (name "Interface") "Board test points")\n'
        '        (field (name "Offboard") "no"))\n'
        '      (libsource (lib "EXAMPLE") (part "Conn") (description "Test points, EXAMPLE"))\n'
        '      (sheetpath (names "/") (tstamps "/")))'
    )
    nets.setdefault("GND", []).append(("J9", 1))
    lines = []
    for code, (name, nodes) in enumerate(sorted(nets.items()), start=1):
        lines.append(f'    (net (code "{code}") (name "/{name}") (class "Default")')
        lines += [f'      (node (ref "{r}") (pin "{p}") (pintype "passive"))' for r, p in nodes]
        lines[-1] += ")"
    write(
        INPUTS / "OBC-board.net",
        '(export (version "E")\n'
        "  (design\n"
        '    (source "/EXAMPLE/flatsat_obc.kicad_sch")\n'
        '    (tool "Eeschema 8.0.0")\n'
        '    (sheet (number "1") (name "/") (tstamps "/")\n'
        '      (title_block (title "EXAMPLE flatsat OBC board") (company "EXAMPLE") (rev "A"))))\n'
        "  (components\n" + "\n".join(comps) + ")\n"
        "  (nets\n" + "\n".join(lines) + "))\n",
    )


def write_tool_format() -> None:
    """inputs/tool-format/: a lead of the AIT team's own WireViz tool (pinlevel, pinfunction, the
    parts in a templates file): File > Open imports it."""
    write(
        INPUTS / "tool-format" / "templates" / "flatsat-templates.yaml",
        "# EXAMPLE: the part templates of a team tool. Invented parts, not a real design.\n"
        "connectors:\n"
        "  banana_red: &banana_red\n"
        "    type: 4 mm safety socket, red (EXAMPLE)\n"
        "    pincount: 1\n"
        "    pinlabels: [+BAT]\n"
        "  banana_black: &banana_black\n"
        "    type: 4 mm safety socket, black (EXAMPLE)\n"
        "    pincount: 1\n"
        "    pinlabels: [RTN_BAT]\n"
        "  probe: &probe\n"
        "    type: Multimeter probe pair (EXAMPLE)\n"
        "    pincount: 2\n"
        "    pinlabels: [V, COM]\n"
        "cables:\n"
        "  test_lead: &test_lead\n"
        "    type: Silicone test lead, 1 mm2 (EXAMPLE)\n"
        "    wirecount: 2\n"
        "    gauge: 1 mm2\n"
        "    colors: [RD, BK]\n",
    )
    write(
        INPUTS / "tool-format" / "W208-tool.yaml",
        "# EXAMPLE: a bench lead from the team tool: the battery line test sockets of the\n"
        "# breakout box to a multimeter. Lengths without a unit are in metres in this tool.\n"
        "metadata:\n"
        "  title: 'W208 bench, breakout box test sockets to multimeter (EXAMPLE)'\n"
        "  pn: W208\n"
        "connectors:\n"
        "  BOB +BAT [BOB; TP+]:\n"
        "    <<: *banana_red\n"
        "    pinlevel: [33V]\n"
        "    pinfunction: [Battery line test socket]\n"
        "  BOB RTN [BOB; TP-]:\n"
        "    <<: *banana_black\n"
        "    pinlevel: [0V]\n"
        "    pinfunction: [Battery return test socket]\n"
        "  DMM [DMM; IN]:\n"
        "    <<: *probe\n"
        "    pinlevel: [33V, 0V]\n"
        "    pinfunction: [Voltage input, Common]\n"
        "cables:\n"
        "  W1:\n"
        "    <<: *test_lead\n"
        "    length: 1.0\n"
        "connections:\n"
        "- - BOB +BAT [BOB; TP+]: [1]\n"
        "  - W1: [1]\n"
        "  - DMM [DMM; IN]: [1]\n"
        "- - BOB RTN [BOB; TP-]: [1]\n"
        "  - W1: [2]\n"
        "  - DMM [DMM; IN]: [2]\n",
    )


def waived_findings() -> dict[Any, Any]:
    """The text of each finding that a harness waives, as the rule report gives it."""
    from hds.adapter import load_harness
    from hds.drc import run_drc

    out = {}
    for h in HARNESSES:
        if not h.get("waivers"):
            continue
        view = load_harness(OUT / f"{h['name']}.yml", None, CFG)
        report = run_drc(view)
        wanted = {(rule, target) for rule, target, _reason in waiver_rows(h)}
        for f in [*report.findings, *report.waived]:
            if (f.rule_id, f.target) in wanted:
                out[(h["name"], f.rule_id, f.target)] = f.message
    return out


def library_hashes() -> dict[str, str]:
    """The hash of each entry of the example library, as Add to harness records it."""
    from hds.library import entry_hash, load_library

    return {e.name: entry_hash(e) for e in load_library(LIB).entries}


def library_sections() -> dict[str, dict[str, str]]:
    """The section hashes of each entry of the example library, as Add to harness records them
    (roadmap R147)."""
    from hds.library import entry_sections, load_library

    return {e.name: dict(entry_sections(e)) for e in load_library(LIB).entries}


def generate() -> None:
    write_library()
    LIB_HASHES.clear()
    LIB_HASHES.update(library_hashes())
    LIB_SECTIONS.clear()
    LIB_SECTIONS.update(library_sections())
    write_parts()
    write_workmanship()
    write_logo()
    write_harnesses({})
    hashes = compute_hashes()
    FINDINGS.update(waived_findings())
    write_harnesses(hashes)
    write_icd()
    write_block_list()
    write_device_table()
    write_netlist()
    write_tool_format()


def _point_to(folder: Path) -> None:
    global OUT, LIB, CFG, INPUTS
    OUT, LIB, CFG, INPUTS = folder, folder / "library", folder / "config", folder / "inputs"


def _same(a: Path, b: Path) -> bool:
    """The same bytes, line ends aside: a checkout on Windows may turn LF into CRLF."""
    return a.read_bytes().replace(b"\r\n", b"\n") == b.read_bytes().replace(b"\r\n", b"\n")


def check() -> int:
    """Make the example again in a copy of the folder and compare: 0 when every file is the
    same, else 1 with the files that differ."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "flatsat"
        shutil.copytree(OUT, copy)
        here = OUT
        _point_to(copy)
        generate()
        _point_to(here)
        a = sorted(p.relative_to(here) for p in here.rglob("*") if p.is_file())
        b = sorted(p.relative_to(copy) for p in copy.rglob("*") if p.is_file())
        differ = [str(r) for r in a if r in b and not _same(here / r, copy / r)]
        differ += [f"{r} (new)" for r in b if r not in a]
    for d in differ:
        print(f"differs: {d}")
    return 1 if differ else 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--check"]
    if args:
        ROOT = Path(args[0]).resolve()
        _point_to(ROOT / "src" / "hds" / "examples" / "flatsat")
    if "--check" in sys.argv[1:]:
        sys.exit(check())
    generate()
    print(f"{len(HARNESSES)} harnesses, {len(DEVICES)} devices, {len(PARTS)} parts")
