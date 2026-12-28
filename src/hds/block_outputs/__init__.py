# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The outputs of the block diagram of a project (`hds.blocks`): the drawing as SVG and PNG, and
the list of blocks and interfaces as text, `.csv`, `.ods` or JSON.

This is the block diagram renderer of the rule 1 exception (CLAUDE.md): it draws blocks,
subsystem frames and interface lines, never a harness (harness drawings come from WireViz).

The drawing uses the places on the canvas that the file gives (`Diagram.has_layout`: every block
and subsystem has one); otherwise `auto_layout` places them: each subsystem is a frame around what
it holds, in rows. `drawing` turns a diagram into a list of shapes (`Rect`, `Line`, `Text`) in
canvas units; `svg` and `png` draw the same shapes, so the two files show the same picture. Text
is measured with the font that the package ships (Inter, `PICTURE_FONT`), so nothing depends on
the fonts of the computer.
The same diagram always gives the same bytes.

    diagram = load_blocks(blocks_path(folder))
    write_drawing(diagram, folder / "system.blocks.svg")    # or .png
    write_list(diagram, folder / "system.blocks.ods")       # or .csv, .json, .txt

**Status of the links** (roadmap R26): `drawing`, `svg`, `png` and `write_drawing` take an
optional `status` (interface id -> `LinkStatus`, made by `hds.block_verify.link_status` from the
harnesses of the project). The lines then show the state of each planned interface instead of
the plain plan: a harness (solid, in the colour of its type, the harness names on the label), no
harness yet (grey, dashed, "not built yet"), a problem (red), or not needed for the model shown
(pale, dotted); `highlight` puts a halo under the lines of one harness; a built line has the
box connectors at its two ends (`LinkStatus.ends`, roadmap R30). The legend then also explains
the states. Without `status` the drawing is the plan, as before.

**One subsystem with its partners** (roadmap R29): `subsystem_view` makes a diagram of its own
for one subsystem: the subsystem with all it holds, and outside its frame each block that has an
interface with it (a *partner*), with the interfaces of the subsystem; an interface between two
partners is left out. `drawing`, `svg`, `png` and `write_drawing` take `subsystem=NAME` and draw
that view: always by `auto_layout` (the places of the file are for the whole diagram), the
partners pale and each with the name of its own subsystem above its name, and a legend entry for
them. Nothing is stored: the file has one diagram (`blocks export --subsystem`, the editor's
*Export subsystem picture…*). Without `subsystem` the drawing is the whole diagram, as before.

**Folded subsystems** (roadmap R59): a subsystem with `folded: true` is drawn as one box at its
place (its name, "6 blocks inside" and, with `status`, the worst state of its links), and what
it holds is not drawn. A link from a block inside it to a block outside ends at the box; the
links between the same two drawn items of one interface type are drawn as one line ("power (3
links)", in the worst state of the links). A link between two blocks of the same folded subsystem
is not drawn. A subsystem view draws its own subsystem unfolded.

**PDF for a review** (roadmap R63): `write_drawing` to a `.pdf` file (or `write_pdf`) writes one
landscape page, A3 or A4 (`PAPERS`): a title line with the project folder, the file, the Git
revision of the file and the date (`page_heading`), and under it the same drawing fitted to the
sheet, painted with Pillow at 300 dpi and stored lossless. It is a picture, not vector text,
with an invisible text layer over it (`text_layer`: the title line and the labels at their
places, text render mode 3), so that the names can be searched, copied and read aloud (HF7-28).

**Changes since a revision** (roadmap R73): `drawing`, `svg`, `png`, `write_drawing` and the PDF
take optional `marks` (`ChangeMarks`, made by `hds.block_changes.change_marks` from `blocks diff`):
each subsystem, block and link added or changed since the revision gets a dashed outline (a pale
band under a line) in the accent colour, and a legend line under the title says what the outlines
are and what was removed. Without `marks` (the default) nothing is marked, as before.

**A picture of a highlight** (roadmap R140): `drawing`, `svg`, `png`, `write_drawing` and the PDF
take optional `faint` (`Faint`, made by `hds.block_highlight.faint_of`): what the highlight leaves
out is drawn faint, as on the canvas of the System tab, a legend row under the title names the
highlight with its counts and says that faint is not removed, and the PDF title line names it
(`with_highlight`). Without `faint` (the default) every item is drawn as it is, as before.

