# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The team's own fields of the harnesses (roadmap R74): `harness_fields` in
`config/types.json` (name, unit, text or number, the harness kinds that have it), the values
under `harness.fields` in the sidecar, a rename or removal carried through the sidecars, and the
columns of the status table (`drc --project`), the project report and the cover of the plan.
No value is invented or judged (rule 5); the WireViz `.yml` never changes (rule 3). Each test
fails on 6.28.0 (no harness fields). All values are EXAMPLE data. R-FLD-30 to R-FLD-37."""

from __future__ import annotations

import csv
import io
import json
import shutil
from pathlib import Path

import jsonschema
import pytest
import yaml
from test_plan53 import cells_of, text

from hds import types_edit
from hds.adapter import load_harness
from hds.meta import HarnessMeta, MetaError, dump_meta, load_meta, meta_from_text
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.project_report import read_report
from hds.project_status import COLUMNS, read_status, status_ods, write_status
from hds.schema import meta_schema
from hds.vocabulary import (
    HarnessField,
    TypesError,
    dump_types,
    from_dict,
    load_types,
    remove,
    rename,
    types_json_schema,
    with_harness_fields,
)
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures" / "plan53"
FIELDS = [
    {"name": "Serial number"},
    {"name": "Test house", "kinds": ["EM", "Vibration"]},
    {"name": "Mass measured", "unit": "g", "kind": "number"},
]
TYPES = {
    "harness_kinds": {"Vibration": {"name": "vibration test harness"}},
    "harness_fields": FIELDS,
}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A folder with two harnesses (link: kind EM, with values; other: kind FM, none) and a
    config folder that lists the harness fields."""
    out = tmp_path / "project"
    out.mkdir()
    for name in ("link.yml", "link.meta.yaml"):
        shutil.copy(FIX / name, out / name)
    meta = out / "link.meta.yaml"
    body = meta.read_text(encoding="utf-8")
    old = 'harness: {label: "W101 EXAMPLE", kind: EM}'
    assert old in body
    meta.write_text(
        body.replace(
            old,
            "# the harness of the EXAMPLE\n"
            'harness: {label: "W101 EXAMPLE", kind: EM,\n'
            "  fields: {Serial number: SN-0042, Mass measured: 412.5}}  # measured on the bench",
        ),
        encoding="utf-8",
    )
    shutil.copy(FIX / "link.yml", out / "other.yml")
    (out / "other.meta.yaml").write_text("harness: {kind: FM}\n", encoding="utf-8")
    (out / "config").mkdir()
    (out / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    return out


# ---- config/types.json -----------------------------------------------------------------------
def test_the_harness_fields_are_read_in_order_with_their_kinds() -> None:
    types = from_dict(TYPES)
    assert types.harness_fields == (
        HarnessField("Serial number"),
        HarnessField("Test house", kinds=("EM", "Vibration")),
        HarnessField("Mass measured", "g", True),
    )
    assert [f.name for f in types.fields_of_kind("EM")] == [
        "Serial number",
        "Test house",
        "Mass measured",
    ]
    assert [f.name for f in types.fields_of_kind("FM")] == ["Serial number", "Mass measured"]
    assert [f.name for f in types.fields_of_kind(None)] == ["Serial number", "Mass measured"]
    assert types.harness_fields[2].label == "Mass measured [g]"
    # written back the same, and nothing without them (old files unchanged)
    assert json.loads(dump_types(types))["harness_fields"] == FIELDS
    assert "harness_fields" not in json.loads(dump_types(from_dict({})))
    jsonschema.validate(json.loads(dump_types(types)), types_json_schema())


@pytest.mark.parametrize(
    ("raw", "words"),
    [
        ({"harness_fields": {"name": "A"}}, "give a list of fields"),
        ({"harness_fields": [{"name": "A", "sum": True}]}, "unknown key"),
        ({"harness_fields": [{"name": "A", "colour": "red"}]}, "unknown key"),
        ({"harness_fields": [{"unit": "g"}]}, "give the name of the field"),
        ({"harness_fields": [{"name": "A"}, {"name": "A"}]}, "a field A already"),
        ({"harness_fields": [{"name": "A", "kinds": ["PFM"]}]}, "PFM is no harness kind"),
        ({"harness_fields": [{"name": "A", "kinds": "FM"}]}, "give a list of harness kinds"),
        ({"harness_fields": [{"name": "A", "kinds": ["FM", "FM"]}]}, "in the list twice"),
        ({"harness_fields": [{"name": "A", "kind": "date"}]}, "give text or number"),
    ],
)
def test_a_wrong_harness_field_is_refused_with_its_place(raw: object, words: str) -> None:
    with pytest.raises(TypesError, match=words) as exc:
        from_dict(raw)
    assert "harness_fields" in str(exc.value)


def test_a_rename_or_removal_of_a_kind_carries_into_the_field_kinds() -> None:
    types = from_dict(TYPES)
    renamed = rename(types, "harness_kinds", "Vibration", "Shaker")
    assert renamed.harness_fields[1].kinds == ("EM", "Shaker")
    model = rename(types, "models", "EM", "EQM")
    assert model.harness_fields[1].kinds == ("EQM", "Vibration")
    # an own kind goes: it leaves the list; a field of only that kind goes with it
    one = with_harness_fields(types, [HarnessField("Shaker log", kinds=("Vibration",))])
    assert remove(one, "harness_kinds", "Vibration").harness_fields == ()
    assert remove(types, "harness_kinds", "Vibration").harness_fields[1].kinds == ("EM",)
    # a shipped kind is only hidden: it is still a kind, and keeps its fields
    assert remove(types, "models", "EM").harness_fields[1].kinds == ("EM", "Vibration")
    with pytest.raises(TypesError, match="no harness kind"):
        with_harness_fields(types, [HarnessField("X", kinds=("PFM",))])
    with pytest.raises(TypesError, match="twice"):
        with_harness_fields(types, [HarnessField("X"), HarnessField("X")])


# ---- the sidecar -----------------------------------------------------------------------------
def test_the_sidecar_holds_the_values_as_typed(folder: Path) -> None:
    meta = load_meta(folder / "link.meta.yaml")
    assert meta.harness.fields == (("Serial number", "SN-0042"), ("Mass measured", 412.5))
    again = yaml.safe_load(dump_meta(meta))["harness"]["fields"]
    assert again == {"Serial number": "SN-0042", "Mass measured": 412.5}
    # a YAML date is the text it reads as; a whole number stays whole
    m = meta_from_text(
        folder / "x.meta.yaml", "harness: {fields: {Delivered: 2026-12-31, N: 3.0}}\n"
    )
    assert m.harness.fields == (("Delivered", "2026-12-31"), ("N", 3.0))
    assert yaml.safe_load(dump_meta(m))["harness"]["fields"] == {"Delivered": "2026-12-31", "N": 3}
    assert HarnessMeta().to_dict() == {}  # no fields: no key
    jsonschema.validate(yaml.safe_load(dump_meta(meta)), meta_schema())


@pytest.mark.parametrize(
    ("value", "words"),
    [
        ("{A: true}", "give a text or a number"),
        ("{A: [1, 2]}", "give a text or a number"),
        ("{A: ''}", "not empty"),
        ("{A: .nan}", "finite number"),
        ("[A]", "give a mapping"),
        ("{'A,B': 1}", "no comma"),
    ],
)
def test_a_wrong_value_is_refused_with_its_path(folder: Path, value: str, words: str) -> None:
    with pytest.raises(MetaError, match=words) as exc:
        meta_from_text(folder / "x.meta.yaml", f"harness: {{fields: {value}}}\n")
    assert "harness.fields" in str(exc.value)


def test_the_wireviz_file_stays_pure_and_renders(folder: Path) -> None:
    before = (folder / "link.yml").read_bytes()
    view = load_harness(folder / "link.yml", config_dir=folder / "config")
    assert view.meta.harness.fields[0] == ("Serial number", "SN-0042")
    assert (folder / "link.yml").read_bytes() == before
    assert "fields" not in (folder / "link.yml").read_text(encoding="utf-8")
    wireviz.parse(folder / "link.yml", return_types="harness")


# ---- rename and removal of a field ----------------------------------------------------------
def test_a_rename_takes_the_values_of_the_sidecars_along_and_keeps_comments(
    folder: Path,
) -> None:
    plan = types_edit.plan_harness_field_rename(
        folder, folder / "config", "Serial number", "Serial No."
    )
    assert plan.lines == [
        "config/types.json: written",
        "link.meta.yaml: harness.fields Serial number -> Serial No.",
    ]
    types_edit.apply(plan)
    body = (folder / "link.meta.yaml").read_text(encoding="utf-8")
    assert "# the harness of the EXAMPLE" in body and "# measured on the bench" in body
    assert load_meta(folder / "link.meta.yaml").harness.fields[0] == ("Serial No.", "SN-0042")
    assert load_types(folder / "config").harness_fields[0].name == "Serial No."
    assert (folder / "link.meta.yaml.bak").is_file()
    with pytest.raises(types_edit.TypesEditError, match="already"):
        types_edit.plan_harness_field_rename(folder, folder / "config", "Serial No.", "Test house")


def test_a_rename_onto_a_name_that_a_sidecar_holds_is_refused(folder: Path) -> None:
    meta = folder / "link.meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace("Mass measured: 412.5", "Batch: B7"),
        encoding="utf-8",
    )
    with pytest.raises(types_edit.TypesEditError, match="both Serial number and Batch"):
        types_edit.plan_harness_field_rename(folder, folder / "config", "Serial number", "Batch")


