# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R98: the team's materials list as the default parts. `import-parts` reads `.ods` (the
first visible sheet), says which columns it read and which it left out, and reads the mark
`generic` (column Generic, Default or Placeholder). `parts.json` can say that a part with no part
number is generic too. A pick writes the WireViz part fields from the record, nothing invented.
The real materials list is not available: every heading and part here is EXAMPLE data."""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from hds.config import ConfigError, load_config, plan_edits, reviewed_parts
from hds.drc.parts import (
    PartsImportError,
    generic_first,
    import_parts,
    is_generic,
    wireviz_part,
)
from hds.odf_read import visible_sheet
from hds.ods.table import table_ods

ROOT = Path(__file__).resolve().parents[1]
NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
# invented headings of a materials list: two that the import knows under other names, one that
# it does not know (Supplier), one generic mark
HEADER = ["Item", "Type", "Maker", "MPN", "Description", "Supplier", "Default"]
ROWS = [
    ["GEN-MD09-F", "connector", "", "", "Micro-D 9 socket, generic (EXAMPLE)", "", "yes"],
    ["GEN-W24-RD", "wire", "", "", "Wire AWG24 red, generic (EXAMPLE)", "", "yes"],
    ["EX-MD09-F", "connector", "EXAMPLE Co", "EX-MD9S-01", "Micro-D 9 socket (EXAMPLE)", "S1", ""],
]


def _cells(cells: list[str]) -> str:
    return "".join(
        f"<table:table-cell><text:p>{c}</text:p></table:table-cell>" if c else "<table:table-cell/>"
        for c in cells
    )


def _ods(path: Path, sheets: list[tuple[str, list[list[str]], bool]]) -> Path:
    """An `.ods` file with the sheets (name, rows, hidden), as LibreOffice writes a hidden sheet:
    a table style with `table:display="false"`."""
    body = ""
    for name, rows, hidden in sheets:
        style = ' table:style-name="ta2"' if hidden else ' table:style-name="ta1"'
        trs = "".join(f"<table:table-row>{_cells(r)}</table:table-row>" for r in rows)
        body += f'<table:table table:name="{name}"{style}>{trs}</table:table>'
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<office:document-content xmlns:office="{NS["office"]}" xmlns:style="{NS["style"]}" '
        f'xmlns:table="{NS["table"]}" xmlns:text="{NS["text"]}"><office:automatic-styles>'
        '<style:style style:name="ta1" style:family="table">'
        '<style:table-properties table:display="true"/></style:style>'
        '<style:style style:name="ta2" style:family="table">'
        '<style:table-properties table:display="false"/></style:style>'
        f"</office:automatic-styles><office:body><office:spreadsheet>{body}"
        "</office:spreadsheet></office:body></office:document-content>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("content.xml", content)
    return path


def _parts(config: Path) -> dict[str, dict[str, object]]:
    data = json.loads((config / "parts.json").read_text(encoding="utf-8"))
    return dict(data["parts"])


# ---- R-MAT-01: .ods, first visible sheet ---------------------------------------------------
def test_an_ods_materials_list_is_imported_from_its_first_visible_sheet(tmp_path: Path) -> None:
    notes = [["Item", "Description"], ["NOT-A-PART", "a hidden sheet of notes"]]
    src = _ods(
        tmp_path / "materials.ods", [("Notes", notes, True), ("Parts", [HEADER, *ROWS], False)]
    )
    assert visible_sheet(src) == "Parts"
    result = import_parts(src, tmp_path / "config")
    assert result.source_format == "ods" and result.ok
    assert sorted(result.added) == ["EX-MD09-F", "GEN-MD09-F", "GEN-W24-RD"]
    parts = _parts(tmp_path / "config")
    assert "NOT-A-PART" not in parts
    assert parts["EX-MD09-F"] == {
        "category": "connector",
        "manufacturer": "EXAMPLE Co",
        "part_number": "EX-MD9S-01",
        "description": "Micro-D 9 socket (EXAMPLE)",
    }
    assert parts["GEN-MD09-F"]["generic"] is True
    assert "generic" not in parts["EX-MD09-F"]  # an empty cell says nothing
    assert result.source["file"] == "materials.ods"


def test_an_ods_written_by_hds_reads_as_the_same_parts_as_csv(tmp_path: Path) -> None:
    ods = tmp_path / "list.ods"
    ods.write_bytes(table_ods("Materials", "Materials", HEADER, ROWS, [30.0] * len(HEADER)))
    csv = tmp_path / "list.csv"
    csv.write_text(
        "\n".join(",".join(f'"{c}"' for c in r) for r in [HEADER, *ROWS]) + "\n", encoding="utf-8"
    )
    import_parts(ods, tmp_path / "a")
    import_parts(csv, tmp_path / "b")
    assert _parts(tmp_path / "a") == _parts(tmp_path / "b")


def test_an_ods_with_every_sheet_hidden_or_not_a_table_is_refused(tmp_path: Path) -> None:
    hidden = _ods(tmp_path / "hidden.ods", [("Parts", [HEADER, *ROWS], True)])
    with pytest.raises(PartsImportError, match="no visible sheet"):
        import_parts(hidden, tmp_path / "config")
    broken = tmp_path / "broken.ods"
    broken.write_text("not a zip", encoding="utf-8")
    with pytest.raises(PartsImportError, match="not an .ods file"):
        import_parts(broken, tmp_path / "config")
    assert not (tmp_path / "config" / "parts.json").exists()


# ---- R-MAT-02: the columns read and left out ----------------------------------------------
def test_the_import_names_the_columns_it_read_and_left_out(tmp_path: Path) -> None:
    src = _ods(tmp_path / "materials.ods", [("Parts", [HEADER, *ROWS], False)])
    result = import_parts(src, tmp_path / "config")
    assert result.columns == [
        ("Item", "id"),
        ("Type", "category"),
        ("Maker", "manufacturer"),
        ("MPN", "part_number"),
        ("Description", "description"),
        ("Default", "generic"),
    ]
    assert result.left_out == ["Supplier"]


def test_the_command_prints_the_columns(tmp_path: Path) -> None:
    src = _ods(tmp_path / "materials.ods", [("Parts", [HEADER, *ROWS], False)])
    (tmp_path / "config").mkdir()
    cmd = [sys.executable, "-m", "hds.cli", "import-parts", str(src), "--config"]
    out = subprocess.run(
        [*cmd, str(tmp_path / "config")], capture_output=True, text=True, check=False
    )
    assert out.returncode == 0, out.stderr
    assert "columns read: Item -> id, Type -> category, Maker -> manufacturer" in out.stdout
    assert "Default -> generic" in out.stdout
    assert "columns left out: Supplier" in out.stdout


# ---- R-MAT-03: the mark generic ------------------------------------------------------------
@pytest.mark.parametrize("heading", ["Generic", "Default", "Placeholder", "Generic part"])
def test_a_column_generic_sets_and_clears_the_mark(tmp_path: Path, heading: str) -> None:
    cfg = tmp_path / "config"
    first = tmp_path / "a.csv"
    first.write_text(f"Part ID,{heading}\nGEN-1,yes\nGEN-2,1\nEX-3,no\n", encoding="utf-8")
    import_parts(first, cfg)
    parts = _parts(cfg)
    assert parts["GEN-1"]["generic"] is True and parts["GEN-2"]["generic"] is True
    assert parts["EX-3"]["generic"] is False
    second = tmp_path / "b.csv"
    second.write_text(f"Part ID,{heading}\nGEN-1,false\nGEN-2,\n", encoding="utf-8")
    import_parts(second, cfg)
    parts = _parts(cfg)
    assert parts["GEN-1"]["generic"] is False  # cleared
    assert parts["GEN-2"]["generic"] is True  # an empty cell keeps it


def test_a_generic_mark_that_is_not_yes_or_no_leaves_the_row_out(tmp_path: Path) -> None:
    src = tmp_path / "a.csv"
    src.write_text("Part ID,Generic\nGEN-1,maybe\nGEN-2,yes\n", encoding="utf-8")
    result = import_parts(src, tmp_path / "config")
    assert result.problems == ["row 2: generic 'maybe' is not true or false"]
    assert list(_parts(tmp_path / "config")) == ["GEN-2"]


def test_generic_parts_come_first_and_the_mark_is_strict(tmp_path: Path) -> None:
    parts = {"B": {}, "A": {}, "Z": {"generic": True}, "C": {"generic": False}}
    assert list(generic_first(parts)) == ["Z", "A", "B", "C"]
    assert is_generic({"generic": True}) and not is_generic({"generic": "yes"})
    assert not is_generic(None)
    cfg = tmp_path / "config"
    cfg.mkdir()
    bad = {"placeholder": False, "parts": {"X": {"generic": "yes"}}}
    (cfg / "parts.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ConfigError, match=r"parts\.X\.generic: give true or false"):
        load_config(cfg).file("parts").values()


# ---- R-MAT-04: a part with no part number, by the team's rule ------------------------------
def test_a_part_without_a_part_number_is_generic_only_when_the_team_says_so(
    tmp_path: Path,
) -> None:
    cfg = tmp_path / "config"
    src = tmp_path / "a.csv"
    src.write_text(
        "Part ID,Part number,Generic\nNO-PN,,\nWITH-PN,EX-1,\nKEPT,,no\n", encoding="utf-8"
    )
    import_parts(src, cfg)
    parts = reviewed_parts(load_config(cfg))
    assert not any(is_generic(r) for r in parts.values())  # never guessed
    plan_edits(cfg, [("parts.generic_without_part_number", "true")]).write()
    parts = reviewed_parts(load_config(cfg))
    assert is_generic(parts["NO-PN"])
    assert not is_generic(parts["WITH-PN"]) and not is_generic(parts["KEPT"])  # own mark wins
    assert "generic" not in _parts(cfg)["NO-PN"]  # the file itself is not changed
    with pytest.raises(ConfigError):
        plan_edits(cfg, [("parts.generic_without_part_number", '"yes"')])


# ---- R-MAT-05: the WireViz part fields of a pick -------------------------------------------
def test_a_pick_writes_only_what_the_record_gives() -> None:
    rec = {"manufacturer": "EXAMPLE Co", "part_number": "EX-MD9S-01", "description": "d"}
    assert wireviz_part("EX-MD09-F", rec) == {
        "pn": "EX-MD09-F",
        "manufacturer": "EXAMPLE Co",
        "mpn": "EX-MD9S-01",
    }
    assert wireviz_part("GEN-MD09-F", {"generic": True, "part_number": " "}) == {"pn": "GEN-MD09-F"}


# ---- R-MAT-06: the flatsat example ---------------------------------------------------------
def test_the_flatsat_example_has_generic_parts_from_an_ods_materials_list() -> None:
    flatsat = ROOT / "src" / "hds" / "examples" / "flatsat"
    data = json.loads((flatsat / "config" / "parts.json").read_text(encoding="utf-8"))
    generic = sorted(pid for pid, rec in data["parts"].items() if rec.get("generic") is True)
    assert generic and all(pid.startswith("FS-GEN-") for pid in generic)
    assert {"file": "materials-list.ods"}.items() <= next(
        r for r in data["_imports"] if r["file"] == "materials-list.ods"
    ).items()
    assert visible_sheet(flatsat / "inputs" / "materials-list.ods") is not None
