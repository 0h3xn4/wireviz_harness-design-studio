# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The ports of a block made by hand (`hds.library.add_device_port`, `edit_device_port`,
`remove_device_port`, `make_library`): each port is a connector of the block's device in the
connector library, so the block diagram file holds no connector (CLAUDE.md rule 1) and a new
harness of a link takes the port as before. Each device file stays pure WireViz (rule 3). The
devices and names are EXAMPLE data."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.block_harness import default_ends
from hds.block_ports import block_ports
from hds.blocks import Diagram
from hds.config import library_folder
from hds.library import (
    LibraryError,
    add_device_port,
    edit_device_port,
    find_device,
    load_library,
    make_library,
    remove_device_port,
    restore,
    restore_checked,
    snapshot,
)
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"

PLAN = """\
format: 1
blocks:
  OBC: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, name: 28 V power (EXAMPLE), type: power}
"""


def upstream_connectors(path: Path) -> set[str]:
    with redirect_stdout(io.StringIO()):
        return set(wireviz.parse(path, return_types="harness").connectors)


def test_a_port_on_a_block_without_device_makes_the_device(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    assert add_device_port(lib, "OBC", interface="28 V power (EXAMPLE)") == "J1"
    path = lib / "OBC.yml"
    assert set(yaml.safe_load(path.read_text("utf-8"))) == {"connectors", "connections"}
    assert upstream_connectors(path) == {"J1"}  # pure WireViz, drawn by upstream
    device = find_device(load_library(lib), "OBC")
    assert device.connectors == ["J1"]
    assert device.entries[0].connector_meta.interface == "28 V power (EXAMPLE)"
    assert device.entries[0].pins == ("1",)  # one pin to fill in, no invented part


def test_the_next_port_takes_the_next_free_name(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    add_device_port(lib, "OBC")
    assert add_device_port(lib, "OBC", interface="CAN (EXAMPLE)") == "J2"
    assert add_device_port(lib, "OBC", "P7") == "P7"
    assert upstream_connectors(lib / "OBC.yml") == {"J1", "J2", "P7"}
    with pytest.raises(LibraryError, match="has a connector J2 already"):
        add_device_port(lib, "OBC", "J2")
    with pytest.raises(LibraryError):
        add_device_port(lib, "bad name")


def test_the_block_shows_the_port_and_a_new_harness_takes_it(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    d = Diagram.from_dict(yaml.safe_load(PLAN))
    add_device_port(lib, "OBC", interface="28 V power (example)")
    library = load_library(lib)
    ports = block_ports(d, library)
    assert [(p.connector, p.links) for p in ports["OBC"]] == [("J1", ("IF-1",))]
    obc = [e for e in default_ends(d, ["IF-1"], library) if e.block == "OBC"][0]
    assert obc.device == "OBC" and obc.connectors == ("J1",)


def test_rename_and_interface_keep_the_rest_of_the_device(tmp_path: Path) -> None:
    lib = tmp_path / "library"
    shutil.copytree(FLATSAT / "library", lib)
    before = find_device(load_library(lib), "ADCS")
    assert edit_device_port(lib, "ADCS", "J2", name="J20", interface="CAN bus (EXAMPLE)") == "J20"
    after = find_device(load_library(lib), "ADCS")
    assert after.connectors == ["J1", "J20", "J3"]
    j2, j20 = before.entry("J2"), after.entry("J20")
    assert j20.attrs == j2.attrs and j20.pin_meta == j2.pin_meta  # type, part, pins stay
    assert j20.connector_meta.interface == "CAN bus (EXAMPLE)"
    assert after.entry("J1") == before.entry("J1")
    assert upstream_connectors(lib / "ADCS.yml") == {"J1", "J20", "J3"}
    edit_device_port(lib, "ADCS", "J20", interface="")  # a spare connector
    assert find_device(load_library(lib), "ADCS").entry("J20").connector_meta.interface is None


def test_remove_a_port_and_the_last_one_leaves_the_device_empty(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    add_device_port(lib, "OBC")
    add_device_port(lib, "OBC", interface="CAN (EXAMPLE)")
    assert remove_device_port(lib, "OBC", "J1") is False
    assert upstream_connectors(lib / "OBC.yml") == {"J2"}
    assert remove_device_port(lib, "OBC", "J2") is True  # HF2-21 (R54): the device stays
    assert (lib / "OBC.yml").exists() and not (lib / "OBC.meta.yaml").exists()
    with pytest.raises(LibraryError, match="has no connector J2"):
        remove_device_port(lib, "OBC", "J2")


def test_a_snapshot_brings_the_device_back(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    empty = snapshot(lib, "OBC")
    add_device_port(lib, "OBC", interface="CAN (EXAMPLE)")
    one = snapshot(lib, "OBC")
    add_device_port(lib, "OBC")
    restore(one)
    assert find_device(load_library(lib), "OBC").connectors == ["J1"]
    restore(empty)
    assert not (lib / "OBC.yml").exists()


def test_make_library_points_config_to_a_new_folder(tmp_path: Path) -> None:
    config = tmp_path / "project" / "config"
    lib = make_library(config, "../library")
    assert lib == (tmp_path / "project" / "library").resolve() and lib.is_dir()
    assert library_folder(config).resolve() == lib  # type: ignore[union-attr]
    # an existing file keeps its other keys and stops being a placeholder
    (config / "library.json").write_text(
        json.dumps({"placeholder": True, "exclude": ["J9"]}), "utf-8"
    )
    make_library(config, "parts")
    data = json.loads((config / "library.json").read_text("utf-8"))
    assert data == {"placeholder": False, "exclude": ["J9"], "folder": "parts"}


def test_restore_checked_writes_back_only_the_bytes_the_step_left(tmp_path: Path) -> None:
    """HF2-01: an undo or redo of a port step writes the device files back only when they still
    hold what the step left; a device edited since is left, and a replaced file keeps a .bak."""
    lib = tmp_path / "library"
    before = snapshot(lib, "PCDU")
    add_device_port(lib, "PCDU", "J1")
    after = snapshot(lib, "PCDU")
    done, left = restore_checked(after, before)  # the undo: the device was new, so it goes
    assert left == [] and not (lib / "PCDU.yml").exists() and (lib / "PCDU.yml.bak").is_file()
    assert done == [lib / "PCDU.yml"]
    assert restore_checked(before, after) == ([lib / "PCDU.yml"], [])  # the redo
    edited = (lib / "PCDU.yml").read_text(encoding="utf-8") + "# filled in\n"
    (lib / "PCDU.yml").write_text(edited, encoding="utf-8")
    assert restore_checked(after, before) == ([], [lib / "PCDU.yml"])
    assert (lib / "PCDU.yml").read_text(encoding="utf-8") == edited


def test_the_last_port_leaves_a_device_with_no_ports(tmp_path: Path) -> None:
    """HF2-21 (R54): removing the last port keeps the device file with no connector, so the
    block keeps its device; the file before stays in the .bak; the library reads it as a device
    with no ports, and upstream WireViz still reads the file (rule 3)."""
    lib = tmp_path / "library"
    add_device_port(lib, "PCDU", "J1", "Power")
    text = (lib / "PCDU.yml").read_text(encoding="utf-8")
    assert remove_device_port(lib, "PCDU", "J1") is True
    assert (lib / "PCDU.yml").is_file()
    assert (lib / "PCDU.yml.bak").read_text(encoding="utf-8") == text
    assert upstream_connectors(lib / "PCDU.yml") == set()
    library = load_library(lib)
    assert library.problems == [] and library.empty == [lib / "PCDU.yml"]
    device = find_device(library, "PCDU")
    assert device.connectors == [] and device.entries == ()
    assert add_device_port(lib, "PCDU", interface="Power") == "J1"  # a port again
    assert find_device(load_library(lib), "PCDU").connectors == ["J1"]
    assert remove_device_port(lib, "PCDU", "J1") is True


def test_a_device_with_no_ports_is_refused_by_add_device_and_removed_in_devices(
    tmp_path: Path,
) -> None:
    from hds.library import add_device, remove_device
    from hds.yaml_writer import HarnessDoc

    lib = tmp_path / "library"
    add_device_port(lib, "PCDU", "J1", "Power")
    remove_device_port(lib, "PCDU", "J1")
    device = find_device(load_library(lib), "PCDU")
    doc = HarnessDoc({"connectors": {}, "cables": {}, "connections": []})
    with pytest.raises(LibraryError, match="has no connector yet: add its ports"):
        add_device(doc, device)
    assert remove_device(lib, "PCDU") == [lib / "PCDU.yml"]
    assert not (lib / "PCDU.yml").exists() and (lib / "PCDU.yml.bak").is_file()
    with pytest.raises(LibraryError, match="has no device PCDU"):
        remove_device(lib, "PCDU")