**The modules** (roadmap R82), each built only on the ones before it: `base` (the look, the
shapes, the size of a block), `placement` (places, the subsystem view, folded subsystems),
`router` (straight and right-angle lines), `jumps` (line jumps, shared tracks), `labels` (line
labels and box connector names), `picture` (the shapes of the whole picture), `render` (SVG,
PNG), `pdf_writer` (the review page, `write_drawing`; `pdf_document`, the PDF writer of several
pages with text that the harness drawing for print uses, R91, and `drawing_page`, `image_sheet`
for the pages of the connection overview, R102) and `lists` (the list of blocks and
interfaces). This package keeps every public name of them: import from `hds.block_outputs`."""

from __future__ import annotations

from hds.block_outputs.base import (
    BLOCK_H,
    BLOCK_PAD,
    BLOCK_STYLE,
    BLOCK_W,
    BOUNDARY_STROKE,
    DONE,
    FAINT_CHANGED_LEGEND,
    FAINT_LEGEND,
    FAINT_PALE,
    FAINT_TEXT_CONTRAST,
    FOLD_H,
    FOLD_LEGEND,
    FOLD_STACK,
    FOLD_STATE_ROOM,
    FRAME_FILLS,
    FRAME_HEAD,
    FRAME_PAD,
    FRAME_SIZE,
    FRAME_STROKE,
    GAP_X,
    GAP_Y,
    HALO,
    ICON_LEFT,
    ICON_RIGHT,
    ICON_ROOM,
    ICON_SIZE,
    ICON_STROKE,
    INK,
    LEGEND_ICON,
    LINE_STYLE,
    MARGIN,
    MARK,
    MARK_BAND,
    MARK_DASHES,
    MARK_GAP,
    MARK_REMOVED,
    MARK_ROW,
    MARK_WIDTH,
    MUTED,
    NAME_SIZE,
    NOT_NEEDED,
    OPEN,
    PAPER,
    PARTNER_INK,
    PARTNER_LEGEND,
    PARTNER_PALE,
    PICTURE_FONT,
    PROBLEM,
    SEP,
    SMALL_SIZE,
    SPREAD,
    STATE_NAMES,
    STATE_STYLE,
    TITLE_SIZE,
    ChangeMarks,
    Drawing,
    DrawingStopped,
    Faint,
    Icon,
    Line,
    Lines,
    LinkStatus,
    Point,
    Points,
    Rect,
    Shape,
    Text,
    block_size,
    cap_height,
    contrast,
    faint_text,
    folded_blocks,
    folded_size,
    item_key,
    stop_point,
    stopped_when,
    text_width,
    type_picture,
)
from hds.block_outputs.jumps import (
    CROSS_EPS,
    JUMP,
    JUMP_STEPS,
    Crossing,
    JumpPlaces,
    jumped,
    shared_tracks,
)
from hds.block_outputs.labels import AIR, BLOCK_COVER, LEADER_WIDTH, PARALLEL_SIN, PORT_PAD, Place
from hds.block_outputs.lanes import (
    END_PAD,
    LEG,
    NEAR,
    OUTWARD,
    ROUTE_ALONG,
    ROUTE_BEND,
    ROUTE_CROSS,
    ROUTE_HEAD,
    ROUTE_HIDDEN,
    ROUTE_SHARED,
    SHARED_GAP,
    STRAIGHT_PAD,
    GridState,
    Stretches,
)
from hds.block_outputs.lists import (
    ANY_MODEL,
    BLOCK_FIELD_HEAD,
    FIELD_WIDTH,
    LIST_COLUMNS,
    LIST_FORMAT,
    LIST_SUFFIXES,
    LIST_VERSION,
    LIST_WIDTHS,
    SUM_HEAD,
    WHOLE,
    block_field_columns,
    block_field_rows,
    field_cells,
    field_sheets,
    link_sum_columns,
    link_sum_heads,
    link_sum_rows,
    link_sum_text,
    link_sums_lines,
    list_columns,
    list_csv,
    list_data,
    list_json,
    list_ods,
    list_rows,
    list_text,
    list_title,
    models_text,
    reqs_text,
    sum_columns,
    sum_rows,
    sums_text,
    write_list,
)
from hds.block_outputs.pdf_writer import (
    DEFAULT_PAPER,
    HARNESS_FILES,
    HEADING_GAP,
    HEADING_MM,
    MAX_ENLARGE,
    NOTICE_MM,
    PAGE_MARGIN,
    PAPERS,
    PDF_DPI,
    TEXT_LAYER,
    PageText,
    PdfPage,
    PdfSheet,
    drawing_page,
    fit_scale,
    folded_note,
    image_sheet,
    page_heading,
    pdf,
    pdf_document,
    pdf_page,
    pdf_string,
    text_layer,
    unprintable,
    with_highlight,
    write_drawing,
    write_pdf,
)
from hds.block_outputs.picture import drawing, drawing_inputs, mark_legend_text
from hds.block_outputs.placement import (
    FOLDED,
    MAX_TRIES,
    WORST,
    Fold,
    SubsystemView,
    auto_layout,
    bundles,
    drawn_lines,
    fold_state,
    folded_view,
    layout,
    subsystem_stem,
    subsystem_view,
)
from hds.block_outputs.render import DRAWING_SUFFIXES, PNG_SCALE, png, raster, svg
from hds.block_outputs.router import quick_lines

__all__ = [
    "AIR",
    "ANY_MODEL",
    "BLOCK_COVER",
    "BLOCK_FIELD_HEAD",
    "BLOCK_H",
    "BLOCK_PAD",
    "BLOCK_STYLE",
    "BLOCK_W",
    "BOUNDARY_STROKE",
    "CROSS_EPS",
    "ChangeMarks",
    "Faint",
    "Crossing",
    "DEFAULT_PAPER",
    "DONE",
    "DRAWING_SUFFIXES",
    "Drawing",
    "DrawingStopped",
    "END_PAD",
    "FIELD_WIDTH",
    "FOLDED",
    "FAINT_CHANGED_LEGEND",
    "FAINT_LEGEND",
    "FAINT_PALE",
    "FAINT_TEXT_CONTRAST",
    "FOLD_H",
    "FOLD_LEGEND",
    "FOLD_STACK",
    "FOLD_STATE_ROOM",
    "FRAME_FILLS",
    "FRAME_HEAD",
    "FRAME_PAD",
    "FRAME_SIZE",
    "FRAME_STROKE",
    "Fold",
    "GAP_X",
    "GAP_Y",
    "GridState",
    "HALO",
    "HARNESS_FILES",
    "HEADING_GAP",
    "HEADING_MM",
    "ICON_LEFT",
    "ICON_RIGHT",
    "ICON_ROOM",
    "ICON_SIZE",
    "ICON_STROKE",
    "INK",
    "Icon",
    "JUMP",
    "JUMP_STEPS",
    "JumpPlaces",
    "LEADER_WIDTH",
    "LEG",
    "LEGEND_ICON",
    "LINE_STYLE",
    "LIST_COLUMNS",
    "LIST_FORMAT",
    "LIST_SUFFIXES",
    "LIST_VERSION",
    "LIST_WIDTHS",
    "Line",
    "Lines",
    "LinkStatus",
    "MARGIN",
    "MARK",
    "MARK_BAND",
    "MARK_DASHES",
    "MARK_GAP",
    "MARK_REMOVED",
    "MARK_ROW",
    "MARK_WIDTH",
    "MAX_ENLARGE",
    "MAX_TRIES",
    "MUTED",
    "NAME_SIZE",
    "NEAR",
    "NOT_NEEDED",
    "OPEN",
    "OUTWARD",
    "NOTICE_MM",
    "PAGE_MARGIN",
    "PAPER",
    "PAPERS",
    "PARALLEL_SIN",
    "PARTNER_INK",
    "PARTNER_LEGEND",
    "PARTNER_PALE",
    "PICTURE_FONT",
    "PDF_DPI",
    "PNG_SCALE",
    "PORT_PAD",
    "PROBLEM",
    "PageText",
    "PdfPage",
    "PdfSheet",
    "Place",
    "Point",
    "Points",
    "ROUTE_ALONG",
    "ROUTE_BEND",
    "ROUTE_CROSS",
    "ROUTE_HEAD",
    "ROUTE_HIDDEN",
    "ROUTE_SHARED",
    "Rect",
    "SEP",
    "SHARED_GAP",
    "SMALL_SIZE",
    "SPREAD",
    "STATE_NAMES",
    "STATE_STYLE",
    "STRAIGHT_PAD",
    "SUM_HEAD",
    "Shape",
    "Stretches",
    "SubsystemView",
    "TEXT_LAYER",
    "TITLE_SIZE",
    "Text",
    "WHOLE",
    "WORST",
    "auto_layout",
    "block_field_columns",
    "block_field_rows",
    "block_size",
    "bundles",
    "cap_height",
    "contrast",
    "drawing",
    "drawing_inputs",
    "drawing_page",
    "drawn_lines",
    "field_cells",
    "field_sheets",
    "faint_text",
    "fit_scale",
    "fold_state",
    "folded_blocks",
    "folded_note",
    "folded_size",
    "folded_view",
    "image_sheet",
    "item_key",
    "stop_point",
    "stopped_when",
    "jumped",
    "layout",
    "link_sum_columns",
    "link_sum_heads",
    "link_sum_rows",
    "link_sum_text",
    "link_sums_lines",
    "list_columns",
    "list_csv",
    "list_data",
    "list_json",
    "list_ods",
    "list_title",
    "list_rows",
    "list_text",
    "mark_legend_text",
    "models_text",
    "page_heading",
    "pdf",
    "pdf_document",
    "pdf_page",
    "pdf_string",
    "png",
    "quick_lines",
    "raster",
    "reqs_text",
    "shared_tracks",
    "subsystem_stem",
    "subsystem_view",
    "sum_columns",
    "sum_rows",
    "sums_text",
    "svg",
    "text_layer",
    "text_width",
    "type_picture",
    "unprintable",
    "with_highlight",
    "write_drawing",
    "write_list",
    "write_pdf",
]
