# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules on the drawing of a harness: its texts (E2E-H-04) and its print (R104 TPL-17):

  text-not-drawable  a text of a connector or cable of the .yml (its name, type, manufacturer,
                  part numbers, notes, pins, pin labels, wire labels, accessories) with an `&`,
                  `<` or `>` that Graphviz reads as markup (`Smith & Sons`, `D-sub <9>`): neither
                  upstream WireViz nor HDS can draw the harness (`hds.drawn_texts`). One finding
                  for each text, naming the field; read from the .yml as written, no drawing

  bom-text-markup a text of a line of the parts list (`additional_bom_items`) with an `&`, `<` or
                  `>` that the HTML page of the WireViz BOM reads as markup (`Tape <black>`):
                  that page drops or breaks it; the .tsv, the plan and the PDF are right
                  (V645-E-03). One warning for each text

  pdf-text-size   the smallest text of the WireViz drawing on the PDF for print (`export --pdf`,
                  `hds.harness_pdf`) is below the team limit `config/plan.json`
                  `pdf_min_text_mm`: on the paper of the PDF that the same export writes
                  (`--paper`, the paper of the Export window), else on the default paper (A3);
                  the finding names the paper (HF6-04)

The limit is the team's; without it the rule is not checked and draws nothing. With it, the rule
has WireViz draw the harness as the export does (`hds.print_sheet.drawing_size`, Graphviz `dot`), so
it takes a moment on a large harness; when `dot` was stopped at its time limit (`hds.dot_limit`),
the rule is not checked, and within one export it does not wait for that drawing again
(`hds.print_sheet.one_wait_per_drawing`, CHKH-02). The finding gives the text on each larger
paper and suggests grouping the wires of one end pair into one cable or bundle. No height is built
in."""

from __future__ import annotations

from typing import TYPE_CHECKING

from hds.drawn_texts import bom_item_problems, text_problems

from .context import Ctx, Out, Rule

if TYPE_CHECKING:
    from hds.adapter import HarnessView

KEY = "pdf_min_text_mm"
DRAWN_BASIS = (
    "Rule 3 of the project: every .yml renders with upstream WireViz. The design assessment has "
    "no requirement for it."
)
# the drawing was not made: Graphviz `dot` was stopped at its time limit (R200, CHKH-02)
STOPPED = "the drawing was stopped (Graphviz dot did not finish in {seconds} s)"
# `run_drc(drawing=False)`: the count of the open errors does not draw (CHKH-03)
NOT_DRAWN = "the drawing was not made for this count of the open errors"


def waits_for_drawing(view: HarnessView) -> bool:
    """Whether the rules of `view` would have Graphviz draw the harness now: it has wires, the
    team limit is set and the drawing is not kept yet. The Check window then draws it in a worker
    first (CHKH-03), so the window thread does not wait for `dot`."""
    from hds.print_sheet import drawing_kept

    ctx = Ctx(view)
    return bool(ctx.wires) and ctx.value("plan", KEY).ok and not drawing_kept(view)


def _pdf_text_size(ctx: Ctx, out: Out) -> None:
    from hds.adapter import HarnessError, RenderStopped
    from hds.print_sheet import (
        DEFAULT_SHEET,
        drawing_kept,
        drawing_size,
        small_text_warning,
        text_by_paper,
        title_frame,
    )

    if not ctx.wires:
        return  # nothing drawn that a cable maker reads
    limit = ctx.need(out, "plan", KEY)
    if limit is None:
        return
    if not ctx.drawing and not drawing_kept(ctx.view):  # no wait for dot (CHKH-03)
        out.skip(NOT_DRAWN)
        return
    try:
        size, dpi, font = drawing_size(ctx.view)
    except RenderStopped as stopped:  # no second wait in the same export (CHKH-02)
        out.skip(STOPPED.format(seconds=stopped.stopped.seconds))
        return
    except HarnessError as exc:
        out.skip(f"the drawing cannot be made: {exc}")
        return
    frame, _logo_notes = title_frame(ctx.view)
    by_paper = text_by_paper(size, dpi, font, frame)
    paper = ctx.paper if ctx.paper in by_paper else DEFAULT_SHEET
    text = small_text_warning("The PDF for print", paper, by_paper[paper], float(limit), by_paper)
    if text:
        out.hit(ctx.view.name, text)


def _text_not_drawable(ctx: Ctx, out: Out) -> None:
    """One finding for each text of a connector or cable of the .yml as written that Graphviz
    cannot draw (`hds.drawn_texts`); the target is the connector or cable."""
    for problem in text_problems(ctx.view.yaml_data):
        out.hit(problem.item, problem.message())


def _bom_text_markup(ctx: Ctx, out: Out) -> None:
    """One warning for each text of a parts list line that the HTML page of the WireViz BOM
    reads as markup (`hds.drawn_texts.bom_item_problems`); the target is the harness."""
    for problem in bom_item_problems(ctx.view.yaml_data):
        out.hit(ctx.view.name, problem.message())


PRINT_RULES: tuple[Rule, ...] = (
    Rule("text-not-drawable", "error", "Texts that WireViz cannot draw", (),
         "WireViz puts the texts of connectors and cables into the drawing as Graphviz markup: "
         "an &, < or > there (Smith & Sons, D-sub <9>) stops the drawing, so neither upstream "
         "WireViz nor the Preview and Export can make the SVG, PNG or HTML of the harness.",
         "Change the text that the finding names: write and for &, and words or brackets for < "
         "and > (Smith and Sons, D-sub (9)). A link <a href=...>text</a> (in a name, part "
         "number, manufacturer, supplier, type, subtype, note, image caption or accessory "
         "only), the Graphviz text tags <b>, <i>, <br/> and a character reference such as "
         "&amp; still draw. In a pin, pin label or wire label write the plain text instead of "
         "a link.",
         _text_not_drawable, basis=DRAWN_BASIS),
    Rule("bom-text-markup", "warning", "Parts list texts that the HTML BOM reads as markup", (),
         "WireViz writes the parts list lines into the HTML page of its BOM as HTML: a <black> "
         "there vanishes and a </table> ends the table early, so whoever orders from that page "
         "reads another part. The .tsv, the plan and the PDF show the text as written.",
         "Change the text that the warning names: write and for &, and words or brackets for < "
         "and > (Tape, black; Tape (black)).",
         _bom_text_markup, basis=DRAWN_BASIS),
    Rule("pdf-text-size", "warning", "Text of the printed drawing below the team limit", (),
         "Text smaller than the team reads on the bench is misread or not read at all: a wrong "
         "pin or colour is wired.",
         "Print on a larger paper (export --pdf --paper A1 or A0, or the paper in the Export "
         "window), or group the wires that run between the same two connectors into one cable "
         "or bundle so that WireViz draws them as one block; waive the warning with a reason "
         "when the team prints the harness on a larger paper.",
         _pdf_text_size,
         basis="The limit of the team in config/plan.json pdf_min_text_mm. The design "
         "assessment has no requirement for it."),
)  # fmt: skip
