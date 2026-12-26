# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The edits of the block diagram editor of the Workbench (`hds.gui.block_editor`) that need the
geometry of the drawing: new blocks and frames, drag and drop into a frame, resize, align,
spread, same size, snap to the grid.

Each function takes a `hds.blocks.Diagram` and returns a new one (the model is immutable, so the
editor keeps the old one for undo). The editor works in the units of the file (`Box`); every
block and subsystem has its place (`placed`), so that the file holds the layout that the
canvas shows and `blocks export` draws the same picture. Nothing here reads or writes a harness.

- **Drop:** a block or a frame that is moved goes into the innermost frame under its centre
  (or to the top of the diagram); a frame moves with all it holds.
- **Frames grow:** after each edit, a frame grows until it holds what is in it, with room for
  its name (`fit_frames`); it never shrinks by itself.
- **Align, spread, same size** (roadmap R58): they only move or resize; a block or a frame
  never changes its subsystem by them, even where it ends up over another frame (the frame
  that holds it grows instead).
- **Keyboard** (roadmap R86): the arrow keys move the selection by a grid step (`nudge`, five
  with Shift) and never change a subsystem either; Tab walks the blocks in reading order
  (`reading_order`, `next_in_order`).
- **Copies:** redundant copies of a block (`copy_names`, `add_copies`, roadmap R38) are plain
  blocks next to it, with the links of the block that the person keeps.
- **Insert a subsystem:** a subsystem of another `system.blocks.yaml` with all it holds
  (`insertion`, `insert_subsystem`, roadmap R39): renamed on a clash, never merged; the source
  is only read.
- **Paste after Cut** (`cut_links`, `paste_cut`, roadmap R87): the Paste of cut items is a move;
  the links of the Cut come back to the blocks that are still there, with their own ids when
  these are free. A paste of a copy never takes the id of a link.
- **Fold:** a folded subsystem (`fold`, `unfold`, roadmap R59) is one box at the top left
  corner of its frame; what it holds keeps its places (and moves with the box), and the frame
  grows round it again when it unfolds. A drop never goes into a folded frame.
- **Several items at once** (`edit_many`, roadmap R69): one change (a type, a model, a
  subsystem, a requirement ID, a field, the notes) on each selected block or link that it fits,
  in one new diagram (one undo step); an item that it does not fit is named, not changed.

The package (roadmap R160) is a chain of modules, each built only on the ones before it: `base`
(the grid, places, frames, drop, nudge, reading order, resize), `links` (new links, the links of
a Cut, bend points), `folding` (fold and unfold), `placing` (new blocks and frames, align,
spread, same size), `copies` (redundant copies, an inserted subsystem), `pasting` (where a paste
goes, Paste after Cut), `many_edits` (one change on several items) and `merging` (a change
made here put on a file that another program changed since, R175). It re-exports every
public name of its modules; code outside imports only the package."""

from __future__ import annotations

from hds.block_edit.base import (
    ALIGNS,
    COPY_GAP,
    FIRST_COPY,
    FRAME_H,
    FRAME_W,
    GRID,
    INSERT_GAP,
    MAX_COPIES,
    MIN_H,
    MIN_W,
    NEW_NAMES,
    NEW_SUBSYSTEM,
    NEXT_COPY,
    NUDGE_BIG,
    PASTE_STEP,
    PASTE_TRIES,
    SPREADS,
    bounds,
    drop,
    fit_frames,
    frame_at,
    next_in_order,
    nudge,
    placed,
    reading_order,
    resize,
    snap,
)
from hds.block_edit.copies import (
    BESIDE_GAP,
    Insertion,
    add_block_beside,
    add_copies,
    copy_names,
    free_place,
    insert_subsystem,
    insertion,
    pin_devices,
)
from hds.block_edit.folding import (
    fold,
    folded_holders,
    hidden,
    is_folded,
    unfold,
    unfold_for,
    unfold_into,
)
from hds.block_edit.links import (
    CutLinks,
    LinksBack,
    add_bend,
    add_link,
    cut_links,
    free_link_id,
    move_bend,
    remove_bend,
    straighten,
)
from hds.block_edit.many_edits import (
    Change,
    Edited,
    Item,
    edit_many,
    set_field,
    set_model,
    set_notes,
    set_req,
    set_subsystem,
    set_type,
)
from hds.block_edit.merging import MergeConflict, merged
from hds.block_edit.pasting import (
    paste_cut,
    paste_offset,
)
from hds.block_edit.placing import (
    add_block,
    add_linked_block,
    add_subsystem,
    align,
    placed_tops,
    same_size,
    spread,
)

__all__ = [
    "ALIGNS",
    "COPY_GAP",
    "Change",
    "CutLinks",
    "Edited",
    "FIRST_COPY",
    "FRAME_H",
    "FRAME_W",
    "GRID",
    "INSERT_GAP",
    "Insertion",
    "Item",
    "MergeConflict",
    "LinksBack",
    "MAX_COPIES",
    "MIN_H",
    "MIN_W",
    "NEW_NAMES",
    "NEW_SUBSYSTEM",
    "NEXT_COPY",
    "NUDGE_BIG",
    "PASTE_STEP",
    "PASTE_TRIES",
    "SPREADS",
    "add_bend",
    "add_block",
    "BESIDE_GAP",
    "add_block_beside",
    "add_copies",
    "add_link",
    "add_linked_block",
    "add_subsystem",
    "align",
    "bounds",
    "copy_names",
    "cut_links",
    "drop",
    "edit_many",
    "fit_frames",
    "fold",
    "folded_holders",
    "frame_at",
    "free_link_id",
    "free_place",
    "hidden",
    "insert_subsystem",
    "insertion",
    "is_folded",
    "move_bend",
    "next_in_order",
    "nudge",
    "paste_cut",
    "paste_offset",
    "pin_devices",
    "placed",
    "placed_tops",
    "reading_order",
    "remove_bend",
    "resize",
    "same_size",
    "set_field",
    "set_model",
    "set_notes",
    "set_req",
    "set_subsystem",
    "set_type",
    "snap",
    "spread",
    "straighten",
    "unfold",
    "unfold_for",
    "unfold_into",
    "merged",
]
