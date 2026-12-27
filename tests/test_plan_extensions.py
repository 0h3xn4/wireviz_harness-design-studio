# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The sheets and columns of the harness plan that 5.3.0 asks for (REQ-OUT-06, OUT-07, OUT-10,
OUT-11, OUT-13, OUT-14, OUT-15, OUT-16, WIRE-06, PIN-03, LABEL-01, LABEL-02): Start here, Cut list,
Labels and Review; strip lengths, contact parts, crimp tools and open ends; the column Done, the
length note and the page breaks; the connector label and its format. Each one is checked by the
verifier, and a plan changed after writing is found.

All connectors, parts, tools and numbers are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from pathlib import Path

import pytest
import yaml
from test_ods_plan import sheets_of, to_fill_count
from test_ods_verify import rewrite, sub

from hds import schema
from hds.adapter import HarnessView, load_harness, view_of
from hds.config import ConfigError, label_format, load_config
from hds.diff import diff_views
from hds.drc import run_drc
from hds.drc.parts import import_parts
from hds.meta import Meta, MetaError, dump_meta
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.plan import CUT_NOTE, LENGTH_NOTE, NOT_LONGER, plan_bytes

FIX = Path(__file__).parent / "fixtures"
Row = list[str | float]

SIDECAR = {
    "connectors": {
        "J1": {
            "mates_device": "OBC (EXAMPLE)",
            "mates_connector": "J5",
            "icd_doc": "ICD-0001",
            "icd_version": "1",
            "icd_link": "ICD-0001.pdf",
            "length_to": "rear",
            "part_id": "CONN-EX-01",
            "label": "J1 TO OBC (EXAMPLE)",
        },
        "J2": {"mates_device": "PCDU (EXAMPLE)", "length_to": "face"},
    },
    "pins": {
        "J1": {
            "1": {"termination": "crimp", "contact_part": "C-EX-01"},
            "2": {"termination": "crimp", "contact_part": "C-EX-01"},
            "3": {"termination": "solder", "contact_part": "C-EX-02"},
            "4": {"termination": "crimp", "contact_part": "C-EX-03"},
        },
        "J2": {"1": {"contact_part": "C-EX-01"}},
    },
    "wires": {
        "W1": {"1": {"part_id": "WIRE-EX-01", "strip_a_mm": 4, "strip_b_mm": 5.5, "label": "W1-1"}}
    },
}
PARTS = {
    "placeholder": False,
    "parts": {
        "C-EX-01": {"crimp_tool": "TOOL-EX-01 (EXAMPLE)", "link": "C-EX-01.pdf"},
        "C-EX-02": {"crimp_tool": "TOOL-EX-02 (EXAMPLE)"},
        "C-EX-03": {"description": "contact without a tool (EXAMPLE)"},
    },
}


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    """The bench lead (EXAMPLE) with a fuller sidecar and a reviewed config folder."""
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    (tmp_path / "bench.meta.yaml").write_text(yaml.safe_dump(SIDECAR), encoding="utf-8")
    config = tmp_path / "config"
    config.mkdir()
    (config / "parts.json").write_text(json.dumps(PARTS), encoding="utf-8")
    return tmp_path / "bench.yml"


