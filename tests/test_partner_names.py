# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Connect by signal names reads the partner's name (roadmap R40, 5.3 REQ-PIN-09): a box ICD
often puts the name of the far device into a pin name (`PL_TX` on the OBC for the TX line of
the payload `PL`), while the far ICD writes `TX`. After the strict passes (same name, two ends of a
line), the pins still free are compared with the name of the far device taken off; the far
device is the sidecar `mates_device` of the other connector, whatever the project calls it.
Each pin is used once and every proposal says how it matched. The names are EXAMPLE data."""

from __future__ import annotations

from hds.gui import strings as S
from hds.gui.lookup import partner_rest, signal_matches
from hds.meta import ConnectorMeta
from hds.yaml_writer import HarnessDoc


def _doc(
    names_a: list[str],
    names_b: list[str],
    dev_a: str | None = "OBC (EXAMPLE)",
    dev_b: str | None = "PL",
) -> HarnessDoc:
    """J1 (mates `dev_a`) and J2 (mates `dev_b`) with the signal names, pins 1, 2, ..."""
    doc = HarnessDoc()
    for cid, names, dev in (("J1", names_a, dev_a), ("J2", names_b, dev_b)):
        pins = ", ".join(str(i) for i in range(1, len(names) + 1))
        doc.add_connector(cid, pins)
        for i, name in enumerate(names, start=1):
            doc.set_signal(cid, str(i), name)
        if dev is not None:
            doc.meta.connectors[cid] = ConnectorMeta(mates_device=dev)
    return doc


def _found(doc: HarnessDoc) -> list[tuple[str, str, str]]:
    return [(m.pin_a, m.pin_b, m.relation) for m in signal_matches(doc, "J1", "J2")]


def test_the_rest_of_a_pin_name_after_the_partner_name() -> None:
    assert partner_rest("PL_TX", "PL") == "TX"
    assert partner_rest("pl.tx", "PL") == "tx"  # case left out
    assert partner_rest("TX-PL", "PL") == "TX"  # at the end too
    assert partner_rest("STAR_TRACKER_TX", "Star tracker") == "TX"  # a space is any separator
    assert partner_rest("PCDU_28V", "PCDU") == "28V"
    # no separator, nothing left, no partner: not read
    assert partner_rest("PLTX", "PL") is None
    assert partner_rest("PL_", "PL") is None
    assert partner_rest("PL_TX", None) is None and partner_rest("PL_TX", " ") is None
    # a name that names two devices is read whole (5.3)
    assert partner_rest("PL_OBC_TX", "PL", "OBC") is None
    assert partner_rest("PL_TX_PL", "PL") is None
    # any device name of the project: no list of names is built in
    assert partner_rest("Magnetometer-X.SDA", "Magnetometer-X") == "SDA"


def test_a_partner_named_pin_matches_the_plain_name_of_the_far_icd() -> None:
    # 5.3: TTC2_TX is TX in a link to TTC2 (the partner's line, by the partner's name)
    doc = _doc(["PL_PPS", "PL_CLK", "GND"], ["CLK", "PPS", "GND"])
    assert _found(doc) == [
        ("1", "2", "partner"),  # PL_PPS - PPS
        ("2", "1", "partner"),  # PL_CLK - CLK
        ("3", "3", "equal"),  # GND - GND
    ]
    # PL_TX pairs with TX as the same line and with RX as the far end: whose TX is it? Both
    # rows come and neither is sure (HF2-05); the person ticks one from the ICD
    doc = _doc(["PL_TX", "PL_RX"], ["RX", "TX"])
    assert [(m.pin_a, m.pin_b, m.relation, m.sure) for m in signal_matches(doc, "J1", "J2")] == [
        ("1", "2", "partner", False),
        ("1", "1", "partner-counterpart", False),
        ("2", "1", "partner", False),
        ("2", "2", "partner-counterpart", False),
    ]
    # the two ends of one line once the partner is off, when no name is the same
    assert _found(_doc(["PL_CMD_TX"], ["CMD_RX"])) == [("1", "1", "partner-counterpart")]
    # the far ICD names its partner, or both do
    assert _found(_doc(["TX"], ["OBC (EXAMPLE)_TX"])) == [("1", "1", "partner")]
    assert _found(_doc(["PL_CLK"], ["OBC (EXAMPLE)_CLK"])) == [("1", "1", "partner")]


def test_the_strict_passes_come_first_and_each_pin_is_used_once() -> None:
    # J2 has TX and PL_TX; J1 has PL_TX and TX: the same names pair first, the rest stays free
    doc = _doc(["PL_TX", "TX"], ["TX", "PL_TX"])
    assert _found(doc) == [("1", "2", "equal"), ("2", "1", "equal")]
    # two J1 pins that both read as TX once the partner is off: only the first gets the pin
    doc = _doc(["PL_TX", "PL.TX"], ["TX"])
    assert _found(doc) == [("1", "1", "partner")]


def test_without_mates_device_nothing_changes() -> None:
    names_a, names_b = ["PL_TX", "UART_TX", "CAN_H"], ["TX", "UART_RX", "CAN_H"]
    plain = _doc(names_a, names_b, None, None)
    assert _found(plain) == [("2", "2", "counterpart"), ("3", "3", "equal")]
    # the name of another device is not taken off (the partner here is PCDU, not PL)
    other = _doc(names_a, names_b, "OBC", "PCDU")
    assert _found(other) == _found(plain)


def test_the_match_column_says_partner_name() -> None:
    assert S.MATCH_WORDS["partner"] == "partner name"
    assert S.MATCH_WORDS["partner-counterpart"] == "partner name, two ends of a line"