def test_a_removal_of_a_field_with_values_needs_drop_values(folder: Path) -> None:
    assert types_edit.harness_field_uses(folder, "Mass measured") == [
        "link.meta.yaml: harness.fields.Mass measured"
    ]
    assert types_edit.harness_field_uses(folder, "Test house") == []
    with pytest.raises(types_edit.TypesEditError, match="holds values"):
        types_edit.plan_harness_field_remove(folder, folder / "config", "Mass measured")
    plan = types_edit.plan_harness_field_remove(
        folder, folder / "config", "Mass measured", drop_values=True
    )
    assert "link.meta.yaml: harness.fields.Mass measured taken out" in plan.lines
    types_edit.apply(plan)
    assert load_meta(folder / "link.meta.yaml").harness.fields == (("Serial number", "SN-0042"),)
    assert [f.name for f in load_types(folder / "config").harness_fields] == [
        "Serial number",
        "Test house",
    ]
    # a field without values goes without asking
    plan = types_edit.plan_harness_field_remove(folder, folder / "config", "Test house")
    assert plan.lines == ["config/types.json: written"]


# ---- the outputs -----------------------------------------------------------------------------
def test_the_status_table_has_a_column_per_field(folder: Path, tmp_path: Path) -> None:
    status = read_status(folder)
    heads = ["Serial number", "Test house", "Mass measured [g]"]
    # the fields go before Note; Sub-Version stays the last column (HF7-22)
    assert status.columns == (*COLUMNS[:-2], *heads, "Note", "Sub-Version")
    link, other = status.rows
    # the unit once, in the heading: "Mass measured [g]" over "412.5" (R130, as VIS5-19)
    assert link.field_cells(status.fields) == ("SN-0042", "", "412.5")
    assert other.has_fields == ("Serial number", "Mass measured")  # FM has no Test house
    text_out = status.to_text()
    assert "Serial number" in text_out and "SN-0042" in text_out and "412.5" in text_out
    assert "412.5 g" not in text_out
    data = json.loads(status.json())
    assert data["harnesses"][0]["fields"] == {"Serial number": "SN-0042", "Mass measured": 412.5}
    assert "fields" not in data["harnesses"][1]
    write_status(status, tmp_path / "s.csv")
    rows = list(csv.reader(io.StringIO((tmp_path / "s.csv").read_text(encoding="utf-8"))))
    assert rows[0][-5:] == [*heads, "Note", "Sub-Version"]
    assert rows[1][-5:-2] == ["SN-0042", "", "412.5"]
    # the .ods asks for a value only where the kind of the harness has the field
    cells = cells_of(status_ods(status), "Status")
    first = len(COLUMNS) - 1  # 1-based column of the first field (before Note, Sub-Version)
    col = [chr(ord("A") + first - 1 + n) for n in range(3)]
    head_row = next(r for r in range(1, 6) if text(cells, f"A{r}") == "Harness")
    link_row, other_row = head_row + 1, head_row + 2
    assert [text(cells, f"{c}{head_row}") for c in col] == heads
    assert [text(cells, f"{c}{link_row}") for c in col] == ["SN-0042", TO_FILL, "412.5"]
    # a field its kind does not have reads "-", as any value not given (VIS6-17)
    assert [text(cells, f"{c}{other_row}") for c in col] == [TO_FILL, "-", TO_FILL]


