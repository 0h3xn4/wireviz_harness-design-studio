# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 3, batch G3 (import, config and naming), in the core and on the command
line.

- HF3-05: a cable length without a unit that the import is not given a unit for is not written
  into the `.yml` (WireViz would read it in metres). The value as written goes into the sidecar
  (`imported.bare_lengths`), and `length-missing` names it at every Check until the length is
  typed with its unit. Task: import the team's tool harnesses, Check and Export days later.
  Likely error: missing the exit code 3 or the summary line once. Consequence: a BOM and a cut
  list 1000 times too long (100 m per cable), found only at procurement.
- HF3-21: a block rename also carries `config/naming.json` `devices.<old>` (in the same list,
  Change them too / Only here), and a `devices` key that names no device of the project is a
  finding of `wire-signal-mismatch`. Task: rename the wheel block, then Check. Likely error:
  waiving the new warnings as rename noise. Consequence: a waived warning hides a later real
  polarity swap on the RS-422 lines."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds import project_rename
from hds.adapter import load_harness
from hds.cli import BARE_LENGTHS, main
from hds.drc import run_drc
from hds.meta import Meta, MetaError, load_meta
from hds.signal_names import device_key
from hds.tool_import import import_tool_harness
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

AIT = Path(__file__).parent / "fixtures" / "tool_format" / "ait"
SAT = AIT / "EXAMPLE_SAT_RW-D01-P02-H101.yaml"
CABLE = "W11"  # a used cable (WireViz leaves out the unused ones: part-unused)
FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


def _findings(path: Path, rule: str) -> list[tuple[str, str]]:
    config = path.parent / "config"
    view = load_harness(path, config_dir=config if config.is_dir() else None)
    return [(f.target, f.message) for f in run_drc(view).findings if f.rule_id == rule]


# ---- HF3-05 ------------------------------------------------------------------------------------
def test_a_bare_length_is_not_written_and_is_kept_in_the_sidecar(tmp_path: Path) -> None:
    bare: list[tuple[str, str]] = []
    doc, notes = import_tool_harness(SAT, [AIT / "templates"], bare=bare)
    assert "length" not in doc.cables[CABLE] and "length_unit" not in doc.cables[CABLE]
    lengths = doc.meta.imported.bare_lengths
    assert lengths[CABLE] == "100.0" and len(lengths) == len(bare)
    assert (CABLE, "100.0") in bare  # the caller can still ask for the unit
    note = next(n for n in notes if "has no unit" in n)
    assert "not written" in note and ".meta.yaml" in note
    out = tmp_path / "sat.yml"
    doc.save(out)
    # pure WireViz: no length, so no 100 m in the BOM
    assert "length" not in yaml.safe_load(out.read_text(encoding="utf-8"))["cables"][CABLE]
    harness = wireviz.parse(out, return_types="harness")
    assert not any(c.length for c in harness.cables.values())
    side = yaml.safe_load((tmp_path / "sat.meta.yaml").read_text(encoding="utf-8"))
    assert side["imported"]["bare_lengths"][CABLE] == "100.0"
    # every Check names the value until the unit is typed
    found = dict(_findings(out, "length-missing"))
    assert CABLE in found and set(found) <= set(lengths)
    assert "100.0" in found[CABLE] and "no unit" in found[CABLE]


def test_a_chosen_unit_writes_the_length_and_no_sidecar_note() -> None:
    doc, _notes = import_tool_harness(SAT, [AIT / "templates"], length_unit="mm")
    assert (doc.cables[CABLE]["length"], doc.cables[CABLE]["length_unit"]) == (100, "mm")
    assert doc.meta.imported.bare_lengths == {}


def test_the_note_goes_once_the_length_is_typed_with_its_unit(tmp_path: Path) -> None:
    doc, _ = import_tool_harness(SAT, [AIT / "templates"])
    out = tmp_path / "sat.yml"
    doc.save(out)
    again = HarnessDoc.load(out)
    again.data["cables"][CABLE]["length"] = 100
    again.data["cables"][CABLE]["length_unit"] = "mm"
    again.save(out)
    after = load_meta(tmp_path / "sat.meta.yaml").imported.bare_lengths
    assert CABLE not in after and after  # the others still wait for their unit
    assert CABLE not in dict(_findings(out, "length-missing"))
    # a cable that is no longer there loses its note too (it is never an error)
    doc2, _ = import_tool_harness(SAT, [AIT / "templates"])
    doc2.meta.imported.bare_lengths["Gone cable"] = "5"
    doc2.save(tmp_path / "two.yml")
    two = load_meta(tmp_path / "two.meta.yaml").imported.bare_lengths
    assert "Gone cable" not in two and two[CABLE] == "100.0"


