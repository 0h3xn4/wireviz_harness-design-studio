# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Fixes of the R211 Windows first-use walk (R212): WALKWIN-02 and -08 (R-WALK-17: signal names
of a device table, Rename signal), -06, -07 and -09 (R-WALK-20: the setup text, `wires --project
.`, blocks added beside). All values are EXAMPLE data."""

from __future__ import annotations

import importlib.util
import os
import shutil
from pathlib import Path

import pytest
import yaml

from hds.block_edit import BESIDE_GAP, GRID, add_block_beside, add_subsystem
from hds.block_outputs import FRAME_PAD
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.signal_rename import plan_rename

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
CLI_MD = ROOT / "docs" / "CLI.md"

HARNESS = """\
connectors:
  CAMERA_J2:
    pincount: 3
  PCDU_J5:
    pincount: 3
cables:
  W1:
    wirecount: 2
connections:
  - [CAMERA_J2: [1, 3], W1: [1, 2], PCDU_J5: [1, 3]]
"""
SIDECAR = """\
connectors:
  CAMERA_J2: {library: 'CAMERA:J2'}
pins:
  CAMERA_J2:
    '3': {function: RTN_CAM}
  PCDU_J5:
    '3': {function: RTN_CAM}
"""


def _tool(name: str):  # tools/<name>.py
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---- R-WALK-17: WALKWIN-02, WALKWIN-08 -------------------------------------------------------
def _cli_example_table() -> str:
    text = CLI_MD.read_text(encoding="utf-8")
    block = text.split("An example table (EXAMPLE data):", 1)[1].split("```", 2)[1]
    return block.strip() + "\n"


@pytest.mark.parametrize("source", ["docs", "flatsat"])
def test_the_example_device_tables_give_signal_names_as_pin_labels(
    source: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    table = tmp_path / "pins.csv"
    if source == "docs":
        table.write_text(_cli_example_table(), encoding="utf-8")
        want = {"J101": ["UART1_TX", "UART1_RX"], "J102": ["CAN_L", "CAN_H"]}
    else:
        shutil.copyfile(FLATSAT / "inputs" / "BOB-pinout.csv", table)
        want = {"J1": ["+BAT", "RTN_BAT"], "J2": ["+BAT", "RTN_BAT"]}
    lib = tmp_path / "lib"
    assert main(["library", "import-device", str(table), "--name", "DEV", "--dir", str(lib)]) == 0
    assert "no signal column" not in capsys.readouterr().err
    data = yaml.safe_load((lib / "DEV.yml").read_text(encoding="utf-8"))
    for cid, names in want.items():
        labels = [x for x in data["connectors"][cid]["pinlabels"] if x]
        assert labels == names


def test_a_table_with_signal_names_under_function_gets_a_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    table = tmp_path / "old.csv"
    table.write_text(
        "connector,interface,type,pin,function,direction,level\n"
        "J1,Battery line,D-sub 3W3 male,1,+BAT,bidir,33V\n,,,3,RTN_BAT,bidir,0V\n",
        encoding="utf-8",
    )
    lib = tmp_path / "lib"
    assert main(["library", "import-device", str(table), "--name", "BOB", "--dir", str(lib)]) == 0
    captured = capsys.readouterr()
    assert "wrote" in captured.out  # read as before: a note, nothing refused
    assert "note: no signal column: the pins get no signal names (pin labels)" in captured.err
    assert "Put the signal names under signal" in captured.err


def _project(tmp_path: Path) -> Path:
    folder = tmp_path / "sat"
    folder.mkdir()
    (folder / "harness-5.yml").write_text(HARNESS, encoding="utf-8")
    (folder / "harness-5.meta.yaml").write_text(SIDECAR, encoding="utf-8")
    return folder


def test_rename_says_a_function_is_no_signal_and_says_it_once(tmp_path: Path) -> None:
    plan = plan_rename(_project(tmp_path), "RTN_CAM", "RTN_28V_CAM")
    summary, why = plan.summary(), plan.blocked()
    assert summary == "RTN_CAM is the label of no pin and no wire of sat"
    assert why == (
        "it is only the sidecar function of 2 pins, and a function is no signal: a signal is a "
        "pin label or a wire label"
    )
    assert summary not in why  # WALKWIN-08: the sentence was said twice


def test_rename_sends_a_function_of_a_library_device_to_the_device(tmp_path: Path) -> None:
    plan = plan_rename(_project(tmp_path), "RTN_CAM", "RTN_28V_CAM")
    library, own = plan.also
    assert library.startswith(
        "harness-5: connector CAMERA_J2 pin 3: sidecar function RTN_CAM: it comes from the "
        "library device CAMERA (connector J2): change it in the device"
    )
    assert "not in the sidecar" in library and "change it there too" not in library
    assert own == (
        "harness-5: connector PCDU_J5 pin 3: sidecar function RTN_CAM: change it there too"
    )


def test_the_rename_command_says_the_reason_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project(tmp_path)
    assert main(["rename-signal", "RTN_CAM", "RTN_28V_CAM", "--project", str(folder)]) == 1
    captured = capsys.readouterr()
    assert captured.out.count("is the label of no pin and no wire") == 1
    assert "nothing renamed: it is only the sidecar function of 2 pins" in captured.err
    assert "is the label of no pin" not in captured.err


# ---- R-WALK-20: WALKWIN-06, WALKWIN-07, WALKWIN-09 -------------------------------------------
def test_the_setup_has_its_own_information_page(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    text = bi.setup_info_text("6.38.0", docs=True)
    assert "start the Workbench from the Start menu: Harness Design Studio" in text
    assert "F1 opens the user manual" in text and "Documentation" in text
    assert ".zip" not in text and "This folder" not in text and "unpack" not in text
    assert "Documentation" not in bi.setup_info_text("6.38.0")
    stage = tmp_path / "stage"
    (stage / "bin").mkdir(parents=True)
    (stage / "LICENSE").write_text("GPL", encoding="utf-8")
    (stage / "INSTALL.txt").write_text("x", encoding="utf-8")
    info = tmp_path / "setup-info.txt"
    info.write_text(text, encoding="utf-8")
    iss = bi.inno_script(stage, "6.38.0", tmp_path / "out", "setup", info)
    assert f"InfoBeforeFile={info}\n" in iss
    assert "FinishedLabel=" in iss.split("[Messages]", 1)[1] and "Start menu" in iss
    assert bi.check_iss(iss) == []


def test_the_windows_build_writes_the_setup_text(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    stage = tmp_path / "stage"
    (stage / "bin").mkdir(parents=True)
    (stage / "LICENSE").write_text("GPL", encoding="utf-8")
    (stage / "INSTALL.txt").write_text("x", encoding="utf-8")
    dist, work = tmp_path / "dist", tmp_path / "work"
    dist.mkdir()
    work.mkdir()
    if os.name == "nt" and bi.find_iscc():
        pytest.skip("ISCC would build the setup here")
    made = bi.build_windows(stage, dist, "6.38.0", work)
    iss = made[0].read_text(encoding="utf-8")
    info = Path(iss.split("InfoBeforeFile=", 1)[1].splitlines()[0])
    assert info.name == "setup-info.txt" and "Start menu" in info.read_text(encoding="utf-8")


def test_wires_project_dot_names_the_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _project(tmp_path)
    monkeypatch.chdir(folder)
    assert main(["wires", "--project", ".", "--link", "IF-5"]) == 1
    err = capsys.readouterr().err
    assert "wires: sat has no system.blocks.yaml: the links come from it." in err


BESIDE = """\
format: 1
title: Beside (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: -80, y: 0, width: 160, height: 60}
"""


def test_frames_round_blocks_added_beside_do_not_touch(tmp_path: Path) -> None:
    assert BESIDE_GAP >= 2 * FRAME_PAD + GRID
    (tmp_path / FILE_NAME).write_text(BESIDE, encoding="utf-8")
    d = load_blocks(tmp_path / FILE_NAME)
    d, pcdu = add_block_beside(d, "flight", (0, 0), beside="OBC")
    d, camera = add_block_beside(d, "flight", (0, 0), beside=pcdu)
    boxes = {b.name: b.box for b in d.blocks}
    assert boxes[pcdu].x == boxes["OBC"].x + boxes["OBC"].width + BESIDE_GAP
    d, left = add_subsystem(d, (0, 0), ["OBC", pcdu])
    d, right = add_subsystem(d, (0, 0), [camera])
    a, b = d.subsystem(left).box, d.subsystem(right).box
    assert a.x + a.width < b.x  # WALKWIN-09: the frames overlapped by 6
