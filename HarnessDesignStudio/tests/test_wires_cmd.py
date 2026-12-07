# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`wires DIR --import FILE` (design of 5.4.0, part E): the command line takes exactly what the
editor's Paste wires window takes, because both call `own_design.plan_wire_list`."""

import json
from pathlib import Path

import pytest

from harness_design_studio.cli.main import main as cli_main
from harness_design_studio.core.commands import apply_ops
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.io.saver import save_project
from harness_design_studio.core.model import Wire
from harness_design_studio.core.own_design import ConnectorSpec, plan_own_harness, plan_wire_list
from harness_design_studio.core.samples import start_project

# EXAMPLE data: a fictitious test lead
LIST = "From\tTo\tSignal\nP1.1\tP2.1\t28V\nP1:2, P2:2\n# a note\n\nP2 GND P1 3 RTN\n"


def lead(tmp_path: Path) -> tuple[Path, str]:
    p = start_project()
    ops, hid, _ = plan_own_harness(
        p, "Lead", [ConnectorSpec("P1", "1-4"), ConnectorSpec("P2", "1, 2, 3, GND")]
    )
    apply_ops(p, ops)
    d = tmp_path / "proj"
    save_project(p, d)
    return d, hid


def run(capsys: pytest.CaptureFixture[str], *args: object) -> tuple[int, str, str]:
    code = cli_main([str(a) for a in args])
    seen = capsys.readouterr()
    return code, seen.out, seen.err


def _ends(ws: list[Wire]) -> list[tuple[str, str, str, str, str | None]]:
    return [(w.from_connector, w.from_pin, w.to_connector, w.to_pin, w.signal) for w in ws]


def test_import_adds_what_the_window_adds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d, hid = lead(tmp_path)
    f = tmp_path / "wires.tsv"
    f.write_text(LIST, encoding="utf-8")
    code, out, err = run(capsys, "wires", d, "--import", f)
    assert code == 0, err
    assert f"Added 3 wire(s) to {hid}" in out
    got = load_project(d).project.harnesses[hid].wires
    # the same wires as the plan the Paste wires window runs
    d2, _ = lead(tmp_path / "b")
    p2 = load_project(d2).project
    ops, problems = plan_wire_list(p2, hid, LIST)
    assert problems == []
    apply_ops(p2, ops)
    assert _ends(got) == _ends(p2.harnesses[hid].wires)
    code, out, _ = run(capsys, "wires", d, "--json")
    doc = json.loads(out)
    assert doc["ok"] and doc["harness"] == hid
    assert doc["wires"] == ["P1.1 P2.1 28V", "P1.2 P2.2", "P2.GND P1.3 RTN"]


def test_the_listing_reads_back_in(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d, hid = lead(tmp_path)
    f = tmp_path / "wires.csv"
    f.write_text("P1.1;P2.1;28V\nP1.4;P2.GND\n", encoding="utf-8")
    assert run(capsys, "wires", d, "--import", f)[0] == 0
    code, out, _ = run(capsys, "wires", d)
    assert code == 0
    listed = [line.strip() for line in out.splitlines()[1:]]
    d2, _ = lead(tmp_path / "b")
    back = tmp_path / "back.txt"
    back.write_text("\n".join(listed), encoding="utf-8")
    assert run(capsys, "wires", d2, "--import", back)[0] == 0
    assert run(capsys, "wires", d2)[1] == out


def test_a_bad_line_changes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d, hid = lead(tmp_path)
    before = sorted(p.read_bytes() for p in d.rglob("*.json"))
    f = tmp_path / "wires.txt"
    f.write_text("P1.1 P2.1\nP1.9 P2.2\nP1.1 P1.1\n", encoding="utf-8")
    code, _out, err = run(capsys, "wires", d, "--import", f, "--harness", "Lead")
    assert code == 2
    assert "Line 2: connector P1 has no pin '9'." in err
    assert "Line 3: a wire cannot start and end on the same pin." in err
    assert "Nothing was changed" in err
    assert load_project(d).project.harnesses[hid].wires == []
    assert before == sorted(p.read_bytes() for p in d.rglob("*.json"))


def test_which_harness(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d = tmp_path / "empty"
    save_project(start_project(), d)
    code, _out, err = run(capsys, "wires", d)
    assert code == 2 and "no harness yet" in err
    d, _hid = lead(tmp_path)
    code, _out, err = run(capsys, "wires", d, "--harness", "W999")
    assert code == 2 and "does not exist" in err
