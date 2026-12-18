# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R67: an import of the tool format over a harness that is there keeps the HDS sidecar data.

The engineer keeps editing a harness in the tool and imports each new revision. The import makes
only the pin `level` and `function` of the sidecar; every other key (the tie to a link
`implements`, mates, requirement IDs, connector check records, library links, waivers, layout)
was made in HDS and stays. A key whose connector, pin or wire is gone is dropped and listed. The
change list comes first; `--dry-run` writes nothing and `--replace-sidecar` is the old way."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds.adapter import load_harness
from hds.cli import main
from hds.meta import Meta, PinMeta
from hds.tool_import import import_tool_files, merge_sidecar
from wireviz import wireviz

TOOL = Path(__file__).parent / "fixtures" / "tool_format"
SOURCE = TOOL / "EXAMPLE_harness.yaml"
D9M, D9F, RED = "D9M [EX2; DEV-B]", "uD9F [EX1; DEV-A]", "Socket red [EX-PWR]"

#: What the person added in HDS after the first import.
HDS_DATA: dict[str, Any] = {
    "harness": {"implements": ["IF-1"], "reqs": ["REQ-HAR-001"], "label": "W101"},
    "connectors": {
        D9M: {
            "mates_device": "DEV-B",
            "checked_by": "EX",
            "checked_on": "2026-12-01",
            "library": "EXAMPLE_D9",
            "reqs": ["REQ-CON-001"],
        },
        RED: {"mates_device": "PSU", "label": "P-RED"},
    },
    "pins": {D9F: {"4": {"notes": "checked on the bench", "level": "RS422"}}},
    "waivers": [{"rule_id": "pin-unused", "target": f"{D9F}:2", "reason": "spare pin"}],
    "layout": {D9M: {"x": 10, "y": 20}, RED: {"x": 30, "y": 40}},
}


