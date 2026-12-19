# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R104 TPL-13, TPL-14 and TPL-15 (fix package FX5), on invented EXAMPLE harnesses:

- TPL-14: the pin direction `passive` (a contact of a switch or a loop, which never drives). The
  rule wire-direction counts it as no output: an output and a passive pin, or two passive pins,
  on one net are no error; two outputs and only inputs stay errors. Old files stay valid.
- TPL-13: the Direction columns of the 5.3 sheets print PWR-IN and PWR-OUT from the role power
  and the direction in or out (PWR without a direction), and PASSIVE; the check of the plan works
  them out on its own.
- TPL-15: the prefixes that the team lists in naming.json come off both ends, so two prefixed
  names of one TX/RX line pair; every remaining finding says how to fix it. Each test failed
  before the fix."""

from __future__ import annotations

from pathlib import Path

from test_drc_support import check_text, hits, reviewed, targets
from test_ods_plan import sheets_of

from hds.adapter import load_harness
from hds.drc.context import signal_relation
from hds.meta import DIRECTIONS, load_meta
from hds.ods import verify_plan, write_plan
from hds.pin_words import direction_words, read_direction
from hds.signal_names import naming_hint, naming_of

# ---- TPL-14: the direction passive ---------------------------------------------------------------

LOOP = """\
connectors:
  J1: {pins: [1, 2], pinlabels: [EXAMPLE_OFF_A, EXAMPLE_OFF_B]}
  J2: {pins: [1, 2], pinlabels: [EXAMPLE_OFF_A, EXAMPLE_OFF_B]}
cables:
  W1: {wirecount: 2, colors: [WH, BU], length: 1 m}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""


def _dirs(j1: str, j2: str) -> dict[str, object]:
    return {
        "pins": {
            "J1": {"1": {"direction": j1}, "2": {"direction": j1}},
            "J2": {"1": {"direction": j2}, "2": {"direction": j2}},
        }
    }


def test_passive_is_a_direction_of_the_sidecar_and_a_built_in_word(tmp_path: Path) -> None:
    assert "passive" in DIRECTIONS and DIRECTIONS[:3] == ("in", "out", "bidir")
    word = read_direction("passive", direction_words())
    assert word is not None and word.direction == "passive"
    word = read_direction("Passive ", direction_words())  # the built-in word PASSIVE
    assert word is not None and word.direction == "passive" and word.role is None
    meta = tmp_path / "h.meta.yaml"
    meta.write_text("pins:\n  J1:\n    '1': {direction: passive}\n", encoding="utf-8")
    assert load_meta(meta).pin("J1", "1").direction == "passive"
    # the team still extends the words (naming.json direction_words)
    team = direction_words({"CONTACT": {"direction": "passive"}})
    found = read_direction("contact", team)
    assert found is not None and found.direction == "passive"


def test_an_output_and_a_passive_pin_are_no_error(tmp_path: Path) -> None:
    for j1, j2 in (("out", "passive"), ("passive", "passive"), ("passive", "in")):
        r = check_text(tmp_path, LOOP, meta=_dirs(j1, j2))
        assert hits(r, "wire-direction") == [], (j1, j2)
        assert r.status("wire-direction") == "pass", (j1, j2)


def test_two_outputs_and_only_inputs_stay_errors(tmp_path: Path) -> None:
    r = check_text(tmp_path, LOOP, meta=_dirs("out", "out"))
    assert {f.severity for f in hits(r, "wire-direction")} == {"error"}
    assert "2 outputs" in hits(r, "wire-direction")[0].message
    r = check_text(tmp_path, LOOP, meta=_dirs("in", "in"))
    assert "only inputs" in hits(r, "wire-direction")[0].message


# ---- TPL-13 and TPL-14: the Direction words of the 5.3 sheets ------------------------------------

POWER = """\
connectors:
  J1: {pins: [1, 2, 3, 4, 5], pinlabels: [EXAMPLE_PWR_IN, EXAMPLE_PWR_OUT, EXAMPLE_PWR, EX_RTN,
       EXAMPLE_LOOP]}
  J2: {pins: [1, 2, 3, 4, 5], pinlabels: [EXAMPLE_PWR_IN, EXAMPLE_PWR_OUT, EXAMPLE_PWR, EX_RTN,
       EXAMPLE_LOOP]}
cables:
  W1: {wirecount: 5, colors: [RD, OG, YE, BK, WH], length: 1 m}
connections:
  - - J1: [1, 2, 3, 4, 5]
    - W1: [1, 2, 3, 4, 5]
    - J2: [1, 2, 3, 4, 5]
"""
POWER_META = """\
connectors:
  J1: {length_to: rear}
  J2: {length_to: rear}
pins:
  J1:
    "1": {role: power, direction: in}
    "2": {role: power, direction: out}
    "3": {role: power}
    "4": {role: return, direction: in}
    "5": {direction: passive}
  J2:
    "1": {role: ground}
    "5": {direction: passive}
"""


