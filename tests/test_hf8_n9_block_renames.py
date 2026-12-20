# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 8, batch N9 (R-HFF-57): HF8-22, decision D9.

A block renamed together with another edit of it (a new letter and a note in one baseline) read
as one removed and one added block in `blocks diff` and in the review picture: the pair was made
only when every other field was equal. Now a block that went away and a new one are one renamed
block when each link of the old one ends on the new one at the same end and no other block fits
too; the link ends decide, nothing is guessed from the name (rule 5). The fields that changed
with the name are listed under the rename. EXAMPLE data only (the flatsat example)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hds.block_changes import (
    ADDED,
    BLOCK,
    REMOVED,
    RENAMED,
    change_marks,
    compare,
    removed_words,
    renamed_words,
)
from hds.blocks import FILE_NAME, Diagram, load_blocks

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


def _old() -> Diagram:
    return load_blocks(FLATSAT / FILE_NAME)


def _edited(d: Diagram, name: str, **values: Any) -> Diagram:
    data = d.to_dict()
    data["blocks"][name].update(values)
    return Diagram.from_dict(data)


def test_a_rename_with_a_new_note_is_one_renamed_block() -> None:
    """Fails before the fix: `removed: OBC` and `added: OBC-B`."""
    old = _old()
    new = _edited(old.rename("OBC", "OBC-B"), "OBC-B", notes="On-board computer B (EXAMPLE)")
    changes = compare(FLATSAT, "v1", old, new)
    blocks = changes.of(BLOCK)
    assert [(c.change, c.name) for c in blocks] == [(RENAMED, "OBC-B")]
    [item] = blocks
    assert item.old_name == "OBC"
    assert item.fields == (
        ("name", "OBC", "OBC-B"),
        ("notes", "On-board computer (EXAMPLE)", "On-board computer B (EXAMPLE)"),
    )
    assert item.text() == (
        "renamed: OBC -> OBC-B\n"
        "      notes: On-board computer (EXAMPLE) -> On-board computer B (EXAMPLE)"
    )
    text = changes.text()
    assert "Blocks: 0 added, 0 removed, 0 changed, 1 renamed\n  renamed: OBC -> OBC-B\n" in text
    assert "removed: OBC" not in text and "added: OBC-B" not in text
    # one row for the name and one for the note in the .ods sheet
    assert [r[4] for r in item.rows()] == ["name", "notes"]
    # the review picture and the highlight: renamed, with what else changed; nothing removed
    assert removed_words(changes) == ()
    assert renamed_words(changes) == ("OBC -> OBC-B (notes changed)",)
    marks = change_marks(changes)
    assert marks.renamed == ("OBC -> OBC-B (notes changed)",)
    assert "block:OBC-B" in marks.keys


def test_a_plain_rename_still_names_no_field() -> None:
    old = _old()
    changes = compare(FLATSAT, "v1", old, old.rename("TRX", "TRX-A"))
    assert renamed_words(changes) == ("TRX -> TRX-A",)
    [item] = changes.of(BLOCK)
    assert item.text() == "renamed: TRX -> TRX-A"


def test_a_rename_with_two_changed_fields_names_both() -> None:
    old = _old()
    new = _edited(
        old.rename("OBC", "OBC-B"), "OBC-B", notes="B (EXAMPLE)", models=["Flatsat", "EM"]
    )
    changes = compare(FLATSAT, "v1", old, new)
    [item] = changes.of(BLOCK)
    assert item.change == RENAMED
    assert [w for w, _b, _a in item.fields] == ["name", "models", "notes"]
    assert renamed_words(changes) == ("OBC -> OBC-B (models, notes changed)",)


def test_a_link_that_does_not_follow_keeps_removed_and_added() -> None:
    """One link of OBC went with the block: the link ends do not match, nothing is guessed."""
    old = _old()
    renamed = _edited(old.rename("OBC", "OBC-B"), "OBC-B", notes="B (EXAMPLE)")
    gone = next(i.id for i in renamed.interfaces if "OBC-B" in (i.from_block, i.to_block))
    new = renamed.remove(gone)
    changes = {(c.change, c.name) for c in compare(FLATSAT, "v1", old, new).of(BLOCK)}
    assert changes == {(REMOVED, "OBC"), (ADDED, "OBC-B")}


def test_blocks_without_links_and_other_values_are_not_paired() -> None:
    """With no link the ends tell nothing: a changed block without links stays removed and
    added (rule 5); the same values still pair, as before (HF7-26)."""
    old = Diagram.from_dict({"format": 1, "blocks": {"A": {"type": "flight", "notes": "x"}}})
    new = Diagram.from_dict({"format": 1, "blocks": {"B": {"type": "flight", "notes": "y"}}})
    changes = {(c.change, c.name) for c in compare(FLATSAT, "v1", old, new).of(BLOCK)}
    assert changes == {(REMOVED, "A"), (ADDED, "B")}
    same = Diagram.from_dict({"format": 1, "blocks": {"B": {"type": "flight", "notes": "x"}}})
    [item] = compare(FLATSAT, "v1", old, same).of(BLOCK)
    assert (item.change, item.old_name, item.name) == (RENAMED, "A", "B")


def test_two_renamed_blocks_pair_by_their_links() -> None:
    """Two blocks renamed and changed at once: each pairs with the one its links moved to."""
    old = Diagram.from_dict(
        {
            "format": 1,
            "blocks": {"A": {"type": "flight"}, "B": {"type": "flight"}, "C": {"type": "flight"}},
            "interfaces": [
                {"id": "IF-1", "from": "A", "to": "C", "type": "data"},
                {"id": "IF-2", "from": "C", "to": "B", "type": "data"},
            ],
        }
    )
    new = _edited(
        _edited(old.rename("A", "A2").rename("B", "B2"), "A2", notes="n"), "B2", notes="m"
    )
    pairs = {(c.change, c.old_name, c.name) for c in compare(FLATSAT, "v1", old, new).of(BLOCK)}
    assert pairs == {(RENAMED, "A", "A2"), (RENAMED, "B", "B2")}
