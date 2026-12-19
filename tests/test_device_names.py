# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R107 follow-up (R-BLD-43, R-BLD-44): a name that Windows keeps for a device (CON, PRN, AUX,
NUL, COM1 to COM9, LPT1 to LPT9, also with an extension) is refused for every new file that hds
writes, on every computer, with a message that says why and offers another name: a harness, a
library device or part, a new harness from the block diagram, a harness kind or model (a folder
name) and a team standard. On Windows 10 such a file is the device itself (`con.csv` is the
console); a project made on Linux with one would not open there. A file of such a name that
exists already (made on Linux before) still opens and saves. Every name here is EXAMPLE data."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from hds.cli import main
from hds.files import (
    DeviceNameError,
    atomic_write,
    check_new_file,
    device_name_message,
    disk_message,
    windows_device,
    write_pair,
)
from hds.library import DeviceConnector, DevicePin, LibraryError, save_device
from hds.yaml_writer import DocError, HarnessDoc

LINUX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="Windows cannot make the file")


def test_the_device_names_of_windows_are_known() -> None:
    for name in ("CON", "con.yml", "Aux.meta.yaml", "NUL .txt", "com1", "LPT9.csv", "COM\u00b9"):
        assert windows_device(name) is not None, name
    assert windows_device("prn.x.y") == "PRN"
    for name in ("console.yml", "EX_AUX.yml", "COM10", "com0", "LPT", "AUX_1.yml", ".con.yml"):
        assert windows_device(name) is None, name


def test_the_message_says_why_and_offers_a_name() -> None:
    text = device_name_message("CON.yml")
    assert text.startswith("CON.yml cannot be used as a name.")
    assert "Windows keeps CON for a device" in text
    assert "COM1 to COM9 and LPT1 to LPT9, also with an extension" in text
    assert "would not open on Windows" in text and text.endswith("for example CON_1.yml.")
    device = device_name_message("aux", "aux.yml")
    assert "It becomes the file aux.yml, and Windows keeps AUX" in device
    assert device.endswith("for example aux_1.")


def test_a_new_file_of_a_device_name_is_not_written(tmp_path: Path) -> None:
    with pytest.raises(DeviceNameError) as caught:
        atomic_write(tmp_path / "nul.yml", "connectors: {}\n")
    assert isinstance(caught.value, OSError)  # every caller that reports disk errors shows it
    assert disk_message(caught.value, tmp_path / "nul.yml") == device_name_message("nul.yml")
    with pytest.raises(OSError) as pair:
        write_pair(tmp_path / "W1.yml", "a: 1\n", tmp_path / "LPT1.meta.yaml", "b: 2\n")
    assert disk_message(pair.value, tmp_path / "W1.yml") == device_name_message("LPT1.meta.yaml")
    assert list(tmp_path.iterdir()) == []  # no temporary file stays, nothing half written
    check_new_file(tmp_path / "console.yml")  # an ordinary name passes


def test_a_harness_is_not_saved_under_a_device_name(tmp_path: Path) -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "1-2")
    with pytest.raises(DocError, match="Windows keeps CON for a device.*Nothing was saved"):
        doc.save(tmp_path / "CON.yml")
    assert list(tmp_path.iterdir()) == []


@LINUX_ONLY
def test_a_harness_of_a_device_name_made_before_still_opens_and_saves(tmp_path: Path) -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "1-2")
    doc.save(tmp_path / "W1.yml")
    old = tmp_path / "aux.yml"  # made on Linux before this check
    old.write_text((tmp_path / "W1.yml").read_text(encoding="utf-8"), encoding="utf-8")
    again = HarnessDoc.load(old)
    again.add_connector("J2", "1-2")
    again.save(old)
    assert "J2" in HarnessDoc.load(old).connectors


def test_a_library_device_of_a_device_name_is_refused(tmp_path: Path) -> None:
    lib = tmp_path / "library"
    con = [DeviceConnector("J1", pins=(DevicePin("1"),))]
    with pytest.raises(LibraryError, match="It becomes the file AUX.yml, and Windows keeps AUX"):
        save_device(lib, "AUX", con)
    assert not lib.exists() or list(lib.iterdir()) == []
    save_device(lib, "EX_AUX", con)  # an ordinary name is written


def test_the_command_refuses_a_device_name_for_an_imported_device(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    table = tmp_path / "team-pins.csv"
    table.write_text("Pinout,Function\n1,EX_SIG\n", encoding="utf-8")
    lib = tmp_path / "library"
    lib.mkdir()
    args = ["library", "import-device", str(table), "--name", "com3", "--connector", "J1"]
    assert main([*args, "--dir", str(lib)]) != 0
    err = capsys.readouterr().err
    assert "Windows keeps COM3 for a device" in err and "for example com3_1" in err
    assert list(lib.iterdir()) == []


def test_new_harnesses_from_the_diagram_refuse_a_device_name(tmp_path: Path) -> None:
    from hds.block_harness import BatchRow, NewHarnessError, check_names

    for name in ("NUL", "nul.yml", "Lpt2"):
        with pytest.raises(NewHarnessError, match="Windows keeps .* for a device"):
            check_names(tmp_path, [BatchRow("IF-1", "IF-1", name, None)])
    check_names(tmp_path, [BatchRow("IF-1", "IF-1", "W_NUL", None)])


def test_a_new_harness_kind_or_model_is_not_a_device_name() -> None:
    """A model and a harness kind are folder names too (config/kinds/<kind>/)."""
    from hds.vocabulary import Named, TypesError, load_types, put, rename

    types = load_types(None)
    with pytest.raises(TypesError, match="Windows keeps PRN for a device"):
        put(types, "harness_kinds", Named("PRN", "EXAMPLE kind"))
    with pytest.raises(TypesError, match="Windows keeps COM2 for a device"):
        rename(types, "models", types.models[0].key, "com2")
    put(types, "harness_kinds", Named("EX_KIND", "EXAMPLE kind"))
    put(types, "harness_kinds", types.harness_kinds[0])  # an entry that is there: no new folder


def test_a_types_file_with_a_device_name_kind_still_opens(tmp_path: Path) -> None:
    """Opening stays as it was: a types.json written before keeps working."""
    from hds.vocabulary import load_types

    config = tmp_path / "config"
    config.mkdir()
    (config / "types.json").write_text(
        json.dumps({"harness_kinds": {"aux": {"name": "EXAMPLE kind"}}}), encoding="utf-8"
    )
    assert "aux" in [k.key for k in load_types(config).harness_kinds]


def test_a_team_standard_is_not_named_like_a_device(tmp_path: Path) -> None:
    from hds.standards import StandardsError, save_plan

    config = tmp_path / "config"
    config.mkdir()
    (config / "naming.json").write_text('{"placeholder": false}', encoding="utf-8")
    with pytest.raises(StandardsError, match="Windows keeps NUL for a device"):
        save_plan(config, tmp_path / "standards", "NUL")
    save_plan(config, tmp_path / "standards", "EX_TEAM")


def test_the_next_free_names_skip_a_device_name() -> None:
    from hds.block_harness import next_names

    assert next_names(["COM0"], set(), 2) == ["COM10", "COM11"]
    assert next_names(["W1"], set(), 1) == ["W2"]
