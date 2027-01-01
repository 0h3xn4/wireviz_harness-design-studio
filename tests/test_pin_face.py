# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The geometry of the pin face view (roadmap R101, `hds.pin_face`): staggered rows, rings, the
mirror of each side and the colour groups. GUI-free, so that the PDF of R102 draws the same."""

from __future__ import annotations

import math

import pytest

from hds.pin_face import (
    ROLE_CLASSES,
    SIDES,
    Group,
    default_side,
    face_places,
    face_view,
    group_of,
    group_slots,
    insert_of,
    is_mirrored,
    mirror,
    pin_groups,
)
from hds.pin_rows import parse_rows


def xy(face: object, pin: str) -> tuple[float, float]:
    place = face.place_of(pin)  # type: ignore[attr-defined]
    assert place is not None, pin
    return place.x, place.y


def test_two_d_type_rows_are_staggered_by_half_a_pitch_and_centred() -> None:
    face = face_places(parse_rows("1:5 / 6:9"))
    assert [xy(face, str(n)) for n in range(1, 6)] == [(float(i), 0.0) for i in range(5)]
    assert [xy(face, str(n)) for n in range(6, 10)] == [(i + 0.5, 1.0) for i in range(4)]
    assert (face.width, face.height) == (4.0, 1.0)
    assert [p.row for p in face.places] == [1] * 5 + [2] * 4


def test_rows_of_the_same_length_are_offset_by_half_a_pitch_each() -> None:
    # a high-density D-sub (MIL-DTL-24308 arrangement 2): row 2 half a pitch LEFT of row 1
    face = face_places(parse_rows("1:5 / 6:10 / 11:15"))
    assert [xy(face, p)[0] for p in ("1", "6", "11")] == [0.5, 0.0, 0.5]
    assert face.width == 4.5


def test_a_shorter_row_three_rows_down_keeps_the_stagger() -> None:
    # DB-44 HD: row 3 starts under pin 1, not under pin 2 (VAL3-04)
    face = face_places(parse_rows("1:15 / 16:30 / 31:44"))
    firsts = [xy(face, p)[0] for p in ("1", "16", "31")]
    assert [b - a for a, b in zip(firsts, firsts[1:], strict=False)] == [-0.5, 0.5]


def test_a_single_row_is_a_line() -> None:
    face = face_places(parse_rows("1:3"))
    assert [xy(face, p) for p in "123"] == [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)]
    assert face.height == 0.0


def test_rings_are_clockwise_from_the_top_one_pitch_apart() -> None:
    face = face_places(parse_rows("1:6 / 7 (rings)"))
    assert face.rings
    cx, cy = xy(face, "7")  # a ring of one pin is the centre
    x1, y1 = xy(face, "1")
    assert x1 == pytest.approx(cx) and y1 < cy  # pin 1 at the top
    x2, _ = xy(face, "2")
    assert x2 > cx  # then clockwise: to the right on the pin face
    radius = math.dist((cx, cy), (x1, y1))
    assert radius >= 1.0
    assert math.dist(xy(face, "1"), xy(face, "2")) == pytest.approx(1.0, abs=1e-6)
    assert all(0 <= p.x <= face.width and 0 <= p.y <= face.height for p in face.places)


def test_two_rings_stay_a_pitch_apart() -> None:
    face = face_places(parse_rows("1:12 / 13:16 (rings)"))
    centre = (face.width / 2, face.height / 2)
    outer = math.dist(centre, xy(face, "1"))
    inner = math.dist(centre, xy(face, "13"))
    assert outer - inner >= 1.0 - 1e-9 and inner > 0


@pytest.mark.parametrize(
    ("side", "insert", "mirrored"),
    [
        ("pin_face", "pin", False),
        ("pin_face", "socket", False),
        ("socket_face", "pin", True),
        ("socket_face", "socket", True),
        ("wire_side", "pin", True),  # the rear of a pin insert: the pin face mirrored
        ("wire_side", "socket", False),  # the rear of a socket insert: the pin face again
    ],
)
def test_the_one_rule_of_the_mirror(side: str, insert: str, mirrored: bool) -> None:
    assert is_mirrored(side, insert) is mirrored  # type: ignore[arg-type]
    face = face_places(parse_rows("1:5 / 6:9"), side, insert)  # type: ignore[arg-type]
    assert face.mirrored is mirrored and face.side == side
    first, last = xy(face, "1")[0], xy(face, "5")[0]
    assert (first > last) is mirrored  # pin 1 at the right when mirrored


def test_the_socket_face_is_the_pin_face_mirrored_left_to_right() -> None:
    layout = parse_rows("1:5 / 6:9")
    pin, socket = face_places(layout, "pin_face"), face_places(layout, "socket_face")
    for a in pin.places:
        b = socket.place_of(a.pin)
        assert b is not None
        assert (b.x, b.y) == (pin.width - a.x, a.y)
    assert mirror(mirror(pin.places, pin.width), pin.width) == pin.places


def test_a_mirrored_ring_runs_counter_clockwise() -> None:
    face = face_places(parse_rows("1:6 / 7 (rings)"), "socket_face")
    assert xy(face, "2")[0] < xy(face, "7")[0]


def test_a_wrong_side_or_insert_is_refused() -> None:
    with pytest.raises(ValueError, match="side"):
        face_places(parse_rows("1:3"), "front")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="insert"):
        face_places(parse_rows("1:3"), "pin_face", "plug")  # type: ignore[arg-type]
    assert SIDES == ("pin_face", "socket_face", "wire_side")


def test_the_insert_and_the_first_side_come_from_the_wireviz_subtype() -> None:
    assert insert_of("female") == "socket" and insert_of(" Female ") == "socket"
    assert insert_of("male") == "pin"
    assert default_side("female") == "socket_face"
    assert default_side("male") == "pin_face"


@pytest.mark.parametrize("word", ["female", "Socket", "RECEPTACLE", "f", " F "])
def test_a_socket_insert_is_read_from_the_words_of_the_team(word: str) -> None:
    # TPL-09: the team writes `socket` or `receptacle` (a micro-D RCPT); before only `female`
    assert insert_of(word) == "socket" and default_side(word) == "socket_face"


@pytest.mark.parametrize("word", ["male", "PIN", "Plug", "m"])
def test_a_pin_insert_is_read_from_the_words_of_the_team(word: str) -> None:
    assert insert_of(word) == "pin" and default_side(word) == "pin_face"


@pytest.mark.parametrize("word", [None, "", "hermaphroditic", "EX-SERIES"])
def test_an_unknown_insert_names_no_side(word: object) -> None:
    # TPL-09: a subtype that names no insert gave "pin side" before; a face drawn for the wrong
    # insert is mirrored, so it is now said to be unknown and drawn as the rows are written
    assert insert_of(word) is None and default_side(word) is None
    assert face_view(word) == ("pin_face", "pin")


def test_the_group_is_the_role_else_the_signal_name() -> None:
    assert group_of("power", "V28_A") == Group("role", "power")
    assert group_of(None, "CAN_H") == Group("signal", "CAN_H")
    assert group_of(" ", "  ") is None and group_of(None, None) is None


def test_signal_names_get_palette_places_in_face_order_and_never_one_twice() -> None:
    # VIS4-03: the places repeated past the palette, and roles took places in pin order
    groups = [Group("role", "power"), None, Group("signal", "A"), Group("role", "return")]
    assert group_slots(groups, 6) == {Group("signal", "A"): 0}  # a role keeps its class colour
    many = [Group("signal", f"S{i}") for i in range(4)]
    assert list(group_slots(many, 3).values()) == [0, 1, 2, None]
    with pytest.raises(ValueError):
        group_slots(many, 0)


def test_the_role_classes_are_those_of_the_overview() -> None:
    from hds.overview import CLASSES, UNKNOWN, role_class

    assert ROLE_CLASSES == tuple(k for k in CLASSES if k != UNKNOWN)
    assert group_of(role_class("ground"), "GND") == Group("role", "return")
    assert group_of(UNKNOWN, "CAN_H") == Group("signal", "CAN_H")


def test_pin_groups_follow_the_layout() -> None:
    layout = parse_rows("1:3")
    got = pin_groups(layout, {"1": "power"}, {"1": "V28", "2": "GND", "3": ""})
    assert got == {"1": Group("role", "power"), "2": Group("signal", "GND"), "3": None}
