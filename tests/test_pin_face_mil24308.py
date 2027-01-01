# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pin face view (`hds.pin_face`) against the insert arrangements of MIL-DTL-24308K with
Amendment 1 (5 December 2022), Appendix A, figures A-1 to A-5 (validation finding VAL3-04).

The positions below are transcribed by hand from the figures of the standard, not taken from
HDS: the figures show the *pin insert front* ("Markings are shown for the pin insert front.
Socket inserts are opposite.", A.4.1.1 e). For the figures whose dimensions are all legible
(arrangement 1 shell 1, arrangement 2 shells 1 to 3) the centres are given in inches from the
centre line of the insert, x to the right and the rows from the top. For the others they are
given in pitches, read from the figure (the first pin of each row, in half pitches from the
first pin of row 1).

The rows are written as a user writes them from the same figure: row 1 at the top, the pins of
each row from left to right. HDS must draw the pin face as the figure (no turn, no mirror), the
socket face and the wire side of a pin insert as its mirror image, and the wire side of a socket
insert as the figure again.
"""

from __future__ import annotations

import pytest

from hds.pin_face import face_places
from hds.pin_rows import face_gap, parse_rows


def _inches(rows: list[list[float]], y_rows: list[float]) -> dict[str, tuple[float, float]]:
    """Pins numbered from 1 along the rows, each row listed left to right by its x in inches."""
    out: dict[str, tuple[float, float]] = {}
    n = 1
    for xs, y in zip(rows, y_rows, strict=True):
        for x in xs:
            out[str(n)] = (x, y)
            n += 1
    return out


def _run(first: float, count: int, pitch: float) -> list[float]:
    return [round(first + i * pitch, 4) for i in range(count)]


# Figure A-1, arrangement 1 (9 size 20 contacts): row 1 at +.216 to -.216, pitch .108,
# row 2 at +/-.054 and +/-.162; rows .112 apart.
DE9 = _inches([_run(-0.216, 5, 0.108), _run(-0.162, 4, 0.108)], [0.056, -0.056])

# Figure A-1, arrangement 2 (15 size 22D contacts): pitch .090; pin 1 at -.170, pin 6 at -.215,
# pin 11 at -.170 again; rows .078 apart.
DE15 = _inches(
    [_run(-0.170, 5, 0.090), _run(-0.215, 5, 0.090), _run(-0.170, 5, 0.090)],
    [0.078, 0.0, -0.078],
)

# Figure A-2, arrangement 2 (26 size 22D contacts): pin 1 at -.340, pin 10 at -.385, pin 19 at
# -.340 (under pin 1); row 3 ends at +.290 (pin 26 under pin 8).
DA26 = _inches(
    [_run(-0.340, 9, 0.090), _run(-0.385, 9, 0.090), _run(-0.340, 8, 0.090)],
    [0.078, 0.0, -0.078],
)

# Figure A-3, arrangement 2 (44 size 22D contacts): pin 1 at -.610, pin 16 at -.655, pin 31 at
# -.610 (under pin 1); pin 15 at +.650, pin 30 at +.605, pin 44 at +.560.
DB44 = _inches(
    [_run(-0.610, 15, 0.090), _run(-0.655, 15, 0.090), _run(-0.610, 14, 0.090)],
    [0.078, 0.0, -0.078],
)

INCH_CASES = {
    "DE-9 (arrangement 1, shell 1)": ("1:5 / 6:9", DE9, 0.108),
    "DE-15 (arrangement 2, shell 1)": ("1:5 / 6:10 / 11:15", DE15, 0.090),
    "DA-26 (arrangement 2, shell 2)": ("1:9 / 10:18 / 19:26", DA26, 0.090),
    "DB-44 (arrangement 2, shell 3)": ("1:15 / 16:30 / 31:44", DB44, 0.090),
}

# In pitches: (pins of the row, first pin in half pitches from pin 1), rows from the top.
# Figure A-2 arr. 1 (15), A-3 arr. 1 (25), A-4 arr. 1 (37) and arr. 2 (62: pin 22 half a pitch
# left of pin 1, pin 43 under pin 1), A-5 arr. 1 (50) and arr. 2 (78: pin 21 half a pitch right
# of pin 1, pin 40 under pin 1, pin 60 half a pitch right of pin 40).
PITCH_CASES = {
    "DA-15 (arrangement 1, shell 2)": [(8, 0), (7, 1)],
    "DB-25 (arrangement 1, shell 3)": [(13, 0), (12, 1)],
    "DC-37 (arrangement 1, shell 4)": [(19, 0), (18, 1)],
    "DC-62 (arrangement 2, shell 4)": [(21, 0), (21, -1), (20, 0)],
    "DD-50 (arrangement 1, shell 5)": [(17, 0), (16, 1), (17, 0)],
    "DD-78 (arrangement 2, shell 5)": [(20, 0), (19, 1), (20, 0), (19, 1)],
}


def _pitch_case(rows: list[tuple[int, int]]) -> tuple[str, dict[str, tuple[float, float]]]:
    text, ref, n = [], {}, 1
    for r, (count, half) in enumerate(rows):
        text.append(f"{n}:{n + count - 1}")
        for i in range(count):
            ref[str(n + i)] = (half / 2 + i, -float(r))  # y up, as the figures
        n += count
    return " / ".join(text), ref


CASES: dict[str, tuple[str, dict[str, tuple[float, float]]]] = {}
for _name, (_text, _ref, _pitch) in INCH_CASES.items():
    # in pitches, y up; the rows of arrangement 2 are .078 apart, drawn one pitch apart by HDS
    _ys = sorted({y for _, y in _ref.values()}, reverse=True)
    CASES[_name] = (_text, {k: (x / _pitch, -float(_ys.index(y))) for k, (x, y) in _ref.items()})
for _name, _rows in PITCH_CASES.items():
    CASES[_name] = _pitch_case(_rows)


def _normal(places: dict[str, tuple[float, float]]) -> dict[str, tuple[float, float]]:
    """Moved so that the leftmost centre is at x = 0 and the top row at y = 0 (y down)."""
    left = min(x for x, _ in places.values())
    return {k: (round(x - left, 6), round(y, 6)) for k, (x, y) in places.items()}


Places = dict[str, tuple[float, float]]


def _reference(ref: Places, mirrored: bool) -> Places:
    """The figure with y pointing down (the rows from the top), mirrored left to right if asked."""
    return _normal({k: ((-x if mirrored else x), -y) for k, (x, y) in ref.items()})


SIDES = [
    ("pin_face", "pin", False),  # the figure: the pin insert front
    ("socket_face", "socket", True),  # "socket inserts are opposite"
    ("wire_side", "pin", True),  # the rear of a pin insert: the pin face mirrored
    ("wire_side", "socket", False),  # the rear of a socket insert: the socket face mirrored
]


@pytest.mark.parametrize("name", list(CASES))
@pytest.mark.parametrize(("side", "insert", "mirrored"), SIDES)
def test_the_face_matches_the_insert_arrangement_of_mil_dtl_24308(
    name: str, side: str, insert: str, mirrored: bool
) -> None:
    text, ref = CASES[name]
    face = face_places(parse_rows(text), side, insert)  # type: ignore[arg-type]
    hds = _normal({p.pin: (p.x, p.y) for p in face.places})
    want = _reference(ref, mirrored)
    wrong = {k: (hds.get(k), v) for k, v in want.items() if hds.get(k) != v}
    assert not wrong, f"{name}, {side} of a {insert} insert: pin (HDS, standard) {wrong}"


def _standard_neighbours(ref: dict[str, tuple[float, float]]) -> set[frozenset[str]]:
    """The pairs of pins in rows next to each other that are nearest neighbours on the face of the
    standard: half a pitch apart across (no contact between them)."""
    rows = sorted({y for _, y in ref.values()}, reverse=True)
    out: set[frozenset[str]] = set()
    for a, (xa, ya) in ref.items():
        for b, (xb, yb) in ref.items():
            if a < b and abs(rows.index(ya) - rows.index(yb)) == 1 and abs(xa - xb) <= 0.5 + 1e-6:
                out.add(frozenset((a, b)))
    return out


@pytest.mark.parametrize("name", list(CASES))
def test_the_power_return_rule_misses_no_neighbour_of_the_standard_face(name: str) -> None:
    """`power-return-adjacent` judges pins in rows next to each other with `face_gap`, which takes
    the rows as centred on each other. Every pair of neighbours across two rows of the standard
    must be judged as neighbours ('across'), so that the rule never misses one."""
    text, ref = CASES[name]
    layout = parse_rows(text)
    for pair in _standard_neighbours(ref):
        a, b = sorted(pair, key=int)
        gap = face_gap(layout, a, b, 1, lambda _pin: False)
        assert gap is not None and gap.way == "across", (name, a, b, gap)


@pytest.mark.parametrize(
    ("text", "firsts"),
    [
        # the 10-pin JTAG header of the flatsat example: two rows of 5, as drawn in 6.45
        ("1 3 5 7 9 / 2 4 6 8 10", {"1": 0.0, "2": 0.5}),
        ("1:4 / 5:8 / 9:12", {"1": 0.0, "5": 0.5, "9": 0.0}),  # no standard names it
        ("1:10 / 11:20 / 21:29", {"1": 0.0, "11": 0.5, "21": 1.0}),
    ],
)
def test_other_rows_of_the_same_length_keep_their_face(text: str, firsts: dict[str, float]) -> None:
    """Only the row counts of the high-density D-sub of the standard move to the left: rows of
    the same length of another family (a two-row header, a layout that no reference names) keep
    the face HDS drew before, since nothing tells their stagger (VAL3-04)."""
    face = face_places(parse_rows(text))
    got = {p: face.place_of(p).x for p in firsts}  # type: ignore[union-attr]
    assert got == firsts


@pytest.mark.parametrize("name", [k for k in CASES if "arrangement 2" in k])
def test_the_connection_overview_draws_the_face_of_the_standard(name: str) -> None:
    """The faces of the connection overview (the Harness tab view and the overview PDF) come
    from the same layout: a socket plug shows its socket face (the figure mirrored), a pin plug
    its pin face (the figure)."""
    from pathlib import Path

    from hds.adapter import view_of
    from hds.meta import ConnectorMeta
    from hds.overview import layout, overview
    from hds.yaml_writer import HarnessDoc

    text, ref = CASES[name]
    count = str(len(ref))
    d = HarnessDoc()
    for cid, sub in (("EX_J1", "female"), ("EX_P1", "male")):
        d.add_connector(cid, count, type="EX-HD", subtype=sub)
        d.meta.connectors[cid] = ConnectorMeta(rows=parse_rows(text))
    d.add_wire(("EX_J1", "1"), ("EX_P1", "1"))
    view = view_of(d.data, d.meta, None, Path("EX_HD.yml"))
    places = {p.node.id: p for p in layout(overview(view), faces=True).places}
    for cid, mirrored in (("EX_J1", True), ("EX_P1", False)):
        face = places[cid].face
        assert face is not None
        hds = _normal({p.pin: (p.x, p.y) for p in face.places})
        assert hds == _reference(ref, mirrored), f"{name} {cid}"
