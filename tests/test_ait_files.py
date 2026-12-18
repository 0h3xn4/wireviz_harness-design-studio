# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Harness files of an AIT engineer's own WireViz tool (December 2026), as they come: part
templates kept in a separate templates file (`<<: *name`, as `wireviz --prepend` reads them),
`pinlevel` and `pinfunction` on the connectors, an HTML logo in `metadata.company`, revision
keys such as X.X.X and SV001, connector names with spaces, brackets and semicolons, a reversed
pin range, lengths without a unit or of 0, and empty lists.

- Opening one (`load_harness`, `HarnessDoc.load`, `render`) says what the file is, names the
  templates that are not in it and asks for the import; the command line prints the command.
- The import (`import_tool_harness`) with the templates file makes pure WireViz that upstream
  WireViz renders, and `drc`, `plan` and `export` run on it.

The files under tests/fixtures/tool_format/ait are copies of the three files the engineer sent,
with the names of people and of the project replaced by EXAMPLE. Their templates file is not
the engineer's: it holds invented EXAMPLE parts with the same anchor names."""

from __future__ import annotations

import io
import re
import shutil
import struct
import zipfile
import zlib
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.adapter import ToolFormatError, load_harness
from hds.cli import main
from hds.export import render_files
from hds.tool_import import (
    MissingTemplatesError,
    find_templates,
    import_tool_harness,
    templates_needed,
)
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

AIT = Path(__file__).parent / "fixtures" / "tool_format" / "ait"
TEMPLATES = AIT / "templates" / "EXAMPLE_parts.yaml"
TH1 = AIT / "EXAMPLE_TH1-VRW_StandAlone.yaml"
SAT = AIT / "EXAMPLE_SAT_RW-D01-P02-H101.yaml"
HTV = AIT / "EXAMPLE_HTV32-inside.yaml"
FILES = (TH1, SAT, HTV)
TH1_TEMPLATES = [
    "microd25mpigtail",
    "amphenol_865609SLTLF_24_28",
    "banana_socket_4mm_black_screw",
    "banana_socket_4mm_red_screw",
    "microd25fpigtail",
    "pigtail_25_codes",
]
HTV_TEMPLATES = [
    "amphenol_865609PLTXLF_24_28",
    "banana_socket_4mm_red_screw",
    "banana_socket_4mm_black_screw",
]


