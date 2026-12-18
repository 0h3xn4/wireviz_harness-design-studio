# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 2, batch F3 (import and naming), in the core and on the command line.

- HF2-06: a templates file chosen for an earlier project never wins over the templates file
  next to the harness. Task: import the harnesses of a second project. Likely error: not reading
  the notes line with the old path. Consequence: parts of the wrong project in the BOM.
- HF2-17: two templates files next to the harness that define a part differently: the import
  does not pick one by file name; it stops and names the files.
- HF2-16: a batch import takes a unit for each file.
- HF2-18: `import-tool` with lengths left without a unit gives exit code 3 (the files are still
  written) and a column of them in the summary. Task: script an import. Likely error: checking
  only the exit code. Consequence: a BOM 1000 times too long.
- HF2-19: Open example into a folder whose `config/` is the person's own is refused.
- HF2-05: a partner name (`PL_TX` on the OBC) reads both ways: Connect by signal names ticks
  neither reading, and the direction rule reads no direction from it.
- HF2-20: `naming.json` `devices` gives `same_endings` and `prefixes` for one device only.
- HF2-23: a new harness from a link ticks no connector when two of the device have the
  interface."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.adapter import load_harness
from hds.block_harness import default_ends
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import BARE_LENGTHS, main
from hds.config import ConfigError, load_config
from hds.drc import run_drc
from hds.example_copy import ExampleError, copy_example, list_examples
from hds.gui.lookup import auto_direction, signal_matches
from hds.library import load_library
from hds.meta import ConnectorMeta
from hds.signal_names import naming_hint, naming_of, relation
from hds.tool_import import (
    TemplatesConflictError,
    find_templates,
    import_tool_files,
    templates_needed,
)
from hds.yaml_writer import HarnessDoc

AIT = Path(__file__).parent / "fixtures" / "tool_format" / "ait"
HTV = "EXAMPLE_HTV32-inside.yaml"
SAT = "EXAMPLE_SAT_RW-D01-P02-H101.yaml"
FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


def _project(root: Path, name: str) -> Path:
    """A copy of the AIT fixture folder (harnesses and templates/) as project `name`."""
    shutil.copytree(AIT, root / name)
    return root / name


def _old_parts(path: Path, plug: str) -> Path:
    """A templates file with the same anchors as the project's, the D-sub 9 plug typed `plug`."""
    text = (AIT / "templates" / "EXAMPLE_parts.yaml").read_text(encoding="utf-8")
    path.write_text(text.replace("EXAMPLE D-sub 9 plug", plug), encoding="utf-8")
    return path


def _plug_type(folder: Path, name: str) -> str:
    data = yaml.safe_load((folder / name).read_text(encoding="utf-8"))
    return str(data["connectors"]["Dsub9_1"]["type"])


# ---- HF2-06 / HF2-17 -----------------------------------------------------------------------------
def test_the_templates_next_to_the_harness_win_over_a_remembered_file(tmp_path: Path) -> None:
    old = _old_parts(tmp_path / "old_parts.yaml", "OLD-PROJECT D-sub 9 plug")
    proj = _project(tmp_path, "projB")
    harness = proj / HTV
    found = find_templates(harness, templates_needed(harness), [old])
    assert found == [proj / "templates" / "EXAMPLE_parts.yaml"]
    results = import_tool_files([harness], tmp_path / "out", extra_templates=[old], write=True)
    assert results[0].ok, results[0].problem
    assert _plug_type(tmp_path / "out", "EXAMPLE_HTV32-inside.yml") == "EXAMPLE D-sub 9 plug"
    # a remembered file still serves the templates that nothing next to the harness defines
    alone = tmp_path / "alone"
    alone.mkdir()
    shutil.copy(harness, alone / HTV)
    assert find_templates(alone / HTV, templates_needed(alone / HTV), [old]) == [old]
    # the files the person chose for this import come first
    assert find_templates(harness, templates_needed(harness), (), [old]) == [old]


