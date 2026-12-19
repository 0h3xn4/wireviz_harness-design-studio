# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules on WireViz pin mates (`-->`) that the archive ran on links: link-unpaired,
link-signal-mismatch and link-power-return (link-direction is in test_drc_electrical.py), and
pin-shared (several wire ends on one pin; a splice and a pin marked shared by design are left
out) and pin-shared-mark (a shared mark on a pin with fewer than two wires). Device links of the
archive are not on the core (rule 1): a mate of two connectors of one harness is the link here."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from test_drc_support import check, hits, skipped, targets

from hds.adapter import load_harness
from hds.drc import DrcReport, run_drc
from hds.drc.context import signal_relation
from hds.meta import MetaError


def mated(a: list[str], b: list[str], mates: list[int] | None = None) -> dict[str, Any]:
    """Two connectors J1 and P1 (EXAMPLE) whose pins `mates` (default: all of P1) are mated pin
    by pin; `a` and `b` are the signal names ("" for none)."""
    mates = mates if mates is not None else list(range(1, len(b) + 1))
    return {
        "metadata": {"title": "Mated pair (EXAMPLE)"},
        "connectors": {
            "J1": {"pins": list(range(1, len(a) + 1)), "pinlabels": a},
            "P1": {"pins": list(range(1, len(b) + 1)), "pinlabels": b},
        },
        "connections": [[{"J1": mates}, "-->", {"P1": mates}]],
    }


def run(tmp_path: Path, harness: dict[str, Any], meta: dict[str, Any] | None = None) -> DrcReport:
    yml = tmp_path / "mated.yml"
    yml.write_text(yaml.safe_dump(harness, sort_keys=False), encoding="utf-8")
    side = tmp_path / "mated.meta.yaml"
    side.write_text(yaml.safe_dump(meta or {}), encoding="utf-8")
    return run_drc(load_harness(yml, meta_path=side))


def roles(**by_pin: str) -> dict[str, Any]:
    """Pin roles of the sidecar: `J1_3="power"` is the role of pin 3 of J1."""
    out: dict[str, Any] = {}
    for key, role in by_pin.items():
        cid, pin = key.split("_")
        out.setdefault(cid, {})[pin] = {"role": role}
    return {"pins": out}


# ---- signal names --------------------------------------------------------------------------------


def test_same_names_and_the_two_ends_of_a_line_are_related() -> None:
    assert signal_relation("CLK+", " clk+ ") == "equal"
    assert signal_relation("UART_TX", "UART_RX") == "counterpart"
    assert signal_relation("SPW_DOUT+", "SPW_DIN+") == "counterpart"
    assert signal_relation("TXD", "RXD") == "counterpart"
    assert signal_relation("TX1", "RX1") == "counterpart"
    assert signal_relation("UART_TX", "SYNC_RX") == ""
    assert signal_relation("TX1", "RX2") == ""
    assert signal_relation("+28V", "RTN") == ""
    assert signal_relation("", "") == "" and signal_relation(None, "TX") == ""


def test_a_mate_of_the_two_ends_of_a_line_passes(tmp_path: Path) -> None:
    r = run(tmp_path, mated(["UART_TX", "UART_RX", "+28V"], ["UART_RX", "UART_TX", "+28V"]))
    assert hits(r, "link-signal-mismatch") == [] and r.status("link-signal-mismatch") == "pass"
    assert hits(r, "link-unpaired") == [] and r.status("link-unpaired") == "pass"


def test_a_mate_of_two_different_names_is_found(tmp_path: Path) -> None:
    r = run(tmp_path, mated(["UART_TX", "+28V"], ["SYNC_RX", "+28V"]))
    [f] = hits(r, "link-signal-mismatch")
    assert f.target == "J1:1+P1:1" and f.severity == "warning"
    assert f.message == (
        "The mate of J1 and P1 pairs pin 1 of J1 with pin 1 of P1, but their signals differ "
        '(UART_TX and SYNC_RX). If both ICDs mean the same line, add "UART" and "SYNC" to '
        "prefixes in config/naming.json (for every device of the project)"
    )  # a prefix for each name (R104 TPL-15)
    assert f.requirement == "" and f.fix.startswith("Check the pin mate")