def view_of_bench(bench: Path, label_format: str | None = None) -> HarnessView:
    config = bench.parent / "config"
    if label_format is not None:
        plan = {"placeholder": False, "label_format": label_format}
        (config / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return load_harness(bench, None, config)


def body(rows: list[Row], first: int = 3) -> list[Row]:
    return rows[first:]


def block(rows: list[Row], cid: str) -> list[Row]:
    start = next(i for i, r in enumerate(rows) if r and str(r[0]).startswith(cid + " · "))
    out = []
    for r in rows[start + 1 :]:
        if len(r) == 1 and " · " in str(r[0]):
            break
        out.append(r)
    return out


OPEN = {  # one cable with a loose shield end, from the WireViz example ex01 style
    "connectors": {"X1": {"pincount": 2, "pinlabels": ["A", "GND"]}, "X2": {"pincount": 1}},
    "cables": {"C1": {"wirecount": 1, "shield": True, "length": 1, "colors": ["RD"]}},
    "connections": [[{"X1": [1]}, {"C1": [1]}, {"X2": [1]}], [{"X1": [2]}, {"C1": ["s"]}]],
}


# ---- config and sidecar: strict fields ----------------------------------------------------------


def test_the_connector_label_is_a_strict_sidecar_field() -> None:
    meta = Meta.from_dict({"connectors": {"J1": {"label": "J1 (EXAMPLE)"}}})
    assert meta.connector("J1").label == "J1 (EXAMPLE)"
    assert meta.to_dict() == {"connectors": {"J1": {"label": "J1 (EXAMPLE)"}}}
    with pytest.raises(MetaError, match="connectors.J1.label: give a text"):
        Meta.from_dict({"connectors": {"J1": {"label": ["a", "b"]}}})


@pytest.mark.parametrize(
    "data, message",
    [
        ({"label_format": "standard"}, "label_format: give one of sidecar .*, harness_device"),
        ({"label_format": 1}, "label_format: give one of"),
        ({"labels": "sidecar"}, "labels: unknown key"),
    ],
)
def test_plan_json_is_strict(tmp_path: Path, data: dict[str, object], message: str) -> None:
    (tmp_path / "plan.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_config(tmp_path)


@pytest.mark.parametrize("tool", [12, "", "  ", ["T"]])
def test_the_crimp_tool_of_a_part_is_a_text(tmp_path: Path, tool: object) -> None:
    parts = {"parts": {"C-EX-01": {"crimp_tool": tool}}}
    (tmp_path / "parts.json").write_text(json.dumps(parts), encoding="utf-8")
    with pytest.raises(ConfigError, match=r"parts.C-EX-01.crimp_tool: give a text"):
        load_config(tmp_path)


def test_the_label_format_is_opt_in(tmp_path: Path) -> None:
    assert label_format(load_config(None)) == ""  # the default: typed label, else MPN (R100)
    path = tmp_path / "plan.json"
    path.write_text('{"placeholder": true, "label_format": "harness_device_connector"}')
    assert label_format(load_config(tmp_path)) == ""  # not reviewed: not used
    path.write_text('{"placeholder": false, "label_format": "harness_device_connector"}')
    assert label_format(load_config(tmp_path)) == "harness_device_connector"


def test_the_parts_import_reads_a_crimp_tool_column(tmp_path: Path) -> None:
    src = tmp_path / "parts.csv"
    src.write_text("Part ID,Description,Crimp tool\nC-EX-01,Contact (EXAMPLE),TOOL-EX-01\n")
    import_parts(src, tmp_path / "config")
    parts = json.loads((tmp_path / "config" / "parts.json").read_text(encoding="utf-8"))
    assert parts["parts"]["C-EX-01"]["crimp_tool"] == "TOOL-EX-01"
    assert load_config(tmp_path / "config").file("parts").usable


# ---- Start here (REQ-OUT-06, REQ-OUT-10) --------------------------------------------------------


def test_start_here_lists_the_open_items(bench: Path) -> None:
    view = view_of_bench(bench)
    data = plan_bytes(view)
    sheets = sheets_of(data)
    rows = body(sheets["Start here"])
    assert rows[0] == ["Ends not decided", 0.0]
    assert rows[1] == ["Parts without a wire", 0.0]
    fill = to_fill_count(data, skip=("Start here",))  # a formula cell copies one: not counted
    assert [r[0] for r in rows[2:4]] == [
        "Values to fill in for manufacture",
        "Other values to fill in",
    ]
    assert rows[2][1] + rows[3][1] == float(fill)
    assert str(rows[3][2]).startswith("Cover ")
    assert ", Production " in str(rows[2][2])
    report = run_drc(view)
    counts = [r[1] for r in rows[4:]]
    assert counts == [
        len(report.errors),
        len(report.warnings),
        len(report.waived),
        len(report.ignored_waivers),
        len(report.not_checked),
    ]
    assert [r[0] for r in rows[4:]] == [
        "Open errors", "Open warnings", "Waived warnings", "Waivers without effect",
        "Not checked",
    ]  # fmt: skip
    assert not any("release" in str(c).lower() for r in rows for c in r)


def test_an_open_end_is_an_end_not_decided_and_named_in_every_sheet() -> None:
    view = view_of(OPEN)
    sheets = sheets_of(plan_bytes(view))
    assert body(sheets["Start here"])[0] == ["Ends not decided", 1.0, "C1:s end B"]
    bom = sheets["BOM"]
    i = bom.index(["Open ends (a wire end on no connector); not in the WireViz BOM"])
    assert bom[i + 1][1:3] == ["Open end", 1.0] and bom[i + 1][4] == "C1:s end B"
    labels = body(sheets["Labels"])
    assert ["C1:s", "wire", "B", "open end", TO_FILL] in labels
    cut = body(sheets["Cut list"], 4)
    assert next(r for r in cut if r[0] == "C1:s")[7] == "open end"  # Length to (B)


# ---- Production and Cut list (REQ-OUT-13, REQ-OUT-14, REQ-WIRE-06) ------------------------------


def test_production_has_strip_lengths_done_and_the_splices_last(bench: Path) -> None:
    rows = sheets_of(plan_bytes(view_of_bench(bench)))["Production"]
    head = rows[3]
    assert head[-3:] == ["Shield end (far end)", "Strip (here) [mm]", "Done"]
    assert head[8] == "Length [mm] (end to end)" and rows[1] == [LENGTH_NOTE]
    j1, j2 = block(rows, "J1"), block(rows, "J2")
    assert j1[0][2] == "W1:1" and j1[0][14] == 4.0  # strip A at the from end
    assert next(r for r in j2 if r[2] == "W1:1")[14] == 5.5  # strip B at the to end
    assert next(r for r in j1 if r[2] == "W2:1")[14] == TO_FILL
    assert all(len(r) <= 15 for r in j1)  # Done stays empty, to tick by hand
    bands = [str(r[0]) for r in rows[4:] if len(r) == 1]
    assert [b.split(" · ")[1] for b in bands] == ["connector", "connector", "splice"]


def test_the_cut_list_has_one_row_per_wire(bench: Path) -> None:
    view = view_of_bench(bench)
    rows = sheets_of(plan_bytes(view))["Cut list"]
    assert rows[1] == [CUT_NOTE] and CUT_NOTE.startswith(LENGTH_NOTE)
    assert rows[3] == [
        "Wire", "Cable", "Colour", "Colour name", "Gauge", "Length [mm] (end to end)",
        "Length to (A)", "Length to (B)", "Cut length [mm] (rear to rear)", "Strip A [mm]",
        "Strip B [mm]", "From (A)", "To (B)", "Label",
    ]  # fmt: skip
    data = body(rows, 4)
    assert sorted(r[0] for r in data) == sorted(w.id for w in view.wires())
    w1 = next(r for r in data if r[0] == "W1:1")
    assert w1 == [  # J2 is measured to its face and has no depth: no cut length
        "W1:1", "W1", "RD", "red", "0.5 mm²", 1200.0, "rear", "face", TO_FILL, 4.0, 5.5,
        "J1.1", "J2.1", "W1-1",
    ]  # fmt: skip
    c1 = next(r for r in data if r[0] == "C1:1")
    assert c1[9:11] == [TO_FILL, TO_FILL]


def cut_lengths(harness: dict[str, object], sidecar: dict[str, object]) -> dict[str, object]:
    """The column Cut length [mm] (rear to rear) of each wire, by wire."""
    rows = sheets_of(plan_bytes(view_of(harness, Meta.from_dict(sidecar))))["Cut list"]
    col = rows[3].index("Cut length [mm] (rear to rear)")
    return {str(r[0]): r[col] for r in rows[4:]}


def lead(length: object, unit: str | None = "m") -> dict[str, object]:
    """One wire from J1 to J2 (EXAMPLE)."""
    cable: dict[str, object] = {"wirecount": 1, "length": length, "colors": ["RD"]}
    if unit is not None:
        cable["length_unit"] = unit
    return {
        "connectors": {"J1": {"pincount": 1}, "J2": {"pincount": 1}},
        "cables": {"W1": cable},
        "connections": [[{"J1": [1]}, {"W1": [1]}, {"J2": [1]}]],
    }


REAR = {"length_to": "rear"}
FACE = {"length_to": "face", "depth_mm": 12.5}  # EXAMPLE depth


@pytest.mark.parametrize(
    "length, unit, j1, j2, want",
    [
        (1.2, "m", REAR, REAR, 1200),  # nothing to take off; in mm
        (1.2, "m", REAR, FACE, 1187.5),  # 1.2 m - 12.5 mm
        (1.2, "m", {"length_to": "face", "depth_mm": 10}, FACE, 1177.5),
        (0.3, "m", FACE, FACE, 275),  # exact decimals: not 274.99999999999997
        (300, "mm", FACE, REAR, 287.5),
        (30, "cm", FACE, REAR, 287.5),
        (2, "ft", REAR, REAR, "2 ft"),  # no depth: any unit, as written
        (2, "ft", FACE, REAR, TO_FILL),  # no mm in a foot here: nothing is guessed
        (0.02, "m", FACE, FACE, NOT_LONGER),
        (1.2, "m", REAR, {"length_to": "face"}, TO_FILL),  # depth-missing
        (1.2, "m", REAR, {"depth_mm": 12.5}, TO_FILL),  # the point is not known
        (0, "m", REAR, REAR, TO_FILL),  # no length
    ],
)
def test_the_cut_length_takes_the_depth_of_each_face_end_off(
    length: float, unit: str, j1: dict[str, object], j2: dict[str, object], want: object
) -> None:
    assert cut_lengths(lead(length, unit), {"connectors": {"J1": j1, "J2": j2}}) == {"W1:1": want}


def test_an_open_end_takes_nothing_off() -> None:
    harness = {
        "connectors": {"J1": {"pincount": 1}},
        "cables": {"W1": {"wirecount": 1, "length": 1, "length_unit": "m"}},
        "connections": [[{"J1": [1]}, {"W1": [1]}]],
    }
    assert cut_lengths(harness, {"connectors": {"J1": FACE}}) == {"W1:1": 987.5}


def test_the_verifier_checks_the_cut_length(bench: Path, tmp_path: Path) -> None:
    sidecar = {**SIDECAR, "connectors": {**SIDECAR["connectors"]}}
    sidecar["connectors"]["J2"] = {**SIDECAR["connectors"]["J2"], "depth_mm": 12.5}
    bench.with_name("bench.meta.yaml").write_text(yaml.safe_dump(sidecar), encoding="utf-8")
    view = view_of_bench(bench)
    rows = sheets_of(plan_bytes(view))["Cut list"]
    assert next(r for r in rows if r[0] == "W1:1")[8] == 1187.5
    assert not any(f.rule_id == "depth-missing" for f in run_drc(view).findings)
    out = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(out, view) == []
    sidecar["connectors"]["J2"]["depth_mm"] = 20
    bench.with_name("bench.meta.yaml").write_text(yaml.safe_dump(sidecar), encoding="utf-8")
    problems = verify_plan(out, view_of_bench(bench))
    assert any(p.startswith("Cut list I") and "1187.5" in p for p in problems), problems


# ---- BOM and Pinout (REQ-OUT-07, REQ-PIN-03) ----------------------------------------------------


def test_contact_parts_are_bom_lines_beside_the_wireviz_bom(bench: Path) -> None:
    view = view_of_bench(bench)
    bom = sheets_of(plan_bytes(view))["BOM"]
    entries = view.harness.bom()
    assert [r[0] for r in bom[3 : 3 + len(entries)]] == [float(e["id"]) for e in entries]
    i = 3 + len(entries)
    assert bom[i] == ["Contact parts of the sidecar (contact_part); not in the WireViz BOM"]
    assert bom[i + 1 : i + 4] == [
        ["", "Contact part C-EX-01", 3.0, "", "J1.1, J1.2, J2.1"],
        ["", "Contact part C-EX-02", 1.0, "", "J1.3"],
        ["", "Contact part C-EX-03", 1.0, "", "J1.4"],
    ]
    assert len(bom) == i + 4  # no open end in the bench lead


def test_the_pinout_shows_the_crimp_tool_of_the_contact_part(bench: Path) -> None:
    rows = sheets_of(plan_bytes(view_of_bench(bench)))["Pinout"]
    assert rows[2][7:9] == ["Contact part", "Crimp tool"]
    j1 = block(rows, "J1")
    assert [r[7:9] for r in j1] == [
        ["C-EX-01", "TOOL-EX-01 (EXAMPLE)"],
        ["C-EX-01", "TOOL-EX-01 (EXAMPLE)"],
        ["C-EX-02", ""],  # soldered: no crimp tool
        ["C-EX-03", TO_FILL],  # the part has no tool
    ]
    j2 = block(rows, "J2")
    assert j2[1][7:9] == [TO_FILL, TO_FILL]  # no contact part


def test_a_placeholder_parts_file_gives_no_crimp_tool(bench: Path) -> None:
    parts = bench.parent / "config" / "parts.json"
    parts.write_text(json.dumps({**PARTS, "placeholder": True}), encoding="utf-8")
    rows = sheets_of(plan_bytes(view_of_bench(bench)))["Pinout"]
    assert block(rows, "J1")[0][7:9] == ["C-EX-01", TO_FILL]


# ---- Labels (REQ-LABEL-01, REQ-LABEL-02) --------------------------------------------------------


def test_the_labels_sheet_in_the_sidecar_format(bench: Path) -> None:
    sheets = sheets_of(plan_bytes(view_of_bench(bench, "sidecar")))
    rows = sheets["Labels"]
    assert rows[2] == ["Item", "Kind", "End", "At", "Label"]
    data = body(rows)
    assert data[:4] == [
        ["bench", "harness", "", "", TO_FILL],
        ["bench", "harness kind", "", "", TO_FILL],
        ["J1", "connector", "", "", "J1 TO OBC (EXAMPLE)"],
        ["J2", "connector", "", "", TO_FILL],
    ]
    assert ["W1:1", "wire", "A", "J1.1", "W1-1"] in data
    assert ["W1:1", "wire", "B", "J2.1", "W1-1"] in data
    assert not any(r[0] == "S1" for r in data)  # a splice has no label
    j1 = next(str(r[0]) for r in sheets["Production"] if str(r[0]).startswith("J1 · "))
    j2 = next(str(r[0]) for r in sheets["Production"] if str(r[0]).startswith("J2 · "))
    assert j1.endswith(" · label: J1 TO OBC (EXAMPLE)") and "label:" not in j2


def test_the_harness_device_connector_format(bench: Path) -> None:
    sheets = sheets_of(plan_bytes(view_of_bench(bench, "harness_device_connector")))
    data = body(sheets["Labels"])
    assert data[2:4] == [
        ["J1", "connector", "", "", "bench:OBC (EXAMPLE):J5"],
        ["J2", "connector", "", "", f"bench:PCDU (EXAMPLE):{TO_FILL}"],
    ]
    assert ["W1:1", "wire", "A", "J1.1", "W1-1"] in data  # a wire label stays as it is
    heads = [str(r[0]) for r in sheets["Pinout"] if " · label: " in str(r[0])]
    assert [h.split(" · label: ")[1].split(" · ")[0] for h in heads] == [
        "bench:OBC (EXAMPLE):J5",
        f"bench:PCDU (EXAMPLE):{TO_FILL}",
    ]


def test_a_connector_that_plugs_into_nothing_gets_harness_and_id(bench: Path) -> None:
    sidecar = {**SIDECAR, "connectors": {"J1": SIDECAR["connectors"]["J1"]}}
    bench.with_name("bench.meta.yaml").write_text(yaml.safe_dump(sidecar), encoding="utf-8")
    data = body(sheets_of(plan_bytes(view_of_bench(bench, "harness_device_connector")))["Labels"])
    assert data[3] == ["J2", "connector", "", "", "bench:J2"]


def test_the_harness_label_is_a_strict_sidecar_field() -> None:
    meta = Meta.from_dict({"harness": {"label": "W001 (EXAMPLE)"}, "connectors": {}})
    assert meta.harness.label == "W001 (EXAMPLE)"
    assert meta.to_dict() == {"harness": {"label": "W001 (EXAMPLE)"}}
    assert dump_meta(meta).startswith("harness:")
    assert Meta.from_dict({"harness": None}).to_dict() == {}
    with pytest.raises(MetaError, match="harness.label: give a text"):
        Meta.from_dict({"harness": {"label": ["a", "b"]}})
    with pytest.raises(MetaError, match="harness.colour: unknown field"):
        Meta.from_dict({"harness": {"colour": "RD"}})
    with pytest.raises(MetaError, match="harness: give a mapping"):
        Meta.from_dict({"harness": "W001"})
    node = schema.meta_schema()["properties"]["harness"]
    assert (
        list(node["properties"]) == ["label", "kind", "implements", "reqs", "fields"]
        and node["additionalProperties"] is False
    )


def test_the_labels_sheet_gives_the_harness_label(bench: Path, tmp_path: Path) -> None:
    side = bench.with_name("bench.meta.yaml")
    old = load_harness(bench)
    sidecar = {"harness": {"label": "BENCH LEAD (EXAMPLE)"}, **SIDECAR}
    side.write_text(yaml.safe_dump(sidecar), encoding="utf-8")
    view = view_of_bench(bench)
    data = body(sheets_of(plan_bytes(view))["Labels"])
    assert data[0] == ["bench", "harness", "", "", "BENCH LEAD (EXAMPLE)"]
    out = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(out, view) == []
    sidecar["harness"]["label"] = "OTHER LEAD (EXAMPLE)"
    side.write_text(yaml.safe_dump(sidecar), encoding="utf-8")
    problems = verify_plan(out, view_of_bench(bench))
    assert any(p.startswith("Labels E4: expected 'OTHER LEAD") for p in problems), problems
    changes = diff_views(old, view, "old", "new").changes
    assert [(c.kind, c.change) for c in changes if c.kind == "sidecar harness"] == [
        ("sidecar harness", "added")
    ]


# ---- Review (REQ-OUT-16) ------------------------------------------------------------------------


def test_the_review_sheet(bench: Path) -> None:
    view = view_of_bench(bench)
    plan = plan_bytes(view)
    sheets = sheets_of(plan)
    rows = sheets["Review"]
    assert rows[2] == ["Kind", "Item", "Rule", "Requirement", "Text"]
    data = body(rows)
    report = run_drc(view)
    kinds = [r[0] for r in data]
    assert kinds.count("not checked") == len(report.not_checked)
    assert kinds.count("waived") == len(report.waived)
    assert kinds.count("error") + kinds.count("warning") == len(report.findings)
    # the cells to fill in, one row per sheet and column heading (LAG-08)
    fill = [r for r in data if r[0] == "values to fill in"]
    assert sum(int(str(r[4]).rsplit(": ", 1)[1].split()[0]) for r in fill) == to_fill_count(plan)
    assert fill[0][1:] == ["Cover F2", "", "", "Doc.-No.: 1 cell"]  # the 5.3 layout first
    fill = [r for r in fill if str(r[1]).startswith("Production ")]
    production = sheets["Production"]
    r, c = next(
        (r, c)
        for r in range(4, len(production))
        for c, v in enumerate(production[r])
        if v == TO_FILL
    )
    col = "ABCDEFGHIJKLMNOP"[c]
    assert str(fill[0][1]).startswith(f"Production {col}{r + 1}")
    rows = [k for k in range(4, len(production)) if production[k][c : c + 1] == [TO_FILL]]
    assert str(fill[0][4]) == f"{production[3][c]}: {len(rows)} cell{'s' * (len(rows) > 1)}"
    sources = [r for r in data if r[0] == "source"]
    assert ["source", "J1", "", "", "ICD: ICD-0001 version 1, link: ICD-0001.pdf"] in [
        [*r[:2], "", "", r[4]] for r in sources
    ]
    texts = {r[1]: r[4] for r in sources}
    assert texts["C-EX-01"] == "part link: C-EX-01.pdf"
    assert texts["C-EX-02"] == f"part link: {TO_FILL}"
    assert texts["WIRE-EX-01"] == "part: not in a reviewed config/parts.json"
    # no release entry: only the open cell of Release on the Cover (5.3 layout) names it
    assert not any("release" in str(c).lower() for r in data if r[1] != "Cover F4" for c in r)


def test_a_waived_finding_shows_its_reason() -> None:
    view = load_harness(FIX.parent.parent / "src" / "hds" / "examples" / "waived_lead.yml")
    data = body(sheets_of(plan_bytes(view))["Review"])
    waived = [r for r in data if r[0] == "waived"]
    assert waived and all("Waived because: " in str(r[4]) for r in waived)


# ---- page breaks (REQ-OUT-15) -------------------------------------------------------------------


def big(n: int = 8, pins: int = 30) -> dict[str, object]:
    """n connectors of `pins` pins each, wired one to the next (EXAMPLE)."""
    ids = [f"J{i}" for i in range(1, n + 1)]
    data: dict[str, object] = {
        "connectors": {c: {"pincount": pins} for c in ids},
        "cables": {f"W{i}": {"wirecount": pins, "length": 1} for i in range(1, n)},
        "connections": [
            [{ids[i - 1]: list(range(1, pins + 1))}, {f"W{i}": list(range(1, pins + 1))},
             {ids[i]: list(range(1, pins + 1))}]
            for i in range(1, n)
        ],
    }  # fmt: skip
    return data


def test_a_block_that_does_not_fit_starts_a_page(tmp_path: Path) -> None:
    view = view_of(big())
    out = write_plan(view, tmp_path / "big.ods")
    rows = sheets_of(out.read_bytes())["Production"]
    content = zipfile.ZipFile(out).read("content.xml").decode("utf-8")
    assert 'fo:break-before="page"' in content
    production = content[content.index('table:name="Production"') :]
    production = production[: production.index("</table:table>")]
    row_xml = production.split("<table:table-row")[1:]
    # the row styles that start a page (a row of wrapped cells has a row style for its
    # height too, CHK-C01)
    paged = set(
        re.findall(r'style:name="(ro[0-9]+)" style:family="table-row">'
                   r'<style:table-row-properties fo:break-before="page"', content)
    )  # fmt: skip
    breaks = [
        i
        for i, r in enumerate(row_xml)
        if (m := re.match(r' table:style-name="(ro[0-9]+)"', r)) and m.group(1) in paged
    ]
    assert breaks and all(len(rows[i]) == 1 and " · connector · " in rows[i][0] for i in breaks)
    assert verify_plan(out, view) == []
    small = write_plan(load_harness(FIX / "bench.yml"), tmp_path / "small.ods")
    text = zipfile.ZipFile(small).read("content.xml").decode("utf-8")
    sheet = text[text.index('table:name="Production"') :]
    sheet = sheet[: sheet.index("</table:table>")]
    paged = re.findall(
        r'style:name="(ro[0-9]+)" style:family="table-row">'
        r'<style:table-row-properties fo:break-before="page"',
        text,
    )
    assert not any(f'table:style-name="{name}"' in sheet for name in paged)  # one page


def _break_row_style(path: Path) -> str:
    """The row style of a page break without a height of its own (rows of wrapped cells have
    row styles too, VIS4-12)."""
    text = zipfile.ZipFile(path).read("content.xml").decode("utf-8")
    found = re.search(
        r'style:name="(ro[0-9]+)" style:family="table-row"><style:table-row-properties '
        r'fo:break-before="page" style:use-optimal-row-height="true"/>',
        text,
    )
    assert found is not None
    return found.group(1)


def test_a_moved_or_removed_page_break_is_found(tmp_path: Path) -> None:
    view = view_of(big())
    out = write_plan(view, tmp_path / "big.ods")
    style = _break_row_style(out)
    rewrite(
        out,
        "content.xml",
        sub(f'<table:table-row table:style-name="{style}">', "<table:table-row>"),
    )
    assert any("starts a page before the rows" in p for p in verify_plan(out, view))
    out = write_plan(view, tmp_path / "big2.ods")
    rewrite(
        out,
        "content.xml",
        sub(r"(table:name=\"Cut list\".*?)<table:table-row>(<table:table-cell)",
            rf'\1<table:table-row table:style-name="{style}">\2'),
    )  # fmt: skip
    assert any(p.startswith("Cut list: starts a page") for p in verify_plan(out, view))


# ---- the verifier finds a changed plan ----------------------------------------------------------


@pytest.mark.parametrize(
    "change, message",
    [
        (sub(r">TOOL-EX-01 \(EXAMPLE\)<", ">TOOL-EX-99<"), "Pinout I"),
        (  # the harness sheet of the 5.3 layout shows the label too (R100)
            sub(r'(table:name="Labels".*?)>J1 TO OBC \(EXAMPLE\)<', r"\1>J1 TO PCDU<"),
            "Labels E6",
        ),
        (sub(r">Contact part C-EX-02<", ">Contact part C-EX-09<"), "BOM B"),
        (sub(r'office:value="5.5"><text:p>5.5<', 'office:value="7"><text:p>7<'), "Production O"),
        (
            sub(
                r'(table:name="Cut list".*?)office:value="5.5"><text:p>5.5<',
                r'\1office:value="7"><text:p>7<',
            ),
            "Cut list K",
        ),
        (sub(r">Ends not decided<", ">Ends decided<"), "Start here A4"),
        (sub(r">values to fill in<", ">values given<"), "Review A"),
        (sub(r">part link: C-EX-01.pdf<", ">part link: other.pdf<"), "Review E"),
        (sub(r">Strip \(here\) \[mm\]<", ">Strip [mm]<"), "Production O4"),
        (sub(r">Done<", ">OK<"), "Production P4"),
        (sub(r">Lengths are in mm. Length: the cable", ">The cable"), "Production A2"),
    ],
)
def test_a_changed_cell_of_a_new_sheet_or_column_is_found(
    bench: Path, tmp_path: Path, change: object, message: str
) -> None:
    view = view_of_bench(bench)
    out = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(out, view) == []
    rewrite(out, "content.xml", change)  # type: ignore[arg-type]
    assert any(p.startswith(message) for p in verify_plan(out, view)), verify_plan(out, view)


def test_a_changed_count_on_start_here_is_found(bench: Path, tmp_path: Path) -> None:
    view = view_of_bench(bench)
    out = write_plan(view, tmp_path / "bench.ods")
    rewrite(
        out,
        "content.xml",
        sub(r'(>Other values to fill in</text:p></table:table-cell><table:table-cell[^>]*'
            r'office:value=")\d+', r"\g<1>1"),
    )  # fmt: skip
    assert any(p.startswith("Start here B7: expected") for p in verify_plan(out, view))


def test_a_plan_of_another_label_format_is_found(bench: Path, tmp_path: Path) -> None:
    out = write_plan(view_of_bench(bench), tmp_path / "bench.ods")
    problems = verify_plan(out, view_of_bench(bench, "harness_device_connector"))
    assert any("expected 'bench:OBC (EXAMPLE):J5'" in p for p in problems), problems
    assert any("label: bench:OBC (EXAMPLE):J5" in p for p in problems)


def test_a_new_finding_of_the_rules_is_found_on_review(bench: Path, tmp_path: Path) -> None:
    view = view_of_bench(bench)
    out = write_plan(view, tmp_path / "bench.ods")
    (bench.parent / "config" / "segregation.json").write_text(
        '{"placeholder": false, "power_return_gap_pins": 1}', encoding="utf-8"
    )
    problems = verify_plan(out, view_of_bench(bench))
    assert any(p.startswith(("Review ", "Start here ")) for p in problems), problems


@pytest.mark.parametrize("yml", ["power_lead", "signal_pair", "splice_ground", "waived_lead"])
def test_the_example_plans_verify_with_their_config(yml: str, tmp_path: Path) -> None:
    folder = FIX.parent.parent / "src" / "hds" / "examples"
    view = load_harness(folder / f"{yml}.yml", None, folder / "config")
    assert label_format(view.config) == "harness_device_connector"
    out = write_plan(view, tmp_path / f"{yml}.ods")
    assert verify_plan(out, view) == []
    labels = body(sheets_of(out.read_bytes())["Labels"])
    assert all(str(r[4]).startswith(f"{yml}:") for r in labels if r[1] == "connector")


# ---- the documents name the sheets and columns of the plan ------------------------------------


def test_the_cli_doc_lists_each_sheet_in_order_and_the_new_columns() -> None:
    from hds.ods import plan, verify

    text = (FIX.parent.parent / "docs" / "CLI.md").read_text(encoding="utf-8")
    part = text[
        text.index("## harness-design-studio plan") : text.index("## harness-design-studio export")
    ]
    listed = [m for m in re.findall(r"^\| `([^`]+)` \|", part, flags=re.MULTILINE)]
    assert [x for x in listed if x in plan.SHEETS] == list(plan.SHEETS) == list(verify.SHEETS)
    word = ["eight", "nine", "ten", "eleven"][len(plan.SHEETS) - 8]
    assert f"the plan has the {word} work sheets" in part
    for name in ("Cover", "Change_Register", "<harness>", "Notes", "CON_<device>-<connector>"):
        assert f"| `{name}` |" in part, name
    for name in (
        "Strip (here) [mm]",
        "Done",
        "Crimp tool",
        plan.ENDS_NOT_DECIDED,
        plan.NOT_WIRED,
        plan.VALUES_FOR_MAKING,
        plan.OTHER_VALUES,
        plan.LENGTH,
        plan.CUT_LENGTH,
        *plan.TEST_HEAD,
    ):
        assert f"`{name}`" in part, name
