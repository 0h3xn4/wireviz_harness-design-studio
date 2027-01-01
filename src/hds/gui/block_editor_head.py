# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The head of the System tab: what the highlight shows and its state line (roadmap R57, R73,
R156), the line of a picture of the highlight (R140) and the state at the right of the head
(saved, the problems, the status counts, the open harness).

Functions of the editor (`EditorBase`), moved out of the class by roadmap R172 so that the base
layer of the editor has room; `EditorBase` keeps a method of each name that calls them, so the
layers above and the Workbench call them as before. They read the editor and change nothing,
but for the state line that `set_head_line` sets and the status that `say_status_in` says."""

from __future__ import annotations

import re
import time
from collections.abc import Sequence
from typing import TYPE_CHECKING

from hds.block_highlight import (
    faint_of,
    hidden_note,
    highlight_name,
    kind_none_note,
    page_line,
    planned_models,
    subsystem_lit,
)
from hds.block_outputs import ChangeMarks, Faint
from hds.block_verify import Finding
from hds.gui import strings as S
from hds.gui.a11y import announce
from hds.gui.block_highlight import (
    BOUNDARY,
    CHANGED,
    FROM_HARNESSES,
    HARNESS_KIND,
    LINK_KINDS,
    NOT_BUILT,
    REDUNDANT,
    REQUIREMENT,
    TYPES,
    Lit,
)

if TYPE_CHECKING:
    from hds.gui.block_editor_base import EditorBase

REMOVED_NAMED = 3  # the head names this many renamed and removed items each, the rest counted


def harness_findings_text(found: Sequence[Finding]) -> str:
    """The findings of the harnesses against the diagram (`blocks verify`) in the head of the
    System tab: "1 harness warning (Check)", "2 harness errors, 1 harness warning (Check)"
    (HF5-13)."""
    errors = sum(f.severity == "error" for f in found)
    warnings = len(found) - errors
    words = []
    if errors:
        words.append(S.BLK_HARNESS_ERRORS[0 if errors == 1 else 1].format(n=errors))
    if warnings:
        words.append(S.BLK_HARNESS_WARNINGS[0 if warnings == 1 else 1].format(n=warnings))
    return S.BLK_HARNESS_FINDINGS.format(what=", ".join(words))


def highlight_what(e: EditorBase) -> str:
    """What the highlight shows, in a few words ("Power, Data"); "" without one."""
    hl = e.highlight
    if hl is None:
        return ""
    if hl.kind in (TYPES, HARNESS_KIND, REQUIREMENT, BOUNDARY):  # as `blocks export`
        return highlight_name(hl, e.types)
    if hl.kind == NOT_BUILT:  # with the model that Show shows (HF9-10), as the CLI
        return S.BLK_HL_NOT_BUILT_SHORT.format(model=e.model() or S.BLK_HL_EVERY_MODEL)
    if hl.kind == REDUNDANT:
        return S.BLK_HL_REDUNDANT_SHORT
    if hl.kind == CHANGED:
        return S.BLK_HL_CHANGED_SHORT.format(rev=hl.rev)
    return S.BLK_HL_EMPTY_FIELD_SHORT


def highlight_text(e: EditorBase, names: bool = True) -> str:
    """The state line of the highlight: "Highlight: Power, 14 of 52 links"; "" without
    one. A lit link that a folded subsystem hides is named ("1 inside folded AOCS",
    HF9-23). `names`: Changed since… names what was renamed and removed (False for a
    picture, whose row of the marks names them once, HF9-21)."""
    hl, got = e.highlight, e.lit_items
    if hl is None or got is None:
        return ""
    what = e.highlight_what()
    if hl.kind in FROM_HARNESSES and e.harness_verification() is None:
        return S.BLK_HL_STATE_UNKNOWN.format(what=what)
    if e.model_not_planned():  # HF9-09
        return S.BLK_HL_STATE_NO_MODEL.format(what=what, model=e.model())
    if hl.kind in LINK_KINDS:
        text = S.BLK_HL_STATE_LINKS.format(what=what, n=got.links, total=got.all_links)
        text += kind_none_note(hl, got)  # a kind that builds no link says so (R156)
    elif hl.kind == CHANGED:
        text = changed_text(e, what, got, names)
    else:
        text = S.BLK_HL_STATE_ITEMS.format(
            what=what,
            blocks=got.blocks,
            all_blocks=got.all_blocks,
            links=got.links,
            all_links=got.all_links,
        )
    return text + hidden_note(got)


def model_not_planned(e: EditorBase) -> bool:
    """Not built yet is on while Show shows a model that no block of the diagram is planned
    for: no link needs it, so a count of 0 would read "that model is complete" (HF9-09)."""
    model = e.model()
    hl = e.highlight
    return (
        hl is not None
        and hl.kind == NOT_BUILT
        and bool(model)
        and model not in planned_models(e.diagram)
    )


def changed_text(e: EditorBase, what: str, got: Lit, names: bool = True) -> str:
    """The state line of Changed since…: the changed blocks and links, what was renamed (as
    `blocks diff` and the review picture name it, HF8-21) and what was removed (it cannot be
    drawn, so it is named): the first few of each, the rest counted. Without `names` only
    the counts (the picture names them in the row of the marks, HF9-21)."""
    text = S.BLK_HL_STATE_CHANGED.format(
        what=what,
        blocks=got.blocks,
        bs="" if got.blocks == 1 else "s",
        links=got.links,
        ls="" if got.links == 1 else "s",
    )
    marks = e.change_marks
    renamed = marks.renamed if marks is not None else ()
    removed = e.removed_since
    if not removed and not got.keys:
        return S.BLK_HL_STATE_UNCHANGED.format(what=what)
    if not names:
        return text
    for words, items in ((S.BLK_HL_RENAMED, renamed), (S.BLK_HL_REMOVED, removed)):
        if items:
            text += words.format(names=", ".join(items[:REMOVED_NAMED]))
            if len(items) > REMOVED_NAMED:
                text += S.BLK_HL_REMOVED_MORE.format(n=len(items) - REMOVED_NAMED)
    return text


def highlight_faint(e: EditorBase, subsystem: str | None = None) -> Faint | None:
    """The highlight on, for a picture of it (R140); None without one, and while what it
    keeps is not known (Not built yet while the diagram has errors or the harnesses cannot
    be read: the canvas then draws every item as it is). `subsystem`: for the picture of
    that subsystem, whose row counts what is on its page (HF9-08, HF9-22). The row of
    Changed since… leaves the removed items to the row of the marks (HF9-21)."""
    hl, got = e.highlight, e.lit_items
    if hl is None or got is None:
        return None
    if hl.kind in FROM_HARNESSES and e.harness_verification() is None:
        return None
    what, line = e.highlight_what(), e.highlight_text(names=False)
    if subsystem is not None and e.diagram.subsystem(subsystem) is not None:
        links = e.from_harnesses()
        marks = e.change_marks if hl.kind == CHANGED else None
        changed = marks.keys if marks is not None else frozenset()
        page = subsystem_lit(e.diagram, hl, subsystem, links, changed)
        if not e.model_not_planned():
            line = page_line(hl, what, page, got)
        return faint_of(page, line, what, hl)
    return faint_of(got, line, what, hl)


def highlight_marks(e: EditorBase, faint: Faint | None) -> ChangeMarks | None:
    """The marks of a picture of Changed since… (`faint` drawn), as the canvas outlines the
    changed items (VIS3-07); None for any other picture."""
    if faint is not None and e.highlight is not None and e.highlight.kind == CHANGED:
        return e.change_marks
    return None


#: the parts of the state line that give way first when it does not fit (VIS8-01), by rank:
#: the highlight (its button and the status bar say it too), the open harness (the Harness tab
#: and the title say it too), then the values to fill in, which nothing else on the screen
#: says (HF10-05: with a harness open, a short head showed `Open harness: W203.yml` and kept
#: the count only in the tooltip). The state, the problems, the status counts and the tests
#: always stay.
HIGHLIGHT_PART, OPEN_PART, FILL_PART = 1, 2, 3


def state_tip(e: EditorBase) -> str:
    """The tooltip of the state: where every change goes, and what the next change does to a
    file on disk that cannot be read (E2E-S-13)."""
    tip = S.SYS_STATE_TIP.format(path=e.path)
    if e.unreadable is not None:
        tip += "\n" + S.SYS_UNREADABLE_TIP.format(error=e.unreadable)
    return tip


def head_parts(e: EditorBase) -> list[tuple[str, int]]:
    """The parts of the state at the right of the head, each with its rank (0: it always stays,
    else the order in which it gives way when the line is short, VIS8-01): saved, the
    highlight, the problems, the status counts, the tests (the failed count first), that the
    drawing follows, the values to fill in and the open harness."""
    problems = e.diagram.check()
    errors = sum(p.severity == "error" for p in problems)
    parts: list[tuple[str, int]] = []
    if e.read_only:
        parts.append((S.SYS_STATE_READ_ONLY, 0))
    elif e.save_error is not None:
        parts.append((S.SYS_STATE_NOT_SAVED, 0))
    elif e.unreadable is not None:  # not "Saved" while the file on disk is damaged (E2E-S-13)
        parts.append((S.SYS_STATE_UNREADABLE, 0))
    else:
        parts.append((S.SYS_STATE_SAVED, 0))
    if e.highlight is not None:
        parts.append((e.highlight_text(), HIGHLIGHT_PART))
    found = e.verification.findings if e.verification is not None else ()
    warnings = len(problems) - errors
    counts = {
        "errors": S.BLK_ERRORS_COUNT[0 if errors == 1 else 1].format(n=errors),
        "warnings": S.BLK_WARNINGS_COUNT[0 if warnings == 1 else 1].format(n=warnings),
    }
    if found:
        # the findings of the harnesses count too, not only those of the diagram (HF5-13)
        parts.append((S.BLK_PROBLEMS_DIAGRAM.format(**counts), 0))
        parts.append((harness_findings_text(found), 0))
    else:
        parts.append((S.BLK_PROBLEMS.format(**counts), 0))
    if e.model() is not None and e.reading_harnesses():
        parts.append((S.BLK_STATUS_READING, 0))  # the status follows (R225; after a save too)
    status = status_text(e)
    if status is not None:
        parts.append((status, 0))
        if e.tests_head:  # the plans that are not counted are in the tooltip (VIS8-01)
            parts.append((e.tests_head, 0))
    if e.canvas.drawing_follows():  # the canvas still shows the lines of before (CHKI-06)
        parts.append((S.BLK_DRAWING_FOLLOWS, 0))
    fill = e.fill_text()
    if fill:
        parts.append((fill, FILL_PART))
    if e.verification is not None and e.open_harness:
        parts.append((S.BLK_OPEN_HARNESS.format(name=e.open_harness), OPEN_PART))
    return parts


def status_text(e: EditorBase) -> str | None:
    """The status counts of the links for the head, as short pairs with the number last (VIS10-19):
    "links built 380 of 400", with the links started and those with a problem when there are
    some ("links built 14 of 16 · 1 with a problem"); None while there is no status or it is
    worked out again (after a save, PR919-02). The open count is in the tooltip
    (`status_whole`)."""
    counts = _status_counts(e)
    if counts is None:
        return None
    done, opened, started, bad = counts
    parts = [S.BLK_HEAD_BUILT.format(done=done, total=done + opened + started)]
    if started:  # harnesses with no wire yet are not done (HF5-02)
        parts.append(S.BLK_HEAD_STARTED.format(n=started))
    if bad:
        parts.append(S.BLK_HEAD_PROBLEMS.format(n=bad))
    return " · ".join(parts)


def status_whole(e: EditorBase) -> str | None:
    """The status counts of the links in one sentence, for the tooltip of the head: "380 done,
    20 open, 0 with a problem"; None as `status_text`."""
    counts = _status_counts(e)
    if counts is None:
        return None
    done, opened, started, bad = counts
    if started:
        return S.BLK_STATUS_COUNTS_STARTED.format(
            done=done, started=started, open=opened, problems=bad
        )
    return S.BLK_STATUS_COUNTS.format(done=done, open=opened, problems=bad)


