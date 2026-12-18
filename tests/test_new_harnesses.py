# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""New harnesses for several links at once (roadmap R70): `hds.block_harness.batch_rows`,
`make_harnesses` and `blocks new-harness`. Each ticked link gets its own harness made as New
harness… makes one (end connectors only, `harness.kind`, `harness.implements`, no wire); a link
already built for the kind is listed, not ticked, with its harness named; no file is ever
overwritten. The devices and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hds.block_harness import (
    BatchRow,
    NewHarnessError,
    batch_rows,
    check_names,
    kinds_of_harnesses,
    make_harnesses,
    next_names,
    project_library,
    taken_names,
)
from hds.block_verify import verify
from hds.blocks import blocks_path, load_blocks, project_types
from hds.cli import main
from hds.connection_list import load_views
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
PROJECT = ROOT / "src" / "hds" / "examples" / "project"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    """The flatsat example without W101 (IF-1 and IF-2 not built for Flatsat)."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    for suffix in (".yml", ".meta.yaml"):
        (folder / f"W101{suffix}").unlink()
    return folder


def _rows(folder: Path, **kw: object) -> list[BatchRow]:
    d = load_blocks(blocks_path(folder), project_types(folder / "config"))
    views = load_views(folder)
    return batch_rows(
        d,
        verify(d, views),
        kinds_of_harnesses(views),
        taken_names(folder),
        **kw,  # type: ignore[arg-type]
    )


def raw_wires(path: Path) -> list[object]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [*(raw.get("cables") or {}), *(raw.get("connections") or [])]


def test_next_names_follow_the_series_and_skip_taken_names() -> None:
    names = ["W101", "W102", "W207", "notes"]
    assert next_names(names, {"w208"}, 2) == ["W209", "W210"]
    assert next_names(["W001", "W002"], set(), 1) == ["W003"]
    assert next_names(["a", "b"], set(), 2) == ["harness-1", "harness-2"]
    assert next_names([], {"harness-1"}, 1) == ["harness-2"]


def test_rows_of_every_link_for_a_model(flatsat: Path) -> None:
    rows = _rows(flatsat, model="Flatsat")
    by_id = {r.interface: r for r in rows}
    assert len(rows) == 16
    # not built: ticked, with the next names of the Flatsat series (W102 to W107)
    assert (by_id["IF-1"].tick, by_id["IF-1"].name, by_id["IF-1"].kind) == (True, "W108", "Flatsat")
    assert (by_id["IF-2"].tick, by_id["IF-2"].name) == (True, "W109")
    # built: listed, not ticked, the harness named (HF: no second harness for a built link)
    assert not by_id["IF-3"].tick and by_id["IF-3"].note == "built by W102"
    assert by_id["IF-15"].note == "built by W204, W205"
    assert by_id["IF-1"].label == "IF-1 PCDU - OBC (28 V power OBC)"


def test_rows_of_selected_links_and_of_a_model_they_do_not_need(flatsat: Path) -> None:
    rows = _rows(flatsat, ids=["IF-1", "IF-11"], model="FM")
    assert [r.interface for r in rows] == ["IF-1", "IF-11"]
    assert not rows[0].tick and rows[0].note == "not needed for FM"
    assert not rows[1].tick and rows[1].note == "built by W207"  # an EGSE link: any kind
    # every link: only those that the model needs (FM: the EGSE links)
    assert {r.interface for r in _rows(flatsat, model="FM")} == {f"IF-{n}" for n in range(11, 17)}
    with pytest.raises(NewHarnessError, match="no interface IF-99"):
        _rows(flatsat, ids=["IF-99"])


def test_without_a_model_each_link_takes_a_model_not_built_yet(tmp_path: Path) -> None:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    rows = {r.interface: r for r in _rows(folder, kinds=["FM", "EM"])}
    assert rows["IF-1"].kind == "EM" and rows["IF-1"].tick  # FM is W001
    assert rows["IF-2"].kind == "FM" and rows["IF-2"].tick
    assert not rows["IF-5"].tick and rows["IF-5"].note == "built by W002"


def test_make_harnesses_writes_one_file_pair_per_ticked_link(flatsat: Path) -> None:
    d = load_blocks(blocks_path(flatsat), project_types(flatsat / "config"))
    rows = _rows(flatsat, model="Flatsat")
    before = {p.name: p.read_bytes() for p in flatsat.iterdir() if p.is_file()}
    library = project_library(flatsat)
    assert library is not None
    assert [m.path.name for m in make_harnesses(d, flatsat, rows, library, dry_run=True)] == [
        "W108.yml",
        "W109.yml",
    ]
    assert not (flatsat / "W108.yml").exists()  # dry run
    made = make_harnesses(d, flatsat, rows, library)
    assert [(m.interface, m.path.name, m.kind) for m in made] == [
        ("IF-1", "W108.yml", "Flatsat"),
        ("IF-2", "W109.yml", "Flatsat"),
    ]
    # nothing else changed
    assert {p.name: p.read_bytes() for p in flatsat.iterdir() if p.name in before} == before
    doc = HarnessDoc.load(flatsat / "W108.yml")
    assert doc.meta.harness.kind == "Flatsat" and doc.meta.harness.implements == ("IF-1",)
    assert not raw_wires(flatsat / "W108.yml")  # no wire (rule 1)
    ends = {doc.meta.connectors[c].mates_device for c in doc.connectors}
    assert ends == {"PCDU", "OBC"}
    raw = yaml.safe_load((flatsat / "W108.yml").read_text(encoding="utf-8"))
    assert set(raw) <= {"connectors", "cables", "connections", "metadata", "options", "tweak"}
    # the links are built now
    assert all(not r.tick for r in _rows(flatsat, model="Flatsat"))


def test_no_file_is_overwritten(flatsat: Path) -> None:
    d = load_blocks(blocks_path(flatsat), project_types(flatsat / "config"))
    rows = _rows(flatsat, model="Flatsat")
    taken = [
        r if r.interface != "IF-1" else BatchRow(**{**r.__dict__, "name": "W102"}) for r in rows
    ]
    with pytest.raises(NewHarnessError, match="has a harness W102 already"):
        make_harnesses(d, flatsat, taken, None)
    twice = [
        r if r.interface != "IF-1" else BatchRow(**{**r.__dict__, "name": "w109"}) for r in rows
    ]
    with pytest.raises(NewHarnessError, match="two new harnesses are named"):
        check_names(flatsat, twice)
    bad = [r if r.interface != "IF-1" else BatchRow(**{**r.__dict__, "name": "a/b"}) for r in rows]
    with pytest.raises(NewHarnessError, match="cannot be a file name"):
        check_names(flatsat, bad)
    assert not (flatsat / "W108.yml").exists() and not (flatsat / "W109.yml").exists()
    (flatsat / "W109.meta.yaml").write_text("harness: {kind: EM}\n", encoding="utf-8")
    assert "w109" in taken_names(flatsat)  # a lone sidecar holds the name too


def test_cli_new_harness(flatsat: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(
            [
                "blocks",
                "new-harness",
                "--not-built",
                "--model",
                "Flatsat",
                str(flatsat),
                "--dry-run",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "would write" in out and "W108.yml (IF-1, kind Flatsat)" in out
    assert "IF-3 PCDU - ADCS (28 V power ADCS): left out, built by W102" in out
    assert "dry run: nothing written" in out and not (flatsat / "W108.yml").exists()
    assert main(["blocks", "new-harness", "IF-2", str(flatsat), "--model", "Flatsat"]) == 0
    assert "wrote" in capsys.readouterr().out
    assert HarnessDoc.load(flatsat / "W108.yml").meta.harness.implements == ("IF-2",)
    assert main(["blocks", "new-harness", "IF-2", str(flatsat), "--model", "Flatsat"]) == 0
    assert "nothing to make: every link is built" in capsys.readouterr().out
    # wrong use: both or none, an unknown id or model
    assert main(["blocks", "new-harness", str(flatsat)]) == 2
    assert main(["blocks", "new-harness", "IF-1", "--not-built", str(flatsat)]) == 2
    assert main(["blocks", "new-harness", "IF-99", str(flatsat)]) == 2
    assert main(["blocks", "new-harness", "--not-built", "--model", "XX", str(flatsat)]) == 2
