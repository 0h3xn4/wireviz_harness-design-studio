# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`HarnessDoc.pin_users`: everything of a harness on one pin as WireViz reads it, not only the
one-wire sets of `wires_at` (CHKK-01: a shield on a pin was not seen). EXAMPLE data."""

from __future__ import annotations

import yaml

from hds.meta import Meta
from hds.yaml_writer import HarnessDoc, PinUse

YML = """\
connectors:
  X1:
    pins: [1, 2, 3, 4, 5, 6]
    pinlabels: [PWR, RTN, SIG, SHLD, '', '']
    loops: [[2, 6]]
  X2:
    pins: [1, 2, 3, 4]
  X3:
    pins: [1, 2]
cables:
  W1:
    wirecount: 3
    shield: true
  W2:
    wirecount: 1
connections:
  - - X1: [1, 2, 3]
    - W1: [1, 2, 3]
    - X2: [1, 2, 3]
  - - X1: [4]
    - W1: [s]
  - - X1: [4]
    - W2: [1]
    - X2: [4]
  - - X1: [3]
    - -->
    - X3: [1]
"""


def test_wires_shields_mates_and_loops_on_a_pin() -> None:
    doc = HarnessDoc.from_yaml(YML)
    assert doc.pin_users("X1", "1") == [PinUse("wire", "W1:1")]
    assert doc.pin_users("X1", "2") == [PinUse("wire", "W1:2"), PinUse("loop", "X1:6")]
    assert doc.pin_users("X1", "3") == [PinUse("wire", "W1:3"), PinUse("mate", "X3:1")]
    assert set(doc.pin_users("X1", "4")) == {PinUse("shield", "W1"), PinUse("wire", "W2:1")}
    assert doc.pin_users("X1", "5") == []
    assert doc.pin_users("X1", "6") == [PinUse("loop", "X1:2")]
    assert doc.pin_users("X3", "1") == [PinUse("mate", "X1:3")]
    assert [w.id for w in doc.wires_at("X1", "4")] == ["W2:1"]  # one-wire sets only


def test_a_shield_pin_of_the_sidecar_counts_at_its_end_only() -> None:
    yml = YML.replace("  - - X1: [4]\n    - W1: [s]\n", "")
    meta = 'wires:\n  W1:\n    "s": {shield_end_a: pigtail, shield_pin_a: "4"}\n'
    doc = HarnessDoc.from_yaml(yml)
    assert PinUse("shield", "W1") not in doc.pin_users("X1", "4")
    doc = HarnessDoc.from_yaml(yml)
    doc.meta = Meta.from_dict(yaml.safe_load(meta))
    assert set(doc.pin_users("X1", "4")) == {PinUse("shield", "W1"), PinUse("wire", "W2:1")}
    assert PinUse("shield", "W1") not in doc.pin_users("X2", "4")  # end b of W1 is X2