def status_tip(e: EditorBase) -> str:
    """The line of the tooltip of the head with the whole status (`status_whole`: open,
    started, with a problem, VIS10-19), after a line break; "" without a status."""
    status = status_whole(e)
    return "\n" + S.SYS_STATUS_TIP.format(status=status) if status else ""


def _status_counts(e: EditorBase) -> tuple[int, int, int, int] | None:
    """(done, open, started, with a problem) of the links that Show shows; None as
    `status_text`."""
    if e.verification is None or e.reading_harnesses():
        return None
    model = e.model()
    done, opened = e.verification.counts(model or None)
    started = e.verification.started(model or None)
    return done, opened, started, e.verification.problems(model or None)


def head_text(e: EditorBase) -> str:
    """The state at the right of the head: saved, the problems, the status counts, the tests,
    the values to fill in, the open harness and what Undo takes back."""
    return " · ".join(text for text, _ in head_parts(e))


def head_shorter(parts: Sequence[tuple[str, int]]) -> tuple[str, ...]:
    """The state line `parts` shorter and shorter: each drops the next part that gives way
    (VIS8-01), so that a short head cuts the highlight before a failed test."""
    out = []
    for rank in sorted({r for _, r in parts if r}):
        parts = [(t, r) for t, r in parts if r != rank]
        out.append(" · ".join(t for t, _ in parts))
    return tuple(out)


