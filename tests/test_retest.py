# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Which tests to repeat after a change (roadmap R168, `hds.ods.retest`, `plan --retest`): the
tests of the harness now against the test rows of its filled-in plan, as new, changed, gone and
unchanged tests, with the results written before the change. Nothing is carried over (decision
D2): the list is a new file, the plan is only read. EXAMPLE values only."""

from __future__ import annotations

import datetime as dt
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from test_plan_results import _q, edit_test_sheet

from hds.adapter import load_harness
from hds.cli import main
from hds.odf_read import ods_rows, ods_sheet_names
from hds.ods import (
    copy_name,
    default_plan,
    plan_results,
    read_retest,
    retest_name,
    write_plan,
    write_retest,
)
from hds.ods.results import CHANGED
from hds.ods.retest import GONE, NEW, UNCHANGED
from hds.project_status import COLUMNS, read_status

# three nets J1.n to J2.n through W1: 3 continuity tests (1 to 3), 3 isolation tests (4 to 6)
THREE = """\
connectors:
  J1: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
  J2: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
cables:
  W1: {wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - J1: [1-3]
    - W1: [1-3]
    - J2: [1-3]
"""
# the far end of wire 3 moved from J2 pin 3 to the free pin 4 (a rework)
MOVED = THREE.replace("    - J2: [1-3]", "    - J2: [1, 2, 4]")
RESULTS = ["PASS 0.1 ohm", "PASS 0.1 ohm", "PASS 0.2 ohm", "PASS", "PASS", "PASS"]


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """W001 with its plan W001.ods, every test written."""
    root = tmp_path / "project"
    root.mkdir()
    (root / "W001.yml").write_text(THREE, encoding="utf-8")
    write_plan(load_harness(root / "W001.yml"), root / "W001.ods")
    edit_test_sheet(root / "W001.ods", RESULTS)
    return root


def _change(folder: Path, text: str) -> None:
    (folder / "W001.yml").write_text(text, encoding="utf-8")


def _by(found: object, change: str) -> list[tuple[str, ...]]:
    return [(r.tool[3], r.tool[4], r.expected) for r in found.of(change)]  # type: ignore[attr-defined]


def test_a_moved_wire_gives_new_changed_gone_and_unchanged_tests(folder: Path) -> None:
    _change(folder, MOVED)
    found = read_retest(load_harness(folder / "W001.yml"), folder / "W001.ods")
    assert found.counts_text() == "1 new, 3 changed, 1 gone, 2 unchanged tests"
    assert _by(found, NEW) == [("J1.3", "J2.4", "continuity")]
    assert _by(found, GONE) == [("J1.3", "J2.3", "continuity")]
    assert _by(found, UNCHANGED) == [
        ("J1.1", "J2.1", "continuity"),
        ("J1.2", "J2.2", "continuity"),
    ]
    # the gone and the unchanged tests keep the result written for them, to read, not to reuse
    assert [r.result for r in found.of(GONE, UNCHANGED)] == [
        "PASS 0.1 ohm",
        "PASS 0.1 ohm",
        "PASS 0.2 ohm",
    ]


def test_an_isolation_test_changes_with_the_pins_of_its_net_or_of_the_other_nets(
    folder: Path,
) -> None:
    """An isolation test is measured between the pins of its net and those of all other nets:
    the moved wire changes the isolation of its own net and of both other nets."""
    _change(folder, MOVED)
    found = read_retest(load_harness(folder / "W001.yml"), folder / "W001.ods")
    why = {r.tool[3]: r.why for r in found.of("changed")}
    assert why == {
        "J1.1": "pins of the other nets +\u00a0J2.4, -\u00a0J2.3",
        "J1.2": "pins of the other nets +\u00a0J2.4, -\u00a0J2.3",
        "J1.3": "pins of the net +\u00a0J2.4, -\u00a0J2.3",
    }
    assert all(r.expected == "isolation" for r in found.of("changed"))


def test_a_signal_change_renames_the_tests_of_its_net_only(folder: Path) -> None:
    """Only the signal name changed: the same pins, so the tests of its net are renamed, not to
    repeat (CHKG-03)."""
    _change(folder, THREE.replace("SIG,", "DATA,"))  # the label of J1 pin 3 only
    found = read_retest(load_harness(folder / "W001.yml"), folder / "W001.ods")
    assert found.counts_text() == "0 new, 0 changed, 2 renamed, 0 gone, 4 unchanged tests"
    assert {r.why for r in found.of("renamed")} == {"signal SIG to DATA"}
    assert found.to_repeat == 0


def test_the_same_pins_through_another_wire_is_a_changed_continuity_test(folder: Path) -> None:
    """The same two pins through another wire: the continuity test is changed, not new, and the
    isolation tests (the same pins) are unchanged."""
    _change(
        folder,
        THREE.replace("wirecount: 3", "wirecount: 4")
        .replace("[RD, BK, WH]", "[RD, BK, WH, GN]")
        .replace("    - W1: [1-3]", "    - W1: [1, 2, 4]"),
    )  # fmt: skip
    found = read_retest(load_harness(folder / "W001.yml"), folder / "W001.ods")
    assert found.counts_text() == "0 new, 1 changed, 0 gone, 5 unchanged tests"
    (changed,) = found.of("changed")
    assert (changed.tool[3], changed.tool[4], changed.why) == ("J1.3", "J2.3", "wires W1:3 to W1:4")
    assert changed.result == "PASS 0.2 ohm"  # written before, shown apart, never carried over


def test_the_row_numbers_and_net_names_do_not_make_a_test_new(folder: Path) -> None:
    """A net added before the others renumbers every row and net; its tests are new, the
    continuity tests of the others stay unchanged."""
    _change(
        folder,
        THREE.replace("J1: {pins: [1, 2, 3, 4]", "J0: {pins: [1]}\n  J1: {pins: [1, 2, 3, 4]")
        .replace("wirecount: 3, colors: [RD, BK, WH]", "wirecount: 4, colors: [RD, BK, WH, GN]")
        + "  - - J0: [1]\n    - W1: [4]\n    - J2: [4]\n",
    )  # fmt: skip
    found = read_retest(load_harness(folder / "W001.yml"), folder / "W001.ods")
    assert _by(found, NEW) == [
        ("J0.1", "J2.4", "continuity"),
        ("J0.1", "every other net", "isolation"),
    ]
    assert len(found.of(UNCHANGED)) == 3  # the three continuity tests
    assert found.count(GONE) == 0


def test_a_retest_row_counts_with_the_result_written_lowest(folder: Path) -> None:
    """A test typed twice (a retest after rework): the result written lowest counts, as the
    status counts it (R143)."""
    path = folder / "W001.ods"
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    sheet = next(t for t in root.iter(_q("table", "table")) if t.get(_q("table", "name")) == "Test")
    rows = list(sheet.iter(_q("table", "table-row")))
    first = next(r for r in rows if "PASS 0.1 ohm" in "".join(r.itertext()))
    again = ET.fromstring(ET.tostring(first))
    for p in again.iter(_q("text", "p")):
        if p.text == "PASS 0.1 ohm":
            p.text = "PASS 0.3 ohm (after rework)"
    parent = next(e for e in sheet.iter() if first in list(e))
    parent.insert(list(parent).index(rows[-1]) + 1, again)
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)
    found = read_retest(load_harness(folder / "W001.yml"), path)
    assert found.counts_text() == "0 new, 0 changed, 0 gone, 6 unchanged tests"
    assert found.of(UNCHANGED)[0].result == "PASS 0.3 ohm (after rework)"


def test_the_list_is_a_new_file_and_the_plan_is_only_read(folder: Path) -> None:
    _change(folder, MOVED)
    plan = folder / "W001.ods"
    before = plan.read_bytes()
    found = read_retest(load_harness(folder / "W001.yml"), plan)
    out = retest_name(plan, "W001", dt.date(2026, 12, 25))
    assert out.name == "W001.retest-2026-12-25.ods"
    write_retest(found, out)
    assert plan.read_bytes() == before
    assert retest_name(plan, "W001", dt.date(2026, 12, 25)).name == "W001.retest-2026-12-25-2.ods"
    assert ods_sheet_names(out) == ["Retest", "Unchanged and gone", "Notes"]
    rows = [c for _, c in ods_rows(out, "Retest")]
    assert rows[0][:9] == [
        "Test", "Net", "Wires", "From", "To", "Signal", "Expected", "Result", "Checked by",
    ]  # fmt: skip
    assert rows[0][9:] == ["Change", "Result before the change"]
    # the tests to repeat, with Result and Checked by empty: nothing is carried over (D2)
    assert [(r[3], r[4], r[7], r[8], r[9].split(":")[0]) for r in rows[1:]] == [
        ("J1.3", "J2.4", "", "", "new"),
        ("J1.1", "every other net", "", "", "changed"),
        ("J1.2", "every other net", "", "", "changed"),
        ("J1.3", "every other net", "", "", "changed"),
    ]
    other = [c for _, c in ods_rows(out, "Unchanged and gone")]
    assert [(r[3], r[7], r[8]) for r in other[1:]] == [
        ("J1.3", "gone", "PASS 0.2 ohm"),
        ("J1.1", "unchanged", "PASS 0.1 ohm"),
        ("J1.2", "unchanged", "PASS 0.1 ohm"),
    ]
    notes = {r[1] for _, r in ods_rows(out, "Notes") if r[0] == "Note"}
    assert any(n.startswith("Nothing is carried over") for n in notes)
    with pytest.raises(ValueError):
        write_retest(found, plan)  # never over the plan


def test_the_status_counts_the_tests_to_repeat(folder: Path) -> None:
    _change(folder, MOVED)
    view = load_harness(folder / "W001.yml")
    got = plan_results(view, folder)
    assert got.state == CHANGED and got.retest == (1, 3, 1, 0)
    assert got.text() == (
        "plan changed since export: 1 new, 3 changed, 1 gone tests; see the retest list"
    )
    assert got.to_dict()["retest"] == {"new": 1, "changed": 3, "gone": 1}
    assert "plan W001.yml --retest" in got.note and "File > Retest list…" in got.note
    row = next(r for r in read_status(folder).rows if r.file == "W001.yml")
    assert dict(zip(COLUMNS, row.cells(), strict=True))["Test results"] == got.text()


def test_plan_retest_prints_the_counts_and_writes_the_list(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _change(folder, MOVED)
    plan = folder / "W001.ods"
    before = plan.read_bytes()
    out = folder / "retest.ods"
    assert main(["plan", str(folder / "W001.yml"), "--retest", "-o", str(out)]) == 0
    text = capsys.readouterr().out
    assert "retest: 1 new, 3 changed, 1 gone, 2 unchanged tests" in text
    assert "new         3  N3   J1.3 to J2.4  continuity" in text
    assert 'gone        3  N3   J1.3 to J2.3  continuity (result before: "PASS 0.2 ohm")' in text
    assert f"wrote {out}" in text
    assert out.is_file() and plan.read_bytes() == before


def test_plan_retest_finds_the_copy_that_the_export_kept(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The usual way: the export replaced the filled plan (--force) and kept it as
    W001.results-<date>.ods; the new plan holds no result, so the copy is compared."""
    out = folder / "out"
    yml = folder / "W001.yml"
    assert main(["export", str(yml), "-o", str(out)]) == 0
    edit_test_sheet(out / "W001.ods", RESULTS)
    _change(folder, MOVED)
    capsys.readouterr()
    assert main(["export", str(yml), "-o", str(out)]) == 1
    err = capsys.readouterr().err
    assert f"plan {yml} --retest` lists the tests to repeat" in err
    kept = copy_name(out / "W001.ods")
    assert main(["export", str(yml), "-o", str(out), "--force"]) == 0
    assert kept.is_file()
    assert default_plan(load_harness(yml), folder)[0] == kept
    capsys.readouterr()
    assert main(["plan", str(yml), "--retest"]) == 0
    text = capsys.readouterr().out
    assert f"compared W001.yml with {kept} (W001.ods holds no result" in text
    assert "retest: 1 new, 3 changed, 1 gone, 2 unchanged tests" in text
    assert list(out.glob("W001.retest-*.ods"))


def test_plan_retest_without_a_plan_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "W001.yml").write_text(THREE, encoding="utf-8")
    assert main(["plan", str(tmp_path / "W001.yml"), "--retest"]) == 1
    assert "W001.ods: no such plan; export the harness first." in capsys.readouterr().err
    assert not list(tmp_path.glob("*.ods"))


def test_plan_retest_refuses_force_and_plan_needs_retest(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = str(folder / "W001.yml")
    assert main(["plan", yml, "--retest", "--force"]) == 2
    assert main(["plan", yml, "--plan", str(folder / "W001.ods")]) == 2
    capsys.readouterr()


def test_the_same_tests_after_another_change_say_so(folder: Path) -> None:
    """Only a length changed after the export: no test to repeat, and the note says the harness
    changed (the team decides)."""
    out = folder / "out"
    yml = folder / "W001.yml"
    assert main(["export", str(yml), "-o", str(out)]) == 0
    edit_test_sheet(out / "W001.ods", RESULTS)
    _change(folder, THREE.replace("length: 1,", "length: 2,"))
    found = read_retest(load_harness(yml), out / "W001.ods", out)
    assert found.to_repeat == 0 and found.count(GONE) == 0
    assert any("the harness changed after the export" in n for n in found.notes)
