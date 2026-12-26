# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R158, the leftovers of the audits (core part, R-HFF-90 to R-HFF-92):

- VIS7 follow-up (decision D5, output): on A4 the pin numbers of the overview PDF printed about
  1.8 mm (W101, W104). Now the faces are drawn larger until their numbers print at least 2 mm,
  as far as the smallest text of the page grows with them (a wide harness on A4 cannot print
  every text at 2 mm; A3 prints them all larger).
- Pin keys `01` and `1` (decision D5, format strictness): YAML reads both as 1, and the record
  of the first was lost without a word. Now the sidecar is refused with both keys named; and a
  key like `010`, which YAML reads as the octal number 8 (another pin), is refused too.

Each test fails before the fix. All values are EXAMPLE data (the flatsat example, or invented
values)."""

from __future__ import annotations

import re
import shutil
from datetime import date
from pathlib import Path

import pytest

import hds.overview_pdf as overview_pdf
from hds import cli
from hds.adapter import load_harness
from hds.block_outputs import PDF_DPI, Rect, Text, cap_height
from hds.meta import MetaError, meta_from_text
from hds.overview import layout, overview
from hds.overview_pdf import PIN_MIN_MM, overview_pages, page_drawing

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
ALL = sorted(p.stem for p in FLATSAT.glob("W*.yml"))


def _view(name: str):  # type: ignore[no-untyped-def]
    return load_harness(FLATSAT / f"{name}.yml", None, FLATSAT / "config")


def _mm(size: float, scale: float) -> float:
    return cap_height(size) * scale / PDF_DPI * 25.4


def _pin_numbers(name: str, paper: str) -> tuple[list[Text], float]:
    """The pin numbers drawn on the page of `name` (plain, centred, no key: the item numbers
    are bold) and the scale it prints at."""
    ov = overview(_view(name))
    pins = {p for n in ov.nodes for p in n.pins}
    d, scale = page_drawing(ov, paper, "Connection overview")
    texts = [
        s
        for s in d.shapes
        if isinstance(s, Text)
        and not s.bold
        and s.anchor == "middle"
        and s.key is None
        and s.text in pins
    ]
    return texts, scale


# ---- VIS7 follow-up: pin numbers at least 2 mm ------------------------------------------------
@pytest.mark.parametrize(
    ("name", "paper"),
    [("W101", "A4"), ("W104", "A4"), *((n, "A3") for n in ALL)],
)
def test_the_pin_numbers_print_at_least_2_mm(name: str, paper: str) -> None:
    """On A4 W101 and W104 printed their pin numbers about 1.8 mm high, W206 1.6 mm. Since the
    pictures draw with Inter (R217, PATHS-03), whose names are a little wider than those of
    Pillow's font, W206 on A4 is a page that cannot print every text at 2 mm, as W204 and W205:
    its pin numbers print 1.9 mm, as high as its smallest fixed text (the test below)."""
    texts, scale = _pin_numbers(name, paper)
    assert texts
    assert min(_mm(t.size, scale) for t in texts) >= PIN_MIN_MM - 0.01


@pytest.mark.parametrize("name", ALL)
def test_larger_faces_never_make_the_smallest_text_of_a_page_smaller(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where a page cannot print every text at 2 mm (W204, W205 on A4), the faces grow only as
    far as the smallest text of the page grows with them."""
    view = _view(name)
    _data, now, _title = overview_pages([view], "A4", date(2026, 12, 25), False)
    monkeypatch.setattr(overview_pdf, "PIN_MIN_MM", 0.0)  # the faces at their screen size
    _data, before, _title = overview_pages([view], "A4", date(2026, 12, 25), False)
    assert now >= before - 0.005


