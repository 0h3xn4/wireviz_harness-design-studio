# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Signal names in two naming styles (AIT import finding IMP-10): one device writes `RS422_TXA`
where the far device writes `RX_P`. The TX at one end is the RX at the other, and `A` is that
device's word for the `P` line. Which ending is the + line differs between makers (for RS-422
and RS-485 some write A for +, others A for -), so no A/B rule is built in: the project says
how its devices write names in `config/naming.json` (`line_ends`, `same_endings`, `prefixes`).
A real crossing (TXA to RX_N where A is P) stays a warning. All names are EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_drc_support import check_text, hits, reviewed, targets

from hds.config import ConfigError, check_file, load_config
from hds.drc.context import signal_relation
from hds.provenance import input_files
from hds.signal_names import BUILT_IN, naming_hint, naming_of, partner_relation

# The two devices of the AIT harness TH1 (anonymised): the box writes RS422_TXA, the test
# equipment RX_P.
TH1 = """
connectors:
  J1: {pins: [14, 16, 17, 18, 8], pinlabels: [RS422_TXA, RS422_TXB, RS422_RXB, RS422_RXA, RTN]}
  J2: {pins: [4, 5, 9, 8, 1], pinlabels: [RX_P, RX_N, TX_N, TX_P, GND]}
cables:
  W1: {wirecount: 5, gauge: 24 AWG, length: 1 m}
connections:
  - - J1: [14, 16, 17, 18, 8]
    - W1: [1, 2, 3, 4, 5]
    - J2: [%s]
"""
STRAIGHT = TH1 % "4, 5, 9, 8, 1"
CROSSED = TH1 % "5, 4, 9, 8, 1"  # TXA to RX_N and TXB to RX_P: a crossed pair
STYLES = {"same_endings": [["A", "P"], ["B", "N"]], "prefixes": ["RS422"]}


def styles(**extra: object) -> object:
    return naming_of({**STYLES, **extra})


# ---- the comparison --------------------------------------------------------------------------


def test_built_in_endings_and_separators() -> None:
    assert signal_relation("TX+", "TX_P") == "equal"  # + and P: the same line
    assert signal_relation("TX-", "tx n") == "equal"
    assert signal_relation("UART_TXP", "UART_RX_P") == "counterpart"  # glued ending
    assert signal_relation("SPW.DOUT_P", "SPW_DIN+") == "counterpart"
    assert signal_relation("TX+", "TX-") == ""  # the two lines of a pair stay apart
    assert signal_relation("TXP", "RXN") == ""
    assert signal_relation("CAN_H", "CAN_L") == ""
    assert signal_relation("FSS3-GND", "FSS3 GND") == "equal"  # - between words separates
    assert signal_relation("+5V", "5V") == ""  # a sign in front stays


def test_a_b_endings_and_prefixes_are_not_built_in() -> None:
    assert signal_relation("RS422_TXA", "RX_P") == ""
    assert signal_relation("TXA", "RX_P") == ""
    assert signal_relation("RS422_TX", "TX") == ""


def test_the_project_says_how_its_devices_write_names() -> None:
    n = styles()
    assert signal_relation("RS422_TXA", "RX_P", n) == "counterpart"
    assert signal_relation("RS422_TXB", "RX_N", n) == "counterpart"
    assert signal_relation("RS422_RXA", "TX+", n) == "counterpart"
    assert signal_relation("RS422_TXA", "TXA", n) == "equal"
    assert signal_relation("RS-422 TXA", "RX_P", n) == "counterpart"  # any separator
    # a real crossing stays a mismatch
    assert signal_relation("RS422_TXA", "RX_N", n) == ""
    assert signal_relation("RS422_TXA", "RX_B", n) == ""
    # the team's prefixes come off both ends too (R104 TPL-15), not without them
    m = styles(prefixes=["RS422", "UART"])
    assert signal_relation("RS422_TX", "UART_RX", m) == "counterpart"
    assert signal_relation("RS422_TX", "UART_RX", m, both_ends=False) == ""
    assert signal_relation("RS422_TX", "UART_RX", n) == ""  # UART is no prefix of n
    assert signal_relation("RS422_TX", "RX", m) == "counterpart"
    # endings count only at the end of a name
    assert signal_relation("A_CLK", "P_CLK", n) == ""


def test_the_project_adds_its_own_line_ends() -> None:
    assert signal_relation("CMD_P", "RSP_P") == ""
    n = naming_of({"line_ends": [["CMD", "RSP"]]})
    assert signal_relation("CMD_P", "RSP_P", n) == "counterpart"
    assert signal_relation("CMD_P", "RSP_N", n) == ""
    assert signal_relation("UART_TX", "UART_RX", n) == "counterpart"  # the built-ins stay


def test_partner_names_use_the_same_comparison() -> None:
    n = styles()
    assert partner_relation("PL_TXA", "RX_P", "OBC", "PL", n) == "partner-counterpart"
    assert partner_relation("PL_TXA", "RX_P", "OBC", "PL", BUILT_IN) == ""


def test_the_hint_names_the_endings_and_the_prefix() -> None:
    hint = naming_hint("RS422_TXA", "RX_P", BUILT_IN)
    assert '["A", "P"]' in hint and '"RS422"' in hint and "config/naming.json" in hint
    assert '["B", "N"]' in naming_hint("TXB", "RX_N", BUILT_IN)
    # never a hint that would make the two lines of a pair the same
    assert naming_hint("CH1_A", "CH1_B", BUILT_IN) == ""
    assert naming_hint("TX_P", "RX_N", BUILT_IN) == ""
    assert naming_hint("V_OUT", "+5V", BUILT_IN) == ""
    # with the styles set, a crossing gets no hint either
    assert naming_hint("RS422_TXA", "RX_N", styles()) == ""


