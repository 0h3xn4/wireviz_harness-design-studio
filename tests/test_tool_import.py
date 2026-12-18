# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The import of the tool format (`hds.tool_import`): harness files with `pinlevel`,
`pinfunction` and parts through YAML anchors of a templates folder, into pure WireViz with the
sidecar (rule 3, rule 4), and the part templates into the connector library. No part is guessed
and no placeholder becomes data (rule 5); no URL is opened (rule 6); the result parses and
renders with upstream WireViz, and `drc` and `plan` run on it.

The harness, the templates and the picture are EXAMPLE data, not a real design."""

from __future__ import annotations

import io
import shutil
import struct
import zlib
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.adapter import load_harness
from hds.cli import main
from hds.library import LibraryError, add_entry, load_library
from hds.tool_import import (
    MAX_BYTES,
    ToolImportError,
    import_tool_harness,
    import_tool_templates,
    read_tool_templates,
    template_files,
)
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

FIXTURES = Path(__file__).parent / "fixtures" / "tool_format"
HARNESS = FIXTURES / "EXAMPLE_harness.yaml"
TEMPLATES = FIXTURES / "templates"
BOX = "BOX:1 (S) [EX-P7.1]"
BOX_NEW = "BOX_1 (S) [EX-P7_1]"
D9F = "uD9F [EX1; DEV-A]"
RED_CABLE = "EXAMPLE wire, 24 AWG, red"


def png(rgb: bytes = b"\x00\xff\x00") -> bytes:
    """A PNG picture of one pixel (EXAMPLE)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    head = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(b"\x00" + rgb))
        + chunk(b"IEND", b"")
    )


@pytest.fixture
def tool(tmp_path: Path) -> Path:
    """A copy of the EXAMPLE tool folder with the picture of the templates."""
    root = tmp_path / "tool"
    shutil.copytree(FIXTURES, root)
    (root / "templates" / "resources").mkdir()
    (root / "templates" / "resources" / "EX-D9F.png").write_bytes(png())
    return root


def imported(tool: Path) -> tuple[HarnessDoc, list[str]]:
    return import_tool_harness(tool / "EXAMPLE_harness.yaml", [tool / "templates"])