def test_two_templates_files_that_differ_are_not_picked_by_file_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    proj = _project(tmp_path, "projB")
    _old_parts(proj / "templates" / "EXAMPLE_parts-rev1.yaml", "OLD REV D-sub 9 plug")
    harness = proj / HTV
    with pytest.raises(TemplatesConflictError) as caught:
        find_templates(harness, templates_needed(harness))
    assert "amphenol_865609PLTXLF_24_28" in caught.value.anchors
    assert {f.name for f in caught.value.files} == {"EXAMPLE_parts.yaml", "EXAMPLE_parts-rev1.yaml"}
    out = tmp_path / "rev.yml"
    assert main(["import-tool", str(harness), "-o", str(out)]) == 1
    err = capsys.readouterr().err
    assert "EXAMPLE_parts-rev1.yaml" in err and "--templates" in err and "differently" in err
    assert not out.exists()
    # the same content twice is fine
    shutil.copy(proj / "templates" / "EXAMPLE_parts.yaml", proj / "templates" / "copy.yaml")
    (proj / "templates" / "EXAMPLE_parts-rev1.yaml").unlink()
    assert len(find_templates(harness, templates_needed(harness))) == 1
    # a batch import names the problem in its row and imports the other files
    _old_parts(proj / "templates" / "EXAMPLE_parts-rev1.yaml", "OLD REV D-sub 9 plug")
    results = import_tool_files([harness], tmp_path / "many")
    assert "differently" in results[0].problem


# ---- HF2-16 / HF2-18 -----------------------------------------------------------------------------
def test_a_batch_takes_a_unit_for_each_file(tmp_path: Path) -> None:
    proj = _project(tmp_path, "p")
    bare: list[tuple[str, str, str]] = []
    trial = import_tool_files([proj], tmp_path / "out", write=False, bare=bare)
    files = sorted({f for f, _c, _v in bare})
    assert files and all(r.ok for r in trial)
    units = {files[0]: "mm"}
    import_tool_files([proj], tmp_path / "out", length_unit=units)
    data = yaml.safe_load((tmp_path / "out" / Path(files[0]).with_suffix(".yml")).read_text())
    assert {c.get("length_unit") for c in data["cables"].values() if "length" in c} == {"mm"}


def test_the_command_line_gives_code_3_for_lengths_without_a_unit(tmp_path: Path) -> None:
    proj = _project(tmp_path, "p")
    out = tmp_path / "out"
    text = io.StringIO()
    with redirect_stdout(text):
        code = main(["import-tool", str(proj), "-o", str(out)])
    assert code == BARE_LENGTHS == 3
    assert (out / Path(SAT).with_suffix(".yml")).is_file()  # written all the same
    out_text = text.getvalue()
    lines = out_text[out_text.index("summary:") :].splitlines()
    head = next(line for line in lines if line.startswith("FILE"))
    assert head.split() == ["FILE", "NOTES", "BARE", "LENGTHS", "PROBLEM"]
    row = next(line for line in lines if line.startswith(SAT))
    assert row.split()[2] != "0"
    with redirect_stdout(io.StringIO()):
        assert main(["import-tool", str(proj), "--length-unit", "m", "-o", str(out)]) == 0
        one = tmp_path / "one.yml"
        assert main(["import-tool", str(proj / SAT), "-o", str(one)]) == BARE_LENGTHS
        assert one.is_file()


# ---- HF2-19 --------------------------------------------------------------------------------------
def test_an_example_is_not_copied_into_a_project_with_its_own_config(tmp_path: Path) -> None:
    lead = next(e for e in list_examples() if not e.project)
    project = tmp_path / "myproj"
    (project / "config").mkdir(parents=True)
    (project / "config" / "requirements.csv").write_text("id,text\n", encoding="utf-8")
    with pytest.raises(ExampleError, match="own config folder"):
        copy_example(lead, project)
    assert sorted(p.name for p in (project / "config").iterdir()) == ["requirements.csv"]
    # an empty folder, and a second example into the folder of the first, still work
    first = tmp_path / "ex"
    copy_example(lead, first)
    other = next(e for e in list_examples() if not e.project and e.name != lead.name)
    copy_example(other, first)


# ---- HF2-05 --------------------------------------------------------------------------------------
def _doc(names_a: list[str], names_b: list[str]) -> HarnessDoc:
    """J1 (mates OBC) and P1 (mates PL) with the signal names, pins 1, 2, ..."""
    doc = HarnessDoc()
    for cid, names, dev in (("J1", names_a, "OBC"), ("P1", names_b, "PL")):
        doc.add_connector(cid, ", ".join(str(i) for i in range(1, len(names) + 1)))
        for i, name in enumerate(names, start=1):
            doc.set_signal(cid, str(i), name)
        doc.meta.connectors[cid] = ConnectorMeta(mates_device=dev)
    return doc


