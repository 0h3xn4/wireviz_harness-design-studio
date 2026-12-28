# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Propose harnesses after the SE day walk R238 (batch B3): no *(not checked)* with nothing to
propose (HF10-17), the note on blocks without a library device in good English (HF10-18), and the
record of a proposal for the review that Export… writes (HF10-20, decision D4). The devices and
values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from hds.blocks import blocks_path, load_blocks, project_types
from hds.connection_list import load_views
from hds.proposal import (
    APART,
    Proposal,
    Settings,
    propose_for,
    read_facts,
    record_dict,
    record_text,
)
from hds.proposal import _no_device_note as no_device_note

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _propose(folder: Path, **kw: object) -> Proposal:
    d = load_blocks(blocks_path(folder), project_types(folder / "config"))
    views = load_views(folder) if any(folder.glob("*.yml")) else []
    return propose_for(d, read_facts(folder, d, views), Settings(**kw))  # type: ignore[arg-type]


def test_nothing_to_propose_marks_no_goal_not_checked() -> None:
    """HF10-17: the flatsat is built and its config/segregation.json is reviewed: Power and
    signals apart is not *(not checked)* when no link is left to judge."""
    assert (FLATSAT / "config" / "segregation.json").is_file()
    p = _propose(FLATSAT, goals=(APART, "fewest"))
    assert p.rows == ()
    apart = next(r for r in p.results if r.goal == APART)
    assert apart.unchecked == ""
    assert "not checked" not in p.text()


def test_apart_is_still_not_checked_with_links_and_no_reviewed_file(tmp_path: Path) -> None:
    """The fix of HF10-17 keeps *(not checked)* where links are left and no file judges them."""
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "library", folder / "library")
    p = _propose(folder, goals=(APART, "fewest"), model="Flatsat")
    assert p.rows
    assert next(r for r in p.results if r.goal == APART).unchecked


def test_the_note_on_blocks_without_a_library_device_reads_well() -> None:
    """HF10-18: "GPS name no library device" was broken English."""
    one = no_device_note(["GPS"])
    assert one.startswith("GPS has no library device, so HDS cannot know its connectors:")
    assert one.endswith("to let HDS find it.")
    many = no_device_note(["CPU", "PSU"])
    assert many.startswith("CPU, PSU have no library device, so HDS cannot know their connectors")
    assert many.endswith("to let HDS find them.")


def test_the_record_of_a_proposal_names_its_goals_rows_score_and_created_files(
    tmp_path: Path,
) -> None:
    """HF10-20, D4: the record says what it is for, the program and the day, the harnesses
    created from it, then the proposal as `blocks propose` prints it."""
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    shutil.copytree(FLATSAT / "library", folder / "library")
    p = _propose(folder, goals=(APART, "fewest"), model="Flatsat")
    text = record_text(p, "flatsat", "9.9.9", "2026-12-28", ("harness-1", "harness-2"))
    lines = text.splitlines()
    assert lines[:3] == [
        "Propose harnesses: flatsat",
        "Written by Harness Design Studio 9.9.9 on 2026-12-28.",
        "Created from this proposal: harness-1, harness-2.",
    ]
    assert lines[3] == "" and lines[4].startswith("Power and signals apart first")
    assert text.endswith(p.text() + "\n")
    assert "together: " in text and "Score: " in text
    plain = record_text(p, "flatsat", "9.9.9", "2026-12-28")
    assert "Nothing created from this proposal yet." in plain
    data = record_dict(p, "flatsat", "9.9.9", "2026-12-28", ("harness-1",))
    assert data["format"] == "hds-proposal" and data["version"] == 1
    assert data["created"] == ["harness-1"] and data["goals"] == [APART, "fewest"]
    assert data["harnesses"] == [r.to_dict() for r in p.rows]
    json.dumps(data)  # plain JSON