def run(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(args)
    return code, buf.getvalue(), capsys.readouterr().err


# ---- the harness --------------------------------------------------------------------------------
def test_without_the_templates_the_anchor_is_named_and_nothing_is_guessed() -> None:
    with pytest.raises(ToolImportError) as exc:
        import_tool_harness(HARNESS)
    text = str(exc.value)
    assert text.startswith("EXAMPLE_harness.yaml, line 13: the part template *example_d9_female")
    assert "wireviz --prepend" in text and "*example_sensor" in text
    with pytest.raises(ToolImportError, match="not in the templates files given"):
        import_tool_harness(HARNESS, [TEMPLATES / "EXAMPLE_cables.yaml"])


def test_a_templates_folder_is_its_yaml_files_in_name_order(tool: Path) -> None:
    files = template_files([tool / "templates"])
    assert [f.name for f in files] == ["EXAMPLE_cables.yaml", "EXAMPLE_connectors.yaml"]
    by_folder = imported(tool)[0].to_yaml()
    by_files = import_tool_harness(tool / "EXAMPLE_harness.yaml", files)[0].to_yaml()
    assert by_folder == by_files
    empty = tool / "empty"
    empty.mkdir()
    with pytest.raises(ToolImportError, match="holds no .yaml"):
        template_files([empty])
    with pytest.raises(ToolImportError, match="There is no templates"):
        template_files([tool / "none"])


def test_pinlevel_and_pinfunction_move_to_the_sidecar_without_placeholders(tool: Path) -> None:
    doc, notes = imported(tool)
    yml = doc.to_yaml()
    assert "pinlevel" not in yml and "pinfunction" not in yml
    assert doc.connectors[D9F]["pinlabels"][:3] == ["GND", "NC", "NC"]  # WireViz keeps them
    pins = doc.meta.pins[D9F]
    assert pins["1"].level == "GND" and pins["1"].function == "Ground"
    assert pins["8"].level == "RS422" and pins["8"].function == "Transmit"
    for p in ("2", "3", "6", "7"):  # 'NC', '/', '-', '' are not data
        assert p not in pins
    assert (
        f"{D9F}: the level of pins 2, 3, 6, 7 is a placeholder of the tool (NC, /, -, empty), "
        "not data: not written." in notes
    )
    assert doc.meta.pins["Sensor [T1]"]["2"].function == "Data"  # from the devices section
    assert any(
        n.startswith("The pin levels and functions (pinlevel, pinfunction) of ") for n in notes
    )


def test_a_list_of_another_length_is_not_written_unless_confirmed(tool: Path) -> None:
    """AUD-52, decision D20: a list of another length may not be in the order of the pins."""
    doc, notes = imported(tool)
    assert all(r.level is None for r in doc.meta.pins.get(BOX_NEW, {}).values())
    assert any("pinlevel has 3 values for 4 pins, so it is left out" in n for n in notes)
    doc, notes = import_tool_harness(
        tool / "EXAMPLE_harness.yaml", [tool / "templates"], by_position=True
    )
    assert {p: r.level for p, r in doc.meta.pins[BOX_NEW].items()} == {
        "1": "5V",
        "2": "5V",
        "3": "GND",
    }
    assert any("pinlevel has 3 values for 4 pins. They are read in" in n for n in notes)


def test_the_import_names_the_parts_with_a_list_of_another_length(
    tool: Path, tmp_path: Path
) -> None:
    """AUD-52: `misaligned` lets the Workbench ask before it reads such a list by position."""
    misaligned: list[str] = []
    import_tool_harness(tool / "EXAMPLE_harness.yaml", [tool / "templates"], misaligned=misaligned)
    assert misaligned == [BOX]  # named as in the tool file
    found: list[str] = []
    assert import_tool_templates(tool / "templates", tmp_path / "a", misaligned=found)
    assert found == []  # the templates of the example have none


def test_names_that_wireviz_takes_stay_and_the_others_get_a_new_name(tool: Path) -> None:
    doc, notes = imported(tool)
    assert D9F in doc.connectors and RED_CABLE in doc.cables  # spaces, brackets, commas
    assert BOX not in doc.connectors and BOX_NEW in doc.connectors
    assert any(f"'{BOX}' cannot stay" in n and BOX_NEW in n for n in notes)
    ends = {(w.from_connector, w.cable, w.to_connector) for w in doc.wires()}
    assert (BOX_NEW, "Twisted pair, EXAMPLE", "Sensor [T1]") in ends


def test_lengths_gauges_and_unknown_keys(tool: Path) -> None:
    doc, notes = imported(tool)
    assert doc.cables["W1"]["length"] == "400 mm"  # the harness value over the template 0.0
    assert "length" not in doc.cables[RED_CABLE]  # no unit: not written (HF3-05)
    assert doc.meta.imported.bare_lengths[RED_CABLE] == "100.0"
    assert "length" not in doc.cables["Twisted pair, EXAMPLE"]  # 0.0: the empty value
    assert any(n.startswith(f'"{RED_CABLE}"') and "not written" in n for n in notes)  # one name
    assert any('"Twisted pair, EXAMPLE": the length 0 is the empty value' in n for n in notes)
    assert "tool_note" not in doc.to_yaml()
    assert "The key tool_note is not a WireViz key: not written (W1)." in notes


def test_company_logo_stays_a_local_picture_links_stay_as_text(tool: Path) -> None:
    doc, notes = imported(tool)
    meta = doc.data["metadata"]
    assert meta["title"] == "EXAMPLE tool harness"
    # the logo of the tool keeps its local path; the picture is not there: a note says where
    assert meta["company"] == '<img src="templates/logo/example.png" width="80" height="30">'
    assert meta["template"] == {"name": "din-6771", "sheetsize": "A4"}
    assert any(
        n.startswith("metadata.company: the logo file templates/logo/example.png is not there")
        for n in notes
    )
    assert doc.connectors[D9F]["mpn"].startswith("<a href=")  # kept as text, never opened
    assert any("holds an HTML link" in n and D9F in n for n in notes)


def test_the_result_is_pure_wireviz_and_renders_upstream(tool: Path, tmp_path: Path) -> None:
    doc, _ = imported(tool)
    out = tmp_path / "out" / "example.yml"
    out.parent.mkdir()
    yml, meta = doc.save(out)
    assert meta is not None and meta.name == "example.meta.yaml"
    picture = out.parent / "resources" / "EX-D9F.png"
    assert doc.copied == [picture] and picture.read_bytes() == png()
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    assert set(data) <= {"metadata", "connectors", "cables", "connections"}
    assert data["connectors"][D9F]["image"]["src"] == "resources/EX-D9F.png"
    wireviz.parse(yml, output_formats=("svg", "html"), output_dir=out.parent)
    assert (out.parent / "example.svg").is_file() and (out.parent / "example.html").is_file()
    view = load_harness(yml)
    assert view.meta.pin(D9F, "4").level == "RS422"
    assert HarnessDoc.load(yml).meta.pins[D9F]["9"].function == "Transmit"


def test_drc_and_plan_run_on_the_result(
    tool: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "example.yml"
    imported(tool)[0].save(out)
    code, text, err = run(["drc", str(out)], capsys)
    assert code in (0, 1) and not err, err
    code, _, err = run(["plan", str(out), "-o", str(tmp_path / "example.ods")], capsys)
    assert code == 0, err


def test_pictures_that_cannot_be_copied_are_notes_or_errors(tool: Path, tmp_path: Path) -> None:
    (tool / "templates" / "resources" / "EX-D9F.png").unlink()
    doc, notes = imported(tool)
    assert "image" not in doc.connectors[D9F]
    assert any("the picture resources/EX-D9F.png is not next to the harness" in n for n in notes)
    (tool / "templates" / "resources" / "EX-D9F.png").write_bytes(png())
    doc, _ = imported(tool)
    out = tmp_path / "x" / "example.yml"
    (out.parent / "resources").mkdir(parents=True)
    (out.parent / "resources" / "EX-D9F.png").write_bytes(png(b"\xff\x00\x00"))
    with pytest.raises(DocError, match="is a different picture"):
        doc.save(out)
    assert not out.exists()


def test_harness_errors_name_the_file_and_the_line(tool: Path) -> None:
    bad = tool / "bad.yaml"
    bad.write_text("connectors:\n  J1: {pincount: 2\n", encoding="utf-8")
    with pytest.raises(ToolImportError, match=r"^bad.yaml, line \d+, column \d+: not valid YAML"):
        import_tool_harness(bad)
    bad.write_text("connectors:\n  J1: {pincount: 2}\n  J1: {pincount: 3}\n", encoding="utf-8")
    with pytest.raises(ToolImportError, match=r"bad.yaml, line 3.*J1 is written twice"):
        import_tool_harness(bad)
    bad.write_text("- just a list\n", encoding="utf-8")
    with pytest.raises(ToolImportError, match="no mapping at the top"):
        import_tool_harness(bad)
    bad.write_bytes(b"connectors:\n  J1: {type: \xff}\n")
    with pytest.raises(ToolImportError, match="not UTF-8"):
        import_tool_harness(bad)
    bad.write_text("x: !!python/object/apply:os.system ['true']\n", encoding="utf-8")
    with pytest.raises(ToolImportError, match="not valid YAML"):  # the safe loader only
        import_tool_harness(bad)
    bad.write_text("connectors:\n  J1: {pincount: 2}\ncables:\n  J1: {wirecount: 1}\n")
    with pytest.raises(ToolImportError, match="a connector and of a cable"):
        import_tool_harness(bad)


def test_a_large_file_or_an_expanding_file_is_refused(tool: Path) -> None:
    big = tool / "big.yaml"
    with big.open("wb") as f:
        f.truncate(MAX_BYTES + 1)
    with pytest.raises(ToolImportError, match="larger than 5 MB"):
        import_tool_harness(big)
    lines = ["a0: &a0 [x, x, x, x, x, x, x, x, x, x]"]
    lines += [f"a{i}: &a{i} [{', '.join([f'*a{i - 1}'] * 10)}]" for i in range(1, 8)]
    bomb = tool / "bomb.yaml"
    bomb.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(ToolImportError, match="too large or nested too deep"):
        import_tool_harness(bomb)


def test_an_anchor_in_two_templates_files_is_an_error(tool: Path) -> None:
    again = tool / "again.yaml"
    again.write_text("cables:\n  - &example_twisted_pair {wirecount: 2}\n", encoding="utf-8")
    with pytest.raises(ToolImportError, match=r"&example_twisted_pair is defined a second time"):
        import_tool_harness(tool / "EXAMPLE_harness.yaml", [tool / "templates", again])


def test_cli_import_tool(tool: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "result" / "example.yml"
    args = ["import-tool", str(tool / "EXAMPLE_harness.yaml"), "-o", str(out)]
    code, text, err = run([*args, "--templates", str(tool / "templates")], capsys)
    assert code == 3, err  # written, but a length without a unit is left (HF2-18)
    assert "note: metadata.company: the logo file templates/logo/example.png" in text
    assert text.splitlines()[-4:-1] == [
        f"wrote {out}",
        f"wrote {out.with_name('example.meta.yaml')}",
        f"wrote {out.parent / 'resources' / 'EX-D9F.png'}",
    ]
    assert "--length-unit" in text.splitlines()[-1]
    assert sorted(p.name for p in out.parent.rglob("*")) == [
        "EX-D9F.png",
        "example.meta.yaml",
        "example.yml",
        "resources",
    ]
    alone = tmp_path / "alone" / "EXAMPLE_harness.yaml"  # no templates file next to it
    alone.parent.mkdir()
    alone.write_bytes(HARNESS.read_bytes())
    code, _, err = run(["import-tool", str(alone), "-o", str(tmp_path / "a.yml")], capsys)
    assert code == 1 and "*example_d9_female is not found" in err
    assert "--without-templates" in err
    same = ["import-tool", str(tool / "EXAMPLE_harness.yaml"), "-o", str(tool / "x.txt")]
    assert run(same, capsys)[0] == 2
    src = str(tool / "EXAMPLE_harness.yaml")
    into = ["import-tool", src, "-o", src, "--templates", str(tool / "templates")]
    assert run(into, capsys)[0] == 2  # never over the input file
    assert (tool / "EXAMPLE_harness.yaml").read_bytes() == HARNESS.read_bytes()


# ---- the templates into the library -------------------------------------------------------------
def test_read_tool_templates_gives_each_anchor_with_its_merges() -> None:
    found = read_tool_templates(TEMPLATES / "EXAMPLE_connectors.yaml")
    assert found["example_d9_male"]["type"] == "EXAMPLE D-sub 9 male"
    assert found["example_d9_male"]["pincount"] == 9  # merged from example_d9_female
    assert set(read_tool_templates(TEMPLATES)) >= {"example_sensor", "example_twisted_pair"}


def test_import_templates_writes_library_entries(tool: Path, tmp_path: Path) -> None:
    lib_dir = tmp_path / "library"
    notes: list[str] = []
    written = import_tool_templates(tool / "templates", lib_dir, notes=notes)
    assert all(p.resolve().is_relative_to(lib_dir.resolve()) for p in written)
    lib = load_library(lib_dir)
    assert not lib.problems
    assert {e.name for e in lib.entries} == {
        "example_d9_female",
        "example_d9_male",
        "example_banana_red",
        "example_banana_black",
        "example_sensor",
        "example_splice",
        "example_splice_2",
        "example_ferrule",
    }
    assert {c.name for c in lib.cables} == {"example_pigtail_4", "example_twisted_pair"}
    d9 = lib.find("example_d9_female")
    assert d9.pin("4").level == "RS422" and d9.pin("1").function == "Ground"
    assert d9.pin("2").level is None  # 'NC' is not data
    assert d9.attrs["image"]["src"] == "resources/EX-D9F.png"
    assert (lib_dir / "resources" / "EX-D9F.png").read_bytes() == png()
    assert "length" not in lib.find_cable("example_pigtail_4").attrs
    assert "image" not in lib.find("example_splice_2").attrs  # the path leaves the folder
    for note in (
        "*example_marker (markers): the library holds connectors and cables only: not imported.",
        "*example_empty_cable: the cable has no wirecount and no colours: not imported.",
    ):
        assert note in notes
    assert any("*example_splice: the picture resources/missing-EX-splice.png" in n for n in notes)
    assert any("*example_splice_2: the picture ../outside/EX.png is not a path" in n for n in notes)
    for path in lib_dir.glob("*.yml"):  # pure WireViz: upstream reads each entry file
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert set(data) <= {"connectors", "cables", "connections"}
        assert "pinlevel" not in path.read_text(encoding="utf-8")
        wireviz.parse(path, return_types="harness")
    doc = HarnessDoc()
    assert add_entry(doc, lib.find("example_sensor")) == "J1"
    assert doc.meta.pins["J1"]["2"].level == "3V3"


def test_import_templates_replaces_only_when_asked(tool: Path, tmp_path: Path) -> None:
    lib_dir = tmp_path / "library"
    import_tool_templates(tool / "templates" / "EXAMPLE_cables.yaml", lib_dir)
    before = sorted(p.name for p in lib_dir.iterdir())
    with pytest.raises(LibraryError, match="example_pigtail_4"):
        import_tool_templates(tool / "templates", lib_dir)
    assert sorted(p.name for p in lib_dir.iterdir()) == before  # nothing is written
    import_tool_templates(tool / "templates", lib_dir, replace=True)
    assert len(load_library(lib_dir).entries) == 8


def test_cli_library_import_templates(
    tool: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lib_dir = tmp_path / "library"
    args = ["library", "import-templates", str(tool / "templates"), "--dir", str(lib_dir)]
    code, text, err = run(args, capsys)
    assert code == 0, err
    assert "note: *example_marker (markers)" in text
    assert f"wrote {lib_dir / 'example_sensor.yml'}" in text
    code, _, err = run(args, capsys)
    assert code == 1 and "--replace" in err
    assert run([*args, "--replace"], capsys)[0] == 0
    missing = ["library", "import-templates", str(tmp_path / "none"), "--dir", str(lib_dir)]
    assert run(missing, capsys)[0] == 1


def test_cli_import_tool_reads_a_misaligned_list_by_position_only_when_asked(
    tool: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AUD-52, decision D20: `--by-position` is the confirmation."""
    from hds.meta import load_meta

    out = tmp_path / "example.yml"
    args = ["import-tool", str(tool / "EXAMPLE_harness.yaml"), "--templates"]
    args += [str(tool / "templates"), "-o", str(out)]
    code, text, err = run(args, capsys)
    assert code == 3, err  # a length without a unit is left (HF2-18)
    assert "pinlevel has 3 values for 4 pins, so it is left out" in text
    assert BOX_NEW not in load_meta(out.with_name("example.meta.yaml")).pins
    code, text, err = run([*args, "--by-position"], capsys)
    assert code == 3, err  # a length without a unit is left (HF2-18)
    assert "pinlevel has 3 values for 4 pins. They are read in" in text
    pins = load_meta(out.with_name("example.meta.yaml")).pins[BOX_NEW]
    assert {p: r.level for p, r in pins.items()} == {"1": "5V", "2": "5V", "3": "GND"}
