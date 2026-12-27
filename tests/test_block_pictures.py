# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Pictures of block types (roadmap R36, 5.3 REQ-GUI-20): a block type of `config/types.json`
may carry `icon`, a picture of the tool or an SVG picture of the team in `config/icons/`; its
blocks then show the picture in front of their name in every drawing. A diagram whose types have
no picture draws as before, a team picture is read as a local line drawing only (rule 6), and a
picture that cannot be used never stops the work: the check says why."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from hds import block_edit, block_icons, schema, standards, vocabulary
from hds.block_icons import (
    SHIPPED_PICTURES,
    PictureError,
    load_picture,
    path_strokes,
    read_svg,
)
from hds.block_outputs import (
    ICON_LEFT,
    NAME_SIZE,
    Icon,
    Text,
    block_size,
    drawing,
    png,
    svg,
    text_width,
)
from hds.blocks import FILE_NAME, Block, load_blocks
from hds.cli import main
from hds.types_edit import TypesEditError, apply, plan_change
from hds.vocabulary import TypesError, dump_types, from_dict, load_types

EXAMPLES = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{}</svg>'
BOX = SVG.format('<rect x="2" y="2" width="20" height="20"/>')

DIAGRAM = """\
format: 1
title: Pictures (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  RW1: {type: wheel, models: [FM]}
  PCDU: {type: pcdu, models: [FM]}
  SCOE: {type: egse}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, name: 28 V, type: power}
- {id: IF-2, from: OBC, to: RW1, name: wheel data, type: data}
- {id: IF-3, from: SCOE, to: OBC, name: umbilical, type: data}
"""
TYPES = {
    "block_types": {
        "wheel": {"name": "reaction wheel", "models": True, "icon": "reaction_wheel"},
        "pcdu": {"name": "power unit", "models": True, "icon": "pcdu.svg"},
        "egse": {"icon": "test_rack"},
    }
}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    (out / "config" / "icons").mkdir(parents=True)
    (out / FILE_NAME).write_text(DIAGRAM, encoding="utf-8")
    (out / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    (out / "config" / "icons" / "pcdu.svg").write_text(
        SVG.format('<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>'), encoding="utf-8"
    )
    return out


def _icons(d: object) -> dict[str | None, list[Icon]]:
    out: dict[str | None, list[Icon]] = {}
    for s in d.shapes:  # type: ignore[attr-defined]
        if isinstance(s, Icon):
            out.setdefault(s.key, []).append(s)
    return out


# ---- the pictures of the tool --------------------------------------------------------------------
def test_the_tool_ships_line_pictures_that_fit_their_box() -> None:
    assert len(SHIPPED_PICTURES) == 23
    for key in ("computer", "battery", "reaction_wheel", "star_tracker", "test_rack", "chamber"):
        assert key in SHIPPED_PICTURES
    for pic in SHIPPED_PICTURES.values():
        assert pic.strokes and all(len(s) >= 2 for s in pic.strokes)
        assert all(0.0 <= v <= 1.0 for s in pic.strokes for p in s for v in p), pic.name
    assert SHIPPED_PICTURES["star_tracker"].filled and not SHIPPED_PICTURES["battery"].filled
    assert block_icons._build() == SHIPPED_PICTURES  # the same numbers every time
    assert block_icons.picture_text("reaction_wheel") == "reaction wheel"
    assert block_icons.picture_text("pcdu.svg") == "pcdu.svg"


# ---- config/types.json ---------------------------------------------------------------------------
def test_a_block_type_takes_a_picture_and_writes_it_back() -> None:
    t = from_dict(TYPES)
    assert t.block_type("wheel").icon == "reaction_wheel"
    assert t.block_type("pcdu").icon == "pcdu.svg"
    assert t.block_type("egse").icon == "test_rack" and t.block_type("egse").shipped
    assert t.block_type("flight").icon == ""  # the shipped types have none
    again = json.loads(dump_types(t))
    assert again["block_types"]["egse"] == {"icon": "test_rack"}
    assert from_dict(again) == t


@pytest.mark.parametrize(
    ("icon", "says"),
    [
        ("batery", "is no picture of the tool"),
        ("../pcdu.svg", "no folder"),
        ("icons/pcdu.svg", "no folder"),
        (".hidden.svg", "not starting with a dot"),
        (3, "as a text"),
    ],
)
def test_a_picture_that_cannot_be_named_is_refused(icon: object, says: str) -> None:
    with pytest.raises(TypesError, match="block_types.lab.icon") as exc:
        from_dict({"block_types": {"lab": {"icon": icon}}})
    assert says in str(exc.value)


def test_the_schema_knows_the_picture() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    v = jsonschema.Draft202012Validator(vocabulary.types_json_schema())
    assert list(v.iter_errors(TYPES)) == []
    assert list(v.iter_errors({"block_types": {"lab": {"icon": "batery"}}}))
    assert schema.config_file(schema.TYPES) in schema.schemas()


# ---- the drawing -------------------------------------------------------------------------------
def test_a_diagram_whose_types_have_no_picture_draws_as_before() -> None:
    d = load_blocks(EXAMPLES / FILE_NAME)
    assert not _icons(drawing(d))
    assert "<path" not in svg(d)


def test_a_block_shows_the_picture_of_its_type_in_front_of_its_name(project: Path) -> None:
    """Fails on 6.23: blocks had the colours of their type only."""
    d = load_blocks(project / FILE_NAME)
    draw = drawing(d)
    icons = _icons(draw)
    assert set(icons) == {"block:RW1", "block:PCDU", "block:SCOE", None}  # None: the legend
    assert "block:OBC" not in icons  # flight has no picture
    look = d.types.block_type("wheel")
    for key in ("block:RW1", "block:PCDU", "block:SCOE"):
        (icon,) = icons[key]
        name = next(s for s in draw.shapes if isinstance(s, Text) and s.key == key and s.bold)
        box = next(
            s for s in draw.shapes if getattr(s, "key", None) == key and hasattr(s, "radius")
        )
        assert icon.x == pytest.approx(box.x + ICON_LEFT)
        left = name.x - text_width(name.text, NAME_SIZE) / 2
        assert left >= icon.x + icon.size + 4  # the picture never covers the name
        assert name.x + text_width(name.text, NAME_SIZE) / 2 <= box.x + box.width
        assert all(box.x <= x <= box.x + box.width for s in icon.strokes for x, _ in s)
    assert icons["block:RW1"][0].colour == look.stroke  # in the outline colour of the block
    assert len(icons[None]) == 3  # the legend shows each picture after the colour of its type
    text = svg(d)
    assert f'stroke="{look.stroke}" stroke-width=' in text and 'stroke-linecap="round"' in text
    assert png(d) == png(d) and svg(d) == text  # the same bytes every time


def test_a_block_too_narrow_for_both_shows_only_its_name(project: Path) -> None:
    text = (
        (project / FILE_NAME)
        .read_text(encoding="utf-8")
        .replace(
            "  OBC: {type: flight, models: [FM]}\n  RW1: {type: wheel, models: [FM]}\n"
            "  PCDU: {type: pcdu, models: [FM]}\n  SCOE: {type: egse}\n",
            "  OBC: {type: flight, models: [FM], x: 0, y: 0, width: 150, height: 56}\n"
            "  RW1: {type: wheel, models: [FM], x: 300, y: 0, width: 150, height: 56}\n"
            "  PCDU: {type: pcdu, models: [FM], x: 0, y: 200, width: 150, height: 56}\n"
            "  Spacecraft check-out rack: {type: egse, x: 300, y: 200, width: 150, height: 56}\n",
        )
    )
    text = text.replace("from: SCOE", "from: Spacecraft check-out rack")
    (project / FILE_NAME).write_text(text, encoding="utf-8")
    icons = _icons(drawing(load_blocks(project / FILE_NAME)))
    assert "block:RW1" in icons and "block:Spacecraft check-out rack" not in icons


def test_a_new_block_has_room_for_the_picture(project: Path) -> None:
    types = load_types(project / "config")
    name = "Reaction wheel assembly 2"
    plain = block_size(Block(name, "flight", ("FM",)), types=types)[0]
    with_picture = block_size(Block(name, "wheel", ("FM",)), types=types)[0]
    assert with_picture > plain


def test_the_subsystem_view_draws_the_pictures_of_the_partners(project: Path) -> None:
    text = DIAGRAM.replace("format: 1\n", "format: 1\nsubsystems:\n  Avionics: {}\n").replace(
        "  OBC: {type: flight, models: [FM]}",
        "  OBC: {type: flight, models: [FM], subsystem: Avionics}",
    )
    (project / FILE_NAME).write_text(text, encoding="utf-8")
    icons = _icons(drawing(load_blocks(project / FILE_NAME), subsystem="Avionics"))
    assert {"block:RW1", "block:PCDU", "block:SCOE"} <= set(icons)


# ---- the pictures of the team ------------------------------------------------------------------
def test_a_team_svg_is_read_as_lines_fitted_into_its_box() -> None:
    pic = read_svg(
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 10">'
        b'<g transform="translate(10 0)"><rect x="0" y="0" width="10" height="10" rx="2"/></g>'
        b'<circle cx="5" cy="5" r="4"/><path d="M0 5a5 5 0 0 1 10 0"/>'
        b'<polyline points="0,0 5,5 10,0"/><line x1="0" y1="10" x2="20" y2="10"/></svg>'
    )
    assert len(pic.strokes) == 5
    xs = [x for s in pic.strokes for x, _ in s]
    ys = [y for s in pic.strokes for _, y in s]
    assert min(xs) == 0 and max(xs) == 1  # the wide side fills the box
    assert min(ys) == pytest.approx(0.25) and max(ys) == pytest.approx(0.75)  # centred
    assert min(x for x, _ in pic.strokes[0]) == pytest.approx(0.5)  # the transform is applied


def test_path_data_reads_every_command() -> None:
    d = "M1 1 L2 2 H3 V3 C4 4 5 5 6 6 S7 7 8 8 Q9 9 10 10 T11 11 A1 1 0 0 1 12 12 z m1 1 l1 0 z"
    strokes = path_strokes(d)
    assert len(strokes) == 2 and strokes[0][0] == (1.0, 1.0)
    assert strokes[0][-1] == (1.0, 1.0)  # z closes
    assert path_strokes("M0 0a1 1 0 011 1") == path_strokes("M0 0a1 1 0 0 1 1 1")
    with pytest.raises(PictureError):
        path_strokes("M0 0 L1")


@pytest.mark.parametrize(
    ("body", "says"),
    [
        ('<image href="https://example.invalid/a.png"/>', "outside itself"),
        (
            '<use xmlns:x="http://www.w3.org/1999/xlink" x:href="other.svg#a"/>'
            '<path d="M0 0L1 1"/>',
            "outside itself",
        ),
        ('<style>@import url(team.css);</style><path d="M0 0L1 1"/>', "@import"),
        ('<path fill="url(file:///etc/passwd)" d="M0 0L1 1"/>', "outside itself"),
        ('<defs><image href="file:///tmp/x.png"/></defs><path d="M0 0L1 1"/>', "outside"),
        ('<script>alert(1)</script><path d="M0 0L1 1"/>', "script"),
        ('<foreignObject><p>x</p></foreignObject><path d="M0 0L1 1"/>', "foreign"),
        ("<text>PCDU</text>", "nothing to draw"),
    ],
)
def test_a_team_svg_that_reaches_outside_or_draws_nothing_is_refused(body: str, says: str) -> None:
    with pytest.raises(PictureError, match=says):
        read_svg(SVG.format(body).encode())


def test_a_doctype_an_entity_a_large_file_or_no_svg_is_refused() -> None:
    entity = b'<!DOCTYPE svg [<!ENTITY e SYSTEM "file:///etc/passwd">]><svg>&e;</svg>'
    with pytest.raises(PictureError, match="DOCTYPE"):
        read_svg(entity)
    with pytest.raises(PictureError, match="larger"):
        read_svg(b"<svg>" + b" " * block_icons.MAX_BYTES + b"</svg>")
    with pytest.raises(PictureError, match="not an SVG picture"):
        read_svg(b"<html/>")
    with pytest.raises(PictureError, match="not valid XML"):
        read_svg(b"PNG")
    assert read_svg(b'<svg width="10" height="10"><path d="M0 0L10 10"/></svg>').strokes


def test_a_picture_that_cannot_be_used_warns_and_its_blocks_draw_without_it(
    project: Path,
) -> None:
    icon = project / "config" / "icons" / "pcdu.svg"
    icon.write_text(SVG.format('<image href="https://example.invalid/pcdu.png"/>'))
    d = load_blocks(project / FILE_NAME)
    (p,) = [p for p in d.check() if p.code == "picture-unusable"]
    assert p.severity == "warning" and p.target == "PCDU"
    assert "pcdu.svg" in p.message and "outside itself" in p.message
    assert "block:PCDU" not in _icons(drawing(d))
    icon.unlink()
    (p,) = [p for p in load_blocks(project / FILE_NAME).check() if p.code == "picture-unusable"]
    assert "there is no file config/icons/pcdu.svg" in p.message


def test_a_changed_team_picture_is_read_again(project: Path) -> None:
    icon = project / "config" / "icons" / "pcdu.svg"
    first = load_picture("pcdu.svg", project / "config")
    icon.write_text(BOX + "\n" * 3, encoding="utf-8")  # another size
    os.utime(icon, ns=(icon.stat().st_atime_ns, icon.stat().st_mtime_ns + 10**9))
    assert load_picture("pcdu.svg", project / "config") != first


# ---- changing the types ------------------------------------------------------------------------
def test_a_change_copies_a_new_team_picture_and_never_replaces_another(project: Path) -> None:
    config = project / "config"
    rack = replace(vocabulary.fallback_block("rack", known=True), icon="rack.svg")
    types = vocabulary.put(load_types(config), "block_types", rack)
    plan = plan_change(config, types, {"rack.svg": BOX.encode()})
    assert "config/icons/rack.svg: added" in plan.lines
    apply(plan)
    assert (config / "icons" / "rack.svg").read_bytes() == BOX.encode()
    assert load_types(config).block_type("rack").icon == "rack.svg"
    with pytest.raises(TypesEditError, match="another picture named rack.svg"):
        plan_change(config, types, {"rack.svg": SVG.format('<path d="M0 0L1 1"/>').encode()})
    with pytest.raises(TypesEditError, match="outside itself"):
        plan_change(
            config, types, {"x.svg": SVG.format('<image href="http://a.invalid/"/>').encode()}
        )


def test_the_command_lists_sets_copies_and_takes_away_pictures(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "list", str(project)]) == 0
    out = capsys.readouterr().out
    assert "  wheel: reaction wheel; has models; picture reaction_wheel" in out
    assert "Pictures of the tool" in out and "test_rack" in out
    assert main(["types", "list", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["pictures"] == list(SHIPPED_PICTURES)
    assert {"key": "wheel", "icon": "reaction_wheel"}.items() <= data["block_types"][4].items()
    assert main(["types", "picture", "flight", "computer", str(project)]) == 0
    assert load_types(project / "config").block_type("flight").icon == "computer"
    own = tmp_path / "pictures" / "obc.svg"
    own.parent.mkdir()
    own.write_text(BOX, encoding="utf-8")
    assert main(["types", "picture", "flight", str(own), str(project)]) == 0
    assert "config/icons/obc.svg: added" in capsys.readouterr().out
    assert (project / "config" / "icons" / "obc.svg").is_file()
    assert load_types(project / "config").block_type("flight").icon == "obc.svg"
    assert main(["types", "picture", "flight", "none", str(project)]) == 0
    assert load_types(project / "config").block_type("flight").icon == ""
    code = main(["types", "add", "block_types", "rack", str(project), "--icon", "test_rack"])
    assert code == 0 and load_types(project / "config").block_type("rack").icon == "test_rack"
    assert main(["types", "picture", "flight", "batery", str(project)]) == 2
    assert "is no picture of the tool" in capsys.readouterr().err
    assert main(["types", "picture", "nothing", "battery", str(project)]) == 2
    assert main(["types", "add", "models", "PFM", str(project), "--icon", "battery"]) == 2


def test_a_team_standard_takes_the_pictures_along(project: Path, tmp_path: Path) -> None:
    std = tmp_path / "standards"
    plan = standards.save_plan(project / "config", std, "Team")
    assert "Team/icons/pcdu.svg" in plan.lines
    standards.apply(plan)
    target = tmp_path / "new" / "config"
    standards.apply(standards.apply_plan(std, "Team", target))
    assert (target / "icons" / "pcdu.svg").read_bytes() == (
        project / "config" / "icons" / "pcdu.svg"
    ).read_bytes()
    assert load_types(target).block_type("pcdu").icon == "pcdu.svg"


# ---- the flatsat example -----------------------------------------------------------------------
def test_each_block_of_the_flatsat_shows_a_picture(tmp_path: Path) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    d = load_blocks(folder / FILE_NAME)
    assert not [p for p in d.check() if p.code == "picture-unusable"]
    icons = _icons(drawing(d))
    drawn = {f"block:{b.name}" for b in d.blocks if d.fold_of(b.name) is None}  # AOCS: R59
    assert drawn <= set(icons)
    assert set(icons) <= drawn | {None}
    unfolded = block_edit.unfold(d, [s.name for s in d.subsystems])
    assert {f"block:{b.name}" for b in d.blocks} <= set(_icons(drawing(unfolded)))
    assert d.types.block_type("breakout").icon == "breakout.svg"  # a picture of the team


def test_a_fixed_team_picture_leaves_the_check_of_the_same_diagram(project: Path) -> None:
    """R-CHKI-07: the check of a diagram is kept per diagram object (LAG2-04), but the warning
    picture-unusable reads the team's file: once the file is fixed (or broken) the same diagram
    checks without (with) the warning, as it tells the person to fix the file."""
    icon = project / "config" / "icons" / "pcdu.svg"
    good = icon.read_text(encoding="utf-8")
    icon.write_text(SVG.format('<image href="https://example.invalid/pcdu.png"/>'))
    d = load_blocks(project / FILE_NAME)
    assert [p for p in d.check() if p.code == "picture-unusable"]
    icon.write_text(good, encoding="utf-8")  # the person fixes the file
    os.utime(icon, ns=(icon.stat().st_atime_ns, icon.stat().st_mtime_ns + 10**9))
    assert not [p for p in d.check() if p.code == "picture-unusable"]
    icon.unlink()  # and the other way
    assert [p for p in d.check() if p.code == "picture-unusable"]
