# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R185 batch H1 (findings CHKG-01, CHKG-04, CHKG-05 of the R184 check pass) on the signal rename
of R179 (`hds.signal_rename`, `rename-signal`):

- CHKG-01: a new name that is already a signal of a harness without the old name is listed and
  named in the summary (the two become one signal), without blocking: joining a chain under one
  name is the main use of the rename;
- CHKG-04: only the label words change in the file text; anchors, connection ranges, flow style
  and quotes stay; a word of an anchored template changes for each connector that takes it, a
  template word that no connector takes is named, not changed; where an edit in place is not
  possible, the file is written again and the list says so;
- CHKG-05: a case twin beside the old name and a twin in another harness are worded apart, and the
  clash text does not send the person round in a circle.

All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hds.cli import main
from hds.signal_rename import plan_rename, text_rename, write_rename
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"

ANCHOR = """\
# an anchored template, as the AIT tools write it
templates:
  - &dsub9
    type: D-sub
    pins: [1, 2, 3]
    pinlabels: [VBAT, RTN, SIG]
connectors:
  J1:
    <<: *dsub9
  J2:
    <<: *dsub9
  J3:
    <<: *dsub9
cables:
  W1: {wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1, length_unit: m}
  W2: {wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - J1: [1-3]
    - W1: [1-3]
    - J2: [1-3]
  - - J2: [1-3]
    - W2: [1-3]
    - J3: [1-3]
"""

TWINS = """\
connectors:
  X1:
    pincount: 3
    pinlabels: [VBAT, Vbat, GND]
  X2:
    pincount: 3
    pinlabels: [VBAT, Vbat, GND]
cables:
  W1: {wirecount: 2}
connections:
  - [X1: [1-2], W1: [1-2], X2: [1-2]]
"""


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _write(folder: Path, name: str, text: str) -> Path:
    folder.mkdir(exist_ok=True)
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


# ---- CHKG-01: a new name of another harness -------------------------------------------------
def test_a_new_name_of_another_harness_is_named_and_does_not_block(fs: Path) -> None:
    """Human factors: +28V_OBC -> +28V_ADCS would join the OBC feed and the ADCS feed of W102
    into one signal; the list and the summary name W102 first."""
    plan = plan_rename(fs, "+28V_OBC", "+28V_ADCS")
    assert [c.harness for c in plan.changes] == ["W101"]
    assert plan.joined and {p.harness for p in plan.joined} == {"W102"}
    assert all(p.text == "+28V_ADCS" for p in plan.joined)
    assert plan.joined_harnesses() == ["W102"]
    assert plan.blocked() == ""  # joining a chain under one name is the main use
    assert plan.summary() == (
        "+28V_OBC -> +28V_ADCS: 2 labels in 1 harness; +28V_ADCS is already a signal of W102"
    )


def test_the_joined_places_are_found_case_ignored(tmp_path: Path) -> None:
    _write(tmp_path, "A.yml", TWINS.replace("Vbat", "SIG"))
    _write(tmp_path, "B.yml", TWINS.replace("VBAT", "x").replace("Vbat", "+28v_bat"))
    plan = plan_rename(tmp_path, "VBAT", "+28V_BAT")
    assert [p.full() for p in plan.joined] == [
        "B: connector X1 pin 2: pin label +28v_bat",
        "B: connector X2 pin 2: pin label +28v_bat",
    ]


def test_the_command_line_lists_the_joined_places(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["rename-signal", "+28V_OBC", "+28V_ADCS", "--project", str(fs), "--dry-run"]) == 0
    out = capsys.readouterr().out
    head = "already a signal of other harnesses (they become one signal with these places):"
    assert head in out
    assert "  W102: connector PCDU_J3 pin 1: pin label +28V_ADCS" in out
    assert "+28V_ADCS is already a signal of W102" in out


# ---- CHKG-04: only the label words change -------------------------------------------------
def test_an_anchored_template_changes_in_one_word_and_the_file_keeps_its_layout(
    tmp_path: Path,
) -> None:
    path = _write(tmp_path, "A1.yml", ANCHOR)
    plan = plan_rename(tmp_path, "VBAT", "+28V_BAT")
    assert plan.changes[0].in_place and plan.count() == 3
    assert not plan.also  # the template word is the word of the three connectors
    write_rename(plan)
    text = path.read_text(encoding="utf-8")
    assert text == ANCHOR.replace("[VBAT, RTN", "[+28V_BAT, RTN")
    harness = wireviz.parse(yaml.safe_load(text), return_types="harness")  # rule 3
    assert harness.connectors["J3"].pinlabels[0] == "+28V_BAT"


