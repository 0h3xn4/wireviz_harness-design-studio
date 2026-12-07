# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Ground equipment in one step: the templates and the plugs (design of 5.5.0, part E)."""

import hashlib
import json
import re
from pathlib import Path

import pytest

from harness_design_studio.core import ground_equipment as ge
from harness_design_studio.core.commands import apply_ops
from harness_design_studio.core.device_file import device_file_problems
from harness_design_studio.core.edit import EditError
from harness_design_studio.core.integrity import check_integrity
from harness_design_studio.core.model import Project
from harness_design_studio.core.samples import start_project
from harness_design_studio.resources import ground_equipment_path
from tools import build_ground_equipment

_FOUND = ground_equipment_path()
assert _FOUND is not None
FOLDER: Path = _FOUND


def project() -> Project:
    return start_project()


def test_the_files_are_those_the_tool_writes() -> None:
    files = build_ground_equipment.build()
    on_disk = {f.name: f.read_bytes() for f in FOLDER.glob("*.device.json")}
    assert on_disk == files, "run python -m tools.build_ground_equipment"
    assert len(files) == 13


@pytest.mark.parametrize("tid", ge.TEMPLATE_IDS)
def test_every_file_keeps_the_rules_of_a_device_file(tid: str) -> None:
    path = FOLDER / f"{tid}.device.json"
    assert device_file_problems(path.name, json.loads(path.read_bytes())) == []
    unit = json.loads(path.read_bytes())["devices"][0]["unit"]
    assert unit["notes"].startswith(ge.NOTE)  # EXAMPLE pinout
    assert ("Passes through" in unit["notes"]) == (tid in ge.PASS_THROUGH)


def test_the_owner_s_list_is_there() -> None:
    names = dict(ge.template_names())
    for words in (
        "Communication interface tester",
        "Power interface tester",
        "Laboratory power supply",
        "Electronic load",
        "TVAC chamber flange (connector sluice)",
        "Breakout box",
        "Battery simulator",
        "Solar array simulator",
    ):
        assert words in names.values()
    assert ge.find_template("fl") == "FL"
    assert ge.find_template("electronic load") == "ELOAD"
    with pytest.raises(EditError):
        ge.find_template("flux capacitor")


# The pin names of the design, section 5.2 (signal where named, else the pin number).
PINS: dict[str, dict[str, list[str]]] = {
    "CIT": {
        "J1": ["TX+", "TX-", "RX+", "RX-", "GND", "6", "7", "8", "9"],
        "J2": ["CANH", "CANL", "CAN_GND", *map(str, range(4, 10))],
        "J3": ["DIN+", "DIN-", "SIN+", "SIN-", "SHIELD", "SOUT+", "SOUT-", "DOUT+", "DOUT-"],
        "J4": ["A_HI", "A_LO"],
        "J5": ["B_HI", "B_LO"],
        "J6": ["TX", "RX", "GND"],
    },
    "PIT": {
        "J1": [str(n) for n in range(1, 16)],
        "J2": [str(n) for n in range(1, 16)],
        "TP": [str(n) for n in range(1, 16)],
        "SHUNT": ["I1+", "I1-", "I2+", "I2-"],
    },
    "PSU": {
        "J1": ["OUT1+", "OUT1-", "SNS1+", "SNS1-", "PE"],
        "J2": ["OUT2+", "OUT2-", "SNS2+", "SNS2-", "PE"],
        "J3": [str(n) for n in range(1, 10)],
    },
    "ELOAD": {"J1": ["IN+", "IN-", "SNS+", "SNS-", "PE"], "J2": [str(n) for n in range(1, 10)]},
    "BATSIM": {
        "J1": ["OUT+", "OUT-", "SNS+", "SNS-", "PE"],
        "J2": ["T1_A", "T1_B", "T2_A", "T2_B"],
        "J3": [str(n) for n in range(1, 10)],
    },
    "SASIM": {
        "J1": ["SEC1+", "SEC1-", "SEC2+", "SEC2-", "SEC3+", "SEC3-", "SEC4+", "SEC4-"],
        "J2": [str(n) for n in range(1, 10)],
    },
    "SCOPE": {f"CH{n}": ["SIG", "COM"] for n in range(1, 5)},
    "DMM": {"J1": ["HI", "LO", "I"]},
}
COUNTS: dict[str, dict[str, int]] = {
    "BOB": {"J1": 37, "J2": 37, "TP": 37},
    "FL": {"J1O": 37, "J1I": 37, "J2O": 37, "J2I": 37, "J3O": 15, "J3I": 15, "J4O": 9, "J4I": 9},
    "UMB": {"J1O": 61, "J1I": 61},
    "SAVER": {"J1": 37, "J2": 37},
    "PP": {**{f"F{n}": 25 for n in range(1, 5)}, **{f"R{n}": 25 for n in range(1, 5)}},
}