def _numbered(text: str) -> re.Pattern[str]:
    """A pattern of `text` with its `{k}` and `{n}` as any numbers."""
    pieces = re.split(r"\{[kn]\}", text)
    return re.compile(r"\d+".join(re.escape(piece) for piece in pieces))


#: the count of the values to fill in as it goes ("counting (82 of 400)")
_COUNTING = _numbered(S.BLK_TO_FILL_COUNTING)


def head_spoken(text: str) -> str:
    """The state line `text` for a screen reader: the count of the values to fill in says that
    it counts, without how far it is. Each new name of the line is read whole, and NVDA read
    the whole line (about 25 words) at each step of the count, every 2 s (LAG3-07); the numbers
    stay in the line and in its tooltip."""
    return _COUNTING.sub(S.BLK_TO_FILL_COUNTING_SPOKEN, text)


def set_head_line(e: EditorBase, parts: list[tuple[str, int]]) -> None:
    """Show the state line `parts`, its shorter forms (VIS8-01) and its name for a screen
    reader (`head_spoken`), which changes only when it says something new (LAG3-07)."""
    e.counts.setText(" · ".join(text for text, _ in parts))
    e.counts.shorter = head_shorter(parts)  # what gives way first (VIS8-01)
    spoken = head_spoken(e.counts.text())
    if e.counts.accessibleName() != spoken:
        e.counts.setAccessibleName(spoken)


# the status of the links read longer than this after an opening is said when it comes (LAG3-08)
STATUS_SAID_AFTER_S = 2.0


def say_status_in(e: EditorBase, since: float | None) -> None:
    """Say the status of the links once when it comes in more than `STATUS_SAID_AFTER_S` after
    `since` (`time.monotonic`, the start of the reading after an opening): a screen reader user
    with the focus on the drawing heard nothing of it and read a link's status before it was in
    (LAG3-08). A quick reading says nothing: the status is there before anyone reads it."""
    status = status_whole(e)
    if since is None or status is None or time.monotonic() - since < STATUS_SAID_AFTER_S:
        return
    announce(e.window(), S.SYS_STATUS_IN.format(status=status))
