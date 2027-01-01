# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R102: the connection overview of a harness (R-OVW-01 to R-OVW-08).

The model (`hds.overview.overview`): one node per connector and per joint, the wires between
the same two nodes grouped by role class (`2 x power`, `2 x no role`) with their signals, a
many-to-many solder joint as one node; the item numbers of *used Connectors* and the connector
labels of the plan.
The layout (`hds.overview.layout`): deterministic, near end left, far end right, joints in the
middle, right angles, a label per line. The PDF (`hds.overview_pdf`): one A3 page per harness
with the pin faces, and `export --overview-pdf`, whose plan names the file in H7.

All names, part numbers and signals are EXAMPLE values, not a real design."""

from __future__ import annotations

import re
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from hds.adapter import HarnessView, load_harness, view_of
from hds.block_outputs import PAPERS, PDF_DPI, Text, image_sheet, pdf_document
from hds.cli import main
from hds.export import OVERVIEW_SUFFIX, STEP_OVERVIEW, export_harness
from hds.meta import Meta
from hds.ods import OVERVIEW_LINE, connector_label, item_numbers, used_connectors, verify_plan
from hds.overview import FAR, MIDDLE, NEAR, NO_SIGNAL, POWER, UNKNOWN, layout, overview
from hds.overview_pdf import (
    CLASS_COLOURS,
    colour_of,
    overview_drawing,
    overview_frame,
    overview_pages,
    write_overview_pdf,
)

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
DAY = date(2026, 12, 19)

HARNESS: dict[str, Any] = {
    "connectors": {
        "EGSE_A": {
            "type": "EX-MD9",
            "subtype": "male",
            "mpn": "EX-MD9P-01",
            "pn": "EX-PN-9P",
            "pins": [1, 2, 3, 4],
            "pinlabels": ["VBUS", "VBUS", "DATA", ""],
        },
        "EGSE_B": {"type": "EX-MD9", "pins": [1, 2, 3], "pinlabels": ["VBUS", "VBUS", ""]},
        "SJ1": {"type": "Solder joint", "pins": ["IN1", "IN2", "IN3", "IN4", "OUT1", "OUT2"]},
        "UNIT": {
            "type": "EX-MD15",
            "subtype": "female",
            "pn": "EX-PN-15S",
            "pins": [1, 2, 3, 4, 5, 6],
            "pinlabels": ["VBUS", "VBUS", "DATA", "", "", ""],
        },
    },
    "cables": {
        "W1": {"wirecount": 2},
        "W2": {"wirecount": 2},
        "W3": {"wirecount": 2},
        "W4": {"wirecount": 2},
        "W5": {"wirecount": 2},
        "W6": {"wirecount": 1},
    },
    "connections": [
        [{"EGSE_A": [1, 2]}, {"W1": [1, 2]}, {"SJ1": ["IN1", "IN2"]}],
        [{"EGSE_B": [1, 2]}, {"W2": [1, 2]}, {"SJ1": ["IN3", "IN4"]}],
        [{"SJ1": ["OUT1", "OUT2"]}, {"W3": [1, 2]}, {"UNIT": [1, 2]}],
        [{"EGSE_A": [3, 4]}, {"W4": [1, 2]}, {"UNIT": [3, 4]}],
        [{"EGSE_B": [3, 3]}, {"W5": [1, 2]}, {"UNIT": [5, 6]}],
        [{"EGSE_A": [4]}, {"W6": [1]}],
    ],
}
SIDECAR: dict[str, Any] = {
    "connectors": {
        "EGSE_A": {"mates_device": "EGSE", "mates_connector": "J1", "rows": "1:2 / 3:4"},
        "EGSE_B": {"mates_device": "EGSE", "mates_connector": "J2"},
        "SJ1": {"joint": True},
        "UNIT": {"mates_device": "UNIT", "mates_connector": "J5", "rows": "1:3 / 4:6"},
    },
    "pins": {"EGSE_A": {"1": {"role": "power"}, "2": {"role": "power"}}},
}


def _view(tmp_path: Path | None = None) -> HarnessView:
    path = (tmp_path / "H9.yml") if tmp_path is not None else Path("H9.yml")
    return view_of(HARNESS, Meta.from_dict(SIDECAR), None, path)


def _texts(ov_groups: Any) -> dict[tuple[str, str], set[str]]:
    out: dict[tuple[str, str], set[str]] = {}
    for g in ov_groups:
        out.setdefault((g.a, g.b), set()).add(g.text)
    return out


# ---- the model (R-OVW-01, R-OVW-02) -------------------------------------------------------------


def test_the_wires_are_grouped_by_role_class_between_the_same_two_nodes() -> None:
    ov = overview(_view())
    assert _texts(ov.groups) == {
        # one net through the joint: the role power of EGSE_A reaches EGSE_B and UNIT too
        ("EGSE_A", "SJ1"): {"2 x power"},
        ("EGSE_B", "SJ1"): {"2 x power"},
        ("SJ1", "UNIT"): {"2 x power"},
        ("EGSE_A", "UNIT"): {"2 x no role"},  # no stated role: one line, its signals under it
        ("EGSE_B", "UNIT"): {"2 x no role"},
    }
    vbus = next(g for g in ov.groups if (g.a, g.b) == ("EGSE_A", "SJ1"))
    assert vbus.wires == ("W1:1", "W1:2") and vbus.count == 2 and vbus.sub == "VBUS"
    assert vbus.details[0] == "W1:1  EGSE_A.1 – SJ1.IN1"
    data = next(g for g in ov.groups if (g.a, g.b) == ("EGSE_A", "UNIT"))
    assert data.sub == f"DATA, {NO_SIGNAL}"


def test_a_many_to_many_joint_is_one_node_in_the_middle() -> None:
    ov = overview(_view())
    sides = {n.id: n.side for n in ov.nodes}
    assert sides == {"EGSE_A": NEAR, "EGSE_B": NEAR, "SJ1": MIDDLE, "UNIT": FAR}
    joint = ov.node("SJ1")
    assert joint is not None and joint.joint
    # four inputs from two plugs and two outputs: three lines, one node
    assert len(ov.groups_of("SJ1")) == 3
    assert sum(g.count for g in ov.groups_of("SJ1")) == 6


def test_a_wire_with_an_open_end_is_named_not_drawn() -> None:
    ov = overview(_view())
    assert ov.open_wires == ("W6:1",)
    assert all("W6:1" not in g.wires for g in ov.groups)


def test_the_colour_is_the_role_class_of_the_net() -> None:
    ov = overview(_view())
    by_pair = {(g.a, g.b): g.klass for g in ov.groups}
    assert by_pair["EGSE_A", "SJ1"] == by_pair["EGSE_B", "SJ1"] == by_pair["SJ1", "UNIT"] == POWER
    assert by_pair["EGSE_B", "UNIT"] == UNKNOWN
    assert colour_of(UNKNOWN) != colour_of(POWER) == CLASS_COLOURS[POWER]
    # the pin faces: a wired pin takes the class of its net, also where no role is stated
    assert ov.pin_classes["UNIT"]["1"] == POWER and ov.pin_classes["UNIT"]["3"] == UNKNOWN


def test_the_boxes_carry_the_label_and_the_item_number_of_the_plan() -> None:
    view = _view()
    ov = overview(view)
    items = item_numbers(view)
    rows = used_connectors(view)
    for n in ov.nodes:
        assert n.item == items.get(n.id)
        if n.item is not None:
            assert n.id in rows[n.item - 1][1]  # the row of used Connectors
        if not n.joint:
            assert n.label == connector_label(view, view.connector(n.id))  # type: ignore[arg-type]
    joint = ov.node("SJ1")
    assert joint is not None and joint.item is None  # a joint without a part is no row (TPL-16)
    a = ov.node("EGSE_A")
    assert a is not None and a.label == "EX-MD9P-01 [H9:EGSE:J1]"  # R100


def test_the_item_numbers_are_the_rows_of_used_connectors() -> None:
    view = _view()
    numbers = item_numbers(view)
    assert sorted(set(numbers.values())) == list(range(1, len(used_connectors(view)) + 1))
    assert numbers["EGSE_A"] != numbers["UNIT"]


# ---- the layout (R-OVW-03) ----------------------------------------------------------------------


def test_the_layout_is_deterministic_and_reads_left_to_right() -> None:
    ov = overview(_view())
    first, second = layout(ov), layout(overview(_view()))
    assert first == second
    place = {p.node.id: p for p in first.places}
    assert place["EGSE_A"].x + place["EGSE_A"].width < place["SJ1"].x
    assert place["SJ1"].x + place["SJ1"].width < place["UNIT"].x
    assert place["EGSE_A"].x == place["EGSE_B"].x  # one column
    for r in first.routes:
        for (x0, y0), (x1, y1) in zip(r.points, r.points[1:], strict=False):
            assert x0 == pytest.approx(x1) or y0 == pytest.approx(y1)  # right angles
        assert 0 <= r.label_x <= first.width
    assert {r.group.text for r in first.routes} >= {"2 x power", "2 x no role"}


def test_the_labels_of_one_side_do_not_overlap() -> None:
    lay = layout(overview(_view()))
    ys = sorted((round(x), y) for r in lay.routes for x, y in r.labels)
    assert len(set(ys)) == len(ys)


def test_the_flatsat_harnesses_lay_out(tmp_path: Path) -> None:
    for yml in sorted(FLATSAT.glob("W*.yml")):
        view = load_harness(yml, None, FLATSAT / "config")
        lay = layout(overview(view), faces=True)
        assert lay.width > 0 and lay.height > 0
        assert len(lay.routes) == len(lay.overview.groups)


def test_the_faces_sit_beside_their_box_with_the_side_named() -> None:
    ov = overview(_view())
    lay = layout(ov, faces=True)
    place = {p.node.id: p for p in lay.places}
    a, u, b = place["EGSE_A"], place["UNIT"], place["EGSE_B"]
    assert a.face_box is not None and a.face_box[0] + a.face_box[2] < a.x  # left of a near box
    assert u.face_box is not None and u.face_box[0] > u.x + u.width  # right of a far box
    assert b.no_rows and b.face is None  # no rows: said, not guessed
    words = {s.text for s in overview_drawing(ov, lay).shapes if isinstance(s, Text)}
    assert {"Mating face, pin side", "Mating face, socket side"} <= words
    assert "Pin face: rows not given" in words
    assert {"2 x power", "VBUS", "EX-MD9P-01 [H9:EGSE:J1]", "SJ1"} <= words
    assert {str(n.item) for n in ov.nodes if not n.joint} <= words  # the item numbers
    assert "power" in words and "no role stated (dashed)" in words  # the legend by class


# ---- the PDF (R-OVW-05, R-OVW-06) ---------------------------------------------------------------


def _pages(data: bytes) -> int:
    found = re.search(rb"/Type /Pages /Kids \[[^\]]*\] /Count (\d+)", data)
    assert found is not None
    return int(found[1])


def test_the_pdf_has_one_a3_landscape_page_per_harness(tmp_path: Path) -> None:
    views = [_view(tmp_path), load_harness(FLATSAT / "W201.yml", None, FLATSAT / "config")]
    done = write_overview_pdf(views, tmp_path / "o.pdf", today=DAY, revision="abc1234")
    data = done.path.read_bytes()
    assert done.pages == 2 and _pages(data) == 2
    w_pt, h_pt = (v / 25.4 * 72 for v in PAPERS["A3"])
    boxes = re.findall(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data)
    assert len(boxes) == 2
    for w, h in boxes:
        assert float(w) == pytest.approx(w_pt, abs=1) and float(h) == pytest.approx(h_pt, abs=1)
    assert done.text_mm > 1.5  # readable on A3


def test_the_pdf_is_the_same_for_the_same_harness(tmp_path: Path) -> None:
    view = _view(tmp_path)
    a, _, title = overview_pages([view], today=DAY, revision="abc1234")
    b, _, _ = overview_pages([view], today=DAY, revision="abc1234")
    assert a == b and title.startswith("Connection overview")


def test_the_title_frame_names_harness_revision_git_and_date(tmp_path: Path) -> None:
    """The title frame of the PDF for print, on the overview too (VIS10-21): the title, the
    harness, its part number, revision, Sub-Version (VIS5-09, D2), Git revision and the date."""
    view = load_harness(FLATSAT / "W201.yml", None, FLATSAT / "config")
    frame = overview_frame(view, DAY, "abc1234")
    assert frame.title.startswith("Connection overview  ·  W201 ")
    cells = dict(frame.cells)
    assert [name for name, _ in frame.cells] == [
        "Harness",
        "Part number",
        "Revision",
        "Sub-Version",
        "Git revision",
        "Date",
    ]
    assert cells["Harness"] == "W201" and cells["Git revision"] == "abc1234"
    assert cells["Sub-Version"].startswith("SV002") and cells["Date"] == "2026-12-19"
    assert frame.company == "EXAMPLE Flatsat Team" and frame.logo is not None
    assert dict(overview_frame(view, DAY, None).cells)["Git revision"] == "not in Git"


def test_the_overview_pages_go_through_the_one_pdf_writer_of_r91() -> None:
    from PIL import Image

    image = Image.new("RGB", (300, 150), "#ffffff")
    sheet = image_sheet(image)
    assert (sheet.width_pt, sheet.height_pt) == (72.0, 36.0) and sheet.images == (image,)
    assert sheet.content == b"q 72.00 0 0 36.00 0 0 cm /Im0 Do Q"
    one = pdf_document([sheet], "T")
    assert _pages(one) == 1 and one.count(b"/Subtype /Image") == 1
    two = pdf_document([sheet, image_sheet(Image.new("RGB", (300, 150), "#000000"))], "T")
    assert _pages(two) == 2 and two.count(b"/Subtype /Image") == 2
    with pytest.raises(ValueError):
        pdf_document([], "T")
    assert PDF_DPI == 300


# ---- the export and the plan (R-OVW-06, R-OVW-07) -----------------------------------------------


def _flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    return folder / "W201.yml"


def test_the_export_writes_the_overview_only_when_asked(tmp_path: Path) -> None:
    yml = _flatsat(tmp_path)
    plain = export_harness(yml, tmp_path / "a", config_dir=yml.parent / "config")
    assert not (tmp_path / "a" / f"W201{OVERVIEW_SUFFIX}").exists()
    assert plain.ok
    steps: list[str] = []
    done = export_harness(
        yml,
        tmp_path / "b",
        config_dir=yml.parent / "config",
        overview_pdf=True,
        progress=steps.append,
    )
    pdf = tmp_path / "b" / f"W201{OVERVIEW_SUFFIX}"
    assert done.ok, (done.failed, done.plan_problems)
    assert pdf.is_file() and pdf in done.files and STEP_OVERVIEW in steps
    assert _pages(pdf.read_bytes()) == 1
    view = load_harness(yml, None, yml.parent / "config")
    plan = tmp_path / "b" / "W201.ods"
    assert verify_plan(plan, view, pdf.name) == []
    assert verify_plan(plan, view) != []  # the independent check reads the line in H7
    assert verify_plan(tmp_path / "a" / "W201.ods", view) == []


def test_the_plan_names_the_overview_in_h7(tmp_path: Path) -> None:
    from test_ods_plan import sheets_of

    from hds.ods import write_plan

    view = load_harness(FLATSAT / "W201.yml", None, FLATSAT / "config")
    path = write_plan(view, tmp_path / "W201.ods", "W201.overview.pdf")
    sheets = sheets_of(path.read_bytes())
    harness = next(rows for name, rows in sheets.items() if name == "W201")
    assert harness[6][7] == OVERVIEW_LINE.format(file="W201.overview.pdf")


def test_the_command_line_option(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    yml = _flatsat(tmp_path)
    out = tmp_path / "out"
    code = main(["export", str(yml), "--config", str(yml.parent / "config"), "-o", str(out),
                 "--overview-pdf"])  # fmt: skip
    assert code in (0, 1)
    assert (out / "W201.overview.pdf").is_file()
    assert "W201.overview.pdf" in capsys.readouterr().out
    assert main(["export", str(yml), "--check", "--overview-pdf"]) == 2


def test_the_project_export_writes_the_overview_too(tmp_path: Path) -> None:
    yml = _flatsat(tmp_path)
    for other in yml.parent.glob("W*.yml"):
        if other.name != "W201.yml":
            other.unlink()
            other.with_suffix(".meta.yaml").unlink(missing_ok=True)
    out = tmp_path / "out"
    main(["export", "--project", str(yml.parent), "-o", str(out), "--overview-pdf"])
    assert (out / "W201.overview.pdf").is_file()


def test_both_pdfs_of_one_export_and_the_old_overview(tmp_path: Path) -> None:
    """The PDF for print (R91) and the overview (R102) in one export; a later export without the
    overview warns about the old file, which its provenance no longer lists."""
    from hds.export import OLD_OVERVIEW
    from hds.provenance import provenance_path, read_provenance

    yml = _flatsat(tmp_path)
    out, config = tmp_path / "out", yml.parent / "config"
    both = export_harness(yml, out, config_dir=config, overview_pdf=True, pdf=True)
    assert both.ok, (both.failed, both.plan_problems)
    assert {out / "W201.pdf", out / f"W201{OVERVIEW_SUFFIX}"} <= set(both.files)
    assert not any("earlier export" in w for w in both.warnings)
    again = export_harness(yml, out, config_dir=config, pdf=True)
    old = OLD_OVERVIEW.format(name=f"W201{OVERVIEW_SUFFIX}", folder=out)
    assert old in again.warnings and not any("W201.pdf in" in w for w in again.warnings)
    listed = {o["file"] for o in read_provenance(provenance_path(out, "W201"))["outputs"]}
    assert "W201.pdf" in listed and f"W201{OVERVIEW_SUFFIX}" not in listed


def test_the_project_export_makes_a_missing_overview(tmp_path: Path) -> None:
    from hds.project_export import export_item, has_overview, list_project

    yml = _flatsat(tmp_path)
    out = tmp_path / "out"
    export_harness(yml, out, config_dir=yml.parent / "config")
    item = next(i for i in list_project(yml.parent, None, out).items if i.stem == "W201")
    assert not item.needed and not has_overview(item)
    assert export_item(item, config=yml.parent / "config").skipped
    done = export_item(item, config=yml.parent / "config", overview_pdf=True)
    assert not done.skipped and has_overview(item)


# ---- a harness of the size of a team template (R104: TPL-07, TPL-08, TPL-09) ---------------------
# R-TPLFIX-06 to R-TPLFIX-09. An invented harness of 7 connectors, 6 joints and 76 wires: two
# controller plugs (near) whose returns and supplies meet in two 14-in joints, four 2-in joints
# for two temperature sensors, data pairs, shields and lines with no role.


def _template_sized() -> HarnessView:
    from hds.meta import ConnectorMeta, PinMeta
    from hds.pin_rows import parse_rows
    from hds.yaml_writer import HarnessDoc

    d = HarnessDoc()
    a, b = "EX_CTRL_A", "EX_CTRL_B"
    for cid, pins, sub in ((a, "44", "male"), (b, "44", "male"), ("EX_DRIVE_1", "15", "female"),
                           ("EX_DRIVE_2", "15", "female"), ("EX_SENS_1", "9", "socket"),
                           ("EX_TEMP_1", "3", None), ("EX_TEMP_2", "3", None)):  # fmt: skip
        d.add_connector(cid, pins, type="EX-MD", subtype=sub)
    for cid, rows in ((a, "1:15 / 16:30 / 31:44"), (b, "1:15 / 16:30 / 31:44"),
                      ("EX_DRIVE_1", "1:8 / 9:15"), ("EX_DRIVE_2", "1:8 / 9:15"),
                      ("EX_SENS_1", "1:5 / 6:9")):  # fmt: skip
        d.meta.connectors[cid] = ConnectorMeta(rows=parse_rows(rows))

    def sig(cid: str, pin: int, name: str, role: str | None = None) -> None:
        d.set_signal(cid, str(pin), name)
        if role:
            d.meta.pins.setdefault(cid, {})[str(pin)] = PinMeta(role=role)

    def joint(name: str, ins: list[tuple[str, int]], outs: list[tuple[str, int]], s: str,
              role: str) -> None:  # fmt: skip
        d.add_solder_joint(len(ins), len(outs), name)
        pins = d.pins(name)
        for (c, p), j in zip(ins, [p for p in pins if p.startswith("IN")], strict=True):
            sig(c, p, s, role)
            d.add_wire((c, str(p)), (name, j))
        for (c, p), j in zip(outs, [p for p in pins if p.startswith("OUT")], strict=True):
            sig(c, p, s, role)
            d.add_wire((name, j), (c, str(p)))

    joint("SJ3", [(a, p) for p in range(30, 37)] + [(b, p) for p in range(30, 37)],
          [("EX_DRIVE_1", 15), ("EX_DRIVE_2", 15)], "RTN", "return")  # fmt: skip
    joint("SJ4", [(a, p) for p in range(20, 27)] + [(b, p) for p in range(20, 27)],
          [("EX_DRIVE_1", 14), ("EX_DRIVE_2", 14)], "VBUS", "power")  # fmt: skip
    joint("SJ1", [(a, 40), (b, 40)], [("EX_TEMP_1", 1)], "T1_PWR", "power")
    joint("SJ2", [(a, 41), (b, 41)], [("EX_TEMP_1", 2)], "T1_RTN", "ground")
    joint("SJ5", [(a, 42), (b, 42)], [("EX_TEMP_2", 1)], "T2_PWR", "power")
    joint("SJ6", [(a, 43), (b, 43)], [("EX_TEMP_2", 2)], "T2_RTN", "ground")
    for n, (c, far) in enumerate(((a, "EX_DRIVE_1"), (b, "EX_DRIVE_2")), 1):
        for k in range(1, 9):
            sig(c, k, f"D{n}_DATA_{k}", "signal")
            d.add_wire((c, str(k)), (far, str(k)), cable=f"C{n}")
        sig(c, 9, "SHIELD", "shield")
        d.add_wire((c, "9"), (far, "9"), cable=f"C{n}S")
    for k in range(4):
        sig(a, 10 + k, f"SENS_A{k + 1}")
        d.add_wire((a, str(10 + k)), ("EX_SENS_1", str(1 + k)), cable="C5")
        sig(b, 10 + k, f"SENS_B{k + 1}")
        d.add_wire((b, str(10 + k)), ("EX_SENS_1", str(5 + k)), cable="C6")
        sig(a, 15 + k, f"AUX_{k + 1}")
        d.add_wire((a, str(15 + k)), ("EX_DRIVE_1", str(10 + k)), cable="C7")
    sig(a, 14, "T1_DATA", "signal")
    d.add_wire((a, "14"), ("EX_TEMP_1", "3"))
    sig(b, 14, "T2_DATA", "signal")
    d.add_wire((b, "14"), ("EX_TEMP_2", "3"))
    assert len(list(d.wires())) == 76
    return view_of(d.data, d.meta, None, Path("EX_BIG.yml"))


def test_one_net_keeps_its_class_through_every_joint() -> None:
    ov = overview(_template_sized())
    by_node: dict[str, set[str]] = {}
    for g in ov.groups:
        for n in (g.a, g.b):
            by_node.setdefault(n, set()).add(g.klass)
    # before: a colour per signal name from a recycled palette, the same net in two colours
    assert by_node["SJ3"] == {"return"} and by_node["SJ4"] == {POWER}
    assert by_node["SJ2"] == by_node["SJ6"] == {"return"}  # ground reads as return, black
    assert ov.pin_classes["EX_DRIVE_1"]["15"] == "return"
    assert ov.pin_classes["EX_SENS_1"]["1"] == UNKNOWN  # no stated role: unknown, dashed
    assert CLASS_COLOURS[POWER] != CLASS_COLOURS["return"] != CLASS_COLOURS["signal"]
    sens = next(g for g in ov.groups if g.b == "EX_SENS_1" and g.a == "EX_CTRL_A")
    assert sens.text == "4 x no role" and sens.sub.startswith("SENS_A1, SENS_A2")


def test_a_template_sized_harness_is_grouped_labelled_and_ordered() -> None:
    ov = overview(_template_sized())
    assert [n.id for n in ov.nodes if n.side == NEAR] == ["EX_CTRL_A", "EX_CTRL_B"]
    assert len(ov.groups) <= 30  # 76 wires; before, one line per signal name (about 60)
    far = [n.id for n in ov.nodes if n.side == FAR]
    assert far.index("EX_DRIVE_1") < far.index("EX_SENS_1") < far.index("EX_DRIVE_2")
    lay = layout(ov)
    for r in lay.routes:  # a label beside every box that a line reaches
        boxes = [n for n in (r.group.a, r.group.b) if not ov.node(n).joint]  # type: ignore[union-attr]
        assert len(r.labels) == max(len(boxes), 1)
    spots = [(round(x), round(y)) for r in lay.routes for x, y in r.labels]
    assert len(set(spots)) == len(spots)


def test_the_pdf_page_is_filled_and_the_legend_is_in_columns() -> None:
    from hds.block_outputs import Line
    from hds.overview_pdf import page_aspect

    ov = overview(_template_sized())
    drawing = overview_drawing(ov, aspect=page_aspect("A3"))
    ratio = drawing.width / drawing.height
    assert page_aspect("A3") * 0.8 < ratio < page_aspect("A3") * 1.25  # the shape of the page
    legend = [s for s in drawing.shapes if isinstance(s, Line) and s.key is None]
    assert len({round(s.points[0][1]) for s in legend}) < len(legend)  # side by side
    assert any(s.dashes for s in legend)  # the unknown class is dashed in the legend too
    _, text_mm, _ = overview_pages([_template_sized()], today=DAY, revision="abc1234")
    assert text_mm > 1.5


def test_a_face_whose_insert_is_not_known_names_no_side() -> None:
    from hds.overview import INSERT_UNKNOWN, face_title

    ov = overview(_template_sized())
    sens, temp, drive = (ov.node(c) for c in ("EX_SENS_1", "EX_TEMP_1", "EX_DRIVE_1"))
    assert sens is not None and face_title(sens)[0] == "Mating face, socket side"  # "socket"
    assert drive is not None and face_title(drive)[0] == "Mating face, socket side"
    assert temp is not None and face_title(temp) == (INSERT_UNKNOWN, "EX_TEMP_1 · 3 contacts")
