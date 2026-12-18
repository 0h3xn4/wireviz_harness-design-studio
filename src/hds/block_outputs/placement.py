# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where the blocks and frames of the block diagram go: the places of the file or `auto_layout`,
the view of one subsystem with its partners (R29) and the folded subsystems (R59)."""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace

from hds.block_outputs.base import (
    BLOCK_H,
    BLOCK_W,
    DONE,
    FRAME_HEAD,
    FRAME_PAD,
    FRAME_SIZE,
    GAP_X,
    GAP_Y,
    MUTED,
    NOT_NEEDED,
    OPEN,
    PROBLEM,
    STATE_STYLE,
    LinkStatus,
    _plural,
    block_size,
    folded_blocks,
    folded_size,
    text_width,
)
from hds.blocks import FILE_NAME, Block, BlocksError, Box, Diagram, Interface, Subsystem

# ---- layout -------------------------------------------------------------------------------------
MAX_TRIES = 1500  # the most layouts that `auto_layout` compares


def _place(
    diagram: Diagram,
    order: dict[str | None, list[Block | Subsystem]],
    notes: Mapping[str, str] | None = None,
) -> dict[str, Box]:
    """Place the children of each frame in rows, in the order `order` gives (`notes`: the line
    above the name of a block, by block name)."""
    boxes: dict[str, Box] = {}
    sizes: dict[str, tuple[float, float]] = {}

    def size_of(item: Block | Subsystem) -> tuple[float, float]:
        if item.name not in sizes:
            if isinstance(item, Block):
                sizes[item.name] = block_size(item, (notes or {}).get(item.name, ""), diagram.types)
            elif item.folded:
                sizes[item.name] = folded_size(diagram, item.name)
            else:
                inner = place(item.name, 0.0, 0.0, dry=True)
                title = text_width(item.name, FRAME_SIZE) + 2 * FRAME_PAD
                sizes[item.name] = (
                    max(inner[0] + 2 * FRAME_PAD, title),
                    inner[1] + FRAME_HEAD + FRAME_PAD,
                )
        return sizes[item.name]

    def place(parent: str | None, x0: float, y0: float, dry: bool = False) -> tuple[float, float]:
        """Place what `parent` holds from (x0, y0); returns the size it takes."""
        items = order.get(parent, [])
        if not items:
            return BLOCK_W, BLOCK_H / 2
        per_row = max(1, math.ceil(math.sqrt(len(items))))
        y, width = y0, 0.0
        for start in range(0, len(items), per_row):
            row = items[start : start + per_row]
            x, height = x0, max(size_of(i)[1] for i in row)
            for item in row:
                w, h = size_of(item)
                if not dry:
                    boxes[item.name] = Box(x, y, w, h)
                    if isinstance(item, Subsystem):
                        # what a folded subsystem holds gets places too (not drawn), where
                        # the frame grows round them when it unfolds
                        place(item.name, x + FRAME_PAD, y + FRAME_HEAD)
                x += w + GAP_X
            width = max(width, x - GAP_X - x0)
            y += height + GAP_Y
        return width, y - GAP_Y - y0

    place(None, 0.0, 0.0)
    return boxes


def _crosses(box: Box, p: tuple[float, float], q: tuple[float, float]) -> bool:
    """True when the segment from `p` to `q` passes through `box` (Liang-Barsky)."""
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for edge_p, edge_q in (
        (-dx, p[0] - box.x),
        (dx, box.x + box.width - p[0]),
        (-dy, p[1] - box.y),
        (dy, box.y + box.height - p[1]),
    ):
        if edge_p == 0:
            if edge_q < 0:
                return False
            continue
        t = edge_q / edge_p
        if edge_p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def _score(diagram: Diagram, boxes: dict[str, Box]) -> float:
    """How poor a layout is: each line that passes behind a block counts much more than the
    length of all lines."""
    blocks = [
        (b.name, boxes[b.name])
        for b in diagram.blocks
        if b.name in boxes and diagram.fold_of(b.name) is None
    ]
    hidden, length = 0, 0.0
    for i in diagram.interfaces:
        ea, eb = diagram.shown_as(i.from_block), diagram.shown_as(i.to_block)
        a, b = boxes.get(ea), boxes.get(eb)
        if a is None or b is None or ea == eb:
            continue
        length += math.dist(a.centre, b.centre)
        hidden += sum(
            1 for name, box in blocks if name not in i.ends and _crosses(box, a.centre, b.centre)
        )
    return hidden * 100000.0 + length


def auto_layout(diagram: Diagram, notes: Mapping[str, str] | None = None) -> dict[str, Box]:
    """A place for every block and subsystem: each subsystem is a frame around what it holds, in
    rows of about the square root of their number. The order in each frame starts as in the file;
    then two items of a frame change places while that leaves fewer lines behind blocks or makes
    the lines shorter (at most `MAX_TRIES` layouts, so a large diagram stays quick). The top of
    the diagram starts at (0, 0). The same diagram always gives the same places. `notes`: a line
    above the name of a block (the subsystem of a partner, `subsystem_view`), by block name."""
    order: dict[str | None, list[Block | Subsystem]] = {
        None: list(diagram.children(None)),
        **{s.name: list(diagram.children(s.name)) for s in diagram.subsystems},
    }
    best = _place(diagram, order, notes)
    best_score = _score(diagram, best)
    tries = 0
    for _ in range(3):
        better = False
        for items in order.values():
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    if tries >= MAX_TRIES:
                        return best
                    tries += 1
                    items[i], items[j] = items[j], items[i]
                    boxes = _place(diagram, order, notes)
                    score = _score(diagram, boxes)
                    if score < best_score - 1e-6:
                        best, best_score, better = boxes, score, True
                    else:
                        items[i], items[j] = items[j], items[i]
        if not better:
            break
    return best


def layout(diagram: Diagram) -> dict[str, Box]:
    """The places of the file when every block and subsystem has one, else `auto_layout`."""
    if diagram.has_layout():
        out: dict[str, Box] = {}
        items: list[Block | Subsystem] = [*diagram.subsystems, *diagram.blocks]
        for item in items:
            if item.box is not None:
                out[item.name] = item.box
        return out
    return auto_layout(diagram)


# ---- one subsystem with its partners (R29) ------------------------------------------------------
def subsystem_stem(name: str) -> str:
    """The file name stem of the picture of the subsystem `name`: `system.blocks.<name>`, each
    character that is not a letter, a digit, `-` or `_` as `_` (a name may hold spaces or `/`)."""
    safe = "".join(c if c.isascii() and (c.isalnum() or c in "-_") else "_" for c in name)
    return f"{FILE_NAME.removesuffix('.yaml')}.{safe}"


@dataclass(frozen=True)
class SubsystemView:
    """The view of one subsystem (`subsystem_view`): `diagram` holds the subsystem (at the top,
    with all it holds) and its partner blocks (at the top, outside its frame), no places and no
    routes; `partners` gives, for each partner block, the subsystem that holds it in the whole
    diagram ("" for a block at the top of it)."""

    subsystem: str
    diagram: Diagram
    partners: Mapping[str, str]


def subsystem_view(diagram: Diagram, name: str) -> SubsystemView:
    """The view of the subsystem `name`: what it holds at any depth, each block outside it that
    has an interface with a block inside it (a partner, in the order of the file), and the
    interfaces with at least one end inside it (an interface between two partners is left out).
    The title says which subsystem it is. Raises `BlocksError` when the diagram has no subsystem
    `name`."""
    if diagram.subsystem(name) is None:
        known = ", ".join(s.name for s in diagram.subsystems) or "none"
        raise BlocksError(
            f"{name}: the block diagram has no subsystem of that name (its subsystems: {known})."
        )
    part = diagram.part([name])
    inside = {b.name for b in part.blocks}
    linked = [
        i
        for i in diagram.interfaces
        if (i.from_block in inside or i.to_block in inside)
        and diagram.block(i.from_block) is not None
        and diagram.block(i.to_block) is not None
    ]
    ends = {e for i in linked for e in i.ends}
    partners = [b for b in diagram.blocks if b.name in ends and b.name not in inside]
    notes = {b.name: (diagram.path(b.name) or ("",))[-1] for b in partners}
    title = f"{name} and its partners"
    view = Diagram(
        f"{diagram.title}: {title}" if diagram.title else title,
        tuple(replace(s, box=None, folded=s.folded and s.name != name) for s in part.subsystems),
        (
            *(replace(b, box=None) for b in part.blocks),
            *(replace(b, subsystem=None, box=None) for b in partners),
        ),
        tuple(replace(i, route=()) for i in linked),
        diagram.types,
        lines=diagram.lines,
    )
    return SubsystemView(name, view, notes)


# ---- folded subsystems (R59) -------------------------------------------------------------------
FOLDED = "\x00folded"  # the type of the stand-in block of a folded subsystem (never in a file)
WORST = (PROBLEM, OPEN, DONE, NOT_NEEDED)  # the states of links, the worst first


@dataclass(frozen=True)
class Fold:
    """A folded subsystem as the drawing shows it: the blocks it stands for, and how many of
    its links (inside it or to the outside) have a problem or are not built yet."""

    blocks: int
    problems: int = 0
    open: int = 0


def _worst(states: Collection[str]) -> str:
    return next((s for s in WORST if s in states), DONE)


def folded_view(
    diagram: Diagram, status: Mapping[str, LinkStatus] | None = None
) -> tuple[Diagram, Mapping[str, LinkStatus] | None, dict[str, Fold]]:
    """The diagram as the drawing shows it when subsystems are folded: each folded subsystem
    that no folded subsystem holds becomes a stand-in block (type `FOLDED`) at its place; what
    the folded subsystems hold is left out; each link to the inside of a folded subsystem ends at
    its box, and the links between the same two drawn items of one type become one line (the
    id of the first, its name "power (3 links)", the worst state of all). Returns that diagram, the
    status for its lines and the folded subsystems drawn. Unchanged without a folded one."""
    folds = [s for s in diagram.subsystems if s.folded and diagram.fold_of(s.name) is None]
    if not folds:
        return diagram, status, {}
    shown = {s.name for s in folds}
    given = status or {}
    out_status = dict(given)
    lines = _folded_lines(diagram, given, out_status)
    info = {s.name: _fold_info(diagram, s.name, given) for s in folds}
    view = replace(
        diagram,
        subsystems=tuple(
            s for s in diagram.subsystems if s.name not in shown and diagram.fold_of(s.name) is None
        ),
        blocks=(
            *(b for b in diagram.blocks if diagram.fold_of(b.name) is None),
            *(Block(s.name, FOLDED, subsystem=s.parent, box=s.box) for s in folds),
        ),
        interfaces=tuple(lines),
    )
    return view, (None if status is None else out_status), info


def _folded_lines(
    diagram: Diagram, given: Mapping[str, LinkStatus], out_status: dict[str, LinkStatus]
) -> list[Interface]:
    """The lines of `folded_view` (and their status, into `out_status`)."""
    rows: list[Interface | tuple[frozenset[str], str]] = []
    groups: dict[tuple[frozenset[str], str], list[Interface]] = {}
    for i in diagram.interfaces:
        a, b = diagram.shown_as(i.from_block), diagram.shown_as(i.to_block)
        if (a, b) == (i.from_block, i.to_block):
            rows.append(i)
            continue
        if a == b:
            continue  # inside one folded subsystem
        k = (frozenset((a, b)), i.type)
        if k not in groups:
            groups[k] = []
            rows.append(k)
        groups[k].append(replace(i, from_block=a, to_block=b, route=()))
    lines: list[Interface] = []
    for row in rows:
        if isinstance(row, Interface):
            lines.append(row)
            continue
        members = groups[row]
        first = members[0]
        states = [st for m in members if (st := given.get(m.id)) is not None]
        if len(members) == 1:
            lines.append(first)
            if states:  # the box connectors of the end at the folded box are not drawn
                out_status[first.id] = replace(states[0], ends=("", ""))
            continue
        name = f"{diagram.types.interface_type(first.type).name} ({len(members)} links)"
        lines.append(replace(first, name=name, notes=None))
        if states:
            worst = _worst({st.state for st in states})
            out_status[first.id] = LinkStatus(worst, "", any(st.highlight for st in states))
    return lines


def drawn_lines(diagram: Diagram) -> dict[str, str | None]:
    """For each interface id: the id of the line that draws it with the folded subsystems of
    `diagram` folded (`folded_view`; HF4-12): itself, the first link of a bundle line to a
    folded box ("power (2 links)" keeps the id of its first link), or None for a link inside
    one folded subsystem (its box stands for it)."""
    out: dict[str, str | None] = {}
    first: dict[tuple[frozenset[str], str], str] = {}
    for i in diagram.interfaces:
        a, b = diagram.shown_as(i.from_block), diagram.shown_as(i.to_block)
        if (a, b) == (i.from_block, i.to_block):
            out[i.id] = i.id
        elif a == b:
            out[i.id] = None
        else:
            out[i.id] = first.setdefault((frozenset((a, b)), i.type), i.id)
    return out


def bundles(diagram: Diagram) -> dict[str, tuple[str, ...]]:
    """The bundle lines of the folded view (HF4-12): the id of the line -> the ids of all the
    links it draws (two or more), in the order of the file."""
    out: dict[str, list[str]] = {}
    for iid, line in drawn_lines(diagram).items():
        if line is not None:
            out.setdefault(line, []).append(iid)
    return {k: tuple(v) for k, v in out.items() if len(v) > 1}


def _fold_info(diagram: Diagram, name: str, given: Mapping[str, LinkStatus]) -> Fold:
    """What the box of the folded subsystem `name` shows: its blocks and the states of the
    links with an end inside it."""
    touching = [
        st.state
        for i in diagram.interfaces
        if name in (diagram.shown_as(i.from_block), diagram.shown_as(i.to_block))
        and (st := given.get(i.id)) is not None
    ]
    return Fold(folded_blocks(diagram, name), touching.count(PROBLEM), touching.count(OPEN))


def fold_state(fold: Fold) -> tuple[str, str]:
    """The line of a folded box that tells the worst state of its links, and its colour ("" for
    none): problems first, then links not built yet."""
    if fold.problems:
        return _plural(fold.problems, "problem", "problems"), str(STATE_STYLE[PROBLEM][0])
    if fold.open:
        return _plural(fold.open, "link not built yet", "links not built yet"), MUTED
    return "", ""
