# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Pin matrix sheet of the harness plan, the colour names on Production, Pin matrix and Cut
list with the WireViz colour as the background, and the label format
`type_harness_device_connector`. The verifier checks each of them. All harness data is
EXAMPLE data."""

from __future__ import annotations

import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest
import yaml
from defusedxml import ElementTree as SafeET
from test_ods_plan import NS, sheets_of
from test_ods_verify import rewrite, sub

from hds.adapter import HarnessView, load_harness, parse_harness
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.plan import SHEETS, plan_bytes
from hds.pin_matrix import colour_name  # the plan takes it from there (AUD-81)

FIX = Path(__file__).parent / "fixtures"
MULTI = {  # a pin with two wires, a pin without a wire, an open end and a wire without a colour
    "connectors": {
        "J1": {"type": "D-sub", "pins": [1, 2, 3, 4], "pinlabels": ["PWR", "SIG", "NC", "OPEN"]},
        "J2": {"pins": [1, 2]},
        "J3": {"pins": [1]},
    },
    "cables": {
        "W1": {
            "wirecount": 3,
            "colors": ["RD", "BUWH", "PK"],
            "gauge": "0.5 mm2",
            "length": 2,
            "length_unit": "m",
        },
        "W2": {"wirecount": 1, "length": 0.5},
    },  # fmt: skip
    "connections": [
        [{"J1": [1, 2]}, {"W1": [1, 2]}, {"J2": [1, 2]}],
        [{"J1": [1]}, {"W2": [1]}, {"J3": [1]}],
        [{"J1": [4]}, {"W1": [3]}],
    ],
}


@pytest.fixture
def multi(tmp_path: Path) -> HarnessView:
    path = tmp_path / "multi.yml"
    path.write_text(yaml.safe_dump(MULTI, sort_keys=False), encoding="utf-8")
    parse_harness(path)  # pure WireViz: upstream parses it
    return load_harness(path)


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


def matrix(view: HarnessView) -> list[list[object]]:
    return sheets_of(plan_bytes(view))["Pin matrix"]


def fills(data: bytes, sheet: str) -> dict[str, str]:
    """The background colour of each cell of `sheet` with a text, by the text of the cell."""
    root = SafeET.fromstring(zipfile.ZipFile(io.BytesIO(data)).read("content.xml"))
    q = "{" + NS["style"] + "}"
    fo = "{" + NS["fo"] + "}"
    background = {}
    for st in root.iter(q + "style"):
        props = st.find(q + "table-cell-properties")
        if props is not None and props.get(fo + "background-color"):
            background[st.get(q + "name")] = props.get(fo + "background-color")
    t = "{" + NS["table"] + "}"
    out: dict[str, str] = {}
    for table in root.iter(t + "table"):
        if table.get(t + "name") != sheet:
            continue
        for cell in table.iter(t + "table-cell"):
            text = "".join(cell.itertext())
            if text and cell.get(t + "style-name") in background:
                out[text] = background[cell.get(t + "style-name")]
    return out


def test_the_pin_matrix_follows_production() -> None:
    assert SHEETS.index("Pin matrix") == SHEETS.index("Production") + 1


def test_the_pin_matrix_has_a_row_per_wire_and_a_column_pair_per_far_end(
    multi: HarnessView,
) -> None:
    rows = matrix(multi)
    assert rows[0] == ["multi · Pin matrix"]
    assert rows[3] == ["Pin", "Pin label", "Wire", "Colour", "Colour name", "Gauge",
                       "Length [mm] (end to end)"] + [
        f"Far end {n}: {w}" for n in (1, 2, 3) for w in ("pin", "pin label")
    ]  # fmt: skip
    assert rows[4] == ["J1 · connector · type: D-sub · far ends: J2, J3, open end"]
    assert rows[5] == [""] * 7 + [
        "J2: pin", "J2: pin label", "J3: pin", "J3: pin label",
        "open end: pin", "open end: pin label",
    ]  # fmt: skip
    assert rows[6:] == [
        ["1", "PWR", "W1:1", "RD", "red", "0.5 mm²", 2000.0, "1"],
        ["1", "PWR", "W2:1", TO_FILL, "", TO_FILL, 500.0, "", "", "1"],
        ["2", "SIG", "W1:2", "BUWH", "blue/white", "0.5 mm²", 2000.0, "2"],
        ["3", "NC", "not connected"],
        ["4", "OPEN", "W1:3", "PK", "pink", "0.5 mm²", 2000.0, "", "", "", "", "open end"],
    ]


def test_a_b_end_names_its_wires_and_a_splice_is_a_far_end(bench: Path) -> None:
    rows = matrix(load_harness(bench))
    j2 = rows.index(["J2 · connector · type: D-sub male · far ends: S1"])
    assert rows[j2 + 1][7:] == ["S1: pin", "S1: pin label"]
    assert rows[j2 + 2 : j2 + 7] == [
        ["1", "+28V", "B end: W1:1"],
        ["2", "RTN", "B end: W2:1"],
        ["3", "CAN_H", "B end: C1:1"],
        ["4", "CAN_L", "B end: C1:2"],
        ["5", "SHLD", "W3:1", "GNYE", "green/yellow", "0.5 mm²", 300.0, "1"],
    ]


def test_the_colour_name_is_in_the_words_of_wireviz() -> None:
    assert colour_name("RD") == "red"
    assert colour_name("GNYE") == "green/yellow"
    assert colour_name("XX") == "XX" and colour_name("#123456") == "#123456"
    assert colour_name(None) == colour_name("") == ""


def test_production_and_the_cut_list_show_the_colour_name(bench: Path) -> None:
    sheets = sheets_of(plan_bytes(load_harness(bench)))
    head = sheets["Production"][3]
    assert head[head.index("Colour") + 1] == "Colour name"
    w1 = next(r for r in sheets["Production"] if r[:3] == ["1", "+28V", "W1:1"])
    assert w1[head.index("Colour") : head.index("Colour") + 2] == ["RD", "red"]
    cut = sheets["Cut list"]
    assert cut[3][2:4] == ["Colour", "Colour name"]
    assert {r[0]: r[3] for r in cut[4:]} == {
        "C1:1": "white", "C1:2": "green", "W1:1": "red", "W2:1": "black", "W3:1": "green/yellow",
    }  # fmt: skip


def test_a_colour_name_cell_has_the_wireviz_colour_as_its_background(multi: HarnessView) -> None:
    data = plan_bytes(multi)
    for sheet in ("Production", "Pin matrix", "Cut list"):
        bg = fills(data, sheet)
        assert bg["red"] == "#ff0000" and bg["pink"] == "#ff66cc", sheet
        assert bg["blue/white"] == "#0066ff", sheet  # the first colour of the code
        assert "RD" not in bg, sheet  # the code cell keeps its own style


def test_a_written_matrix_passes_the_verifier(multi: HarnessView, tmp_path: Path) -> None:
    assert verify_plan(write_plan(multi, tmp_path / "multi.ods"), multi) == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (sub(r">not connected<", ">open<", count=0), "Pin matrix C10"),
        (sub(r">J3: pin label<", ">J3: label<"), "Pin matrix K6"),
        (sub(r">blue/white<", ">blue<"), "Production"),
        (sub(r'fo:background-color="#ff66cc"', 'fo:background-color="#ff0000"'), "Pin matrix"),
    ],
)
def test_a_changed_cell_or_background_of_the_matrix_is_found(
    multi: HarnessView, tmp_path: Path, change: object, message: str
) -> None:
    out = write_plan(multi, tmp_path / "multi.ods")
    rewrite(out, "content.xml", change)  # type: ignore[arg-type]
    problems = verify_plan(out, multi)
    assert any(p.startswith(message) for p in problems), problems


def test_a_changed_background_is_named(multi: HarnessView, tmp_path: Path) -> None:
    out = write_plan(multi, tmp_path / "multi.ods")
    rewrite(
        out, "content.xml", sub(r'fo:background-color="#ff66cc"', 'fo:background-color="#000000"')
    )
    problems = verify_plan(out, multi)
    assert any("the background is #000000, not #ff66cc (the WireViz colour of PK)" in p
               for p in problems), problems  # fmt: skip


# ---- the label format with the connector type ---------------------------------------------------
def labelled(bench: Path, fmt: str) -> HarnessView:
    config = bench.parent / "config"
    config.mkdir(exist_ok=True)
    plan = {"placeholder": False, "label_format": fmt}
    (config / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return load_harness(bench, None, config)


def test_the_type_harness_device_connector_format(bench: Path, tmp_path: Path) -> None:
    view = labelled(bench, "type_harness_device_connector")
    labels = sheets_of(plan_bytes(view))["Labels"][3:]
    rows = {r[0]: r[4] for r in labels if len(r) > 4 and r[1] == "connector"}
    assert rows["J1"] == "D-sub [bench:OBC (EXAMPLE):J5]"
    assert rows["J2"] == "D-sub [bench:J2]"  # plugs into nothing: HARNESS:ID
    out = write_plan(view, tmp_path / "typed.ods")
    assert verify_plan(out, view) == []
    problems = verify_plan(out, labelled(bench, "harness_device_connector"))
    assert any("expected 'bench:OBC (EXAMPLE):J5'" in p for p in problems), problems


def test_a_connector_without_a_type_shows_to_fill_in(bench: Path) -> None:
    data = yaml.safe_load(bench.read_text(encoding="utf-8"))
    del data["connectors"]["J1"]["type"]
    bench.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    view = labelled(bench, "type_harness_device_connector")
    labels = sheets_of(plan_bytes(view))["Labels"][3:]
    assert any(r[:1] == ["J1"] and r[4] == f"{TO_FILL} [bench:OBC (EXAMPLE):J5]" for r in labels)
