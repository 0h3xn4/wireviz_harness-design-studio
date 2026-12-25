# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R167: words that YAML reads as something else (core part, R-YAML-01 to R-YAML-05).

YAML 1.1, as WireViz and HDS read it (`yaml.safe_load`), reads a relay pin label `NO` as false
(the label is gone), `ON` as true (the pin 1), a pin `010` as the octal number 8 and `1:20` as
80. HDS said nothing (reproduced on 9c2d7a5: `drc` gave no finding, `wires --export` wrote an
empty From signal and X1:3 -> X2:8). Now the rule `yaml-reads-as` names each such word where a
name is meant, the WireViz error of a collision names the word, and every file that opened
before still opens. EXAMPLE data only."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from hds.adapter import HarnessError, load_harness
from hds.blocks import BlocksError, blocks_from_text
from hds.drc import run_drc
from hds.library import load_library
from hds.meta import MetaError, meta_from_text
from hds.yaml_words import blocks_words, harness_words, quoted, read_as, sidecar_words

RELAY = """\
connectors:
  X1:
    pinlabels: [COM, NO, NC, A, B]
  X2:
    pins: [01, 02, 010, 4, 5]
cables:
  W1:
    wirecount: 5
    length: 1.50
connections:
  - - X1: [1, 2, 3, 4, 5]
    - W1: [1, 2, 3, 4, 5]
    - X2: [01, 02, 010, 4, 5]
"""

# ON among the labels is true, which is 1 to Python: WireViz finds the pin 1 twice
COLLISION = """\
connectors:
  X1:
    pins: [1, 2, 3]
    pinlabels: [C, ON, OFF]
  X2:
    pins: [1, 2, 3]
cables:
  W1:
    wirecount: 3
connections:
  - - X1: [1, 2, 3]
    - W1: [1, 2, 3]
    - X2: [1, 2, 3]
"""


