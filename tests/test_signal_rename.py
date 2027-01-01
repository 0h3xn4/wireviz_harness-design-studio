# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Rename a signal in every harness of a project (roadmap R179, R-SIGREN-01 to -08).

`plan_rename` lists every pin label and wire label that is the old name (whole name, case and
all), the case twins (listed, not changed), the clashes (the new name is taken in a harness that
holds the old one: nothing is renamed) and what else names the signal (config files, library
entries, sidecar functions: listed, not changed). `write_rename` writes every harness that
changes as one step, each with its `.bak`; the files stay pure WireViz. `rename-signal OLD NEW
--project DIR [--dry-run]` prints the list and writes. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hds.cli import main
from hds.signal_rename import (
    PIN_LABEL,
    WIRE_LABEL,
    RenameError,
    apply_rename,
    plan_rename,
    write_rename,
)
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"

ONE = """\
connectors:
  X1:
    pincount: 3
    pinlabels: [VBAT, Vbat, GND]
  X2:
    pincount: 3
    pinlabels: [VBAT, NO, GND]
cables:
  W1:
    wirecount: 3
    wirelabels: [VBAT, '', VBAT]
connections:
  - [X1: [1, 3], W1: [1, 2], X2: [1, 3]]
"""

TWO = """\
connectors:
  X3:
    pincount: 2
    pinlabels: [VBAT, GND]
  X4:
    pincount: 2
    pinlabels: [VBAT, GND]
cables:
  W1:
    wirecount: 1
connections:
  - [X3: [1], W1: [1], X4: [1]]
"""


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "proj"
    folder.mkdir()
    (folder / "H1.yml").write_text(ONE, encoding="utf-8")
    (folder / "H2.yml").write_text(TWO, encoding="utf-8")
    (folder / "H3.yml").write_text(TWO.replace("VBAT", "+5V"), encoding="utf-8")
    return folder


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _labels(path: Path) -> tuple[dict[str, list[object]], dict[str, list[object]]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    pins = {k: v.get("pinlabels", []) for k, v in data["connectors"].items()}
    wires = {k: v.get("wirelabels", []) for k, v in data.get("cables", {}).items()}
    return pins, wires


# ---- the list -----------------------------------------------------------------------------------
def test_the_list_names_every_pin_label_and_wire_label_of_the_old_name(project: Path) -> None:
    plan = plan_rename(project, "VBAT", "+28V_BAT")
    assert [c.harness for c in plan.changes] == ["H1", "H2"]
    h1 = [p.line() for p in plan.changes[0].places]
    assert h1 == [
        "connector X1 pin 1: pin label VBAT",
        "connector X2 pin 1: pin label VBAT",
        "cable W1 wire 1: wire label VBAT",
        "cable W1 wire 3: wire label VBAT",
    ]
    assert {p.field for p in plan.changes[0].places} == {PIN_LABEL, WIRE_LABEL}
    assert plan.changes[0].places[0].change("+28V_BAT") == (
        "connector X1 pin 1: pin label VBAT -> +28V_BAT"
    )
    assert plan.unused == 1 and plan.blocked() == ""
    assert plan.summary() == "VBAT -> +28V_BAT: 6 labels in 2 harnesses; 1 case twin not changed"
    assert _files(project) == _files(project)  # the list writes nothing


def test_a_case_twin_is_listed_and_not_changed(project: Path) -> None:
    """Human factors: a search-and-replace takes `Vbat` too; the rename lists it apart."""
    plan = plan_rename(project, "VBAT", "+28V_BAT")
    assert [p.full() for p in plan.twins] == ["H1: connector X1 pin 2: pin label Vbat"]
    write_rename(plan)
    pins, wires = _labels(project / "H1.yml")
    assert pins["X1"] == ["+28V_BAT", "Vbat", "GND"]
    assert wires["W1"] == ["+28V_BAT", "", "+28V_BAT"]


def test_a_name_that_no_harness_holds_is_said_and_blocks(project: Path) -> None:
    plan = plan_rename(project, "VBATT", "+28V_BAT")
    assert not plan.changes
    assert plan.summary() == "VBATT is the label of no pin and no wire of proj"
    assert plan.blocked() == "a signal is a pin label or a wire label"  # not twice (WALKWIN-08)
    with pytest.raises(RenameError):
        write_rename(plan)


@pytest.mark.parametrize(
    ("old", "new"), [("", "X"), ("VBAT", "  "), ("VBAT", "VBAT"), ("VBAT", "A\nB")]
)
def test_names_that_cannot_be_used_are_refused(project: Path, old: str, new: str) -> None:
    with pytest.raises(RenameError):
        plan_rename(project, old, new)


# ---- the stops ----------------------------------------------------------------------------------
def test_a_new_name_taken_in_a_harness_of_the_old_one_stops_the_rename(project: Path) -> None:
    """Human factors: two signals must never become one without a word; the name is taken
    case ignored, as the signal search finds it."""
    before = _files(project)
    plan = plan_rename(project, "VBAT", "gnd")
    assert [p.full() for p in plan.clashes] == [
        "H1: connector X1 pin 3: pin label GND",
        "H1: connector X2 pin 3: pin label GND",
        "H2: connector X3 pin 2: pin label GND",
        "H2: connector X4 pin 2: pin label GND",
    ]
    assert "a rename would join two signals of one harness into one" in plan.blocked()
    assert "Rename that one first" not in plan.blocked()  # CHKG-05: not circular
    with pytest.raises(RenameError, match="join two signals"):
        write_rename(plan)
    assert _files(project) == before
    # the new name in a harness that does not hold the old one is no clash (H3 has +5V only)
    assert plan_rename(project, "VBAT", "+5V").blocked() == ""


def test_a_name_that_wireviz_refuses_stops_the_rename(tmp_path: Path) -> None:
    (tmp_path / "S.yml").write_text(
        "connectors:\n  X1: {pincount: 1}\n  X2: {pincount: 1}\ncables:\n"
        "  W1: {wirecount: 1, shield: true, wirelabels: [CLK]}\n"
        "connections:\n  - [X1: [1], W1: [1], X2: [1]]\n",
        encoding="utf-8",
    )
    plan = plan_rename(tmp_path, "CLK", "s")
    assert plan.changes[0].refused and "WireViz would refuse" in plan.blocked()


def test_a_file_that_cannot_be_written_stops_every_write(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All files or none: a write-protected harness leaves the others as they are too."""
    import hds.signal_rename as sr

    before = _files(project)
    monkeypatch.setattr(sr, "can_write", lambda path, *_o: path.name != "H2.yml")
    plan = plan_rename(project, "VBAT", "+28V_BAT")
    assert "H2 cannot be written" in plan.blocked()
    with pytest.raises(RenameError):
        write_rename(plan)
    assert _files(project) == before


def test_a_harness_changed_since_the_list_writes_nothing(project: Path) -> None:
    plan = plan_rename(project, "VBAT", "+28V_BAT")
    text = (project / "H2.yml").read_text(encoding="utf-8")
    (project / "H2.yml").write_text(text.replace("[VBAT, GND]\n  X4", "[VCC, GND]\n  X4"), "utf-8")
    before = _files(project)
    with pytest.raises(RenameError, match="H2.yml changed since the list"):
        write_rename(plan)
    assert _files(project) == before


# ---- the writes ---------------------------------------------------------------------------------
def test_the_rename_writes_every_harness_with_its_bak_and_stays_pure_wireviz(
    project: Path,
) -> None:
    plan = plan_rename(project, "VBAT", "+28V_BAT")
    written = write_rename(plan)
    assert [p.name for p in written] == ["H1.yml", "H2.yml"]
    assert (project / "H1.yml.bak").read_text(encoding="utf-8") == ONE
    assert not (project / "H3.yml.bak").exists()  # a harness without the signal is not written
    for name in ("H1.yml", "H2.yml"):
        text = (project / name).read_text(encoding="utf-8")
        assert "VBAT" not in text and "+28V_BAT" in text
        wireviz.parse(yaml.safe_load(text), return_types="harness")  # rule 3
    assert _labels(project / "H2.yml")[0] == {"X3": ["+28V_BAT", "GND"], "X4": ["+28V_BAT", "GND"]}
    # only the label words change in the text (CHKG-04): the rest stays as the file wrote it
    assert (project / "H1.yml").read_text(encoding="utf-8") == ONE.replace("VBAT", "+28V_BAT")
    # back again: Vbat, the case twin that stayed, is now a clash (case ignored)
    back = plan_rename(project, "+28V_BAT", "VBAT")
    assert [p.full() for p in back.clashes] == ["H1: connector X1 pin 2: pin label Vbat"]


def test_a_wire_label_of_a_spare_wire_is_renamed_too(tmp_path: Path) -> None:
    (tmp_path / "P.yml").write_text(
        "connectors:\n  X1: {pincount: 2}\n  X2: {pincount: 2}\ncables:\n"
        "  W1: {wirecount: 2, wirelabels: [SIG, SIG]}\n"
        "connections:\n  - [X1: [1], W1: [1], X2: [1]]\n",
        encoding="utf-8",
    )
    write_rename(plan_rename(tmp_path, "SIG", "SIG_A"))
    assert _labels(tmp_path / "P.yml")[1] == {"W1": ["SIG_A", "SIG_A"]}


def test_the_open_harness_is_read_from_its_document(project: Path) -> None:
    """The Workbench passes the harness it holds (unsaved changes too) and writes it itself."""
    doc = HarnessDoc.load(project / "H2.yml")
    doc.set_signal("X4", "1", "VCC")
    plan = plan_rename(project, "VBAT", "+28V_BAT", docs={"H2": doc}, writable={"H2": True})
    assert [p.line() for p in plan.changes[1].places] == ["connector X3 pin 1: pin label VBAT"]
    assert doc.signals("X3") == {"1": "VBAT", "2": "GND"}  # the plan changed a copy
    before = (project / "H2.yml").read_bytes()
    write_rename(plan, skip={"H2"})
    assert (project / "H2.yml").read_bytes() == before
    assert [p.line() for p in apply_rename(doc, "VBAT", "+28V_BAT")] == [
        "connector X3 pin 1: pin label VBAT"
    ]
    assert doc.signals("X3")["1"] == "+28V_BAT"


def test_a_harness_that_cannot_be_read_is_named_and_the_others_still_rename(
    project: Path,
) -> None:
    (project / "Bad.yml").write_text("connectors: [", encoding="utf-8")
    plan = plan_rename(project, "VBAT", "+28V_BAT")
    assert [p.name for p, _why in plan.problems] == ["Bad.yml"]
    assert plan.summary().endswith("; 1 harness cannot be read")
    assert plan.blocked() == ""


# ---- named elsewhere ---------------------------------------------------------------------------
def test_config_files_and_library_entries_that_name_the_signal_are_listed_not_changed(
    fs: Path,
) -> None:
    """D1: a config file is often a team standard, so a person changes it there; a library
    entry that gives the old label makes library-drift warn."""
    config = {p.name: p.read_bytes() for p in (fs / "config").glob("*.json")}
    library = {p.name: p.read_bytes() for p in (fs / "library").iterdir() if p.is_file()}
    plan = plan_rename(fs, "CAN_H", "CAN_A_H")
    assert [c.harness for c in plan.changes] == ["W104"]
    assert plan.also[:3] == [
        "config/emc.json shielded_signals names CAN_H: change it there too",
        "config/naming.json signal_map maps CANH -> CAN_H: change it there too",
        "config/colours.json signal_colours pattern CAN_H matches CAN_H, not CAN_A_H: "
        "check it there",
    ]
    # E2E-S-07: the lines of the interface type can name CAN_H too
    assert plan.also[3] == (
        "config/types.json interface type can lines name CAN_H: change it there too, or the "
        "links of that type warn link-line-missing"
    )
    assert plan.also[4] == (
        "library entry OBC:J2 gives pin 7 the label CAN_H: the rule library-drift warns for "
        "W104 OBC_J2 until the entry has the new name; change it there too"
    )
    write_rename(plan)
    assert {p.name: p.read_bytes() for p in (fs / "config").glob("*.json")} == config
    assert {p.name: p.read_bytes() for p in (fs / "library").iterdir() if p.is_file()} == library


def test_a_pattern_that_matches_only_the_new_name_is_listed(tmp_path: Path) -> None:
    (tmp_path / "H.yml").write_text(TWO, encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "naming.json").write_text(
        '{"role_map": {"+28V*": "power", "V*": "power"}}', encoding="utf-8"
    )
    plan = plan_rename(tmp_path, "VBAT", "+28V_BAT")
    assert plan.also == [
        "config/naming.json role_map pattern +28V* matches +28V_BAT, not VBAT: check it there",
        "config/naming.json role_map pattern V* matches VBAT, not +28V_BAT: check it there",
    ]


def test_a_sidecar_function_of_the_old_name_is_listed(project: Path) -> None:
    (project / "H3.meta.yaml").write_text(
        "pins:\n  X3:\n    '1': {function: VBAT}\n", encoding="utf-8"
    )
    plan = plan_rename(project, "VBAT", "+28V_BAT")
    assert "H3: connector X3 pin 1: sidecar function VBAT: change it there too" in plan.also


# ---- the command line --------------------------------------------------------------------------
def test_rename_signal_dry_run_lists_and_writes_nothing(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _files(fs)
    assert main(["rename-signal", "+BAT", "+28V_BAT", "--project", str(fs), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "W202: would change:\n  connector BATSIM_OUT pin 1: pin label +BAT -> +28V_BAT" in out
    assert "W203: would change:" in out
    assert "+BAT -> +28V_BAT: 4 labels in 2 harnesses" in out
    assert out.rstrip().endswith("--dry-run: nothing written")
    assert _files(fs) == before


def test_rename_signal_writes_and_says_each_file(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["rename-signal", "+BAT", "+28V_BAT", "--project", str(fs)]) == 0
    out = capsys.readouterr().out
    assert "wrote W202.yml (the old file kept as .bak)" in out
    assert "wrote W203.yml (the old file kept as .bak)" in out
    assert "+BAT" not in (fs / "W202.yml").read_text(encoding="utf-8")
    assert (fs / "W202.yml.bak").is_file()


def test_rename_signal_exit_codes(fs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = _files(fs)
    assert main(["rename-signal", "CAN_H", "CAN_L", "--project", str(fs)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("nothing renamed: CAN_L is already a signal of a harness")
    assert main(["rename-signal", "NO_SUCH", "X", "--project", str(fs)]) == 1
    assert main(["rename-signal", "A", "A", "--project", str(fs)]) == 2
    assert main(["rename-signal", "A", "B", "--project", str(fs / "nope")]) == 2
    assert _files(fs) == before


def test_the_list_and_the_write_say_how_far_they_are(project: Path) -> None:
    """R-PERF-32: `step(k, n)` before each harness that the list reads (all of the folder) and
    each harness that the write reads again (those that change, not the skipped open one): the
    progress line of the Workbench."""
    listed: list[tuple[int, int]] = []
    plan = plan_rename(project, "VBAT", "+28V", step=lambda k, n: listed.append((k, n)))
    assert listed == [(1, 3), (2, 3), (3, 3)]
    written: list[tuple[int, int]] = []
    write_rename(plan, skip={"H1"}, step=lambda k, n: written.append((k, n)))
    assert written == [(1, 1)]  # H2 only: H3 does not hold the name, H1 is skipped
    assert "+28V" in (project / "H2.yml").read_text(encoding="utf-8")
