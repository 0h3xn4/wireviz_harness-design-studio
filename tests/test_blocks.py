# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram of a project (roadmap R24, CLAUDE.md rule 1 exception): the strict file
`system.blocks.yaml`, the model and its edits, the check, the list, the drawing and the command
`blocks check|list|export`. Nothing of it reaches a harness."""

from __future__ import annotations

import copy
import csv
import io
import json
import re
from pathlib import Path

import pytest
import yaml

from hds import block_outputs, blocks, meta, schema
from hds.block_outputs import (
    LIST_COLUMNS,
    auto_layout,
    drawing,
    layout,
    list_csv,
    list_data,
    list_rows,
    list_text,
    png,
    svg,
    write_drawing,
    write_list,
)
from hds.block_outputs.labels import _overlaps
from hds.block_outputs.placement import _crosses
from hds.blocks import (
    FILE_NAME,
    Block,
    BlocksError,
    Box,
    Diagram,
    Interface,
    Subsystem,
    dump_blocks,
    find_blocks,
    load_blocks,
    save_blocks,
)
from hds.cli import main
from hds.odf_read import ods_rows

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
EXAMPLE = EXAMPLES / FILE_NAME
DOC = ROOT / "docs" / "BLOCKS_FORMAT.md"

SMALL = {
    "format": 1,
    "title": "Small satellite (EXAMPLE)",
    "subsystems": {"Spacecraft": {}, "Avionics": {"parent": "Spacecraft"}, "TVAC": None},
    "blocks": {
        "OBC": {"type": "flight", "models": ["FM", "EM"], "subsystem": "Avionics"},
        "Payload": {"type": "flight", "models": ["FM", "EM"], "subsystem": "Spacecraft"},
        "PCDU": {"type": "flight", "models": ["FM", "QM"], "subsystem": "Spacecraft"},
        "Power supply": {"type": "egse", "subsystem": "TVAC"},
    },
    "interfaces": [
        {
            "id": "IF-1",
            "from": "OBC",
            "to": "Payload",
            "name": "RS422 data nominal",
            "type": "data",
        },
        {
            "id": "IF-2",
            "from": "OBC",
            "to": "Payload",
            "name": "RS422 data redundant",
            "type": "data",
        },
        {"id": "IF-3", "from": "PCDU", "to": "Payload", "name": "28 V power", "type": "power"},
        {"id": "IF-4", "from": "Power supply", "to": "PCDU", "name": "Bench", "type": "power"},
        {"id": "IF-5", "from": "PCDU", "to": "OBC", "name": "28 V power", "type": "power"},
    ],
}


def small() -> Diagram:
    return Diagram.from_dict(copy.deepcopy(SMALL))


def write(folder: Path, data: object) -> Path:
    path = folder / FILE_NAME
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def codes(d: Diagram, library: list[str] | None = None) -> list[tuple[str, str, str]]:
    return [(p.severity, p.code, p.target) for p in d.check(library)]


# ---- the file -----------------------------------------------------------------------------------


def test_the_file_reads_and_writes_the_same_diagram(tmp_path: Path) -> None:
    d = small()
    assert [b.name for b in d.blocks] == ["OBC", "Payload", "PCDU", "Power supply"]
    assert d.block("OBC") == Block("OBC", "flight", ("FM", "EM"), "Avionics")
    assert d.subsystem("Avionics") == Subsystem("Avionics", "Spacecraft")
    assert d.interface("IF-3") == Interface("IF-3", "PCDU", "Payload", "28 V power", "power")
    path = tmp_path / FILE_NAME
    assert save_blocks(path, d) is True
    assert load_blocks(path) == d == find_blocks(tmp_path)
    assert save_blocks(path, d) is False  # the same text: not written again
    text = path.read_text(encoding="utf-8")
    assert text == dump_blocks(d) and text.startswith("format: 1\n")
    # one line per block, subsystem and interface, for short diffs
    assert "  OBC: {type: flight, models: [FM, EM], subsystem: Avionics}\n" in text
    assert "- {id: IF-1, from: OBC, to: Payload, name: RS422 data nominal, type: data}\n" in text
    (tmp_path / "nothing").mkdir()
    assert find_blocks(tmp_path / "nothing") is None


def test_places_and_routes_survive_a_round_trip() -> None:
    d = Diagram(
        "T",
        (Subsystem("A", box=Box(0, 0, 400, 200)),),
        (Block("X: 1", "flight", ("FM",), "A", box=Box(10, 20.5, 150, 56)),),
    )
    d = d.add_block(Block("Y", "gse", box=Box(500, 20, 150, 56)))
    d, i = d.add_interface("X: 1", "Y", "Line", "rf")
    d = d.update_interface(Interface(i.id, "X: 1", "Y", "Line", "rf", route=((300, 50), (300, 80))))
    again = Diagram.from_dict(meta.load_yaml(dump_blocks(d)))
    assert again == d and again.has_layout()
    assert again.block("X: 1") is not None and again.block("X: 1").box == Box(10, 20.5, 150, 56)  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda r: r.pop("format"), "format: give format: 1"),
        (lambda r: r.update(format=2), "format: give format: 1"),
        (lambda r: r.update(colour="red"), "colour: unknown key 'colour'"),
        (lambda r: r["blocks"]["OBC"].update(pins=3), "blocks.OBC.pins: unknown key 'pins'"),
        (lambda r: r["blocks"]["OBC"].pop("type"), "blocks.OBC.type: give the type"),
        (
            lambda r: r["blocks"]["OBC"].update(type=" box"),
            "blocks.OBC.type: give a name that is not empty",
        ),
        (lambda r: r["blocks"]["OBC"].update(type=3), "blocks.OBC.type: give a name as a text"),
        (
            lambda r: r["blocks"]["OBC"].update(models=["FM", "P/FM"]),
            r"blocks.OBC.models\[1\]: give a name .* \(it is also a folder name\)",
        ),
        (
            lambda r: r["blocks"]["OBC"].update(models=["FM", "FM"]),
            r"blocks.OBC.models\[1\]: FM is written twice",
        ),
        (lambda r: r["blocks"]["OBC"].update(models="FM"), "blocks.OBC.models: give a list"),
        (lambda r: r["blocks"]["OBC"].update(x=1, y=2), "blocks.OBC.width: give all of x, y"),
        (
            lambda r: r["blocks"]["OBC"].update(x=1, y=2, width=0, height=5),
            "blocks.OBC.width: give a size above 0",
        ),
        (lambda r: r["blocks"].update({" OBC2": {"type": "egse"}}), "give a name that is not"),
        (lambda r: r["subsystems"].update(Avionics={"parent": 3}), "parent: give a name as a text"),
        (lambda r: r["interfaces"][0].pop("id"), r"interfaces\[0\].id: give the id"),
        (lambda r: r["interfaces"][0].update(id="IF 1"), r"interfaces\[0\].id: give an id of"),
        (
            lambda r: r["interfaces"][0].update(type=["can"]),
            r"interfaces\[0\].type: give a name as a text",
        ),
        (lambda r: r["interfaces"][0].update(wires=2), r"interfaces\[0\].wires: unknown key"),
        (lambda r: r["interfaces"][0].update(route=[[1]]), r"route\[0\]: give a point as \[x, y\]"),
        (lambda r: r.update(interfaces={"a": 1}), "interfaces: give a list of interfaces"),
    ],
)
def test_the_file_is_strict(change: object, message: str) -> None:
    raw = copy.deepcopy(SMALL)
    change(raw)  # type: ignore[operator]
    with pytest.raises(BlocksError, match=message):
        Diagram.from_dict(raw)


def test_an_error_of_the_file_names_the_line_and_never_quotes_a_value(tmp_path: Path) -> None:
    path = tmp_path / FILE_NAME
    path.write_text(
        "format: 1\nblocks:\n  OBC: {type: flight, models: [SE/CRET]}\n", encoding="utf-8"
    )
    with pytest.raises(BlocksError) as err:
        load_blocks(path)
    assert str(err.value).startswith(f"{FILE_NAME}, line 3, column ")
    assert "SECRET" not in str(err.value)
    path.write_text(
        "format: 1\nblocks:\n  OBC: {type: egse}\n  OBC: {type: gse}\n", encoding="utf-8"
    )
    with pytest.raises(BlocksError, match="line 4.*the key OBC is written twice"):
        load_blocks(path)
    path.write_text("", encoding="utf-8")
    with pytest.raises(BlocksError, match="the file is empty"):
        load_blocks(path)


# ---- the model and its edits --------------------------------------------------------------------


def test_lookups_follow_the_file() -> None:
    d = small()
    assert [i.id for i in d.interfaces_of("OBC")] == ["IF-1", "IF-2", "IF-5"]
    assert [i.id for i in d.between("Payload", "OBC")] == ["IF-1", "IF-2"]
    assert d.partners("OBC") == ("Payload", "PCDU")
    assert d.path("OBC") == ("Spacecraft", "Avionics")
    assert d.path("Power supply") == ("TVAC",)
    assert [x.name for x in d.children(None)] == ["Spacecraft", "TVAC"]
    assert [x.name for x in d.children("Spacecraft")] == ["Avionics", "Payload", "PCDU"]
    assert [(n, x.name) for n, x in d.walk()][:3] == [
        (0, "Spacecraft"),
        (1, "Avionics"),
        (2, "OBC"),
    ]
    assert d.next_interface_id() == "IF-6"


def test_a_link_needs_a_harness_per_model_both_flight_blocks_have() -> None:
    """The models of a flight block (FM, EM, QM, Flatsat): an interface between two flight
    blocks needs one harness per common model; one to an EGSE needs one of any kind."""
    d = small()
    assert d.needed_models(d.interface("IF-1")) == ("FM", "EM")  # type: ignore[arg-type]
    assert d.needed_models(d.interface("IF-3")) == ("FM",)  # type: ignore[arg-type]
    assert d.needed_models(d.interface("IF-4")) is None  # type: ignore[arg-type]
    rows = {r[0]: r for r in list_rows(d)}
    assert rows["IF-1"][LIST_COLUMNS.index("Harness per model")] == "FM, EM"
    assert rows["IF-4"][LIST_COLUMNS.index("Harness per model")] == "one, of any kind"
    assert set(blocks.MODELS) <= set(meta.KINDS)


def test_edits_return_a_new_diagram_and_keep_the_old_one() -> None:
    d = small()
    e, new = d.add_interface("OBC", "Power supply", "Test port", "data")
    assert new.id == "IF-6" and d.interface("IF-6") is None and e.interface("IF-6") == new
    e = e.rename("OBC", "Computer")
    assert e.block("OBC") is None and e.block("Computer") is not None
    assert [i.id for i in e.interfaces_of("Computer")] == ["IF-1", "IF-2", "IF-5", "IF-6"]
    e = e.rename("Spacecraft", "Satellite")
    assert e.path("Computer") == ("Satellite", "Avionics")
    e = e.remove("Avionics")  # what it held moves to its parent
    assert e.block("Computer").subsystem == "Satellite"  # type: ignore[union-attr]
    e = e.remove("IF-6")
    assert e.interface("IF-6") is None
    e = e.remove("Computer")  # a block goes with its interfaces
    assert [i.id for i in e.interfaces] == ["IF-3", "IF-4"]
    e = e.update_block(Block("Payload", "flight", ("FM", "EM", "QM"), "Satellite"))
    assert e.needed_models(e.interface("IF-3")) == ("FM", "QM")  # type: ignore[arg-type]
    e = e.add_subsystem(Subsystem("Group", "Satellite"))
    with pytest.raises(BlocksError, match="inside itself"):
        e.update_subsystem(Subsystem("Satellite", "Group"))
    assert small() == d  # unchanged
    for bad in (
        lambda: d.add_block(Block("OBC", "flight")),
        lambda: d.add_block(Block("Avionics", "flight")),
        lambda: d.add_block(Block("New", "flight", subsystem="Nowhere")),
        lambda: d.add_interface("OBC", "OBC"),
        lambda: d.add_interface("OBC", "Avionics"),
        lambda: d.rename("OBC", "PCDU"),
        lambda: d.remove("nothing"),
    ):
        with pytest.raises(BlocksError):
            bad()


# ---- the check ----------------------------------------------------------------------------------


def test_the_check_finds_what_the_values_mean_together() -> None:
    assert codes(small()) == []
    raw = copy.deepcopy(SMALL)
    raw["subsystems"]["Loop A"] = {"parent": "Loop B"}
    raw["subsystems"]["Loop B"] = {"parent": "Loop A"}
    raw["subsystems"]["Lost"] = {"parent": "Nowhere"}
    raw["blocks"]["Avionics"] = {"type": "egse"}
    raw["blocks"]["Charger"] = {"type": "gse", "models": ["FM"], "subsystem": "Nowhere"}
    raw["blocks"]["Star tracker"] = {"type": "flight"}
    raw["blocks"]["Antenna"] = {"type": "flight", "models": ["QM"]}
    raw["interfaces"] += [
        {"id": "IF-1", "from": "OBC", "to": "PCDU", "type": "data"},
        {"id": "IF-7", "from": "OBC", "to": "Spacecraft", "type": "data"},
        {"id": "IF-8", "from": "OBC", "to": "Ghost", "type": "data"},
        {"id": "IF-9", "from": "PCDU", "to": "PCDU", "name": "x", "type": "data"},
        {"id": "IF-10", "from": "OBC", "to": "Antenna", "name": "x", "type": "rf"},
    ]
    found = codes(Diagram.from_dict(raw))
    errors = [f for f in found if f[0] == "error"]
    assert found[: len(errors)] == errors  # errors first
    assert set(errors) == {
        ("error", "name-twice", "Avionics"),
        ("error", "subsystem-loop", "Loop A"),
        ("error", "subsystem-loop", "Loop B"),
        ("error", "unknown-subsystem", "Lost"),
        ("error", "unknown-subsystem", "Charger"),
        ("error", "models-not-flight", "Charger"),
        ("error", "id-twice", "IF-1"),
        ("error", "unknown-block", "IF-7"),
        ("error", "unknown-block", "IF-8"),
        ("error", "self-link", "IF-9"),
    }
    assert set(found) - set(errors) == {
        ("warning", "no-models", "Star tracker"),
        ("warning", "no-interface", "Star tracker"),
        ("warning", "no-interface", "Charger"),
        ("warning", "no-interface", "Avionics"),
        ("warning", "no-name", "IF-1"),
        ("warning", "no-name", "IF-7"),
        ("warning", "no-name", "IF-8"),
        ("warning", "no-common-model", "IF-10"),
    }
    texts = [p.text() for p in Diagram.from_dict(raw).check()]
    assert "ERROR unknown-block IF-7: to: it names a subsystem; an interface joins two blocks" in (
        "\n".join(texts)
    )


def test_the_library_link_is_checked_only_against_a_library() -> None:
    d = small().update_block(Block("OBC", "flight", ("FM",), "Avionics", library="OBC_v2"))
    assert codes(d) == []  # no library: not checked
    assert codes(d, ["OBC_v2"]) == []
    assert codes(d, ["PCDU"]) == [("error", "unknown-device", "OBC")]


def test_the_example_is_clean_and_has_a_flight_segment_and_a_tvac_setup() -> None:
    d = load_blocks(EXAMPLE)
    assert d.check() == []
    assert "EXAMPLE" in (d.title or "")
    types = {b.type for b in d.blocks}
    assert types == set(blocks.BLOCK_TYPES)
    assert {i.type for i in d.interfaces} >= {"data", "power", "discrete", "analog", "rf"}
    assert {"Bench power supply", "RS422 tester", "Chamber feedthrough"} <= {
        b.name for b in d.blocks if d.path(b.name) == ("TVAC test setup",)
    }
    assert len(d.between("OBC", "Payload")) == 2  # several interfaces per pair
    assert len(d.partners("PCDU")) >= 5  # many partners per device


def test_each_example_of_the_format_page_is_a_clean_diagram() -> None:
    fences = re.findall(r"^```yaml\n(.*?)^```", DOC.read_text(encoding="utf-8"), re.M | re.S)
    assert fences
    for text in fences:
        d = Diagram.from_dict(meta.load_yaml(text))
        assert [p for p in d.check() if p.severity == "error"] == []
        assert "EXAMPLE" in (d.title or "")


def test_the_page_lists_each_key_type_model_and_check() -> None:
    text = DOC.read_text(encoding="utf-8")
    for key in (
        *blocks.TOP_KEYS,
        *blocks.BLOCK_KEYS,
        *blocks.SUBSYSTEM_KEYS,
        *blocks.INTERFACE_KEYS,
    ):
        assert f"`{key}`" in text, key
    for value in (*blocks.BLOCK_TYPES, *blocks.MODELS, *blocks.INTERFACE_TYPES):
        assert f"`{value}`" in text, value
    raw = copy.deepcopy(SMALL)
    raw["blocks"]["X"] = {"type": "egse", "models": ["FM"], "library": "Z", "subsystem": "None"}
    raw["subsystems"]["L"] = {"parent": "L"}
    raw["interfaces"] += [
        {"id": "IF-1", "from": "OBC", "to": "Nowhere", "type": "data"},
        {"id": "IF-9", "from": "OBC", "to": "OBC", "type": "data"},
        {"id": "IF-10", "from": "X", "to": "X", "type": "data"},
    ]
    raw["blocks"]["Avionics"] = {"type": "flight"}
    raw["blocks"]["Q"] = {"type": "flight", "models": ["QM"]}
    raw["interfaces"].append({"id": "IF-11", "from": "OBC", "to": "Q", "name": "q", "type": "rf"})
    found = {p.code for p in Diagram.from_dict(raw).check(library=[])}
    assert len(found) == 12  # every code of the check
    for code in found:
        assert f"| `{code}` |" in text, code


def test_the_schema_accepts_the_example_and_refuses_what_the_reader_refuses() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    s = schema.blocks_schema()
    jsonschema.Draft202012Validator.check_schema(s)
    validator = jsonschema.Draft202012Validator(s)
    assert list(validator.iter_errors(yaml.safe_load(EXAMPLE.read_text(encoding="utf-8")))) == []
    assert list(validator.iter_errors(copy.deepcopy(SMALL))) == []
    for change in (
        lambda r: r.update(colour="red"),
        lambda r: r["blocks"]["OBC"].update(type=" box"),
        lambda r: r["blocks"]["OBC"].update(models=["FM", "FM"]),
        lambda r: r["blocks"]["OBC"].update(models=["P/FM"]),
        lambda r: r["blocks"]["OBC"].update(x=3),
        lambda r: r["interfaces"][0].pop("type"),
        lambda r: r.pop("format"),
    ):
        raw = copy.deepcopy(SMALL)
        change(raw)
        assert list(validator.iter_errors(raw)), raw
        with pytest.raises(BlocksError):
            Diagram.from_dict(raw)


# ---- the list -----------------------------------------------------------------------------------


def test_the_list_has_a_row_per_interface_and_per_lone_block(tmp_path: Path) -> None:
    d = small().add_block(Block("Chamber", "facility", subsystem="TVAC"))
    rows = list_rows(d)
    assert [r[0] for r in rows] == ["IF-1", "IF-2", "IF-3", "IF-4", "IF-5", ""]
    assert rows[0][:8] == (
        "IF-1",
        "OBC",
        "flight unit",
        "Spacecraft > Avionics",
        "Payload",
        "flight unit",
        "Spacecraft",
        "RS422 data nominal",
    )
    assert rows[-1][1:4] == ("Chamber", "facility", "TVAC")
    table = list(csv.reader(io.StringIO(list_csv(d))))
    assert tuple(table[0]) == LIST_COLUMNS and [tuple(r) for r in table[1:]] == rows
    ods = write_list(d, tmp_path / "list.ods")
    sheet = [tuple(r) for _, r in ods_rows(ods)]
    assert sheet[0] == LIST_COLUMNS and sheet[1][:2] == ("IF-1", "OBC")
    text = list_text(d)
    assert "      OBC (flight unit; FM, EM; 3 interfaces, 2 partners)" in text
    assert "  IF-4  Power supply - PCDU: Bench (power; harness per model: one, of any kind)" in text
    data = list_data(d)
    assert data["format"] == "hds-blocks-list" and data["version"] == 1
    obc = next(b for b in data["blocks"] if b["name"] == "OBC")
    assert obc["interfaces"] == ["IF-1", "IF-2", "IF-5"] and obc["path"] == [
        "Spacecraft",
        "Avionics",
    ]
    assert data["interfaces"][3]["models"] is None and data["interfaces"][0]["models"] == [
        "FM",
        "EM",
    ]
    assert json.loads((write_list(d, tmp_path / "l.json")).read_text(encoding="utf-8")) == data
    with pytest.raises(ValueError, match="give a file"):
        write_list(d, tmp_path / "l.xlsx")


# ---- the drawing --------------------------------------------------------------------------------


def test_the_automatic_layout_puts_each_block_in_its_frame() -> None:
    d = load_blocks(EXAMPLE)
    boxes = auto_layout(d)
    assert set(boxes) == d.names()
    for item in (*d.blocks, *d.subsystems):
        inner = boxes[item.name]
        for frame in d.path(item.name):
            outer = boxes[frame]
            assert outer.x < inner.x and inner.x + inner.width < outer.x + outer.width
            assert outer.y < inner.y and inner.y + inner.height < outer.y + outer.height
    placed = [boxes[b.name] for b in d.blocks]
    for k, a in enumerate(placed):  # no two blocks overlap
        for b in placed[k + 1 :]:
            assert not _overlaps(a, b)
    assert auto_layout(d) == boxes  # the same places each time


def test_the_layout_keeps_lines_out_from_behind_blocks() -> None:
    d = load_blocks(EXAMPLE)
    boxes = auto_layout(d)
    for i in d.interfaces:
        a, b = boxes[i.from_block].centre, boxes[i.to_block].centre
        behind = [
            x.name for x in d.blocks if x.name not in i.ends and _crosses(boxes[x.name], a, b)
        ]
        assert behind == [], i.id


def test_the_places_of_the_file_are_used_when_every_item_has_one() -> None:
    d = Diagram(
        None,
        (Subsystem("S", box=Box(0, 0, 500, 200)),),
        (
            Block("A", "flight", ("FM",), "S", box=Box(20, 40, 150, 56)),
            Block("B", "egse", box=Box(700, 40, 150, 56)),
        ),
    )
    assert layout(d) == {
        "S": Box(0, 0, 500, 200),
        "A": Box(20, 40, 150, 56),
        "B": Box(700, 40, 150, 56),
    }
    half = d.update_block(Block("B", "egse"))
    assert not half.has_layout() and layout(half) == auto_layout(half)


def test_svg_and_png_show_the_same_drawing_and_are_reproducible(tmp_path: Path) -> None:
    d = load_blocks(EXAMPLE)
    text = svg(d)
    assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<svg ')
    for b in d.blocks:
        assert f">{b.name}</text>" in text
    for i in d.interfaces:
        assert f">{i.name}</text>" in text
    assert "stroke-dasharray" in text  # line patterns, not only colours
    assert text.count("<polyline ") == len(d.interfaces) + len({i.type for i in d.interfaces})
    assert svg(d) == text and png(d) == png(d)
    data = png(d)
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    from PIL import Image

    pic = Image.open(io.BytesIO(data))
    size = drawing(d)
    assert pic.size == (size.width * block_outputs.PNG_SCALE, size.height * block_outputs.PNG_SCALE)
    assert write_drawing(d, tmp_path / "x.svg").read_text(encoding="utf-8") == text
    with pytest.raises(ValueError, match="give a file .svg, .png or .pdf"):
        write_drawing(d, tmp_path / "x.gif")


def test_the_drawing_escapes_text_and_survives_a_broken_diagram() -> None:
    d = Diagram(
        "<b>&</b>",
        (Subsystem("Loop", "Loop"),),
        (Block("A<1>", "flight", subsystem="Loop"), Block("B", "egse", subsystem="Gone")),
        (
            Interface("IF-1", "A<1>", "Ghost", type="data"),
            Interface("IF-2", "A<1>", "B", type="rf"),
        ),
    )
    text = svg(d)
    assert "A&lt;1&gt;" in text and "&lt;b&gt;&amp;&lt;/b&gt;" in text and "<b>" not in text
    assert text.count("<polyline ") == 1 + 1  # IF-2 and its legend line; IF-1 has no far end
    assert png(Diagram())[:4] == b"\x89PNG"


# ---- the command --------------------------------------------------------------------------------


def test_blocks_check_list_and_export_on_the_example(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "check", str(EXAMPLES)]) == 0
    out = capsys.readouterr().out
    assert out.strip() == (
        "system.blocks.yaml: 11 blocks, 5 subsystems, 16 interfaces; 0 errors, 0 warnings; "
        "library links not checked (no block names a library device)"
    )
    assert main(["blocks", "list", str(EXAMPLES)]) == 0
    assert capsys.readouterr().out == list_text(load_blocks(EXAMPLE))
    assert main(["blocks", "list", str(EXAMPLES), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["format"] == "hds-blocks-list"
    assert main(["blocks", "list", str(EXAMPLES), "--export", str(tmp_path / "l.csv")]) == 0
    assert (tmp_path / "l.csv").read_text(encoding="utf-8") == list_csv(load_blocks(EXAMPLE))
    assert main(["blocks", "list", str(EXAMPLES), "--export", "x.csv", "--json"]) == 2
    capsys.readouterr()
    before = sorted(p.name for p in EXAMPLES.iterdir())
    assert main(["blocks", "export", str(EXAMPLES), "-o", str(tmp_path / "out")]) == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "system.blocks.png",
        "system.blocks.svg",
    ]
    assert main(["blocks", "export", str(EXAMPLES), "-o", str(tmp_path / "svg"), "--svg"]) == 0
    assert [p.name for p in (tmp_path / "svg").iterdir()] == ["system.blocks.svg"]
    assert sorted(p.name for p in EXAMPLES.iterdir()) == before  # nothing next to the harnesses


def test_blocks_check_gives_code_1_on_an_error_and_export_draws_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = copy.deepcopy(SMALL)
    raw["interfaces"].append({"id": "IF-9", "from": "OBC", "to": "Ghost", "type": "data"})
    raw["blocks"]["Star tracker"] = {"type": "flight"}
    write(tmp_path, raw)
    assert main(["blocks", "check", str(tmp_path)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "ERROR unknown-block IF-9: to: it names no block of the diagram."
    assert out[1].startswith("WARNING no-models Star tracker: ")
    assert out[-1].endswith(
        "; 1 error, 3 warnings; library links not checked (no block names a library device)"
    )
    assert main(["blocks", "check", str(tmp_path), "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert (data["errors"], data["warnings"]) == (1, 3)
    assert data["problems"][0] == {
        "severity": "error",
        "code": "unknown-block",
        "target": "IF-9",
        "message": "to: it names no block of the diagram.",
    }
    assert main(["blocks", "export", str(tmp_path)]) == 1
    assert "is not drawn" in capsys.readouterr().err
    assert not list(tmp_path.glob("*.svg")) and not list(tmp_path.glob("*.png"))


def test_blocks_check_reads_the_library_of_the_project_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = copy.deepcopy(SMALL)
    raw["blocks"]["OBC"]["library"] = "OBC"
    raw["blocks"]["PCDU"]["library"] = "PCDU"
    write(tmp_path, raw)
    assert main(["blocks", "check", str(tmp_path)]) == 0
    assert "library links not checked (there is no config folder" in capsys.readouterr().out
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "OBC.yml").write_text(
        "connectors:\n  J1: {pincount: 2}\nconnections:\n  - [J1]\n", encoding="utf-8"
    )
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "library.json").write_text(
        json.dumps({"folder": "../lib"}), encoding="utf-8"
    )
    assert main(["blocks", "check", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "ERROR unknown-device PCDU: its library names no device of the connector library." in out
    assert out.rstrip().endswith("library links checked")
    assert main(["blocks", "check", str(tmp_path), "--config", str(tmp_path / "none")]) == 1
    assert "There is no config folder" in capsys.readouterr().err


def test_blocks_without_the_file_or_with_a_bad_file_gives_one_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "check", str(tmp_path)]) == 1
    assert "There is no block diagram system.blocks.yaml in" in capsys.readouterr().err
    (tmp_path / FILE_NAME).write_text("format: 1\nblocks: [\n", encoding="utf-8")
    assert main(["blocks", "list", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("harness-design-studio blocks: system.blocks.yaml, line ")
    assert "Traceback" not in err
    assert main(["blocks", "check", str(tmp_path / "missing")]) == 1
    assert main(["blocks"]) == 2


def test_the_block_diagram_never_touches_a_harness(tmp_path: Path) -> None:
    """Rule 1 exception: the block diagram model reads and writes only its own file; the modules
    of the block diagram import no harness module (adapter, yaml_writer, wireviz)."""
    hds = ROOT / "src" / "hds"
    for path in [
        *sorted((hds / "blocks").glob("*.py")),
        *sorted((hds / "block_outputs").glob("*.py")),
    ]:
        name = path.name
        source = path.read_text(encoding="utf-8")
        for bad in ("wireviz", "hds.adapter", "hds.yaml_writer", "hds.library", "mates_device:"):
            assert f"import {bad}" not in source and f"from {bad}" not in source, (name, bad)
    harness = (EXAMPLES / "power_lead.yml").read_bytes()
    side = (EXAMPLES / "power_lead.meta.yaml").read_bytes()
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "power_lead.yml").write_bytes(harness)
    (folder / "power_lead.meta.yaml").write_bytes(side)
    (folder / FILE_NAME).write_bytes(EXAMPLE.read_bytes())
    for args in (["check"], ["list"], ["export"]):
        assert main(["blocks", *args, str(folder)]) == 0
    assert (folder / "power_lead.yml").read_bytes() == harness
    assert (folder / "power_lead.meta.yaml").read_bytes() == side
