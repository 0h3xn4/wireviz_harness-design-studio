# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R45: many harness files of the tool at once, and a unit for lengths without one.

- `import-tool` takes several files or a folder with `-o FOLDER`: one `.yml` for each input,
  then a summary (file, notes, problem). A file that fails does not stop the others.
- A cable length without a unit (`length: 100.0`) is read by WireViz in metres. With
  `--length-unit m|mm` (the GUI asks) the unit is written into the `.yml`; without it the length
  is not written, the sidecar keeps it and the note says so (HF3-05; no unit is guessed, rule
  5)."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.adapter import load_harness
from hds.cli import main
from hds.tool_import import harness_files, import_tool_files, import_tool_harness
from wireviz import wireviz

AIT = Path(__file__).parent / "fixtures" / "tool_format" / "ait"
TOOL = AIT.parent
SAT = AIT / "EXAMPLE_SAT_RW-D01-P02-H101.yaml"
NAMES = [
    "EXAMPLE_HTV32-inside.yaml",
    "EXAMPLE_SAT_RW-D01-P02-H101.yaml",
    "EXAMPLE_TH1-VRW_StandAlone.yaml",
]


def run(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(args)
    return code, buf.getvalue(), capsys.readouterr().err


@pytest.fixture
def ait(tmp_path: Path) -> Path:
    shutil.copytree(AIT, tmp_path / "ait")
    return tmp_path / "ait"


def _cables(path: Path) -> dict[str, dict[str, object]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return dict(data.get("cables") or {})


# ---- the unit of lengths without one ------------------------------------------------------------
def test_without_a_unit_the_length_is_not_written_and_has_its_note() -> None:
    bare: list[tuple[str, str]] = []
    doc, notes = import_tool_harness(SAT, [AIT / "templates"], bare=bare)
    cable = doc.cables["Shielded and twisted 2 wire"]
    assert "length" not in cable and "length_unit" not in cable  # HF3-05
    assert doc.meta.imported.bare_lengths["Shielded and twisted 2 wire"] == "100.0"
    assert any("the length has no unit: not written" in n for n in notes)
    assert ("Shielded and twisted 2 wire", "100.0") in bare
    assert len(bare) == len({c for c, _ in bare})  # each cable once


@pytest.mark.parametrize("unit", ["mm", "m"])
def test_the_chosen_unit_is_written_into_the_yml(unit: str, tmp_path: Path) -> None:
    doc, notes = import_tool_harness(SAT, [AIT / "templates"], length_unit=unit)
    cable = doc.cables["Shielded and twisted 2 wire"]
    assert (cable["length"], cable["length_unit"]) == (100, unit)
    assert not any("the length has no unit: not written" in n for n in notes)
    word = "millimetres (mm)" if unit == "mm" else "metres (m)"
    assert any(f"the length had no unit; it is written in {word}, as chosen" in n for n in notes)
    out = tmp_path / "sat.yml"
    doc.save(out)
    # pure WireViz: upstream reads the unit, and the BOM orders 100 mm, not 100 m
    harness = wireviz.parse(out, return_types="harness")
    assert {c.length_unit for c in harness.cables.values() if c.length} == {unit}
    view = load_harness(out)
    assert view.yaml_data["cables"]["Shielded and twisted 2 wire"]["length_unit"] == unit


def test_a_length_with_its_unit_or_0_is_not_changed() -> None:
    harness = TOOL / "EXAMPLE_harness.yaml"
    doc, _notes = import_tool_harness(harness, [TOOL / "templates"], length_unit="mm")
    assert doc.cables["W1"]["length"] in ("400 mm", 400)  # had its unit
    assert doc.cables["W1"].get("length_unit", "mm") == "mm"
    assert "length" not in doc.cables["Twisted pair, EXAMPLE"]  # 0: the empty value of the tool
    red = doc.cables["EXAMPLE wire, 24 AWG, red"]
    assert (red["length"], red["length_unit"]) == (100, "mm")


def test_an_unknown_length_unit_is_refused() -> None:
    with pytest.raises(ValueError, match="m or mm"):
        import_tool_harness(SAT, [AIT / "templates"], length_unit="ft")


# ---- many files ---------------------------------------------------------------------------------
def test_a_folder_gives_its_harness_files_not_templates_sidecars_or_imports(ait: Path) -> None:
    (ait / "EXAMPLE_SAT_RW-D01-P02-H101.meta.yaml").write_text("pins: {}\n", encoding="utf-8")
    (ait / ".hidden.yaml").write_text("connectors: {}\n", encoding="utf-8")
    shutil.copy(ait / "templates" / "EXAMPLE_parts.yaml", ait / "parts.yaml")  # templates file
    doc, _ = import_tool_harness(SAT, [AIT / "templates"])
    doc.save(ait / "imported.yml")  # a file the import wrote
    assert [p.name for p in harness_files([ait])] == NAMES
    # a file that the person names is taken as it is; each file once
    assert [p.name for p in harness_files([ait / NAMES[1], ait, ait / NAMES[1]])] == [
        NAMES[1],
        NAMES[0],
        NAMES[2],
    ]


def test_many_files_import_into_a_folder_and_one_failure_does_not_stop_the_others(
    ait: Path, tmp_path: Path
) -> None:
    broken = ait / "EXAMPLE_broken.yaml"
    broken.write_text("connectors:\n  X1: {<<: *nowhere}\n", encoding="utf-8")
    out = tmp_path / "out"
    results = import_tool_files([ait], out)
    assert [r.source.name for r in results] == ["EXAMPLE_broken.yaml", *NAMES]
    first = results[0]
    assert not first.ok and "nowhere" in first.problem and first.output is None
    for r in results[1:]:
        assert r.ok, r.problem
        assert r.output == out / f"{r.source.stem}.yml"
        assert r.output.is_file() and r.notes
        if r.source.name != SAT.name:  # SAT uses no template
            assert r.templates == [ait / "templates" / "EXAMPLE_parts.yaml"]  # found next to it
        wireviz.parse(r.output, return_types="harness")  # pure WireViz
    assert not (out / "EXAMPLE_broken.yml").exists()


def test_two_inputs_with_one_output_name_or_an_input_as_output_are_problems(
    ait: Path, tmp_path: Path
) -> None:
    other = tmp_path / "other"
    other.mkdir()
    shutil.copy(SAT, other / SAT.name)
    results = import_tool_files([ait / SAT.name, other / SAT.name], tmp_path / "out")
    assert results[0].ok
    assert not results[1].ok and "same output file" in results[1].problem
    # an input .yml into its own folder would be replaced: refused, the file is not touched
    plain = ait / "plain.yml"
    shutil.copy(SAT, plain)
    before = plain.read_bytes()
    [same] = import_tool_files([plain], ait)
    assert not same.ok and "input file" in same.problem
    assert plain.read_bytes() == before


def test_a_trial_run_writes_nothing_and_collects_the_questions(ait: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    bare: list[tuple[str, str, str]] = []
    misfits: list[tuple[str, str, int, int]] = []
    results = import_tool_files([ait], out, write=False, bare=bare, misfits=misfits)
    assert all(r.ok for r in results) and not out.exists()
    assert {f for f, _c, _v in bare} == {SAT.name}  # only SAT has lengths without a unit
    assert misfits == [(f"{SAT.name}: VRWD6 [J1]", "pinlevel", 24, 25)]


# ---- the command line ---------------------------------------------------------------------------
def test_the_command_line_imports_a_folder_and_prints_a_summary(
    ait: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (ait / "EXAMPLE_broken.yaml").write_text("connectors:\n  X1: {<<: *nowhere}\n", "utf-8")
    out = tmp_path / "out"
    code, text, err = run(["import-tool", str(ait), "-o", str(out)], capsys)
    assert code == 1, err  # one file failed
    assert sorted(p.name for p in out.glob("*.yml")) == sorted(
        n.replace(".yaml", ".yml") for n in NAMES
    )
    summary = text[text.index("summary:") :]
    assert summary.splitlines()[0] == f"summary: 3 of 4 files imported into {out}"
    lines = summary.splitlines()
    assert lines[1].split() == ["FILE", "NOTES", "BARE", "LENGTHS", "PROBLEM"]
    row = next(line for line in lines if line.startswith("EXAMPLE_broken.yaml"))
    assert "nowhere" in row
    assert any(line.startswith("EXAMPLE_SAT_RW-D01-P02-H101.yaml") for line in lines)
    # the notes of each file are printed under its name, before the summary
    assert f"{SAT.name}\n" in text[: text.index("summary:")]
    assert "--length-unit" in summary  # a hint: SAT has lengths without a unit


def test_the_command_line_takes_several_files_and_a_length_unit(
    ait: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    files = [str(ait / NAMES[0]), str(ait / NAMES[1])]
    code, text, err = run(["import-tool", *files, "--length-unit", "mm", "-o", str(out)], capsys)
    assert code == 0, err
    assert "summary: 2 of 2 files imported" in text
    assert "--length-unit" not in text[text.index("summary:") :]
    sat = _cables(out / SAT.with_suffix(".yml").name)["Shielded and twisted 2 wire"]
    assert (sat["length"], sat["length_unit"]) == (100, "mm")


def test_one_file_still_writes_one_yml_and_many_need_a_folder(
    ait: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "one.yml"
    code, _text, err = run(["import-tool", str(SAT), "--length-unit", "m", "-o", str(out)], capsys)
    assert code == 0, err
    assert _cables(out)["Shielded and twisted 2 wire"]["length_unit"] == "m"
    code, _text, err = run(
        ["import-tool", str(ait / NAMES[0]), str(SAT), "-o", str(tmp_path / "x.yml")], capsys
    )
    assert code == 2 and "folder" in err
    code, _text, err = run(["import-tool", str(SAT), "--length-unit", "km", "-o", str(out)], capsys)
    assert code == 2
    empty = tmp_path / "empty"
    empty.mkdir()
    code, _text, err = run(["import-tool", str(empty), "-o", str(tmp_path / "o")], capsys)
    assert code == 1 and "no harness file" in err