def test_the_pin_names_are_those_of_the_design() -> None:
    assert set(PINS) | set(COUNTS) == set(ge.TEMPLATE_IDS)
    for tid in ge.TEMPLATE_IDS:
        got = {name: pins for name, _what, pins in ge.template_connectors(tid)}
        if tid in PINS:
            assert got == PINS[tid], tid
        else:
            assert {k: len(v) for k, v in got.items()} == COUNTS[tid], tid
            assert all(v == [str(n) for n in range(1, len(v) + 1)] for v in got.values())


def test_the_supply_and_the_load_carry_polarity_and_direction_but_no_value() -> None:
    p = project()
    plan = ge.plan_add_ground(p, "PSU")
    apply_ops(p, plan.ops)
    pins = {x.signal: x for x in p.connectors[f"{plan.unit_id}-J1"].pins}
    assert (pins["OUT1+"].role, pins["OUT1+"].direction) == ("power", "out")
    assert pins["OUT1-"].role == "return" and pins["PE"].role == "ground"
    assert (pins["SNS1+"].role, pins["SNS1+"].direction) == ("signal", "in")
    every = [x for c in p.connectors.values() if c.unit_id == plan.unit_id for x in c.pins]
    assert all(x.current_a is None and x.level is None for x in every)  # PLACEHOLDER: empty
    load = ge.plan_add_ground(p, "ELOAD")
    apply_ops(p, load.ops)
    inp = {x.signal: x for x in p.connectors[f"{load.unit_id}-J1"].pins}
    assert (inp["IN+"].role, inp["IN+"].direction) == ("power", "in")


@pytest.mark.parametrize("tid", ge.TEMPLATE_IDS)
def test_every_template_is_added_in_one_step_with_its_kind_and_pairs(tid: str) -> None:
    p = project()
    before = dict(p.units)
    plan = ge.plan_add_ground(p, tid)
    apply_ops(p, plan.ops)  # one list of ops: one undo step
    assert set(p.units) - set(before) == {plan.unit_id}
    assert plan.unit_id == f"{tid}1"
    unit = p.units[plan.unit_id]
    if tid == "UMB":  # flight hardware with a ground side
        assert unit.kind == "device" and unit.mass_relevant
    else:
        assert unit.kind == "ground_support" and not unit.mass_relevant
    conns = {c.id for c in p.connectors.values() if c.unit_id == plan.unit_id}
    assert len(conns) == len(ge.template_connectors(tid))
    expected = [(f"{tid}1-{a}", f"{tid}1-{b}") for a, b in ge.PASS_THROUGH.get(tid, ())]
    assert plan.pass_through == expected
    assert all(a in conns and b in conns for a, b in plan.pass_through)
    for c in conns:
        part = p.parts[p.connectors[c].part_id]
        assert (
            part.unverified and part.approval == "pending" and "EXAMPLE" in (part.description or "")
        )
    assert not [x for x in check_integrity(p) if plan.unit_id in str(x)]


def test_the_flange_is_the_sluice_with_four_pairs() -> None:
    p = project()
    plan = ge.plan_add_ground(p, "FL", name="Chamber flange A")
    apply_ops(p, plan.ops)
    assert p.units["FL1"].name == "Chamber flange A"
    assert plan.pass_through == [
        ("FL1-J1O", "FL1-J1I"),
        ("FL1-J2O", "FL1-J2I"),
        ("FL1-J3O", "FL1-J3I"),
        ("FL1-J4O", "FL1-J4I"),
    ]
    second = ge.plan_add_ground(p, "FL")  # the next free number; the parts are not made twice
    assert second.unit_id == "FL2"
    assert not [op for op in second.ops if getattr(op, "collection", "") == "parts"]