def _partner_doc() -> HarnessDoc:
    return _doc(["PL_TX", "PL_RX", "GND"], ["TX", "RX", "GND"])


def test_a_partner_name_that_reads_both_ways_is_not_ticked() -> None:
    doc = _partner_doc()
    matches = signal_matches(doc, "J1", "P1")
    sure = [(m.pin_a, m.pin_b) for m in matches if m.sure]
    assert sure == [("3", "3")]  # GND: same name
    unsure = {(m.signal_a, m.signal_b) for m in matches if not m.sure}
    assert unsure == {("PL_TX", "TX"), ("PL_TX", "RX"), ("PL_RX", "RX"), ("PL_RX", "TX")}
    # whose TX is PL_TX? the rules read no direction from it, as the proposal
    assert auto_direction(doc, "J1", "1") == ""
    assert auto_direction(doc, "P1", "1") == "out"
    # one reading only (the payload has no RX): the row is sure, as before
    one = _doc(["PL_TX"], ["TX"])
    assert [(m.relation, m.sure) for m in signal_matches(one, "J1", "P1")] == [("partner", True)]


def test_the_check_reads_no_direction_from_a_partner_name(tmp_path: Path) -> None:
    doc = _partner_doc()
    doc.add_wire(("J1", "1"), ("P1", "1"))  # the straight reading of the proposal
    doc.add_wire(("J1", "2"), ("P1", "2"))
    path = tmp_path / "h.yml"
    doc.save(path)
    report = run_drc(load_harness(path))
    hits = [f for f in report.findings if f.rule_id == "wire-direction"]
    assert hits == [], [f.message for f in hits]


# ---- HF2-20 --------------------------------------------------------------------------------------
def test_same_endings_can_hold_for_one_device_only(tmp_path: Path) -> None:
    n = naming_of({"devices": {"VRWD6": {"same_endings": [["A", "P"]]}}})
    assert relation("TXA", "RX_P", n) == ""  # not for every device
    assert relation("TXA", "RX_P", n.at("VRWD6", "OBC")) == "counterpart"
    assert relation("TXA", "RX_P", n.at("vrwd 6", "OBC")) == ""  # another name
    assert relation("TXA", "RX_N", n.at("VRWD6", "OBC")) == ""  # a crossing stays
    # the endings of a device never join the two lines of a pair with the project's
    both = naming_of(
        {"same_endings": [["A", "P"]], "devices": {"X": {"same_endings": [["A", "N"]]}}}
    )
    assert relation("TX_P", "RX_N", both.at("X")) == ""
    # the hint names the device, or says that the setting is for every device
    hint = naming_hint("TXA", "RX_P", None, "VRWD6", "OBC")
    assert '{"devices": {"VRWD6": {"same_endings": [["A", "P"]]}}}' in hint
    assert "for VRWD6 only" in hint
    assert "every device" in naming_hint("TXA", "RX_P")
    # naming.json takes it, and refuses a wrong one
    config = tmp_path / "config"
    config.mkdir()
    good = {"devices": {"VRWD6": {"same_endings": [["A", "P"]], "prefixes": ["RS422"]}}}
    (config / "naming.json").write_text(json.dumps(good), encoding="utf-8")
    assert load_config(config).file("naming").usable
    bad = {"devices": {"VRWD6": {"same_endings": [["P", "N"]]}}}
    (config / "naming.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ConfigError, match="devices"):
        load_config(config)


# ---- HF2-23 --------------------------------------------------------------------------------------
def test_two_connectors_with_the_interface_are_not_ticked(tmp_path: Path) -> None:
    d = load_blocks(FLATSAT / FILE_NAME)
    library = load_library(FLATSAT / "library")
    can = next(i for i in d.interfaces if {"OBC", "PCDU"} <= set(i.ends) and "CAN" in i.name)
    ends = {e.block: e for e in default_ends(d, [can.id], library)}
    pcdu = ends["PCDU"]
    assert pcdu.connectors == ()
    assert len(pcdu.choose) == 2
