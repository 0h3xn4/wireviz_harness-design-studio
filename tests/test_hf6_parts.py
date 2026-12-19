# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 6, batch K4 (parts and the command line).

HF6-07: `parts replace` into a bundle writes `pn`, `mpn` and `manufacturer` as lists of the
bundle, so the BOM row names the bought part and the parts list of the project has one line for
it (only `pn` was written). HF6-20: `import-parts` takes a tick (`x`, `X`, `✓`) in the Generic
column as true, and the first line names the rows it left out. HF6-23: the help of `--config`
says that `--config none` gives no config folder, not that a single file has none. Every part
here is EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hds import part_replace
from hds.cli import main
from hds.drc.parts import import_parts
from hds.part_replace import Replacement
from hds.yaml_writer import HarnessDoc

PART = {"category": "wire", "manufacturer": "EXAMPLE Co", "part_number": "EX-W22-RD"}


def _bundle(**fields: object) -> HarnessDoc:
    return HarnessDoc(
        {
            "connectors": {"J1": {"pins": [1, 2]}, "J2": {"pins": [1, 2]}},
            "cables": {
                "W1": {"category": "bundle", "wirecount": 2, "length": 1.4, **fields},
            },
            "connections": [[{"J1": [1, 2]}, {"W1": [1, 2]}, {"J2": [1, 2]}]],
        }
    )


# ---- HF6-07 -------------------------------------------------------------------------------------
def test_a_bundle_gets_mpn_and_manufacturer_of_the_part() -> None:
    """Fails before the fix: only pn was written; the BOM row had no MPN and no maker."""
    doc = _bundle(pn=["FS-GEN-W24-RD", "FS-GEN-W24-BK"])
    lines = part_replace.apply_replace(
        doc, Replacement("FS-GEN-W24-RD", "EX-W22"), {"EX-W22": PART}
    )
    cable = doc.cables["W1"]
    assert cable["pn"] == ["EX-W22", "FS-GEN-W24-BK"]
    assert cable["mpn"] == ["EX-W22-RD", ""]
    assert cable["manufacturer"] == ["EXAMPLE Co", ""]
    assert "cable W1: mpn (not given) -> EX-W22-RD, (not given)" in lines
    assert "cable W1: manufacturer (not given) -> EXAMPLE Co, (not given)" in lines


def test_the_other_wires_keep_their_part_and_a_single_maker_spreads() -> None:
    doc = _bundle(pn=["GEN-W24", "EX-W26"], mpn=["", "EX-W26-01"], manufacturer="EXAMPLE Wire")
    part_replace.apply_replace(doc, Replacement("GEN-W24", "EX-W22"), {"EX-W22": PART})
    cable = doc.cables["W1"]
    assert cable["pn"] == ["EX-W22", "EX-W26"]
    assert cable["mpn"] == ["EX-W22-RD", "EX-W26-01"]
    assert cable["manufacturer"] == ["EXAMPLE Co", "EXAMPLE Wire"]


def test_a_part_without_maker_writes_no_maker_list() -> None:
    doc = _bundle(pn=["GEN-W24", "GEN-W24"])
    part_replace.apply_replace(
        doc, Replacement("GEN-W24", "EX-W22"), {"EX-W22": {"category": "wire"}}
    )
    cable = doc.cables["W1"]
    assert cable["pn"] == ["EX-W22", "EX-W22"]
    assert "mpn" not in cable and "manufacturer" not in cable


def test_the_command_says_what_the_part_gives(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "proj"
    (folder / "config").mkdir(parents=True)
    src = tmp_path / "parts.csv"
    src.write_text(
        "Part,Category,Manufacturer,Part number,Generic\n"
        "GEN-W24,wire,,,yes\n"
        "EX-W22,wire,EXAMPLE Co,EX-W22-RD,no\n",
        encoding="utf-8",
    )
    assert import_parts(src, folder / "config").ok
    _bundle(pn=["GEN-W24", "GEN-W24"]).save(folder / "W103.yml")
    assert main(["parts", "replace", "GEN-W24", "EX-W22", "--project", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "the mpn and manufacturer that parts.json gives, are written" in out
    assert "cable W1: mpn (not given) -> EX-W22-RD, EX-W22-RD" in out
    assert "cable W1: manufacturer (not given) -> EXAMPLE Co, EXAMPLE Co" in out


# ---- HF6-20 -------------------------------------------------------------------------------------
def test_a_tick_in_the_generic_column_marks_the_part(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fails before the fix: `x` was refused and the part left out, with the error last."""
    src = tmp_path / "list.csv"
    src.write_text(
        "Part,Category,Generic\nZX-GEN-DS9,connector,x\nZX-GEN-W,wire,yes\nZX-GEN-T,wire,✓\n"
        "ZX-GEN-X,wire,X\nZX-REAL,wire,\n",
        encoding="utf-8",
    )
    config = tmp_path / "config"
    config.mkdir()
    assert main(["import-parts", str(src), "--config", str(config)]) == 0
    parts = json.loads((config / "parts.json").read_text(encoding="utf-8"))["parts"]
    assert all(parts[p]["generic"] is True for p in ("ZX-GEN-DS9", "ZX-GEN-W", "ZX-GEN-T"))
    assert parts["ZX-GEN-X"]["generic"] is True and "generic" not in parts["ZX-REAL"]
    assert "left out (listed below)" not in capsys.readouterr().out


def test_the_first_line_names_the_rows_left_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "list.csv"
    src.write_text("Part,Category,Generic\nZX-A,wire,maybe\nZX-B,wire,no\n", encoding="utf-8")
    config = tmp_path / "config"
    config.mkdir()
    assert main(["import-parts", str(src), "--config", str(config)]) == 1
    captured = capsys.readouterr()
    first = captured.out.splitlines()[0]
    assert first.startswith("parts: 1 added") and ", 1 left out (listed below); wrote" in first
    assert "row 2: generic 'maybe' is not true or false" in captured.err


# ---- HF6-23 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("command", ["export", "drc", "plan"])
def test_the_help_of_config_names_none_as_a_choice(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fails before the fix: "for one file, none: no config folder" read as the default."""
    try:
        main([command, "--help"])
    except SystemExit:
        pass
    out = " ".join(capsys.readouterr().out.split())
    assert "--config none: no config folder" in out
    assert "for one file, none" not in out