def _cli(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "hds.cli", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


@pytest.fixture
def relay(tmp_path: Path) -> Path:
    path = tmp_path / "relay.yml"
    path.write_text(RELAY, encoding="utf-8")
    return path


# ---- R-YAML-01: the words, where a name is meant ------------------------------------------------
def test_the_words_of_the_reproduced_harness_are_found_with_line_and_fix() -> None:
    got = [w.text for w in harness_words(RELAY, "relay.yml")]
    assert got == [
        "relay.yml, line 3, column 22: X1 pinlabels: NO is read as false; write 'NO' (in quotes)",
        "relay.yml, line 5, column 20: X2 pins: 010 is read as 8; write 10",
        "relay.yml, line 13, column 20: connections[0] X2: 010 is read as 8; write 10",
    ]


@pytest.mark.parametrize(
    ("word", "read"),
    [
        ("NO", "false"), ("No", "false"), ("no", "false"), ("OFF", "false"), ("false", "false"),
        ("ON", "true"), ("YES", "true"), ("on", "true"), ("true", "true"),
        ("010", "8"), ("017", "15"), ("1:20", "80"), ("0x1A", "26"), ("1_000", "1000"),
        ("1.10", "1.1"), ("2.50", "2.5"), (".5", "0.5"), ("null", "null (nothing)"),
        ("~", "null (nothing)"),
    ],
)  # fmt: skip
def test_each_kind_of_word_is_named_with_what_yaml_reads(word: str, read: str) -> None:
    text = f"connectors:\n  X1:\n    pinlabels: [A, {word}]\n"
    (w,) = harness_words(text)
    assert (w.written, w.read) == (word, read)


@pytest.mark.parametrize("word", ["01", "07", "1", "12", "1.5", "1.0", "COM", "NC", "Y", "n"])
def test_a_word_read_as_written_is_no_finding(word: str) -> None:
    """`01` is the pin 1 (a plain decimal number), `1.5` reads as 1.5, and the safe loader of
    PyYAML reads Y and n as text (YAML 1.1 lists them, PyYAML does not). (A pin `08` is the
    text 08 while `07` is the number 7: named since R175, CHKF-03.)"""
    assert harness_words(f"connectors:\n  X1:\n    pins: [{word}]\n") == ()


def test_quoted_words_and_number_places_are_not_judged() -> None:
    text = (
        "connectors:\n  X1:\n    pinlabels: ['NO', \"ON\"]\n    pins: [1, 2]\n"
        "cables:\n  W1:\n    length: 1.50\n    gauge: 0.50\n    wirecount: 010\n"
        "options:\n  bgcolor: NO\n"
    )
    assert harness_words(text) == ()


def test_names_loops_wirelabels_and_connection_entries_are_judged() -> None:
    text = (
        "connectors:\n  ON:\n    loops: [[1, 010]]\n"
        "cables:\n  W1:\n    wirelabels: [A, 1.10]\n"
        "connections:\n  - - ON\n    - W1: [010]\n"
    )
    got = [(w.place, w.written) for w in harness_words(text)]
    assert got == [
        ("connectors", "ON"),
        ("ON loops", "010"),
        ("W1 wirelabels", "1.10"),
        ("connections[0]", "ON"),
        ("connections[0] W1", "010"),
    ]


def test_an_anchor_is_named_once() -> None:
    text = "connectors:\n  X1:\n    pinlabels: &l [NO]\n  X2:\n    pinlabels: *l\n"
    assert [w.written for w in harness_words(text)] == ["NO"]


def test_a_file_that_is_no_yaml_mapping_gives_no_words() -> None:
    assert harness_words("connectors: [") == ()
    assert harness_words("- NO") == ()
    assert sidecar_words("::") == ()


def test_read_as_ignores_quoted_scalars() -> None:
    import yaml

    node = yaml.compose("'NO'", Loader=yaml.SafeLoader)
    assert read_as(node) is None


# ---- R-YAML-02: the sidecar and the block diagram ----------------------------------------------
def test_the_keys_and_text_fields_of_a_sidecar_are_judged() -> None:
    text = (
        "connectors:\n  ON: {part_id: 010, icd_version: 1.10}\n"
        "pins:\n  K1:\n    NO: {level: 28V, function: 1.10, current_a: 1.50}\n"
        "wires:\n  W1:\n    1: {label: 1:20}\n"
    )
    got = [w.message for w in sidecar_words(text, "x.meta.yaml")]
    assert got == [
        "connectors: ON is read as true; write 'ON' (in quotes)",
        "connectors.ON.part_id: 010 is read as 8; write '010' (in quotes)",
        "connectors.ON.icd_version: 1.10 is read as 1.1; write '1.10' (in quotes)",
        "pins.K1: NO is read as false; write 'NO' (in quotes)",
        "pins.K1.NO.function: 1.10 is read as 1.1; write '1.10' (in quotes)",
        "wires.W1.1.label: 1:20 is read as 80; write '1:20' (in quotes)",
    ]


def test_the_texts_of_a_block_diagram_are_judged() -> None:
    text = (
        "blocks:\n  OBC: {type: flight, notes: 1.10}\n"
        "interfaces:\n- {id: IF-1, from: OBC, to: OBC, name: 2.50, type: data}\n"
    )
    got = [w.message for w in blocks_words(text)]
    assert got == [
        "blocks.OBC.notes: 1.10 is read as 1.1; write '1.10' (in quotes)",
        "interfaces[0].name: 2.50 is read as 2.5; write '2.50' (in quotes)",
    ]


def test_a_refused_true_or_false_says_to_write_quotes(tmp_path: Path) -> None:
    """A text field of the sidecar or a name of the block diagram that YAML read as true or
    false does not open (as before); its message now says why and how to write it."""
    with pytest.raises(MetaError, match="write such a word in quotes, such as 'NO'"):
        meta_from_text(tmp_path / "x.meta.yaml", "pins:\n  X1:\n    1: {level: NO}\n")
    blocks = "format: 1\ninterfaces:\n- {id: ON, from: A, to: B, type: data}\n"
    with pytest.raises(BlocksError, match=r"interfaces\[0\]\.id: give a name as a text, not "):
        blocks_from_text(tmp_path / "system.blocks.yaml", blocks)


# ---- R-YAML-03: the rule yaml-reads-as --------------------------------------------------------
def test_drc_names_each_word_on_its_connector(relay: Path) -> None:
    report = run_drc(load_harness(relay))
    found = [(f.target, f.message) for f in report.findings if f.rule_id == "yaml-reads-as"]
    assert sorted(found) == [
        ("X1", "relay.yml, line 3, column 22: X1 pinlabels: NO is read as false; write 'NO' "
         "(in quotes)"),
        ("X2", "relay.yml, line 13, column 20: connections[0] X2: 010 is read as 8; write 10"),
        ("X2", "relay.yml, line 5, column 20: X2 pins: 010 is read as 8; write 10"),
    ]  # fmt: skip
    assert {f.severity for f in report.findings if f.rule_id == "yaml-reads-as"} == {"warning"}


def test_drc_names_the_words_of_the_sidecar(relay: Path) -> None:
    relay.with_name("relay.meta.yaml").write_text(
        "connectors:\n  X1: {part_id: 0123}\n", encoding="utf-8"
    )
    found = [f for f in run_drc(load_harness(relay)).findings if f.rule_id == "yaml-reads-as"]
    assert ("X1", "relay.meta.yaml, line 2, column 17: connectors.X1.part_id: 0123 is read as "
            "83; write '0123' (in quotes)") in [(f.target, f.message) for f in found]  # fmt: skip


def test_a_harness_without_such_words_has_no_finding_and_no_skip(tmp_path: Path) -> None:
    path = tmp_path / "ok.yml"
    path.write_text(quoted(RELAY, harness_words(RELAY)), encoding="utf-8")
    report = run_drc(load_harness(path))
    assert not [f for f in report.findings if f.rule_id == "yaml-reads-as"]
    assert not [n for n in report.not_checked if n.rule_id == "yaml-reads-as"]


def test_the_command_line_lists_the_warning_and_its_fix(relay: Path) -> None:
    run = _cli("drc", relay.name, "--json", cwd=relay.parent)
    data = json.loads(run.stdout)
    rules = [f["rule_id"] for f in data["findings"]]
    assert rules.count("yaml-reads-as") == 3


def test_the_rule_can_be_waived_and_is_a_known_rule_id() -> None:
    from hds.config import RULE_IDS

    assert "yaml-reads-as" in RULE_IDS


# ---- R-YAML-04: a collision names the word ----------------------------------------------------
def test_a_collision_of_on_with_pin_1_names_the_word(tmp_path: Path) -> None:
    path = tmp_path / "on.yml"
    path.write_text(COLLISION, encoding="utf-8")
    with pytest.raises(HarnessError) as exc:
        load_harness(path)
    assert str(exc.value) == (
        "on.yml, line 2, column 3: X1:1 is defined both in pinlabels and pins, for different "
        "pins. YAML reads ON in X1 pinlabels as true, OFF in X1 pinlabels as false (true is 1 "
        "and false is 0 to WireViz). Write 'ON' (in quotes), and the others alike."
    )


def test_quoting_the_words_makes_the_collision_open(tmp_path: Path) -> None:
    path = tmp_path / "on.yml"
    path.write_text(quoted(COLLISION, harness_words(COLLISION)), encoding="utf-8")
    view = load_harness(path)
    assert view.connector("X1").signals == {"1": "C", "2": "ON", "3": "OFF"}  # type: ignore[union-attr]


# ---- R-YAML-05: every file still opens; quoted() changes only the words ------------------------
def test_the_file_still_opens_and_reads_as_before(relay: Path) -> None:
    view = load_harness(relay)
    assert view.connector("X2").pins == ("1", "2", "8", "4", "5")  # type: ignore[union-attr]
    assert "2" not in view.connector("X1").signals  # type: ignore[union-attr]


def test_quoted_changes_only_the_words_and_reads_as_written(relay: Path) -> None:
    text = relay.read_text(encoding="utf-8")
    new = quoted(text, harness_words(text))
    assert new == text.replace("COM, NO,", "COM, 'NO',").replace(" 010,", " 10,")
    assert harness_words(new) == ()
    relay.write_text(new, encoding="utf-8")
    view = load_harness(relay)
    assert view.connector("X1").signals["2"] == "NO"  # type: ignore[union-attr]
    assert view.connector("X2").pins == ("1", "2", "10", "4", "5")  # type: ignore[union-attr]
    assert view.yaml_words == ()


def test_quoted_keeps_the_line_ends_of_a_windows_file(tmp_path: Path) -> None:
    """A file with CRLF line ends (written on Windows) keeps them: only the words change."""
    raw = RELAY.replace("\n", "\r\n").encode("utf-8")
    path = tmp_path / "relay.yml"
    path.write_bytes(raw)
    text = raw.decode("utf-8")
    words = load_harness(path).yaml_words
    assert [w.written for w in words] == ["NO", "010", "010"]
    new = quoted(text, words)
    assert new == text.replace("COM, NO,", "COM, 'NO',").replace(" 010,", " 10,")
    assert new.count("\r\n") == text.count("\r\n")


def test_quoted_leaves_a_word_that_moved() -> None:
    words = harness_words(RELAY)
    assert quoted("x" + RELAY, words) != quoted(RELAY, words)
    assert "'NO'" not in quoted("x" + RELAY, words)


def test_library_lists_the_words_of_its_entries(tmp_path: Path) -> None:
    lib = tmp_path / "library"
    lib.mkdir()
    (lib / "relay.yml").write_text(
        "connectors:\n  K1:\n    pinlabels: [COM, NO, NC]\n", encoding="utf-8"
    )
    library = load_library(lib)
    assert [w.message for w in library.words] == [
        "K1 pinlabels: NO is read as false; write 'NO' (in quotes)"
    ]
    assert library.entries and not library.problems
