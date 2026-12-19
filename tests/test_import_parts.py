# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The offline parts import: CSV, TSV, JSON, XLSX and an InvenTree part export, merged into
config/parts.json by part ID. The approval status is copied only when a column states it. All
parts, names and numbers are EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from openpyxl import Workbook

from hds.cli import main
from hds.config import load_config
from hds.drc.parts import PartsImportError, import_parts, map_columns, parse_json_table

CSV = """Part ID,Manufacturer,MPN,Description,Approval,Specification,rated_voltage_v
CONN-EX-01,EXAMPLE Co,EX-9P,D-sub 9 plug (EXAMPLE),approved,,250
WIRE-EX-01,EXAMPLE Co,EX-22,Wire 22 AWG (EXAMPLE),,ESCC 3901/EXAMPLE,600
"""

INVENTREE = """ID,Name,IPN,Description,Category,Active,Manufacturer,MPN,Units,Link
12,D-Sub 9 plug,CON-DE9P,D-Sub 9 plug (EXAMPLE),Connectors/D-Sub,True,EXAMPLE Co,EX-DE9P,pcs,
13,Hook-up wire,WIR-22,PTFE wire 22 AWG (EXAMPLE),Wires,True,EXAMPLE Co,EX-5855,m,
"""


def parts_of(config_dir: Path) -> dict[str, dict[str, object]]:
    data = json.loads((config_dir / "parts.json").read_text(encoding="utf-8"))
    parts = data["parts"]
    assert isinstance(parts, dict)
    return parts


def write(tmp_path: Path, name: str, text: str) -> Path:
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_a_csv_list_becomes_parts(tmp_path: Path) -> None:
    cfg = tmp_path / "config"
    r = import_parts(write(tmp_path, "parts.csv", CSV), cfg)
    assert r.source_format == "csv" and r.added == ["CONN-EX-01", "WIRE-EX-01"] and r.ok
    parts = parts_of(cfg)
    assert parts["CONN-EX-01"] == {
        "manufacturer": "EXAMPLE Co",
        "part_number": "EX-9P",
        "description": "D-sub 9 plug (EXAMPLE)",
        "approval": "approved",
        "ratings": {"rated_voltage_v": 250.0},
    }
    assert "approval" not in parts["WIRE-EX-01"]  # the file says nothing: never guessed
    assert parts["WIRE-EX-01"]["specification"] == "ESCC 3901/EXAMPLE"
    assert load_config(cfg).file("parts").usable  # every value comes from the named file


def test_tsv_json_and_xlsx_give_the_same_parts(tmp_path: Path) -> None:
    import_parts(write(tmp_path, "a.csv", CSV), tmp_path / "csv")
    expected = parts_of(tmp_path / "csv")
    import_parts(write(tmp_path, "a.tsv", CSV.replace(",", "\t")), tmp_path / "tsv")
    assert parts_of(tmp_path / "tsv") == expected
    rows = [line.split(",") for line in CSV.strip().splitlines()]
    records = [dict(zip(rows[0], r, strict=True)) for r in rows[1:]]
    r = import_parts(write(tmp_path, "a.json", json.dumps({"results": records})), tmp_path / "js")
    assert r.source_format == "json" and parts_of(tmp_path / "js") == expected
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append([int(c) if c.isdigit() else (c or None) for c in row])
    wb.save(tmp_path / "a.xlsx")
    r = import_parts(tmp_path / "a.xlsx", tmp_path / "xlsx")
    assert r.source_format == "xlsx" and parts_of(tmp_path / "xlsx") == expected


def test_an_inventree_export_uses_the_ipn_and_never_the_database_id(tmp_path: Path) -> None:
    cfg = tmp_path / "config"
    r = import_parts(write(tmp_path, "inventree.csv", INVENTREE), cfg)
    assert r.source_format == "inventree-csv" and r.added == ["CON-DE9P", "WIR-22"]
    parts = parts_of(cfg)
    assert parts["CON-DE9P"]["category"] == "Connectors/D-Sub"
    assert parts["CON-DE9P"]["part_number"] == "EX-DE9P"
    assert parts["CON-DE9P"]["description"] == "D-Sub 9 plug (EXAMPLE)"
    assert "approval" not in parts["CON-DE9P"]  # InvenTree's Active column is not an approval
    m, _ratings, inventree = map_columns(INVENTREE.splitlines()[0].split(","))
    assert inventree and m["id"] == 2


def test_an_inventree_json_export(tmp_path: Path) -> None:
    rows = [line.split(",") for line in INVENTREE.strip().splitlines()]
    records = [dict(zip(rows[0], r, strict=True)) for r in rows[1:]]
    records[0]["ID"] = 12  # a number in JSON
    r = import_parts(write(tmp_path, "inventree.json", json.dumps(records)), tmp_path / "c")
    assert r.source_format == "inventree-json" and set(parts_of(tmp_path / "c")) == {
        "CON-DE9P",
        "WIR-22",
    }


def test_an_inventree_row_without_ipn_is_left_out(tmp_path: Path) -> None:
    text = INVENTREE + "14,Screw,,M3 screw,Hardware,True,,,pcs,\n"
    r = import_parts(write(tmp_path, "inv.csv", text), tmp_path / "c")
    assert r.problems == ["row 4: no part ID"] and "14" not in parts_of(tmp_path / "c")