def test_the_direction_columns_print_pwr_in_pwr_out_and_passive(tmp_path: Path) -> None:
    yml = tmp_path / "pwr.yml"
    yml.write_text(POWER, encoding="utf-8")
    (tmp_path / "pwr.meta.yaml").write_text(POWER_META, encoding="utf-8")
    view = load_harness(yml)
    plan = write_plan(view, tmp_path / "pwr.ods")
    assert verify_plan(plan, view) == []  # the check works the words out on its own
    sheets = sheets_of(plan.read_bytes())
    rows = sheets["pwr"]
    near = {r[7]: (r[9], r[22]) for r in rows if len(r) > 22 and isinstance(r[7], float)}
    assert {k: v[0] for k, v in near.items()} == {
        1.0: "PWR-IN", 2.0: "PWR-OUT", 3.0: "PWR", 4.0: "PWR-RET", 5.0: "PASSIVE"
    }  # fmt: skip
    assert near[1.0][1] == "GND" and near[5.0][1] == "PASSIVE"
    notes = " ".join(str(v) for r in sheets["Notes"] for v in r)
    assert "PWR-IN power input" in notes and "PASSIVE a contact that never drives" in notes
    pinout = {(r[0], r[1]): r[2] for r in sheets["Pinout"] if len(r) > 2}
    assert pinout["5", "EXAMPLE_LOOP"] == "passive"  # the standard plan: the sidecar value


# ---- TPL-15: team prefixes off both ends ---------------------------------------------------------

UART = """\
connectors:
  J1: {pins: [1, 2, 3, 4], pinlabels: [EXSE_CMD_TX_P, EXSE_CMD_TX_N, EXSE_CMD_RX_P, EX_GND]}
  J2: {pins: [1, 2, 3, 4], pinlabels: [UART_RX_P, UART_RX_N, UART_TX_N, EX_SGND]}
cables:
  W1: {wirecount: 4, colors: [WH, BU, GN, BK], length: 1 m}
connections:
  - - J1: [1, 2, 3, 4]
    - W1: [1, 2, 3, 4]
    - J2: [1, 2, 3, 4]
"""
PREFIXES = {"prefixes": ["EXSE_CMD", "UART"]}


def test_team_prefixes_come_off_both_ends() -> None:
    n = naming_of(PREFIXES)
    assert signal_relation("EXSE_CMD_TX_P", "UART_RX_P", n) == "counterpart"
    assert signal_relation("EXSE_CMD_TX_P", "UART_TX_P", n) == "equal"
    assert signal_relation("EXSE_CMD_TX_P", "UART_RX_N", n) == ""  # a crossing stays
    # without team prefixes nothing comes off (the built-in naming is as it was)
    assert signal_relation("EXSE_CMD_TX_P", "UART_RX_P") == ""
    # a device-scoped prefix counts the same way
    dev = naming_of({"devices": {"EXAMPLE_EGSE": {"prefixes": ["EXSE_CMD"]}}, "prefixes": ["UART"]})
    assert signal_relation("EXSE_CMD_TX_P", "UART_RX_P", dev.at("EXAMPLE_EGSE", "EX")) != ""
    assert signal_relation("EXSE_CMD_TX_P", "UART_RX_P", dev.at("EX")) == ""


def test_the_hint_offers_a_prefix_for_each_name() -> None:
    hint = naming_hint("EXSE_CMD_TX_P", "UART_RX_P")
    assert '"EXSE_CMD" and "UART" to prefixes' in hint and "every device" in hint
    hint = naming_hint("EXSE_CMD_TX_P", "UART_RX_P", None, "EXAMPLE_EGSE", "EXAMPLE_OBC")
    assert '"EXAMPLE_EGSE": {"prefixes": ["EXSE_CMD"]}' in hint
    assert '"EXAMPLE_OBC": {"prefixes": ["UART"]}' in hint
    # never for a crossing, nor for two names that only end alike
    assert naming_hint("EXSE_CMD_TX_P", "UART_RX_N") == ""
    assert naming_hint("EX_PWR_ON_1", "EX_HTR_ON_1") == ""


def test_the_rule_pairs_prefixed_names_and_hints_on_every_finding(tmp_path: Path) -> None:
    r = check_text(tmp_path, UART)
    found = hits(r, "wire-signal-mismatch")
    assert [f.target for f in found] == ["W1:1", "W1:2", "W1:3", "W1:4"]
    assert all("config/naming.json" in f.message for f in found)
    assert '"EXSE_CMD" and "UART" to prefixes' in found[0].message
    assert "line_ends" in found[3].message and "crossed pair" in found[3].message
    r = check_text(tmp_path, UART, config=reviewed(naming=PREFIXES))
    # W1:3 is a crossed pair (RX_P to TX_N); W1:4 two names of ground
    assert targets(r, "wire-signal-mismatch") == ["W1:3", "W1:4"]


def test_connect_by_signal_names_prefers_a_prefix_off_one_end() -> None:
    from hds.gui.lookup import signal_matches
    from hds.yaml_writer import HarnessDoc

    doc = HarnessDoc()
    for cid, names in (
        ("J1", ["EXA_TX", "EXB_TX"]),
        ("J2", ["EXA_RX", "EXB_RX"]),
    ):
        doc.add_connector(cid, "1, 2")
        for i, name in enumerate(names, start=1):
            doc.set_signal(cid, str(i), name)
    n = naming_of({"prefixes": ["EXA", "EXB"]})
    # J1:1 EXA_TX pairs with J2:1 EXA_RX (one prefix, the same on both: a direct counterpart)
    # and EXB_TX with EXB_RX, never across the two interfaces
    found = [(m.pin_a, m.pin_b) for m in signal_matches(doc, "J1", "J2", n)]
    assert found == [("1", "1"), ("2", "2")]
    two = HarnessDoc()
    for cid, names in (("J1", ["EXA_TX"]), ("J2", ["EXB_RX"])):
        two.add_connector(cid, "1")
        two.set_signal(cid, "1", names[0])
    assert [m.relation for m in signal_matches(two, "J1", "J2", n)] == ["counterpart"]
    assert signal_matches(two, "J1", "J2") == []