def test_a_named_pin_mated_with_a_pin_without_a_name_is_found(tmp_path: Path) -> None:
    r = run(tmp_path, mated(["CMD", ""], ["CMD", "STATUS"]))
    [f] = hits(r, "link-signal-mismatch")
    assert f.target == "J1:2+P1:2"
    assert "pin 2 of J1 has no signal while the other is named STATUS" in f.message


def test_a_signal_mismatch_can_be_waived(tmp_path: Path) -> None:
    waiver = {"rule_id": "link-signal-mismatch", "target": "J1:1+P1:1", "reason": "EXAMPLE"}
    r = run(tmp_path, mated(["A"], ["B"]), {"waivers": [waiver]})
    assert hits(r, "link-signal-mismatch") == []
    assert [f.target for f in r.waived] == ["J1:1+P1:1"]


# ---- link-unpaired -------------------------------------------------------------------------------


def test_a_named_pin_that_no_mate_pairs_is_found(tmp_path: Path) -> None:
    r = run(tmp_path, mated(["CMD", "STATUS", "SYNC"], ["CMD", "STATUS"]))
    [f] = hits(r, "link-unpaired")
    assert f.target == "J1:3" and f.severity == "warning"
    assert f.message == "Pin 3 of J1 is named SYNC, but no pin mate of J1 with P1 pairs it"


def test_a_spare_pin_or_a_pin_without_a_name_is_not_unpaired(tmp_path: Path) -> None:
    r = run(tmp_path, mated(["CMD", "SYNC"], ["CMD"]), roles(J1_2="spare"))
    assert hits(r, "link-unpaired") == []
    r = run(tmp_path, mated(["CMD", ""], ["CMD"]))
    assert hits(r, "link-unpaired") == []


def test_a_harness_without_pin_mates_has_no_unpaired_pin(tmp_path: Path) -> None:
    r = check(tmp_path, "power.yml")
    assert hits(r, "link-unpaired") == [] and r.status("link-unpaired") == "pass"


def test_a_whole_connector_mate_is_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, "fanout.yml")  # J2 ==> J3
    for rule, what in (
        ("link-unpaired", "Unpaired pins"),
        ("link-signal-mismatch", "Signal names"),
        ("link-power-return", "Power and return"),
    ):
        assert skipped(r, rule) == [
            f"{what} across the mate of J2 and J3 were not checked: a whole-connector mate "
            "(==>) pairs no pins; use a pin mate (-->)"
        ]


# ---- link-power-return ---------------------------------------------------------------------------

POWER = (["+28V", "RTN", "CMD"], ["+28V", "RTN", "CMD"])


def test_power_mated_without_a_return_is_found(tmp_path: Path) -> None:
    r = run(tmp_path, mated(*POWER), roles(J1_1="power", J1_3="signal"))
    [f] = hits(r, "link-power-return")
    assert f.target == "J1+P1" and f.severity == "warning"
    assert f.message == "The mate of J1 and P1 pairs power (pins 1-1) but no return or ground pin"


def test_power_mated_with_a_return_or_ground_passes(tmp_path: Path) -> None:
    for role in ("return", "ground"):
        r = run(tmp_path, mated(*POWER), roles(J1_1="power", P1_2=role))
        assert hits(r, "link-power-return") == [] and r.status("link-power-return") == "pass"


def test_a_power_loop_of_two_named_ends_has_its_own_return(tmp_path: Path) -> None:
    r = run(tmp_path, mated(["HTR+", "HTR-"], ["HTR+", "HTR-"]), roles(J1_1="power", J1_2="power"))
    assert hits(r, "link-power-return") == []


def test_power_and_return_are_not_checked_without_roles(tmp_path: Path) -> None:
    r = run(tmp_path, mated(*POWER))
    assert hits(r, "link-power-return") == []
    assert skipped(r, "link-power-return") == [
        "Power and return across the mate of J1 and P1 were not checked: no mated pin has a role "
        "(sidecar pins.<connector>.<pin>.role)"
    ]


def test_the_lead_mate_of_equal_names_is_judged_by_link_direction_only(tmp_path: Path) -> None:
    r = check(tmp_path)  # J3 --> P3, SYNC_TX with SYNC_TX: two outputs read from the names
    assert targets(r, "link-direction") == ["J3:1+P3:1", "J3:2+P3:2"]
    assert hits(r, "link-signal-mismatch") == [] and hits(r, "link-unpaired") == []