def run(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(args)
    return code, buf.getvalue(), capsys.readouterr().err


def test_the_fixtures_name_no_person() -> None:
    for f in FILES:
        names = set(re.findall(r"\bname: ([^,}\n]+)", f.read_text(encoding="utf-8")))
        assert names <= {"EXAMPLE author", "''", "EX", "din-6771"}, f.name


@pytest.mark.parametrize(
    ("path", "aliases", "line", "keys"),
    [
        (TH1, TH1_TEMPLATES, 14, ("pinlevel", "pinfunction")),
        (HTV, HTV_TEMPLATES, 19, ("pinlevel", "pinfunction")),
        (SAT, [], 0, ("pinlevel", "pinfunction")),
    ],
    ids=["templates", "templates-and-empty-lists", "pin-keys-only"],
)
def test_opening_a_tool_file_says_what_it_is(
    path: Path, aliases: list[str], line: int, keys: tuple[str, ...], tmp_path: Path
) -> None:
    """Before: "not valid YAML: found undefined alias" or "Connector.__init__() got an
    unexpected keyword argument 'pinlevel'"."""
    for read in (load_harness, HarnessDoc.load, lambda p: render_files(p, tmp_path, ["svg"])):
        with pytest.raises(ToolFormatError) as exc:
            read(path)
        err = exc.value
        assert (list(err.aliases), err.line, err.keys) == (aliases, line, keys)
        text = str(err)
        assert "undefined alias" not in text and "__init__" not in text
        assert text.startswith(f"{path.name} comes from your WireViz tool: ")
        assert "Import it" in text and f"keeps {path.name} as it is" in text
        assert "sidecar" not in text and "prepend" not in text  # no jargon
        if aliases:
            assert f"uses {len(aliases)} parts from the templates file" in text
            assert aliases[0] in text and f"first on line {line}" in text
        else:
            assert "pinlevel and pinfunction lists" in text
    assert not list(tmp_path.iterdir())  # nothing rendered


def test_a_plain_wireviz_file_with_its_own_anchors_still_opens(tmp_path: Path) -> None:
    f = tmp_path / "anchors.yml"
    f.write_text(
        "connectors:\n  X1: &d9 {type: EXAMPLE D-sub 9, pincount: 9}\n  X2: {<<: *d9}\n"
        "cables:\n  W1: {wirecount: 1, colors: [RD]}\n"
        "connections:\n  - - X1: [1]\n    - W1: [1]\n    - X2: [1]\n",
        encoding="utf-8",
    )
    assert set(load_harness(f).harness.connectors) == {"X1", "X2"}


def test_a_broken_yaml_file_keeps_its_yaml_message(tmp_path: Path) -> None:
    f = tmp_path / "broken.yml"
    f.write_text("connectors:\n  X1: [\n", encoding="utf-8")
    with pytest.raises(Exception, match="not valid YAML") as exc:
        load_harness(f)
    assert not isinstance(exc.value, ToolFormatError)


def test_the_command_line_prints_the_import_command(capsys: pytest.CaptureFixture[str]) -> None:
    for cmd in ("drc", "render", "plan", "export"):
        code, _out, err = run([cmd, str(TH1)], capsys)
        assert code == 1, cmd
        assert "microd25mpigtail" in err
        assert f"To import it: harness-design-studio import-tool {TH1} --templates" in err
        assert f"-o {TH1.with_suffix('.yml')}" in err
    code, _out, err = run(["drc", str(SAT)], capsys)
    assert code == 1 and "--templates" not in err  # no templates needed
    assert f"import-tool {SAT} -o {SAT.with_suffix('.yml')}" in err


def test_the_templates_a_harness_needs() -> None:
    assert templates_needed(TH1) == TH1_TEMPLATES
    assert templates_needed(HTV) == HTV_TEMPLATES
    assert templates_needed(SAT) == []


def test_without_its_templates_file_the_import_names_them(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    with pytest.raises(MissingTemplatesError) as exc:
        import_tool_harness(TH1)
    assert list(exc.value.aliases) == TH1_TEMPLATES and exc.value.line == 14
    assert "--templates" not in str(exc.value)  # the Workbench shows it too
    assert "wireviz --prepend" in str(exc.value)
    alone = tmp_path / "in" / TH1.name  # no templates file next to it
    alone.parent.mkdir()
    alone.write_bytes(TH1.read_bytes())
    code, _out, err = run(["import-tool", str(alone), "-o", str(tmp_path / "x.yml")], capsys)
    assert code == 1 and "Use --templates FILE" in err
    assert not (tmp_path / "x.yml").exists()


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_the_import_renders_with_upstream_wireviz(path: Path, tmp_path: Path) -> None:
    doc, _notes = import_tool_harness(path, [TEMPLATES])
    out = tmp_path / path.with_suffix(".yml").name
    doc.save(out)
    data = yaml.safe_load(out.read_text(encoding="utf-8"))
    assert "pinlevel" not in out.read_text(encoding="utf-8")
    harness = wireviz.parse(data, return_types="harness")
    assert harness.connectors
    for cmd in (["drc"], ["plan"], ["export"]):
        assert main([*cmd, str(out)]) in (0, 1)  # findings, no failure to read
    assert (tmp_path / f"{out.stem}.svg").is_file()
    assert (tmp_path / f"{out.stem}.ods").is_file()


def test_what_the_import_keeps_of_the_ait_files(tmp_path: Path) -> None:
    th1, notes = import_tool_harness(TH1, [TEMPLATES])
    # names with spaces, brackets and a semicolon stay; the templates are merged in
    assert th1.connectors["uD25F [TH1; VRW-D-6]"]["type"] == "EXAMPLE Micro-D 25 receptacle"
    assert th1.connectors["Banana socket RED [PWR]"]["color"] == "RD"
    assert th1.cables["W1"]["type"] == "EXAMPLE pigtail wires"
    assert th1.cables["W1"]["length"] in ("400 mm", 400) or th1.cables["W1"].get("length_unit")
    assert "X.X.X" in th1.data["metadata"]["revisions"]
    # the logo tag stays with its local path; the picture is not in the fixtures: a note
    logo = '<img src="templates/logo/EXAMPLE_logo.png" width="80" height="30">'
    assert th1.data["metadata"]["company"] == logo
    assert any("Put the logo at templates/logo/EXAMPLE_logo.png" in n for n in notes)
    assert th1.meta.pins["uD25F [TH1; VRW-D-6]"]["14"].level == "RS422"
    assert "3" not in th1.meta.pins["uD25F [TH1; VRW-D-6]"]  # NC is a placeholder
    sat, notes = import_tool_harness(SAT, [])
    # the reversed range [4-1] keeps its order: 11, 12, 28, 29 -> 4, 3, 2, 1
    ends = [
        (c[0]["BB-OSE (S) [AVI-D02(S)]"], c[2]["FSSE1 [J102]"])
        for c in sat.data["connections"]
        if "FSSE1 [J102]" in c[2] and "Shielded and twisted 4 wire" in c[1]
    ]
    assert ends == [([11], [4]), ([12], [3]), ([28], [2]), ([29], [1])]
    assert "SV001" in sat.data["metadata"]["revisions"]
    # a list with 24 values for 25 pins is not read by position unless asked (AUD-52)
    assert not any(p.level for p in sat.meta.pins.get("VRWD6 [J1]", {}).values())
    # a cable name with commas is one name in the notes
    unit = next(n for n in notes if "has no unit" in n)
    assert '"Single AWG 24 Wire, PTFE isolated, Red"' in unit
    htv, notes = import_tool_harness(HTV, [TEMPLATES])
    assert "length" not in htv.cables["Ethernet"]  # 0.0 is the empty value of the tool
    assert htv.cables["RS422_1"].get("colors", []) == []
    assert htv.connectors["Tvac-inside"].get("pinlabels", []) == []


def test_the_original_file_is_never_written(tmp_path: Path) -> None:
    src = tmp_path / TH1.name
    shutil.copy(TH1, src)
    before = src.read_bytes()
    doc, _notes = import_tool_harness(src, [TEMPLATES])
    doc.save(src.with_suffix(".yml"))
    assert src.read_bytes() == before


# ---- the company logo (a local picture; the real logo is never in the repository) ------------
def placeholder_png() -> bytes:
    """A neutral grey picture of 2 x 1 pixels, made here (no real logo)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    head = struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0)
    rows = zlib.compress(b"\x00" + b"\x80\x80\x80" * 2)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", rows) + chunk(b"IEND", b"")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The AIT files in a project folder with a placeholder logo where their tool keeps it
    (`../templates/logo/` of the harness folder)."""
    root = tmp_path / "project"
    shutil.copytree(AIT, root / "harnesses")
    logo = root / "templates" / "logo" / "EXAMPLE_logo.png"
    logo.parent.mkdir(parents=True)
    logo.write_bytes(placeholder_png())
    return root


def test_the_company_logo_is_kept_and_copied_with_the_harness(project: Path) -> None:
    src = project / "harnesses" / SAT.name
    doc, notes = import_tool_harness(src, [])
    tag = '<img src="logo/EXAMPLE_logo.png" width="80" height="30">'
    assert doc.data["metadata"]["company"] == tag  # out of the folder: next to it, in logo/
    assert any("the logo ../templates/logo/EXAMPLE_logo.png is kept as logo/" in n for n in notes)
    out = project / "out" / "sat.yml"
    doc.save(out)
    assert (out.parent / "logo" / "EXAMPLE_logo.png").read_bytes() == placeholder_png()
    # upstream WireViz writes the tag into the title block of its HTML page
    with redirect_stdout(io.StringIO()):
        wireviz.parse(out, output_formats=("html",), output_dir=out.parent, output_name="sat")
    assert tag in (out.parent / "sat.html").read_text(encoding="utf-8")
    # an HTML page in another folder gets the logo too; a Save As to another folder as well
    other = project / "elsewhere"
    render_files(out, other, ["html"], warnings=[])
    assert (other / "logo" / "EXAMPLE_logo.png").read_bytes() == placeholder_png()
    reopened = HarnessDoc.load(out)
    reopened.save(project / "copy" / "sat.yml")
    assert (project / "copy" / "logo" / "EXAMPLE_logo.png").is_file()


def test_the_plan_cover_shows_no_logo_tag(project: Path) -> None:
    src = project / "harnesses" / SAT.name
    doc, _notes = import_tool_harness(src, [])
    out = project / "out" / "sat.yml"
    doc.save(out)
    assert main(["plan", str(out)]) in (0, 1)
    content = zipfile.ZipFile(out.with_suffix(".ods")).read("content.xml").decode("utf-8")
    assert "&lt;img" not in content and "<img" not in content


@pytest.mark.parametrize(
    ("company", "kept"),
    [
        ('<img src="https://example.invalid/logo.png" width="80">', None),
        ('<img src="data:image/png;base64,AAAA">', None),
        ('<img src="logo.exe">', None),
        (
            '<img src="pic.png" onerror="alert(1)" width="80" height="30px" alt="EX <b>">',
            '<img src="pic.png" width="80" height="30px" alt="EX &lt;b&gt;">',
        ),
        ('<b>EXAMPLE GmbH</b> <img src="pic.png">', '<img src="pic.png"> EXAMPLE GmbH'),
    ],
    ids=["link", "data", "not-a-picture", "attributes", "text"],
)
def test_only_a_local_picture_tag_is_kept(company: str, kept: str | None, tmp_path: Path) -> None:
    (tmp_path / "pic.png").write_bytes(placeholder_png())
    harness = tmp_path / "h.yaml"
    harness.write_text(
        f"metadata:\n  company: '{company}'\nconnectors:\n  X1: {{pincount: 1}}\n",
        encoding="utf-8",
    )
    doc, notes = import_tool_harness(harness)
    assert doc.data["metadata"].get("company") == kept
    if kept is None:
        assert any(
            "not a picture file on this computer" in n and "opens no link" in n for n in notes
        )


# ---- the templates file is found, or the harness opens without it (Burki, 2026-12-17) ------------
def _layout(root: Path, harness: Path, sub: str) -> Path:
    """A copy of `harness` in `root/sub` with the templates in `root/templates`, as the tool
    keeps them; returns the copy."""
    (root / "templates").mkdir(parents=True, exist_ok=True)
    shutil.copy(TEMPLATES, root / "templates" / TEMPLATES.name)
    out = root / sub / harness.name
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(harness, out)
    return out


@pytest.mark.parametrize("sub", [".", "harnesses"], ids=["templates-folder", "folder-next-to-it"])
def test_the_templates_file_next_to_the_harness_is_found(sub: str, tmp_path: Path) -> None:
    harness = _layout(tmp_path, HTV, sub)
    found = find_templates(harness, templates_needed(harness))
    assert found == [tmp_path / "templates" / TEMPLATES.name]
    doc, _notes = import_tool_harness(harness, found)
    assert doc.connectors["Dsub9_1"]["type"]  # the part of the templates file


def test_the_templates_found_must_hold_every_template(tmp_path: Path) -> None:
    harness = tmp_path / HTV.name
    shutil.copy(HTV, harness)
    assert find_templates(harness, templates_needed(harness)) == []  # nothing next to it
    part = tmp_path / "templates" / "part.yaml"
    part.parent.mkdir()
    part.write_text("connectors:\n  - &amphenol_865609PLTXLF_24_28 {pincount: 9}\n", "utf-8")
    assert find_templates(harness, templates_needed(harness)) == []  # 1 of 3: not enough
    # a file chosen before (extra) is read too, for the templates that the file next to the
    # harness does not define (HF2-06: the file next to the harness comes first)
    assert find_templates(harness, templates_needed(harness), [TEMPLATES]) == [part, TEMPLATES]


def test_templates_files_come_before_the_files_that_use_them(tmp_path: Path) -> None:
    folder = tmp_path / "templates"
    folder.mkdir()
    (folder / "a_parts.yaml").write_text(
        "connectors:\n  - &ex_part {<<: *ex_base, pincount: 2}\n", encoding="utf-8"
    )
    (folder / "b_base.yaml").write_text("base:\n  - &ex_base {type: EX}\n", encoding="utf-8")
    (folder / "c_other.yaml").write_text("other:\n  - &ex_other {type: EX}\n", "utf-8")
    harness = tmp_path / "h.yaml"
    harness.write_text(
        "connectors:\n  X1: {<<: *ex_part}\n  X2: {<<: *ex_part}\n"
        "cables:\n  W1: {wirecount: 1}\n"
        "connections:\n  - - X1: [1]\n    - W1: [1]\n    - X2: [1]\n",
        encoding="utf-8",
    )
    found = find_templates(harness, ["ex_part"])
    assert [f.name for f in found] == ["b_base.yaml", "a_parts.yaml"]  # not the unused file
    doc, _ = import_tool_harness(harness, found)
    assert doc.connectors["X1"]["type"] == "EX"


@pytest.mark.parametrize("path", [TH1, HTV], ids=lambda p: p.stem)
def test_without_the_templates_file_the_parts_keep_what_the_harness_says(
    path: Path, tmp_path: Path
) -> None:
    """No part is guessed: a part gets only the pins and wires the harness uses, no type, and a
    WireViz note that the drawing shows. The result renders with upstream WireViz."""
    doc, notes = import_tool_harness(path, without_templates=True)
    assert notes[0].endswith(
        "the template is not found, so these parts have only the pins and wires that the "
        "harness uses, and no type or part number. The drawing says so. Import again with the "
        "templates file to get the full parts."
    )
    out = tmp_path / "out.yml"
    doc.save(out)
    data = yaml.safe_load(out.read_text(encoding="utf-8"))
    harness = wireviz.parse(data, return_types="harness")
    if path == HTV:
        x = data["connectors"]["Dsub9_1"]
        assert x == {
            "pins": [1, 2, 3, 4],
            "notes": "Template amphenol_865609PLTXLF_24_28 not found",
        }
        assert harness.connectors["GND_1"].pins == [1]
    else:
        w1 = data["cables"]["W1"]  # its own wirecount and colors stay
        assert w1["wirecount"] == 25 and w1["notes"] == "Template pigtail_25_codes not found"
        assert "type" not in data["connectors"]["Dsub9 [TH1; G56]"]
        assert data["connectors"]["Dsub9 [TH1; G56]"]["pinlabels"][3] == "RX_P"
    assert not [n for n in notes if "templates not found" in n]  # the stand-in file is not named


def test_a_part_without_template_and_wires_is_left_out(tmp_path: Path) -> None:
    harness = tmp_path / "h.yaml"
    harness.write_text(
        "connectors:\n  X1: {<<: *ex_d9}\n  X2: {<<: *ex_d9}\n  X3: {<<: *ex_d9}\n"
        "cables:\n  W1: {<<: *ex_cable}\n  W2: {<<: *ex_cable}\n"
        "connections:\n  - - X1: [2, 5]\n    - W1: [1, s]\n    - X2: [7, 1]\n",
        encoding="utf-8",
    )
    doc, notes = import_tool_harness(harness, without_templates=True)
    assert doc.connectors["X1"]["pins"] == [2, 5] and doc.connectors["X2"]["pins"] == [1, 7]
    assert "X3" not in doc.connectors and "W2" not in doc.cables
    assert doc.cables["W1"]["wirecount"] == 1 and doc.cables["W1"]["shield"] is True
    assert "X3: left out: template ex_d9 not found and no wire uses it." in notes
    with pytest.raises(MissingTemplatesError):
        import_tool_harness(harness)


def test_the_command_line_finds_the_templates_or_goes_without(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    harness = _layout(tmp_path, HTV, "harnesses")
    out = tmp_path / "out" / "htv.yml"
    code, text, err = run(["import-tool", str(harness), "-o", str(out)], capsys)
    assert code == 0, err
    assert f"templates file found: {tmp_path / 'templates' / TEMPLATES.name}" in text
    assert "type" in yaml.safe_load(out.read_text(encoding="utf-8"))["connectors"]["Dsub9_1"]
    alone = tmp_path / "other" / "alone" / HTV.name  # no templates folder near it
    alone.parent.mkdir(parents=True)
    shutil.copy(HTV, alone)
    code, _text, err = run(["import-tool", str(alone), "-o", str(tmp_path / "a.yml")], capsys)
    assert code == 1 and "--without-templates" in err
    cmd = ["import-tool", str(alone), "--without-templates", "-o", str(tmp_path / "a.yml")]
    code, text, err = run(cmd, capsys)
    assert code == 0, err
    assert "the template is not found" in text


def test_a_logo_out_of_the_folder_that_is_not_there_keeps_its_place(tmp_path: Path) -> None:
    """Before: "../templates/logo/x.png is not a local picture file", and the logo was gone."""
    harness = tmp_path / "harnesses" / "h.yaml"
    harness.parent.mkdir()
    harness.write_text(
        'metadata:\n  company: \'<img src="../templates/logo/EX.png" width="80">\'\n'
        "connectors:\n  X1: {pincount: 1}\n",
        encoding="utf-8",
    )
    doc, notes = import_tool_harness(harness)
    assert doc.data["metadata"]["company"] == '<img src="logo/EX.png" width="80">'
    assert (
        "metadata.company: the logo file ../templates/logo/EX.png is not there. Put the logo at "
        "logo/EX.png next to the saved .yml: the HTML page shows it from there." in notes
    )