def test_without_harness_fields_the_status_table_is_as_before(folder: Path) -> None:
    (folder / "config" / "types.json").unlink()
    status = read_status(folder)
    assert status.columns == COLUMNS and status.fields == ()


def test_the_project_report_lists_the_fields_in_its_status_sheet(folder: Path) -> None:
    report = read_report(folder)
    sheet = next(s for s in report.sheets() if s.name == "Status")
    rows = [[c.value if c is not None else "" for c in r] for r in sheet.rows]
    head = next(r for r in rows if r and r[0] == "Harness")
    assert "Serial number" in head and "Mass measured [g]" in head
    link = rows[rows.index(head) + 1]
    assert link[head.index("Mass measured [g]")] == "412.5"  # the unit once (R130)


def test_the_plan_cover_lists_the_fields_of_the_kind(folder: Path, tmp_path: Path) -> None:
    view = load_harness(folder / "link.yml", config_dir=folder / "config")
    out = write_plan(view, tmp_path / "plan.ods")
    assert verify_plan(out, view) == []
    c = cells_of(out.read_bytes(), "Cover")
    got = {text(c, f"E{r}"): text(c, f"F{r}") for r in range(8, 17) if text(c, f"E{r}")}
    assert got == {
        "Serial number": "SN-0042",
        "Test house": TO_FILL,  # EM has it, no value: to fill in (rule 5)
        "Mass measured [g]": "412.5",  # the unit once, in the label (VIS5-19)
    }
    other = load_harness(folder / "other.yml", config_dir=folder / "config")
    c = cells_of(write_plan(other, tmp_path / "other.ods").read_bytes(), "Cover")
    got = {text(c, f"E{r}"): text(c, f"F{r}") for r in range(8, 17) if text(c, f"E{r}")}
    assert got == {"Serial number": TO_FILL, "Mass measured [g]": TO_FILL}


def test_many_fields_and_a_value_of_no_field_still_show_on_the_cover(
    folder: Path, tmp_path: Path
) -> None:
    many = [{"name": f"Field {n}"} for n in range(20)]
    (folder / "config" / "types.json").write_text(
        json.dumps({"harness_fields": many}), encoding="utf-8"
    )
    view = load_harness(folder / "link.yml", config_dir=folder / "config")
    out = write_plan(view, tmp_path / "many.ods")
    assert verify_plan(out, view) == []
    c = cells_of(out.read_bytes(), "Cover")
    labels = {text(c, f"E{r}") for r in range(1, 60)}
    assert {f"Field {n}" for n in range(20)} <= labels
    assert {"Serial number", "Mass measured"} <= labels  # values of no listed field: as typed