# ---- the config file -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        {"same_endings": [["A", "P"], ["A", "N"]]},  # P and N the same: refused
        {"same_endings": [["P", "N"]]},
        {"same_endings": [["A", "+"], ["A", "-"]]},
        {"same_endings": [["AB", "P"]]},  # an ending is one letter, one number or a sign
        {"same_endings": [["A", "A"]]},
        {"line_ends": [["TX", "TX"]]},
        {"line_ends": [["TX", "R X"]]},
        {"prefixes": ["RS422", ""]},
        {"prefixes": ["_"]},
    ],
)
def test_wrong_naming_values_are_refused(data: dict[str, object]) -> None:
    with pytest.raises(ConfigError):
        check_file("naming", {"placeholder": False, **data})


def test_the_naming_values_are_read(tmp_path: Path) -> None:
    (tmp_path / "naming.json").write_text(
        json.dumps({"placeholder": False, **STYLES}), encoding="utf-8"
    )
    n = naming_of(load_config(tmp_path).file("naming").values())
    assert signal_relation("RS422_TXA", "RX_P", n) == "counterpart"


# ---- the rule --------------------------------------------------------------------------------


def test_without_the_styles_the_rule_warns_and_says_how_to_teach_it(tmp_path: Path) -> None:
    r = check_text(tmp_path, STRAIGHT)
    assert targets(r, "wire-signal-mismatch") == ["W1:1", "W1:2", "W1:3", "W1:4", "W1:5"]
    first = hits(r, "wire-signal-mismatch")[0].message
    assert '["A", "P"]' in first and "config/naming.json" in first
    # RTN and GND: nothing to add, the keys of naming.json and the check of the wire (TPL-15)
    last = hits(r, "wire-signal-mismatch")[4].message
    assert "add " not in last and "crossed pair" in last and "line_ends" in last


def test_with_the_styles_only_real_differences_stay(tmp_path: Path) -> None:
    r = check_text(tmp_path, STRAIGHT, config=reviewed(naming=STYLES))
    assert targets(r, "wire-signal-mismatch") == ["W1:5"]  # RTN and GND: a waiver


def test_with_the_styles_a_crossed_pair_is_still_found(tmp_path: Path) -> None:
    r = check_text(tmp_path, CROSSED, config=reviewed(naming=STYLES))
    assert targets(r, "wire-signal-mismatch") == ["W1:1", "W1:2", "W1:5"]
    assert "add " not in hits(r, "wire-signal-mismatch")[0].message  # nothing offered


def test_a_placeholder_naming_file_is_not_used(tmp_path: Path) -> None:
    r = check_text(tmp_path, STRAIGHT, config={"naming": {"placeholder": True, **STYLES}})
    assert len(targets(r, "wire-signal-mismatch")) == 5


def test_the_naming_file_is_an_input_only_when_the_rules_read_it(tmp_path: Path) -> None:
    yml = tmp_path / "h.yml"
    yml.write_text(STRAIGHT, encoding="utf-8")
    folder = tmp_path / "config"
    folder.mkdir()
    naming = folder / "naming.json"
    naming.write_text(json.dumps({"placeholder": False, "role_map": {"GND": "ground"}}))
    names = [f.file for f in input_files(yml, None, load_config(folder))]
    assert "config/naming.json" not in names
    naming.write_text(json.dumps({"placeholder": False, **STYLES}))
    names = [f.file for f in input_files(yml, None, load_config(folder))]
    assert "config/naming.json" in names


def test_a_plan_with_the_naming_file_as_an_input_passes_its_check(tmp_path: Path) -> None:
    """The plan lists naming.json on Provenance when the rules read it; the check of the plan
    (export, plan --verify) expects it there too (it did not: every export of a project with
    naming styles failed its plan check)."""
    from hds.adapter import load_harness
    from hds.ods import verify_plan, write_plan

    yml = tmp_path / "h.yml"
    yml.write_text(STRAIGHT, encoding="utf-8")
    folder = tmp_path / "config"
    folder.mkdir()
    (folder / "naming.json").write_text(json.dumps({"placeholder": False, **STYLES}))
    view = load_harness(yml, None, folder)
    plan = write_plan(view, tmp_path / "h.ods")
    assert verify_plan(plan, view) == []


# ---- Connect by signal names -----------------------------------------------------------------


def test_connect_by_signal_names_uses_the_styles() -> None:
    from hds.gui.lookup import signal_matches
    from hds.yaml_writer import HarnessDoc

    doc = HarnessDoc()
    for cid, names in (("J1", ["RS422_TXA", "RS422_TXB"]), ("J2", ["RX_N", "RX_P"])):
        doc.add_connector(cid, "1, 2")
        for i, name in enumerate(names, start=1):
            doc.set_signal(cid, str(i), name)
    assert signal_matches(doc, "J1", "J2") == []
    found = [(m.pin_a, m.pin_b, m.relation) for m in signal_matches(doc, "J1", "J2", styles())]
    assert found == [("1", "2", "counterpart"), ("2", "1", "counterpart")]