def test_a_read_only_project_is_refused() -> None:
    p = project()
    p.read_only = True
    with pytest.raises(EditError):
        ge.plan_add_ground(p, "PSU")


# ---- no brand word ------------------------------------------------------------------------------

# Makers of test and laboratory equipment, of bus testers, of connectors and of chambers (one or two
# words each, in lower case), kept as the first 16 hex digits of their SHA-256 so that the repository
# names no brand. A template is generic: none of them may appear in a template file or in the module
# that offers the templates.
BRANDS = frozenset(
    {
        "00fbae3b5551ae04",
        "0bc42ad2893f2c52",
        "1094ef31e36b77ea",
        "11e60b46228a2d84",
        "152cfffad7c2f80f",
        "19e0f50bcf2f6457",
        "1db6483c6ba675e1",
        "26dc28efa03c3c26",
        "2993f8453f06da87",
        "2e4552d936497a45",
        "303183b718421431",
        "32dd3c2ec5dd02a9",
        "3accec05eda0a49a",
        "407647657b8c7a13",
        "45fc051ec2a34843",
        "46869f068ecb821c",
        "49d765a2e4d7bc6d",
        "4b92b77d87ab5167",
        "506b04226735fa85",
        "53f343fbf04ebbcd",
        "554e79e652b29f3a",
        "574aa55ab84435be",
        "5c8411654c2cacac",
        "688fa5fa6ca96d63",
        "6990eaac9a68aa3e",
        "699949a69f87ff18",
        "6b87eb3ec46fe696",
        "6d5976b26bf7d45e",
        "6f24e20080ce4b3e",
        "75f6601332a820de",
        "7625d82f19095a28",
        "78b006a729e1e436",
        "8617d3de9afdba4a",
        "864d02aa853b4699",
        "884c615372ab52e4",
        "8939130ee87a61af",
        "89f2cc9a1e289287",
        "8a8bc5844ece2c19",
        "9e3960b3f8f854ad",
        "9ea2483b344bb5c5",
        "9fdd214866bef947",
        "a0fc26ef424e3a5f",
        "a27f98238d2c1c02",
        "a7872bb14c623dc3",
        "abf36cd32bcc04eb",
        "b0d51c58c8b9c1f4",
        "b491586d982e96ca",
        "b5e5dd909a2330cd",
        "b98de57cfa222e22",
        "bcc08a889a92032a",
        "bf417c88aae840d9",
        "cc6e872950c92039",
        "d08f6b3e84a28689",
        "d391eca65e7176b5",
        "d700e1dd7c1104c9",
        "daf79813ecfbe95e",
        "e081421792c8bedb",
        "e22b56b98e88437e",
        "e8e7f2f5aaf55dae",
        "e922ba855f0224eb",
        "eb18bae81c6b2128",
        "efd9e5fd3971e524",
        "f839bd2a2788a484",
    }
)


def _hash(word: str) -> str:
    return hashlib.sha256(word.encode()).hexdigest()[:16]


def _phrases(text: str) -> set[str]:
    """Every word and every two words in a row, in lower case."""
    words = re.sub(r"[^a-z0-9&-]+", " ", text.casefold()).split()
    return set(words) | {f"{a} {b}" for a, b in zip(words, words[1:], strict=False)}


def test_the_word_list_reads_words_and_word_pairs() -> None:
    assert len(BRANDS) > 50 and all(re.fullmatch(r"[0-9a-f]{16}", h) for h in BRANDS)
    assert _phrases("Lab supply, J1") == {"lab", "supply", "j1", "lab supply", "supply j1"}


def test_no_brand_word() -> None:
    texts = {f.name: f.read_text(encoding="utf-8") for f in FOLDER.glob("*.device.json")}
    texts["ground_equipment.py"] = Path(ge.__file__).read_text(encoding="utf-8")
    texts["build_ground_equipment.py"] = Path(build_ground_equipment.__file__).read_text("utf-8")
    for name, text in texts.items():
        found = sorted(w for w in _phrases(text) if _hash(w) in BRANDS)
        assert not found, f"{name} names {found}"


# ---- the plugs ----------------------------------------------------------------------------------