def test_a_merge_keeps_stored_fields_and_the_placeholder_flag(tmp_path: Path) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "parts.json").write_text(
        json.dumps(
            {
                "placeholder": True,
                "parts": {
                    "WIRE-EX-01": {"approval": "approved", "ratings": {"max_temp_c": 200}},
                    "OTHER": {"approval": "pending"},
                },
            }
        )
    )
    r = import_parts(write(tmp_path, "parts.csv", CSV), cfg)
    assert r.added == ["CONN-EX-01"] and r.updated == ["WIRE-EX-01"]
    parts = parts_of(cfg)
    assert parts["WIRE-EX-01"]["approval"] == "approved"  # an empty cell keeps the stored value
    assert parts["WIRE-EX-01"]["ratings"] == {"max_temp_c": 200, "rated_voltage_v": 600.0}
    assert parts["OTHER"] == {"approval": "pending"}
    assert json.loads((cfg / "parts.json").read_text())["placeholder"] is True
    r = import_parts(write(tmp_path, "parts.csv", CSV), cfg)
    assert r.unchanged == ["CONN-EX-01", "WIRE-EX-01"] and not r.added and not r.updated


def test_an_approval_is_copied_as_written(tmp_path: Path) -> None:
    text = "IPN,Status\nA-1,Approved\nA-2,yes\n"
    import_parts(write(tmp_path, "p.csv", text), tmp_path / "c")
    parts = parts_of(tmp_path / "c")
    assert parts["A-1"]["approval"] == "Approved" and parts["A-2"]["approval"] == "yes"


def test_a_column_unverified_sets_and_clears_the_mark(tmp_path: Path) -> None:
    """The mark `unverified` (rule part-unapproved) comes from a column of the list, so that a
    parts.json with it is made with Import parts…, not by hand. An empty cell keeps the mark."""
    cfg = tmp_path / "c"
    import_parts(write(tmp_path, "p.csv", "Part,Unverified\nA-1,yes\nA-2,false\nA-3,\n"), cfg)
    assert parts_of(cfg) == {"A-1": {"unverified": True}, "A-2": {"unverified": False}, "A-3": {}}
    r = import_parts(write(tmp_path, "q.csv", "Part,Example data\nA-1,\nA-2,1\nA-3,maybe\n"), cfg)
    assert r.problems == ["row 4: unverified 'maybe' is not true or false"]
    assert parts_of(cfg)["A-1"] == {"unverified": True}
    assert parts_of(cfg)["A-2"] == {"unverified": True}


def test_bad_rows_are_listed_and_left_out(tmp_path: Path) -> None:
    text = "Part ID,rated_voltage_v\nP-1,1e3\nP-2,250\nP-2,300\n"
    r = import_parts(write(tmp_path, "p.csv", text), tmp_path / "c")
    assert r.problems == [
        "row 2: rated_voltage_v '1e3' is not a plain number",
        "row 4: part P-2 is in the file twice; the first is kept",
    ]
    assert parts_of(tmp_path / "c") == {"P-2": {"ratings": {"rated_voltage_v": 250.0}}}
    assert not r.ok


@pytest.mark.parametrize(
    "text", ["{", "[]", "[1, 2]", '{"a": 1}', '[{"a": {"b": 1}}]', '[{"a": [1]}]']
)
def test_json_that_is_not_a_flat_list_is_refused(text: str) -> None:
    with pytest.raises(PartsImportError):
        parse_json_table(text)


def test_files_that_cannot_be_imported_are_refused(tmp_path: Path) -> None:
    with pytest.raises(PartsImportError, match="part ID"):
        import_parts(write(tmp_path, "p.csv", "Colour,Size\nred,2\n"), tmp_path / "c")
    with pytest.raises(PartsImportError, match="Only .csv"):
        import_parts(write(tmp_path, "p.xml", "<parts/>"), tmp_path / "c")
    with pytest.raises(PartsImportError, match="not a valid .xlsx"):
        import_parts(write(tmp_path, "p.xlsx", "not a zip"), tmp_path / "c")
    with pytest.raises(PartsImportError, match="no rows"):
        import_parts(write(tmp_path, "p.csv", "IPN\n"), tmp_path / "c")
    with pytest.raises(PartsImportError, match="approval"):
        import_parts(write(tmp_path, "p.csv", "IPN,Approval,Status\nA,x,y\n"), tmp_path / "c")
    assert not (tmp_path / "c").exists()


def test_an_import_into_a_placeholder_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """R104 TPL-12: `config` writes parts.json as a placeholder; an import into it keeps the
    placeholder (a person reviews), but never silently."""
    config = tmp_path / "config"
    config.mkdir()
    (config / "parts.json").write_text('{"placeholder": true}', encoding="utf-8")
    src = tmp_path / "parts.csv"
    src.write_text("Part,Description\nEX-1,EXAMPLE part\n", encoding="utf-8")
    assert main(["import-parts", str(src), "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "parts.json is still a placeholder" in out and "parts.placeholder false" in out
    (config / "parts.json").write_text('{"placeholder": false}', encoding="utf-8")
    assert main(["import-parts", str(src), "--config", str(config)]) == 0
    assert "placeholder" not in capsys.readouterr().out