def test_a_template_word_that_no_connector_takes_is_named_not_changed(tmp_path: Path) -> None:
    text = ANCHOR.replace("  J3:\n    <<: *dsub9\n", "  J3:\n    pincount: 3\n").replace(
        "    pinlabels: [VBAT, RTN, SIG]\n",
        "    pinlabels: [VBAT, RTN, SIG]\n  - type: spare\n    pinlabels: [VBAT]\n",
    )
    path = _write(tmp_path, "A2.yml", text)
    plan = plan_rename(tmp_path, "VBAT", "+28V_BAT")
    assert plan.changes[0].in_place
    assert plan.also == ["A2: templates pin label VBAT (line 8): change it there too"]
    write_rename(plan)
    assert path.read_text(encoding="utf-8").count("VBAT") == 1


def test_the_quote_style_of_the_word_stays_and_a_new_name_gets_quotes_when_it_needs_them(
    tmp_path: Path,
) -> None:
    text = (
        "connectors:\n  X1:\n    pincount: 2\n    pinlabels: ['VBAT', \"VBAT\"]\n"
        "  X2:\n    pincount: 1\n    pinlabels:\n      - VBAT  # the feed\n"
        "cables:\n  W1: {wirecount: 1}\nconnections:\n  - [X1: [1], W1: [1], X2: [1]]\n"
    )
    path = _write(tmp_path, "Q.yml", text)
    write_rename(plan_rename(tmp_path, "VBAT", "+28V_BAT"))
    got = path.read_text(encoding="utf-8")
    assert "['+28V_BAT', \"+28V_BAT\"]" in got and "- +28V_BAT  # the feed" in got
    # a name that YAML reads as something else is written in quotes: it stays a text
    write_rename(plan_rename(tmp_path, "+28V_BAT", "NO"))
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["connectors"]["X2"]["pinlabels"] == ["NO"]
    assert '- "NO"  # the feed' in path.read_text(encoding="utf-8")


def test_a_file_that_cannot_be_edited_in_place_is_written_again_and_the_list_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = (
        "connectors:\n  X1:\n    pincount: 1\n    pinlabels:\n      - |-\n        VBAT\n"
        "  X2:\n    pincount: 1\n"
        "cables:\n  W1: {wirecount: 1}\nconnections:\n  - [X1: [1], W1: [1], X2: [1]]\n"
    )
    path = _write(tmp_path, "B.yml", text)
    plan = plan_rename(tmp_path, "VBAT", "+28V_BAT")
    assert not plan.changes[0].in_place
    assert main(["rename-signal", "VBAT", "+28V_BAT", "--project", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert (
        "B: changes (written again in the HDS layout: the words cannot be changed in place):" in out
    )
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["connectors"]["X1"]["pinlabels"] == [
        "+28V_BAT"
    ]


def test_the_flatsat_rename_changes_only_label_lines(fs: Path) -> None:
    before = {p.name: p.read_text(encoding="utf-8") for p in fs.glob("*.yml")}
    plan = plan_rename(fs, "GND", "SIG_GND")
    assert all(c.in_place for c in plan.changes)
    written = write_rename(plan)
    assert len(written) == 6
    for path in written:
        old = before[path.name].splitlines()
        new = path.read_text(encoding="utf-8").splitlines()
        assert len(old) == len(new)
        changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
        assert changed and all(
            "pinlabels" in a and b == a.replace("GND", "SIG_GND") for a, b in changed
        )


def test_text_rename_gives_none_when_the_text_does_not_hold_the_word(tmp_path: Path) -> None:
    path = _write(tmp_path, "C.yml", TWINS)
    doc = HarnessDoc.load(path)
    assert text_rename(TWINS, doc, "GND9", "X", tmp_path) is None
    assert text_rename("connectors: [", doc, "VBAT", "X", tmp_path) is None


# ---- CHKG-05: case twins worded by where they are -----------------------------------------
def test_twins_beside_the_old_name_and_twins_elsewhere_are_listed_apart(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "H1.yml", TWINS)
    _write(tmp_path, "H2.yml", TWINS.replace("VBAT", "+5V"))
    plan = plan_rename(tmp_path, "VBAT", "+28V_BAT")
    assert {p.harness for p in plan.twins_beside()} == {"H1"}
    assert {p.harness for p in plan.twins_apart()} == {"H2"}
    main(["rename-signal", "VBAT", "+28V_BAT", "--project", str(tmp_path), "--dry-run"])
    out = capsys.readouterr().out
    assert "other case beside the old name, not changed (it stays a signal of its own; to " in out
    assert "change that label in the Inspector):" in out
    assert "other case in other harnesses, not changed (rename each one by itself" in out


def test_the_clash_after_a_twin_was_joined_does_not_send_the_person_round(tmp_path: Path) -> None:
    _write(tmp_path, "H1.yml", TWINS)
    write_rename(plan_rename(tmp_path, "VBAT", "+28V_BAT"))
    why = plan_rename(tmp_path, "Vbat", "+28V_BAT").blocked()
    assert "a rename would join two signals of one harness into one" in why
    assert "Rename that one first" not in why
    assert "change those labels in the Inspector" in why