def _with_device(p: Project) -> str:
    plan = ge.plan_add_ground(p, "SAVER")  # any device with a 37-pin connector
    apply_ops(p, plan.ops)
    return f"{plan.unit_id}-J1"


def test_an_inhibit_plug_with_jumpers_in_one_step() -> None:
    p = project()
    cid = _with_device(p)
    jumpers = ge.parse_jumpers(p, cid, "1-2, 3:4; 5 6")
    assert jumpers == [("1", "2"), ("3", "4"), ("5", "6")]
    ops, hid, notes = ge.plan_plug(p, "inhibit", cid, jumpers)
    apply_ops(p, ops)
    h = p.harnesses[hid]
    assert h.name == f"Inhibit plug (red tag) {cid}" and not notes
    [conn] = h.connectors
    assert conn.mates_with == cid and conn.role == "cable"
    assert sorted((w.from_pin, w.to_pin) for w in h.wires) == jumpers
    assert all(w.from_connector == w.to_connector == conn.id for w in h.wires)


def test_an_enable_plug_keeps_its_words_and_may_have_no_jumper_yet() -> None:
    p = project()
    cid = _with_device(p)
    ops, hid, notes = ge.plan_plug(p, "enable", cid, [], name="Enable plug (green tag) pyro bus")
    apply_ops(p, ops)
    assert p.harnesses[hid].name == "Enable plug (green tag) pyro bus" and notes
    assert ge.plug_name(ge.PLUGS["enable"], cid, "pyro") == "Enable plug (green tag) pyro"


@pytest.mark.parametrize("text", ["1-1", "1-99", "1", "x-y"])
def test_a_jumper_that_is_not_a_pair_of_its_pins_is_refused(text: str) -> None:
    p = project()
    cid = _with_device(p)
    with pytest.raises(EditError):
        ge.parse_jumpers(p, cid, text)


def test_a_pin_with_a_dash_in_its_name() -> None:
    p = project()
    cid = _with_device(p)
    conn = p.connectors[cid]
    from harness_design_studio.core.model import Pin, evolve

    p.connectors[cid] = evolve(conn, pins=[Pin(id="A-1"), Pin(id="A-2"), *conn.pins[2:]])
    assert ge.parse_jumpers(p, cid, "A-1-A-2") == [("A-1", "A-2")]


# ---- the command line ---------------------------------------------------------------------------


def _cli(capsys, *args: object) -> tuple[int, str, str]:  # type: ignore[no-untyped-def]
    from harness_design_studio.cli.main import main

    capsys.readouterr()
    rc = main([str(a) for a in args])
    out, err = capsys.readouterr()
    return rc, out, err


def test_add_device_ground_on_the_command_line(tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    from harness_design_studio.cli.jsonout import SHAPES
    from harness_design_studio.core.io.loader import load_project

    proj = tmp_path / "p"
    assert _cli(capsys, "new", proj)[0] == 0
    rc, out, _ = _cli(capsys, "add-device", proj, "--ground", "list", "--json")
    doc = json.loads(out)
    assert rc == 0 and list(doc) == list(SHAPES["add-device --ground list"])
    assert [t["id"] for t in doc["templates"]] == list(ge.TEMPLATE_IDS)
    rc, out, _ = _cli(capsys, "add-device", proj, "--ground", "FL", "--dry-run", "--json")
    doc = json.loads(out)
    assert rc == 0 and list(doc) == list(SHAPES["add-device --ground"])
    assert doc["device"] == "FL1" and not doc["changed"]
    assert "FL1" not in load_project(proj).project.units
    rc, out, _ = _cli(capsys, "add-device", proj, "--ground", "Electronic load", "--name", "Load A")
    assert rc == 0 and "ELOAD1" in out and "EXAMPLE" in out
    unit = load_project(proj).project.units["ELOAD1"]
    assert unit.name == "Load A" and unit.kind == "ground_support"
    rc, out, _ = _cli(capsys, "add-device", proj, "--ground", "FL")
    assert rc == 0 and "FL1-J1O = FL1-J1I" in out
    for bad in (("--ground", "nothing"), ("--ground", "PSU", "OBC"), ("--name", "x", "OBC"), ()):
        assert _cli(capsys, "add-device", proj, *bad)[0] == 2, bad
