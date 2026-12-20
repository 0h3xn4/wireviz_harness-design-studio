# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 4, batch Y4 (the connection overview) and accessibility batch A4 (the class marks):

- VIS4-06: the background of the signals under a line label covered the tails of its letters
  ("1 x oower"): every label background is drawn before every label text.
- VIS4-07: the overview PDF was fitted by its width and left a third of the sheet empty: it is
  laid out for the room of the page, and `export --overview-pdf --paper` offers A0 to A4.
- VIS4-08: lines between the same two boxes crossed (a tie kept the order of the groups), and a
  line that does not enter a joint bent at its edge: no crossing on W101, W102 and W201, and no
  bend of such a line within a joint radius of the circle.
- VIS4-24: the sheet told its reader to "set the subtype": it says "Insert not known".
- VIS4-28: a line into a joint stepped just before the circle: the joint port takes the height
  of the box port when that lies in the circle.
- A11Y-04: a pin of the overview PDF told its class by colour only, and unknown was a second
  grey beside shield: a letter beside each wired pin, a legend line, and an own colour.

EXAMPLE data only (flatsat and invented harnesses)."""

from __future__ import annotations

import itertools
import math
import shutil
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from hds.adapter import HarnessView, load_harness, view_of
from hds.block_outputs import PDF_DPI, Rect, Text, drawing_page
from hds.cli import main
from hds.meta import Meta
from hds.overview import (
    CLASS_MARKS,
    INSERT_UNKNOWN,
    JOINT_ENTER,
    JOINT_HEAD,
    LINE_SIZE,
    SUB_GAP,
    SUB_SIZE,
    UNKNOWN,
    Layout,
    face_title,
    layout,
    overview,
)
from hds.overview_pdf import (
    CLASS_COLOURS,
    MARK_TEXT,
    OVERVIEW_PAPERS,
    overview_drawing,
    overview_pages,
    page_aspect,
    write_overview_pdf,
)

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
DAY = date(2026, 12, 19)


def _flatsat(name: str) -> HarnessView:
    return load_harness(FLATSAT / f"{name}.yml", None, FLATSAT / "config")


def _segments(points: tuple[tuple[float, float], ...]) -> list[tuple[Any, Any]]:
    return list(itertools.pairwise(points))


def _crosses(s: tuple[Any, Any], t: tuple[Any, Any]) -> bool:
    """A horizontal and a vertical segment that cross inside both (not at an end)."""
    (a, b), (c, d) = s, t
    s_flat, t_flat = math.isclose(a[1], b[1]), math.isclose(c[1], d[1])
    if s_flat == t_flat:
        return False
    if not s_flat:
        (a, b), (c, d) = (c, d), (a, b)
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((c[1], d[1]))
    return x0 + 0.5 < c[0] < x1 - 0.5 and y0 + 0.5 < a[1] < y1 - 0.5


def crossings(lay: Layout) -> list[tuple[str, str]]:
    out = []
    for r, q in itertools.combinations(lay.routes, 2):
        for s in _segments(r.points):
            for t in _segments(q.points):
                if _crosses(s, t):
                    out.append((f"{r.group.a}-{r.group.b} {r.group.text}", q.group.text))
    return out


def joint_circles(lay: Layout) -> dict[str, tuple[float, float, float]]:
    out = {}
    for p in lay.places:
        if p.node.joint:
            r = (p.height - JOINT_HEAD) / 2
            out[p.node.id] = (p.x + p.width / 2, p.y + JOINT_HEAD + r, r)
    return out


def bends_near_joints(lay: Layout) -> list[tuple[str, str]]:
    """The bends of lines that do not enter a joint, closer to a joint centre than two radii
    (one radius from its circle)."""
    out = []
    joints = joint_circles(lay)
    for r in lay.routes:
        if r.group.a in joints or r.group.b in joints:
            continue
        for x, y in r.points[1:-1]:
            for jid, (cx, cy, radius) in joints.items():
                if math.hypot(x - cx, y - cy) < 2 * radius:
                    out.append((r.group.text, jid))
    return out


# ---- VIS4-08 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["W101", "W102", "W201"])
@pytest.mark.parametrize("faces", [False, True])
def test_the_flatsat_overviews_have_no_crossing(name: str, faces: bool) -> None:
    """Before: power and return from OBC to PCDU crossed once each (W101, W102); the return of
    W201 crossed the power line from splice S1 next to the splice."""
    ov = overview(_flatsat(name))
    lay = layout(ov, faces=faces, aspect=page_aspect("A3") if faces else None)
    assert crossings(lay) == []
    assert bends_near_joints(lay) == []


def test_every_flatsat_overview_has_no_crossing_and_no_bend_at_a_joint() -> None:
    for yml in sorted(FLATSAT.glob("W*.yml")):
        lay = layout(overview(_flatsat(yml.stem)))
        assert crossings(lay) == [], yml.stem
        assert bends_near_joints(lay) == [], yml.stem


def _bypass() -> HarnessView:
    """A near box with a line through splice S1 and a return straight to the far box, whose
    port would sit at the height of the splice (the W201 case, invented)."""
    data: dict[str, Any] = {
        "connectors": {
            "A": {"pins": [1, 2, 3, 4]},
            "S1": {"style": "simple", "type": "Splice", "pins": [1]},
            "B": {"pins": [1, 2, 3, 4]},
        },
        "cables": {"W1": {"wirecount": 4}},
        "connections": [
            [{"A": [1, 2]}, {"W1": [1, 2]}, {"S1": [1, 1]}],
            [{"S1": [1]}, {"W1": [3]}, {"B": [2]}],
            [{"A": [3]}, {"W1": [4]}, {"B": [1]}],
        ],
    }
    meta = {
        "pins": {
            "A": {"1": {"role": "power"}, "2": {"role": "power"}, "3": {"role": "return"}},
        }
    }
    return view_of(data, Meta.from_dict(meta), None, Path("X1.yml"))


def test_a_line_past_a_joint_keeps_clear_and_lines_keep_one_order() -> None:
    ov = overview(_bypass())
    assert any(n.joint for n in ov.nodes)
    for faces in (False, True):
        lay = layout(ov, faces=faces)
        assert crossings(lay) == []
        assert bends_near_joints(lay) == []


# ---- VIS4-28 ---------------------------------------------------------------------------------
def test_a_line_meets_a_joint_without_a_short_step() -> None:
    """Every line between a box and a joint either runs straight into the joint or steps by at
    least half a joint radius: no jog of a few units just before the circle (W201: 6 px)."""
    for name in ("W201", "W202", "W203"):
        lay = layout(overview(_flatsat(name)))
        joints = joint_circles(lay)
        for r in lay.routes:
            if not (r.group.a in joints) ^ (r.group.b in joints):
                continue
            ys = {round(y, 3) for _x, y in r.points}
            step = max(ys) - min(ys)
            radius = joints[r.group.a if r.group.a in joints else r.group.b][2]
            assert step == 0 or step >= radius / 2, (name, r.group.text, r.points)


@pytest.mark.parametrize("paper", [None, *OVERVIEW_PAPERS])
def test_a_line_runs_straight_into_a_joint_when_its_box_port_lies_in_the_circle(
    paper: str | None,
) -> None:
    """R130 (VIS5 follow-up): on W201 the `2 x power` line from SAS_OUT stepped 10.5 units up
    just before splice S1 (radius 12) on every paper of the PDF, because a box port was taken
    in only when it lay 3 units inside the rim. A box port inside the circle (by more than the
    width of a line, 1.5 units) now gives a straight line into the joint."""
    assert JOINT_ENTER <= 1.5
    for name in ("W201", "W202", "W203"):
        ov = overview(_flatsat(name))
        lay = layout(ov, faces=paper is not None, aspect=page_aspect(paper) if paper else None)
        joints = joint_circles(lay)
        for r in lay.routes:
            if not (r.group.a in joints) ^ (r.group.b in joints):
                continue
            _cx, cy, radius = joints[r.group.a if r.group.a in joints else r.group.b]
            box_y = r.points[-1][1] if r.group.a in joints else r.points[0][1]
            if abs(box_y - cy) <= radius - 1.5:
                ys = {round(y, 3) for _x, y in r.points}
                assert len(ys) == 1, (name, paper, r.group.text, r.points)
        if name == "W201":  # the case of the audit
            [sas] = [r for r in lay.routes if {r.group.a, r.group.b} == {"SAS_OUT", "S1"}]
            assert len({round(y, 3) for _x, y in sas.points}) == 1, (paper, sas.points)


# ---- VIS4-06 ---------------------------------------------------------------------------------
def test_the_label_backgrounds_come_before_every_label_text() -> None:
    drawing = overview_drawing(overview(_flatsat("W101")), aspect=page_aspect("A3"))
    shapes = list(drawing.shapes)

    def of_a_line(s: object) -> bool:
        return (getattr(s, "key", None) or "").startswith("group:")

    labels = [
        k
        for k, s in enumerate(shapes)
        if isinstance(s, Text) and s.size in (LINE_SIZE, SUB_SIZE) and of_a_line(s)
    ]
    backs = [k for k, s in enumerate(shapes) if isinstance(s, Rect) and of_a_line(s)]
    assert labels and backs
    assert max(backs) < min(labels)  # no background after a text that it could cover
    assert not any(shapes[k].back for k in labels)  # type: ignore[union-attr]
    # one background holds the label and its signals: its bottom is under the signal line
    for k in backs:
        back = shapes[k]
        assert isinstance(back, Rect) and back.height > LINE_SIZE * 0.75 + SUB_GAP + SUB_SIZE * 0.75


def test_the_tails_of_a_bold_label_are_drawn() -> None:
    """At 300 dpi the descender of the p of "1 x power" keeps its ink: the rows under the
    letters, above the signal line, hold dark pixels (before, the paper behind the signal line
    was painted over them)."""
    from hds.block_outputs import Drawing, raster, text_width
    from hds.overview_pdf import label_back

    text, sub, x, y = "1 x power", "+28V_OBC", 10.0, 20.0
    shapes = (
        label_back(x, y, text, sub),
        Text(x, y, text, LINE_SIZE, "#000000", True),
        Text(x, y + SUB_GAP, sub, SUB_SIZE, "#888888"),
    )
    scale = PDF_DPI / 96 * 2
    image = raster(Drawing(120, 50, shapes), scale).convert("L")
    x0 = int((x + text_width("1 x ", LINE_SIZE)) * scale)
    x1 = int((x + text_width("1 x p", LINE_SIZE)) * scale)
    y0 = int((y + LINE_SIZE * 0.3) * scale)
    y1 = int((y + SUB_GAP - SUB_SIZE * 0.55) * scale)
    tail = [image.getpixel((i, j)) for i in range(x0, x1) for j in range(y0, y1)]  # grey: ints
    assert min(int(v) for v in tail) < 100  # type: ignore[arg-type]  # ink under the letters


# ---- VIS4-07 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["W101", "W102", "W201"])
def test_the_overview_fills_the_page(name: str) -> None:
    """The drawing has the shape of the room on the page, so the 300 dpi picture fills the room
    in height as well as in width (W101 filled only the top 60 %)."""
    from hds.block_outputs import HEADING_GAP, HEADING_MM, PAGE_MARGIN

    view = _flatsat(name)
    drawing = overview_drawing(overview(view), aspect=page_aspect("A3"))
    page, _ = drawing_page(drawing, "A3", "x", OVERVIEW_PAPERS)
    w_mm, h_mm = OVERVIEW_PAPERS["A3"]
    room_w = (w_mm - 2 * PAGE_MARGIN) / 25.4 * PDF_DPI
    room_h = (h_mm - 2 * PAGE_MARGIN - HEADING_MM * 1.3 - HEADING_GAP) / 25.4 * PDF_DPI
    scale = min(room_w / drawing.width, room_h / drawing.height)
    if scale < 2.0 * PDF_DPI / 96:  # not held back by the largest enlargement
        assert drawing.height * scale >= 0.9 * room_h
        assert drawing.width * scale >= 0.9 * room_w
    assert page.size == (round(w_mm / 25.4 * PDF_DPI), round(h_mm / 25.4 * PDF_DPI))


def test_w101_prints_larger_than_before() -> None:
    """The smallest text of W101 on A3 (before: the picture 2.06 wide per 1 high on a page of
    1.49, fitted by its width)."""
    ov = overview(_flatsat("W101"))
    drawing = overview_drawing(ov, aspect=page_aspect("A3"))
    assert drawing.width / drawing.height == pytest.approx(page_aspect("A3"), rel=0.05)


@pytest.mark.parametrize("paper", ["A0", "A1", "A2", "A3", "A4"])
def test_every_paper_of_the_harness_pdf(tmp_path: Path, paper: str) -> None:
    import re

    done = write_overview_pdf([_flatsat("W101")], tmp_path / "o.pdf", paper, DAY, "abc1234")
    data = done.path.read_bytes()
    w_pt, h_pt = (v / 25.4 * 72 for v in OVERVIEW_PAPERS[paper])
    box = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data)
    assert box is not None
    assert float(box[1]) == pytest.approx(w_pt, abs=1) and float(box[2]) == pytest.approx(
        h_pt, abs=1
    )
    assert done.paper == paper
    with pytest.raises(ValueError):
        overview_pages([_flatsat("W101")], "B5", DAY, "abc1234")


def test_a_larger_paper_prints_larger_text() -> None:
    sizes = [overview_pages([_flatsat("W201")], p, DAY, "x")[1] for p in ("A4", "A3", "A1")]
    assert sizes[0] < sizes[1] <= sizes[2]


def _copy(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    return folder / "W101.yml"


def test_the_paper_option_goes_with_the_overview(tmp_path: Path) -> None:
    import re

    yml = _copy(tmp_path)
    out = tmp_path / "out"
    code = main(["export", str(yml), "--config", str(yml.parent / "config"), "-o", str(out),
                 "--overview-pdf", "--paper", "A1"])  # fmt: skip
    assert code in (0, 1)
    data = (out / "W101.overview.pdf").read_bytes()
    box = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data)
    assert box is not None and float(box[1]) == pytest.approx(841 / 25.4 * 72, abs=1)
    assert not (out / "W101.pdf").exists()  # the PDF for print only with --pdf
    assert main(["export", str(yml), "--paper", "A1"]) == 2  # neither PDF asked


def test_the_project_export_takes_the_paper_too(tmp_path: Path) -> None:
    import re

    yml = _copy(tmp_path)
    for other in yml.parent.glob("W*.yml"):
        if other.name != "W101.yml":
            other.unlink()
            other.with_suffix(".meta.yaml").unlink(missing_ok=True)
    out = tmp_path / "out"
    main(["export", "--project", str(yml.parent), "-o", str(out), "--overview-pdf",
          "--paper", "A4"])  # fmt: skip
    data = (out / "W101.overview.pdf").read_bytes()
    box = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data)
    assert box is not None and float(box[1]) == pytest.approx(297 / 25.4 * 72, abs=1)


# ---- VIS4-24 ---------------------------------------------------------------------------------
def test_the_sheet_says_what_it_shows_and_no_instruction() -> None:
    ov = overview(_flatsat("W201"))  # SAS_OUT has no insert in its subtype
    node = ov.node("SAS_OUT")
    assert node is not None and face_title(node)[0] == INSERT_UNKNOWN == "Insert not known"
    words = " ".join(s.text for s in overview_drawing(ov).shapes if isinstance(s, Text))
    assert "Insert not known" in words and "subtype" not in words


# ---- A11Y-04 ---------------------------------------------------------------------------------
def test_every_wired_pin_of_the_pdf_carries_its_class_letter() -> None:
    ov = overview(_flatsat("W201"))
    lay = layout(ov, faces=True, aspect=page_aspect("A3"))
    drawing = overview_drawing(ov, lay)
    texts = [s for s in drawing.shapes if isinstance(s, Text)]
    marks = [t for t in texts if t.text in CLASS_MARKS.values() and t.bold]
    wired = {
        (cid, pin)
        for cid, pins in ov.pin_classes.items()
        for pin, k in pins.items()
        if (cid, pin) in ov.wired or k != UNKNOWN
    }
    faced = {p.node.id for p in lay.places if p.face is not None}
    want = [ov.pin_classes[c][p] for c, p in wired if c in faced]
    assert sorted(t.text for t in marks) == sorted(CLASS_MARKS[k] for k in want)
    assert {"P", "R"} <= {t.text for t in marks}  # power and return pins of W201
    assert MARK_TEXT in {t.text for t in texts}  # the legend line
    assert "P power" in MARK_TEXT and "R return" in MARK_TEXT and "SH shield" in MARK_TEXT


def test_unknown_has_its_own_colour_apart_from_shield() -> None:
    """CIEDE2000 between unknown and shield: 20 or more for normal sight and 15 or more in the
    simulated colour blindness, on paper and in both themes (before: 5.5 on paper, the same
    grey in the light theme)."""
    sys.path.insert(0, str(ROOT / "tests"))
    from test_theme_tokens import _de2000, _views

    from hds.gui.theme.tokens import DARK, LIGHT

    pairs = [(CLASS_COLOURS[UNKNOWN], CLASS_COLOURS["shield"])]
    pairs += [(t["class.unknown"], t["class.shield"]) for t in (LIGHT, DARK)]
    for unknown, shield in pairs:
        d = [_de2000(a, b) for a, b in zip(_views(unknown), _views(shield), strict=True)]
        assert d[0] >= 20 and min(d) >= 15, (unknown, shield, d)
    for klass in ("power", "return", "signal", "shield"):
        assert CLASS_COLOURS[UNKNOWN] != CLASS_COLOURS[klass]