# ---- pin-shared ----------------------------------------------------------------------------------


def fan(to: list[int]) -> dict[str, Any]:
    """Pin 1 of J1 wired to the pins `to` of J2 with one cable (EXAMPLE)."""
    return {
        "metadata": {"title": "Fan-out (EXAMPLE)"},
        "connectors": {"J1": {"pins": [1, 2]}, "J2": {"pins": [1, 2, 3]}},
        "cables": {"W1": {"wirecount": len(to), "colors": ["WH"] * len(to)}},
        "connections": [[{"J1": [1] * len(to)}, {"W1": list(range(1, len(to) + 1))}, {"J2": to}]],
    }


def test_several_wires_on_one_pin_are_named(tmp_path: Path) -> None:
    r = run(tmp_path, fan([1, 2, 3]))
    [f] = hits(r, "pin-shared")
    assert f.target == "J1:1" and f.severity == "warning"
    assert f.message == "3 wire ends land on pin 1 of J1: W1:1, W1:2 and W1:3"
    assert r.status("pin-shared") == "fail"


def test_one_wire_on_each_pin_passes_and_a_splice_is_left_out(tmp_path: Path) -> None:
    r = run(tmp_path, fan([1]))
    assert hits(r, "pin-shared") == [] and r.status("pin-shared") == "pass"
    assert hits(check(tmp_path, "fanout.yml"), "pin-shared") == []  # three wires on splice S1


def test_a_shared_pin_can_be_waived(tmp_path: Path) -> None:
    waiver = {"rule_id": "pin-shared", "target": "J1:1", "reason": "Two wires fit (EXAMPLE)"}
    r = run(tmp_path, fan([1, 2]), {"waivers": [waiver]})
    assert hits(r, "pin-shared") == [] and [f.target for f in r.waived] == ["J1:1"]


# ---- shared by design (sidecar pins.<c>.<p>.shared) and pin-shared-mark -------------------------


def shared(*pins: str) -> dict[str, Any]:
    """A sidecar that marks the pins `"J1:1"`, ... as shared by design."""
    out: dict[str, Any] = {}
    for ref in pins:
        cid, pin = ref.split(":")
        out.setdefault(cid, {})[pin] = {"shared": True}
    return {"pins": out}


def test_a_pin_marked_shared_is_left_out_of_pin_shared(tmp_path: Path) -> None:
    r = run(tmp_path, fan([1, 2]), shared("J1:1"))  # one pin to two pins of J2 (2-to-1)
    assert hits(r, "pin-shared") == [] and r.status("pin-shared") == "pass"
    assert hits(r, "pin-shared-mark") == [] and r.status("pin-shared-mark") == "pass"


def test_pin_shared_still_reports_the_other_pins(tmp_path: Path) -> None:
    harness = fan([1, 2])
    harness["cables"]["W2"] = {"wirecount": 2, "colors": ["BK", "BK"]}
    harness["connections"].append([{"J1": [2, 2]}, {"W2": [1, 2]}, {"J2": [3, 3]}])
    r = run(tmp_path, harness, shared("J1:1"))
    assert targets(r, "pin-shared") == ["J1:2", "J2:3"]


def test_a_stale_shared_mark_is_a_warning(tmp_path: Path) -> None:
    harness = fan([1])
    harness["connectors"]["J3"] = {"pins": [1]}  # a connector without a wire
    r = run(tmp_path, harness, shared("J1:1", "J1:2", "J3:1"))
    found = hits(r, "pin-shared-mark")
    assert [f.target for f in found] == ["J1:1", "J1:2", "J3:1"]
    assert {f.severity for f in found} == {"warning"}
    assert found[0].message == "Pin 1 of J1 is marked shared, but only 1 wire end lands on it"
    assert found[1].message == "Pin 2 of J1 is marked shared, but no wire end lands on it"
    assert r.status("pin-shared-mark") == "fail"


def test_a_shared_mark_is_true_or_false_only(tmp_path: Path) -> None:
    with pytest.raises(MetaError, match=r"pins.J1.1.shared: give true or false, not a text"):
        run(tmp_path, fan([1]), {"pins": {"J1": {"1": {"shared": "yes"}}}})