def test_the_pins_of_a_larger_face_keep_their_strokes_and_stay_round() -> None:
    """The face grows as one picture: the pins stay circles round their numbers, and their
    rings keep the line width of the page."""
    d, _scale = page_drawing(overview(_view("W101")), "A4", "Connection overview")
    pin_rings = [
        s
        for s in d.shapes
        if isinstance(s, Rect)
        and s.key is None
        and s.width == s.height
        and abs(s.radius - s.width / 2) < 1e-6
    ]
    texts, _ = _pin_numbers("W101", "A4")
    assert len(pin_rings) >= len(texts)
    assert {r.stroke_width for r in pin_rings} == {1.2}  # the item circles are 1.2 too
    for t in texts:
        assert any(
            abs(r.x + r.width / 2 - t.x) < 1e-6 and abs(r.y + r.height / 2 - t.y) < 1e-6
            for r in pin_rings
        ), t


def test_the_screen_layout_keeps_its_faces() -> None:
    """Only the PDF page grows its faces; the Workbench view keeps them as they are."""
    assert layout(overview(_view("W101")), faces=True).face_scale == 1.0


# ---- pin keys 01 and 1 (D5) -------------------------------------------------------------------
def test_pin_keys_01_and_1_are_refused_with_both_named() -> None:
    text = "pins:\n  J1:\n    01:\n      level: 28V\n    1:\n      role: power\n"
    with pytest.raises(MetaError) as exc:
        meta_from_text(Path("h.meta.yaml"), text)
    assert str(exc.value) == (
        "h.meta.yaml, line 5, column 5: pins.J1.1: the pin 1 is written twice in pins.J1 (as 01 "
        "on line 3 and as 1; YAML reads both as 1). Keep one of the two keys and put all fields "
        "of the pin under it."
    )


@pytest.mark.parametrize(
    "keys", [("1", "1.0"), ("02", "2"), ("+3", "3"), ("true", "1"), ("~", "null")]
)
def test_two_spellings_of_one_value_are_one_key(keys: tuple[str, str]) -> None:
    a, b = keys
    text = f"pins:\n  J1:\n    {a}: {{level: 28V}}\n    {b}: {{role: power}}\n"
    with pytest.raises(MetaError, match=rf"is written twice in pins\.J1 \(as {re.escape(a)} "):
        meta_from_text(Path("h.meta.yaml"), text)


def test_a_key_that_yaml_reads_as_an_octal_number_is_refused() -> None:
    """`010` is 8 to YAML: the record of pin 10 went to pin 8 without a word."""
    text = "pins:\n  J1:\n    010:\n      level: 28V\n"
    with pytest.raises(MetaError) as exc:
        meta_from_text(Path("h.meta.yaml"), text)
    assert str(exc.value) == (
        "h.meta.yaml, line 3, column 5: pins.J1.010: YAML reads the pin key 010 as 8 (a number "
        "with a leading 0 is an octal number). Write 10, or quote it as '010'."
    )


@pytest.mark.parametrize("key", ["01", "07", "0", "10", "'010'", '"01"'])
def test_keys_that_mean_what_they_say_still_read(key: str) -> None:
    """`01` to `07` are the numbers 1 to 7, as meant; a quoted key is text."""
    meta = meta_from_text(Path("h.meta.yaml"), f"pins:\n  J1:\n    {key}:\n      level: 28V\n")
    assert len(meta.pins["J1"]) == 1


def test_the_drc_names_the_two_keys(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    yml = tmp_path / "h.yml"
    shutil.copy(ROOT / "tests" / "fixtures" / "bench.yml", yml)
    (tmp_path / "h.meta.yaml").write_text(
        "pins:\n  J1:\n    01:\n      level: 28V\n    1:\n      role: power\n", encoding="utf-8"
    )
    assert cli.main(["drc", str(yml), "--config", "none"]) != 0
    assert "pins.J1.1: the pin 1 is written twice in pins.J1 (as 01 on line 3" in (
        capsys.readouterr().err
    )


@pytest.mark.parametrize(
    "text",
    [
        "connectors:\n  01: {depth_mm: 2}\n  1: {depth_mm: 3}\n",  # not pin keys: as before
        "harness:\n  fields:\n    010: x\n",
    ],
)
def test_only_pin_keys_are_judged(text: str) -> None:
    """Decision D5 covers the pin keys of a sidecar; no other key stops a file opening."""
    try:
        meta_from_text(Path("h.meta.yaml"), text)
    except MetaError as exc:
        assert "octal" not in str(exc) and "YAML reads both" not in str(exc)