def run(args: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(args)
    return code, buf.getvalue()


def revision_b(folder: Path) -> Path:
    """The same harness, revision B of the tool: the red socket is gone, pin 4 of the D9 female
    has another level and pin 9 another label."""
    text = SOURCE.read_text(encoding="utf-8")
    text = text.replace(
        "pinlevel: [GND, NC, '/', RS422, RS422,", "pinlevel: [GND, NC, '/', LVDS, RS422,"
    )
    text = text.replace("RX_P, RX_N, NC, NC, TX_P, TX_N]", "RX_P, RX_N, NC, NC, TX_P, TX_M]")
    text = text.replace("  Socket red [EX-PWR]: {<<: *example_banana_red}\n", "")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / SOURCE.name
    out.write_text(text, encoding="utf-8")
    shutil.copytree(TOOL / "templates", folder / "templates", dirs_exist_ok=True)
    return out


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    """The first import, with the HDS data added to its sidecar."""
    src = tmp_path / "tool" / SOURCE.name
    src.parent.mkdir()
    shutil.copy(SOURCE, src)
    shutil.copytree(TOOL / "templates", src.parent / "templates")
    out = tmp_path / "project" / "W101.yml"
    code, _ = run(["import-tool", str(src), "-o", str(out), "--length-unit", "mm"])
    assert code == 0
    meta_file = out.with_name("W101.meta.yaml")
    meta = yaml.safe_load(meta_file.read_text(encoding="utf-8"))
    for key, value in HDS_DATA.items():
        if isinstance(value, dict) and isinstance(meta.get(key), dict):
            for k, v in value.items():
                meta[key][k] = {**meta[key].get(k, {}), **v} if isinstance(v, dict) else v
        else:
            meta[key] = value
    for pin, rec in HDS_DATA["pins"][D9F].items():
        meta["pins"][D9F][pin] = {**meta["pins"][D9F][pin], **rec}
    meta_file.write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
    load_harness(out)  # a harness that HDS reads
    return out


def sidecar(path: Path) -> dict[str, Any]:
    return dict(yaml.safe_load(path.with_name(f"{path.stem}.meta.yaml").read_text("utf-8")))


def test_an_import_over_a_harness_keeps_the_hds_sidecar_data(harness: Path) -> None:
    src = revision_b(harness.parent.parent / "rev-b")
    code, out = run(["import-tool", str(src), "-o", str(harness), "--length-unit", "mm"])
    assert code == 0, out
    meta = sidecar(harness)
    assert meta["harness"] == {"label": "W101", "implements": ["IF-1"], "reqs": ["REQ-HAR-001"]}
    assert meta["connectors"][D9M] == HDS_DATA["connectors"][D9M]
    assert RED not in meta.get("connectors", {})  # its connector is gone
    assert meta["layout"] == {D9M: {"x": 10, "y": 20}}
    assert meta["waivers"] == HDS_DATA["waivers"]
    # the import's own keys come from the new file; the note on the pin stays
    assert meta["pins"][D9F]["4"] == {
        "level": "LVDS",
        "function": "Receive",
        "notes": "checked on the bench",
    }
    # the result is still pure WireViz, and HDS reads the pair
    wireviz.parse(harness, return_types="harness")
    load_harness(harness)
    assert harness.with_name("W101.meta.yaml.bak").is_file()


def test_the_change_list_comes_first_with_dropped_and_replaced_on_top(harness: Path) -> None:
    src = revision_b(harness.parent.parent / "rev-b")
    _code, out = run(["import-tool", str(src), "-o", str(harness), "--length-unit", "mm"])
    lines = out.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Import over W101.yml"))
    assert "harness 0 added, 0 removed, 1 changed" in lines[start]
    assert "sidecar " in lines[start] and " dropped." in lines[start]
    listed = lines[start + 1 :]
    first_other = next(
        i for i, line in enumerate(listed) if not line.startswith(("dropped", "replaced"))
    )
    head = listed[:first_other]
    assert any(
        line.startswith(f"dropped  connectors.{RED} (") and "mates_device: PSU" in line
        for line in head
    )
    assert any(line.startswith(f"dropped  layout.{RED}") for line in head)
    assert f"replaced pins.{D9F}.4.level: RS422 -> LVDS" in head
    assert f"changed  pin {D9F}:9" in listed
    assert '           label: "TX_N" -> "TX_M"' in listed
    assert "kept     harness.implements: [IF-1]" in listed
    assert f"kept     connectors.{D9M}.checked_by: EX" in listed
    assert lines.index(next(line for line in lines if line.startswith("wrote "))) > start


def test_a_dry_run_lists_the_changes_and_writes_nothing(harness: Path) -> None:
    before = {p.name: p.read_bytes() for p in harness.parent.iterdir()}
    src = revision_b(harness.parent.parent / "rev-b")
    code, out = run(
        ["import-tool", str(src), "-o", str(harness), "--length-unit", "mm", "--dry-run"]
    )
    assert code == 0
    assert "Import over W101.yml" in out and f"dry run: {harness} is not written" in out
    assert "wrote " not in out
    assert {p.name: p.read_bytes() for p in harness.parent.iterdir()} == before


def test_replace_sidecar_keeps_the_old_way(harness: Path) -> None:
    src = revision_b(harness.parent.parent / "rev-b")
    code, out = run(
        ["import-tool", str(src), "-o", str(harness), "--length-unit", "mm", "--replace-sidecar"]
    )
    assert code == 0
    assert "Import over" not in out
    meta = sidecar(harness)
    assert "harness" not in meta and D9M not in meta.get("connectors", {})
    assert "mates_device: DEV-B" in harness.with_name("W101.meta.yaml.bak").read_text("utf-8")


def test_a_harness_that_cannot_be_read_is_not_replaced(harness: Path) -> None:
    meta_file = harness.with_name("W101.meta.yaml")
    meta_file.write_text("connectors: {NOT-THERE: {mates_device: X}}\n", encoding="utf-8")
    src = revision_b(harness.parent.parent / "rev-b")
    code, out = run(["import-tool", str(src), "-o", str(harness), "--length-unit", "mm"])
    assert code != 0
    assert meta_file.read_text(encoding="utf-8") == "connectors: {NOT-THERE: {mates_device: X}}\n"


def test_many_files_keep_the_sidecar_data_of_each_harness(harness: Path) -> None:
    folder = harness.parent.parent / "rev-b"
    src = revision_b(folder)
    target = harness.parent / f"{src.stem}.yml"
    shutil.copy(harness, target)
    shutil.copy(harness.with_name("W101.meta.yaml"), target.with_name(f"{src.stem}.meta.yaml"))
    trial = import_tool_files([src], harness.parent, length_unit="mm", write=False)
    assert trial[0].ok and trial[0].changes is not None and trial[0].output is None
    assert any(d.startswith(f"connectors.{RED}") for d in trial[0].changes.dropped)
    code, out = run(["import-tool", str(folder), "-o", str(harness.parent), "--length-unit", "mm"])
    assert code == 0, out
    assert f"  Import over {target.name}" in out
    assert sidecar(target)["connectors"][D9M]["mates_device"] == "DEV-B"


def test_an_import_key_the_new_file_no_longer_gives_goes_but_hand_values_stay() -> None:
    old = Meta()
    old.pins = {
        "J1": {"1": PinMeta(level="5V", notes="x"), "2": PinMeta(level="GND")},
        "J2": {"1": PinMeta(level="28V")},  # the new file gives no level for J2: kept
    }
    new = Meta()
    new.pins = {"J1": {"1": PinMeta(level="3V3")}}
    merged, kept, replaced, dropped = merge_sidecar(old, new, {"J1": {"1", "2"}, "J2": {"1"}}, {})
    assert merged.pins["J1"]["1"] == PinMeta(level="3V3", notes="x")
    assert merged.pins["J1"]["2"] == PinMeta()
    assert merged.pins["J2"]["1"] == PinMeta(level="28V")
    assert replaced == ["pins.J1.1.level: 5V -> 3V3"]
    assert dropped == ["pins.J1.2.level (GND): the new file gives no level here"]
    assert "pins.J2.1.level: 28V" in kept and "pins.J1.1.notes: x" in kept
