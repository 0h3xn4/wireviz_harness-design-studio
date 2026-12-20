# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 7, batch L6.

HF7-09: the own rows of a harness in the trace matrix take the worst state of the planned links
the harness builds, so a harness that lacks a line of its interface is not *done* (decision D10).

HF7-26: a block renamed between the baseline and now is one change "renamed: TRX → TRX-A", not one
removed and one added block (decision D12).

HF7-27: the command line `blocks import-list --carry-renames` names the `.bak` files as the way
back, not an Undo that it has not.

HF7-28: the block diagram review PDF holds the visible labels as text (decision D13).

Follow-up of PR 739: `export --project --check` takes the same decision as `export` for a filled
plan whose only change is in the change register. EXAMPLE data only."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.trace import read_trace

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def _drop_gnd(folder: Path) -> None:
    """W105 without its GND wire (pin 5 of both connectors, wire 5 of C1)."""
    path = folder / "W105.yml"
    text = path.read_text(encoding="utf-8")
    for old, new in (
        ("OBC_J3: [1, 2, 3, 4, 5]", "OBC_J3: [1, 2, 3, 4]"),
        ("C1: [1, 2, 3, 4, 5]", "C1: [1, 2, 3, 4]"),
        ("TRX_J2: [3, 4, 1, 2, 5]", "TRX_J2: [3, 4, 1, 2]"),
    ):
        assert old in text
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


# ---- HF7-09 -------------------------------------------------------------------------------------
def test_the_harness_row_says_lines_missing(flatsat: Path) -> None:
    """Fails before the fix: the W105 harness row read plain "W105 Flatsat" (done)."""
    _drop_gnd(flatsat)
    trace = read_trace(flatsat)
    [row] = [r for r in trace.rows if r.requirement == "REQ-FS-030" and r.harness == "W105.yml"]
    assert row.item == "harness"
    assert row.built_text() == "W105 Flatsat (lines missing: GND)"
    [builder] = row.data()["built_by"]
    assert builder["state"] == "lines-missing" and builder["missing"] == ["GND"]
    # the interface row says the same
    [iface] = [r for r in trace.rows if r.requirement == "REQ-FS-030" and r.harness != "W105.yml"]
    assert iface.built_text() == row.built_text()


def test_a_complete_harness_row_stays_done(flatsat: Path) -> None:
    trace = read_trace(flatsat)
    [row] = [r for r in trace.rows if r.requirement == "REQ-FS-030" and r.harness == "W105.yml"]
    assert row.built_text() == "W105 Flatsat"
    data = json.loads(trace.json())
    harness = next(
        r for r in data["rows"] if r["requirement"] == "REQ-FS-030" and r["item"] == "harness"
    )
    assert harness["built_by"][0]["state"] == "done" and "missing" not in harness["built_by"][0]
