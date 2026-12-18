# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Link sums, folded subsystems and the review PDF after the human factors audit HF4 (batch H5):
- HF4-11: the sums over the links of a block are split by the direction the file draws the
  links in, so that the power a PCDU receives is not added to the power it delivers.
- HF4-12: a highlighted link behind a folded frame lights the bundle line that draws it and the
  folded box; a bundle line knows all the links it draws.
- HF4-24: the title line of the PDF names the subsystems that are drawn folded.
Each test fails on 6.31.0. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from hds.block_outputs import (
    SEP,
    bundles,
    drawn_lines,
    folded_note,
    link_sum_rows,
    link_sums_lines,
    list_data,
    pdf,
    write_pdf,
)
from hds.block_outputs.pdf_writer import _pdf_text
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.gui.block_highlight import REQUIREMENT, Highlight, lit

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


def _flatsat() -> Diagram:
    return load_blocks(FLATSAT / FILE_NAME)


def _with_input_power(d: Diagram) -> Diagram:
    """The solar array input IF-12 (SAS to PCDU) 60 W and the battery line IF-14 (BOB to PCDU)
    40 W: what the PCDU receives (the probe of the audit)."""
    for iid, value in (("IF-12", 60), ("IF-14", 40)):
        i = d.interface(iid)
        assert i is not None and i.to_block == "PCDU"
        d = d.update_interface(replace(i, fields=(*i.fields, ("Power", value))))
    return d


# ---- HF4-11 ------------------------------------------------------------------------------------
def test_the_power_a_block_receives_is_not_added_to_what_it_delivers() -> None:
    """Fails on 6.31.0: `Power: at least 130.7 W over 7 links`."""
    d = _with_input_power(_flatsat())
    assert link_sums_lines(d, "PCDU") == [
        "Power: from PCDU at least 30.7 W over 5 links; to PCDU 100 W over 2 links"
    ]
    out, into = d.link_sums("PCDU")
    assert (out.direction, out.total, out.count) == ("from", pytest.approx(30.7), 5)
    assert (into.direction, into.total, into.count) == ("to", 100.0, 2)
    pcdu = next(b for b in list_data(d)["blocks"] if b["name"] == "PCDU")
    assert [(s["direction"], s["links"]) for s in pcdu["link_sums"]] == [("from", 5), ("to", 2)]
    row = next(r for r in link_sum_rows(d) if r[0] == "PCDU")
    assert "from PCDU at least 30.7 W over 5 links; to PCDU 100 W over 2 links" in row


def test_a_block_with_links_one_way_only_shows_that_way() -> None:
    d = _flatsat()
    assert link_sums_lines(d, "CAMERA") == ["Power: to CAMERA to fill in over 1 link"]
    assert [s.direction for s in d.link_sums("SAS")] == ["from"]


# ---- HF4-12 ------------------------------------------------------------------------------------
def test_a_bundle_line_knows_all_its_links() -> None:
    d = _flatsat()  # AOCS is folded: ADCS and RW1 inside
    drawn = drawn_lines(d)
    assert drawn["IF-3"] == "IF-3" and drawn["IF-4"] == "IF-3"  # one line "power (2 links)"
    assert drawn["IF-1"] == "IF-1"
    assert bundles(d)["IF-3"] == ("IF-3", "IF-4")


def test_a_highlighted_link_behind_a_folded_frame_lights_its_line_and_box() -> None:
    """Fails on 6.31.0: only `interface:IF-4` was lit, which has no line: all was faint."""
    d = _flatsat()
    i = d.interface("IF-4")
    assert i is not None
    d = d.update_interface(replace(i, reqs=("REQ-X-99",)))
    got = lit(d, Highlight(REQUIREMENT, requirement="REQ-X-99"))
    assert "interface:IF-4" in got.keys
    assert "interface:IF-3" in got.keys  # the bundle line that draws IF-4
    assert "subsystem:AOCS" in got.keys  # the folded box at its end
    assert got.links == 1  # the count stays the links that match


# ---- HF4-24 ------------------------------------------------------------------------------------
def test_the_pdf_title_line_names_the_folded_subsystems(tmp_path: Path) -> None:
    """Fails on 6.31.0: the title line did not say that AOCS was folded."""
    d = _flatsat()
    assert folded_note(d) == "folded: AOCS"
    heading = f"Project fs{SEP}folded: AOCS"
    assert _pdf_text(heading) in pdf(d, heading="Project fs")
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    page = write_pdf(d, folder / "review.pdf", heading="Project fs")
    assert _pdf_text(heading) in page.path.read_bytes()


def test_an_unfolded_diagram_keeps_its_title_line() -> None:
    d = _flatsat()
    sub = d.subsystem("AOCS")
    assert sub is not None
    d = d.update_subsystem(replace(sub, folded=False))
    assert folded_note(d) == ""
    assert _pdf_text("Project fs") in pdf(d, heading="Project fs")