def test_the_sidecar_key_is_strict() -> None:
    assert Meta.from_dict({"imported": {"bare_lengths": {"W1": 100.0}}}).imported.bare_lengths == {
        "W1": "100.0"
    }
    with pytest.raises(MetaError, match="imported"):
        Meta.from_dict({"imported": {"lengths": {"W1": "1"}}})
    with pytest.raises(MetaError, match="imported.bare_lengths"):
        Meta.from_dict({"imported": {"bare_lengths": ["W1"]}})
    with pytest.raises(MetaError, match="imported.bare_lengths.W1"):
        Meta.from_dict({"imported": {"bare_lengths": {"W1": ""}}})


def test_the_command_line_still_gives_code_3_and_says_the_lengths_were_not_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "sat.yml"
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(["import-tool", str(SAT), "-o", str(out)])
    assert code == BARE_LENGTHS
    text = buf.getvalue()
    assert "not written" in text and "length-missing" in text
    assert "WireViz reads them in metres" not in text
    with redirect_stdout(io.StringIO()) as drc:
        main(["drc", str(out)])
    assert "length-missing" in drc.getvalue() and "100.0" in drc.getvalue()


# ---- HF3-21 ------------------------------------------------------------------------------------
@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _naming(folder: Path) -> dict[str, object]:
    data: dict[str, object] = json.loads(
        (folder / "config" / "naming.json").read_text(encoding="utf-8")
    )
    return data


def _mismatch_wires(folder: Path, harness: str = "W106.yml") -> list[str]:
    return [t for t, _m in _findings(folder / harness, "wire-signal-mismatch")]


def test_a_block_rename_carries_the_naming_devices_key(flatsat: Path) -> None:
    before = _mismatch_wires(flatsat)
    assert before == []  # the flatsat wheel writes RS422 A/B, which naming.json pairs for RW1
    plan = project_rename.plan_device(flatsat, "RW1", "RW1-FM")
    assert "naming.json: devices RW1 -> RW1-FM" in plan.lines
    assert "naming.json" in plan.files
    project_rename.apply(plan)
    devices = _naming(flatsat)["devices"]
    assert isinstance(devices, dict) and list(devices) == ["RW1-FM"]
    assert (flatsat / "config" / "naming.json.bak").is_file()
    text = (flatsat / "config" / "naming.json").read_text(encoding="utf-8")
    assert '"_sources"' in text and text.count("\n") > 20  # only the key changed
    # the harnesses now read the endings of the renamed device: no new warnings
    for side in ("W106.meta.yaml", "W102.meta.yaml"):
        assert "RW1-FM" in (flatsat / side).read_text(encoding="utf-8")
    assert _mismatch_wires(flatsat) == before
    # Undo writes the old key back
    project_rename.undo(plan)
    assert list(_naming(flatsat)["devices"]) == ["RW1"]  # type: ignore[arg-type]


def test_the_command_line_rename_lists_and_writes_naming_json(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "rename", "RW1", "RW1-FM", str(flatsat)]) == 0
    assert "naming.json: devices RW1 -> RW1-FM" in capsys.readouterr().out
    assert "RW1-FM" in _naming(flatsat)["devices"]  # type: ignore[operator]
    # --only-here leaves it
    assert main(["blocks", "rename", "RW1-FM", "RW1-X", str(flatsat), "--only-here"]) == 0
    assert "RW1-FM" in _naming(flatsat)["devices"]  # type: ignore[operator]


def test_a_key_is_matched_as_the_rules_match_it(flatsat: Path) -> None:
    path = flatsat / "config" / "naming.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"RW1":', '"rw1":'), "utf-8")
    plan = project_rename.plan_device(flatsat, "RW1", "RW1-FM")
    assert "naming.json: devices rw1 -> RW1-FM" in plan.lines
    # a rename to a name that naming.json has already is left, and listed
    data = _naming(flatsat)
    data["devices"] = {"rw1": {"prefixes": ["RS422"]}, "RW1-FM": {"prefixes": ["X"]}}
    path.write_text(json.dumps(data), encoding="utf-8")
    plan = project_rename.plan_device(flatsat, "RW1", "RW1-FM")
    assert not any(c.path.name == "naming.json" for c in plan.changes)
    assert any("naming.json" in line and "left as it is" in line for line in plan.lines)
    assert device_key("RW-1") == device_key("rw_1") != device_key("RW1")


def test_a_devices_key_that_names_no_device_is_reported(flatsat: Path) -> None:
    path = flatsat / "config" / "naming.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"RW1":', '"RWI":'), "utf-8")
    found = _findings(flatsat / "W106.yml", "wire-signal-mismatch")
    key = [m for t, m in found if t == "naming.json devices.RWI"]
    assert len(key) == 1 and "names no device of the project" in key[0]
    # a key that names a block or a mates_device is not reported
    path.write_text(path.read_text(encoding="utf-8").replace('"RWI":', '"rw1":'), "utf-8")
    found = _findings(flatsat / "W106.yml", "wire-signal-mismatch")
    assert not any(t.startswith("naming.json") for t, _ in found)
