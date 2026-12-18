# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF4 batch H7 (R-HF-64 to R-HF-66): a connector of a device added from the library, the
project-wide library update of a `differs` connector, the import change list of a lost length
and the wording of `library used` and `blocks new-harness`.

The tasks, likely errors and consequences are in the HF4 findings (HF4-05, HF4-09, HF4-25,
HF4-26). The connectors and values are EXAMPLE data."""

from __future__ import annotations

import io
import os
import shutil
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.cli import main
from hds.drc.context import Ctx
from hds.library import (
    LibraryError,
    add_entries,
    add_entry,
    entry_device,
    load_library,
    next_entry_name,
)
from hds.library_users import DIFFERS, plan_update, write_update
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
TOOL = Path(__file__).parent / "fixtures" / "tool_format"


def _run(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


# ---- R-HF-64: HF4-05, a device connector from the library -----------------------------------
def test_a_device_connector_is_added_with_its_device_name_and_mates(flatsat: Path) -> None:
    lib = load_library(flatsat / "library")
    doc = HarnessDoc.load(flatsat / "W101.yml")
    entry = lib.find("PCDU:J4")
    assert entry_device(entry) == "PCDU"
    assert next_entry_name(doc, entry) == "PCDU_J4"
    assert add_entry(doc, entry) == "PCDU_J4"
    meta = doc.meta.connector("PCDU_J4")
    assert (meta.mates_device, meta.mates_connector, meta.library) == ("PCDU", "J4", "PCDU:J4")
    assert meta.library_hash
    # the same device connector a second time: refused with the reason, nothing added
    before = list(doc.connectors)
    with pytest.raises(DocError, match="PCDU_J4 is taken"):
        add_entry(doc, entry)
    assert list(doc.connectors) == before
    with pytest.raises(LibraryError, match="added once"):
        add_entries(doc, lib.find("CAMERA:J1"), 2)
    # a typed name keeps the mates
    assert add_entry(doc, lib.find("CAMERA:J1"), "CAM_END") == "CAM_END"
    cam = doc.meta.connector("CAM_END")
    assert (cam.mates_device, cam.mates_connector) == ("CAMERA", "J1")
    # one connector in its file, but the box side of a device: a device too (BATSIM OUT)
    assert entry_device(lib.find("BATSIM")) == "BATSIM"
    path = flatsat / "W101.yml"
    doc.save(path)
    wireviz.parse(path, return_types="harness")  # still pure WireViz


def test_a_plain_part_keeps_the_next_free_name(tmp_path: Path) -> None:
    lib_dir = tmp_path / "lib"
    lib_dir.mkdir()
    (lib_dir / "D38.yml").write_text(
        "connectors:\n  J1:\n    type: D38999 (EXAMPLE)\n    pins: [1, 2]\nconnections:\n- [J1]\n",
        encoding="utf-8",
    )
    entry = load_library(lib_dir).find("D38")
    doc = HarnessDoc()
    assert entry_device(entry) is None
    assert add_entry(doc, entry) == "J1" and add_entry(doc, entry) == "J2"
    assert doc.meta.connector("J1").mates_device is None
    assert add_entries(doc, entry, 2) == ["J3", "J4"]


def test_a_mates_connector_of_a_device_is_no_mate_inside_the_harness(flatsat: Path) -> None:
    """OBC_J1 plugs into J1 of the OBC: a connector J1 of the harness is not its mate."""
    doc = HarnessDoc.load(flatsat / "W101.yml")
    doc.add_connector("J1", "1-9", type="D-sub 9 (EXAMPLE)")
    doc.data["connections"].append(["J1"])  # drawn: WireViz leaves out a connector with no set
    path = flatsat / "W101.yml"
    doc.save(path)
    ctx = Ctx(load_harness(path))
    assert ("OBC_J1", "J1") not in ctx.mated_connectors()
    assert "OBC_J1" in ctx.external_mates()


def test_check_blames_no_connector_after_a_device_connector_is_added(flatsat: Path) -> None:
    path = flatsat / "W101.yml"
    doc = HarnessDoc.load(path)
    cid = add_entry(doc, load_library(flatsat / "library").find("PCDU:J4"))
    doc.data["connections"].append([cid])  # drawn: WireViz leaves out a connector with no set
    doc.save(path)
    code, out, _ = _run("drc", str(path), "--config", str(flatsat / "config"))
    assert "does not fit" not in out, out


# ---- R-HF-65: HF4-09, a `differs` connector is not updated without --force -----------------
def _differs_project(tmp_path: Path) -> tuple[Path, Path]:
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "D38.yml").write_text(
        "connectors:\n  J1:\n    type: D38999 (EXAMPLE)\n    pn: P-123\n    pins: [1, 2]\n"
        "    pinlabels: [PWR, RTN]\nconnections:\n- [J1]\n",
        encoding="utf-8",
    )
    proj = tmp_path / "proj"
    proj.mkdir()
    doc = HarnessDoc()
    add_entry(doc, load_library(lib).find("D38"))
    doc.save(proj / "a.yml")
    meta = proj / "a.meta.yaml"  # a harness from before library_hash
    meta.write_text(
        "\n".join(x for x in meta.read_text("utf-8").splitlines() if "library_hash" not in x)
        + "\n",
        encoding="utf-8",
    )
    yml = proj / "a.yml"
    yml.write_text(yml.read_text("utf-8").replace("PWR", "PWR_OBC_SW"), encoding="utf-8")
    (lib / "D38.yml").write_text(
        (lib / "D38.yml").read_text("utf-8").replace("P-123", "P-124"), encoding="utf-8"
    )
    return proj, lib


def test_a_differs_connector_is_not_ticked_and_says_why(tmp_path: Path) -> None:
    proj, lib = _differs_project(tmp_path)
    library = load_library(lib)
    plan = plan_update(proj, library, "D38")
    assert [(u.harness, u.ticked) for u in plan.updates] == [("a", False)]
    assert plan.updates[0].uses[0].state == DIFFERS
    assert "cannot tell which side changed" in plan.updates[0].why
    before = (proj / "a.yml").read_bytes()
    result = write_update(plan)
    assert result.updated == [] and result.left[0][0] == "a"
    assert (proj / "a.yml").read_bytes() == before


def test_cli_update_project_leaves_a_differs_harness_without_force(tmp_path: Path) -> None:
    proj, lib = _differs_project(tmp_path)
    before = (proj / "a.yml").read_bytes()
    code, out, _ = _run("library", "update", "D38", "--project", str(proj), "--dir", str(lib))
    assert code == 1, out
    assert (proj / "a.yml").read_bytes() == before
    code, out, _ = _run(
        "library", "update", "D38", "--project", str(proj), "--dir", str(lib), "--force"
    )
    assert code == 0, out
    assert "P-124" in (proj / "a.yml").read_text("utf-8")


# ---- R-HF-66: HF4-26 and HF4-25, the wording ---------------------------------------------------
def test_library_used_names_the_folder_and_what_differs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    proj, lib = _differs_project(tmp_path)
    monkeypatch.chdir(proj)
    code, out, _ = _run("library", "used", "D38", "--project", ".", "--dir", str(lib))
    assert code == 0
    assert "D38: Used in 1 harness of proj" in out
    assert "  a J1: differs" in out
    assert "P-124" in out  # the difference itself, as library update --dry-run gives it


def test_new_harness_takes_the_folder_after_the_options(flatsat: Path) -> None:
    code, out, err = _run(
        "blocks", "new-harness", "IF-2", "--model", "Flatsat", "--dry-run", str(flatsat)
    )
    assert code == 0, err
    assert "built by W101" in out  # the diagram and harnesses of DIR were read
    # a word that starts with - is still refused
    assert _run("blocks", "new-harness", "IF-2", str(flatsat), "--bogus")[0] == 2
    # the usage shows DIR
    _code, _out, err = _run("blocks", "new-harness", "--help")
    assert "[IF ...] [DIR]" in (_out + err)


def test_the_change_list_says_a_length_is_lost_not_zero(tmp_path: Path) -> None:
    src = tmp_path / "tool" / "EXAMPLE_harness.yaml"
    src.parent.mkdir()
    shutil.copy(TOOL / "EXAMPLE_harness.yaml", src)
    shutil.copytree(TOOL / "templates", src.parent / "templates")
    out = tmp_path / "project" / "W101.yml"
    assert _run("import-tool", str(src), "-o", str(out))[0] in (0, 3)  # lengths not written
    doc = HarnessDoc.load(out)
    cable = next(c for c in doc.cables if "red" in c)
    assert "length" not in doc.cables[cable]
    doc.cables[cable]["length"] = "100 mm"  # typed in HDS
    doc.save(out)
    code, text, err = _run("import-tool", str(src), "-o", str(out), "--dry-run")
    assert '"0 m"' not in text, text
    assert '"100 mm" -> none (the tool file gives no length with a unit)' in text
    assert "1 length of the harness" in text and "goes" in text
    assert os.path.exists(out)
