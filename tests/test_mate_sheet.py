# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The bench sheets of a project (roadmap R52): *Mate* (safe-to-mate) and *Chain test*.

*Mate* has one row per box pin of the connection list, grouped by mating, with the sidecar pin
data as a hint and `Expected` always `to fill in` (rule 5); `--mate DEVICE` writes it for one
unit. *Chain test* has the columns of the plan's *Test* sheet and tests the nets that run through
matched inline pairs, from end to end, with an isolation test against the other chain nets of the
same connectors. Both are read only."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.connection_list import ProjectNets, connection_list, load_views, read_project
from hds.example_copy import EXAMPLES
from hds.interfaces import project_ods, read_interfaces, write_project
from hds.mate_sheet import (
    CHAIN_COLUMNS,
    MATE_COLUMNS,
    NO_WIRE_BEYOND,
    NOT_WIRED,
    PINS_NOT_KNOWN,
    box_pin_lists,
    chain_rows,
    chain_summary,
    mate_devices,
    mate_rows,
    mate_text,
)
from hds.odf_read import OdsError, ods_rows
from hds.ods import CONTINUITY, ISOLATION, NO_TEST, OPEN_END, TEST_HEAD, TO_FILL

FIXTURES = Path(__file__).parent / "fixtures"
INLINE = FIXTURES / "inline"
PROJECT = FIXTURES / "project"
FLATSAT = EXAMPLES / "flatsat"


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


def _sheet(path: Path, name: str) -> list[list[str]]:
    return [cells for _, cells in ods_rows(path, name)]


def _mate(folder: Path, device: str | None = None, wired: bool = False) -> list[list[str]]:
    """The Mate rows of `folder` as the command writes them; `wired`: the wired rows only."""
    views = load_views(folder)
    project = ProjectNets(views)
    result = connection_list(folder, views, project)
    rows = mate_rows(result, project, device, pins=box_pin_lists(folder))
    return [list(m.cells()) for m in rows if m.wired or not wired]


def _chain(folder: Path) -> list[tuple[str, ...]]:
    rows = chain_rows(ProjectNets(load_views(folder)))
    return [(r.net, r.wires, r.start, r.end, r.signal, r.expected) for r in rows]


@pytest.fixture
def inline(tmp_path: Path) -> Path:
    folder = tmp_path / "inline"
    shutil.copytree(INLINE, folder)
    return folder


# ---- Mate ---------------------------------------------------------------------------------------
def test_the_mate_sheet_has_a_row_for_each_box_pin_of_the_connection_list() -> None:
    rows = _mate(PROJECT, wired=True)
    listed = read_project(PROJECT).rows
    assert len(rows) == len(listed)
    assert {(r[0], r[1], r[2], r[4], r[5]) for r in rows} == {
        (r.device, r.box_connector or TO_FILL, r.harness, r.connector, r.pin) for r in listed
    }
    for r in rows:
        assert r[MATE_COLUMNS.index("Expected")] == TO_FILL  # the tool never fills it (rule 5)
        assert r[-3:] == ["", "", ""]  # Measured, Checked by, Mated on: the person's cells


def test_the_rows_of_one_mating_stay_together() -> None:
    rows = _mate(FLATSAT)
    keys = [tuple(r[:5]) for r in rows]  # device, box connector, harness, kind, connector
    blocks = [k for n, k in enumerate(keys) if n == 0 or keys[n - 1] != k]
    assert len(blocks) == len(set(blocks))  # each mating is one block of rows
    pcdu_j2 = [r[5] for r in rows if r[:2] == ["PCDU", "J2"] and r[8] != NOT_WIRED]
    assert pcdu_j2 == ["1", "3", "5", "7"]  # pins in natural order


def test_the_pin_data_of_the_sidecar_is_a_hint() -> None:
    row = next(r for r in _mate(FLATSAT, "PCDU") if r[1] == "J2" and r[5] == "1")
    assert row[MATE_COLUMNS.index("Pin data")] == (
        "direction out; level 28V; current 0.8 A; function Switched 28 V to the OBC"
    )
    assert row[MATE_COLUMNS.index("Expected")] == TO_FILL


def test_a_second_harness_on_the_same_box_connector_is_named(tmp_path: Path) -> None:
    shutil.copytree(PROJECT, tmp_path / "p")
    meta = tmp_path / "p" / "W002.meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace("mates_connector: J6", "mates_connector: J5"),
        encoding="utf-8",
    )
    rows = [r for r in _mate(tmp_path / "p") if r[:2] == ["OBC", "J5"]]
    also = {(r[2], r[5]): r[MATE_COLUMNS.index("Also on this box connector")] for r in rows}
    assert also[("W001.yml", "1")] == "W002.yml X3 (same pin)"
    assert also[("W002.yml", "1")] == "W001.yml X1 (same pin)"
    assert all(v for v in also.values())  # every row of both harnesses names the other one


def test_mate_for_one_device_keeps_only_its_box_connectors() -> None:
    rows = _mate(FLATSAT, "PCDU")
    assert rows and {r[0] for r in rows} == {"PCDU"}
    assert "PCDU" in mate_devices(read_project(FLATSAT))


# ---- Chain test ---------------------------------------------------------------------------------
def test_a_chain_net_is_tested_from_box_to_box_through_the_inline_pair() -> None:
    rows = _chain(INLINE)
    assert rows[0] == (
        "C1",
        "W010.yml W1:1, W011.yml W2:1",
        "W010.yml J2.1 (OBC J2)",
        "W011.yml J1.1 (Payload J1)",
        "TX+",
        CONTINUITY,
    )
    assert [r[0] for r in rows if r[5] == CONTINUITY] == ["C1", "C2", "C3"]


def test_each_chain_net_is_isolated_from_the_other_chain_nets_of_its_connectors() -> None:
    iso = [r for r in _chain(INLINE) if r[5] == ISOLATION]
    assert [(r[0], r[3]) for r in iso] == [
        ("C1", "chain nets C2, C3"),
        ("C2", "chain nets C1, C3"),
        ("C3", "chain nets C1, C2"),
    ]


def test_an_open_end_in_a_chain_says_why_it_has_no_test(inline: Path) -> None:
    yml = inline / "W011.yml"
    text = yml.read_text(encoding="utf-8").replace(
        "  - - J5: [1, 2, 3]\n    - W2: [1, 2, 3]\n    - J1: [1, 2, 3]\n",
        "  - - J5: [1, 2, 3]\n    - W2: [1, 2, 3]\n  - - W2: [1, 2]\n    - J1: [1, 2]\n",
    )
    yml.write_text(text, encoding="utf-8")
    rows = [r for r in _chain(inline) if r[0] == "C3"]
    start = "W010.yml J2.3 (OBC J2)"  # named from the end that can be probed
    assert rows == [
        ("C3", "W010.yml W1:3, W011.yml W2:3", start, OPEN_END, "GND", NO_TEST),
        ("C3", "", start, "chain nets C1, C2", "GND", ISOLATION),
    ]


def test_a_folder_without_inline_pairs_has_no_chain_test() -> None:
    assert _chain(PROJECT) == []
    assert "no net runs through a matched inline pair" in chain_summary([])


def test_the_flatsat_example_has_a_chain_through_the_umbilical() -> None:
    rows = _chain(FLATSAT)
    assert rows and all("W204.yml" in r[2] for r in rows)
    first = rows[0]
    assert first[1] == "W204.yml C1:1, W205.yml C1:1"
    assert first[3] == "W205.yml OBC_J5.1 (OBC J5)"
    assert NO_WIRE_BEYOND not in {r[3] for r in rows}


# ---- the files and the command ------------------------------------------------------------------
def test_the_ods_adds_mate_and_chain_test_with_the_test_columns(
    inline: Path, tmp_path: Path
) -> None:
    before = _files(inline)
    out = write_project(read_interfaces(inline), tmp_path / "p.ods")
    assert _files(inline) == before  # read only
    assert out.read_bytes() == project_ods(read_interfaces(inline))  # the same bytes each time
    mate = _sheet(out, "Mate")
    assert mate[0] == list(MATE_COLUMNS)
    assert len(mate) == 1 + 6 + 2  # 6 wired pins; no library: one "pins not known" per mating
    assert [r[8] for r in mate].count(PINS_NOT_KNOWN) == 2
    chain = _sheet(out, "Chain test")
    assert tuple(chain[0]) == CHAIN_COLUMNS == TEST_HEAD  # the plan's Test sheet layout
    assert chain[1][:7] == [
        "1", "C1", "W010.yml W1:1, W011.yml W2:1", "W010.yml J2.1 (OBC J2)",
        "W011.yml J1.1 (Payload J1)", "TX+", CONTINUITY,
    ]  # fmt: skip


def test_the_command_prints_the_mate_sheet_of_one_device(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["wires", "--project", str(FLATSAT), "--mate", "PCDU"]) == 0
    out, err = capsys.readouterr()
    views = load_views(FLATSAT)
    project = ProjectNets(views)
    result = connection_list(FLATSAT, views, project)
    assert out == mate_text(mate_rows(result, project, "PCDU", pins=box_pin_lists(FLATSAT)))
    assert err.startswith("Mate: ")


@pytest.mark.parametrize("name", ["pcdu.ods", "pcdu.csv", "pcdu.tsv"])
def test_the_command_writes_the_mate_sheet_of_one_device(
    tmp_path: Path, name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out" / name
    assert (
        cli.main(["wires", "--project", str(FLATSAT), "--mate", "PCDU", "--export", str(out)]) == 0
    )
    assert f"wrote {out}" in capsys.readouterr().out
    rows = _mate(FLATSAT, "PCDU")
    if name.endswith(".ods"):
        assert _sheet(out, "Mate")[0] == list(MATE_COLUMNS)
        assert [r[:5] for r in _sheet(out, "Mate")[1:]] == [r[:5] for r in rows]
        with pytest.raises(OdsError):  # the file of one unit holds the sheet Mate alone
            _sheet(out, "Connections")
    else:
        lines = out.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 1 + len(rows)


def test_a_device_that_no_box_connector_names_gives_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["wires", "--project", str(INLINE), "--mate", "PCDU"]) == 2
    err = capsys.readouterr().err
    assert "'PCDU'" in err and "The devices: OBC, Payload." in err


def test_mate_gives_1_for_a_claimed_pin_of_the_device(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copytree(PROJECT, tmp_path / "p")
    meta = tmp_path / "p" / "W002.meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace("mates_connector: J6", "mates_connector: J5"),
        encoding="utf-8",
    )
    assert cli.main(["wires", "--project", str(tmp_path / "p"), "--mate", "OBC"]) == 1
    assert "claimed: OBC J5:1 is reached by W001.yml X1 and W002.yml X3" in capsys.readouterr().err
    assert cli.main(["wires", "--project", str(tmp_path / "p"), "--mate", "PCDU"]) == 0


@pytest.mark.parametrize(
    "extra",
    [
        ["--format", "json"],
        ["--since", "HEAD"],
        ["--trace", "t.csv"],
        ["--export", "out.json"],
    ],
)
def test_mate_with_another_mode_gives_2(
    extra: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli.main(["wires", "--project", str(INLINE), "--mate", "OBC", *extra]) == 2
    assert not list(tmp_path.iterdir())


def test_mate_without_project_gives_2(tmp_path: Path) -> None:
    assert cli.main(["wires", str(INLINE / "W010.yml"), "--mate", "OBC"]) == 2


def test_the_ods_export_prints_the_bench_summaries(
    inline: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["wires", "--project", str(inline), "--export", str(tmp_path / "p.ods")]) == 0
    out = capsys.readouterr().out
    assert "Mate: 6 wired pins, 0 not wired, at 2 matings" in out
    assert "Chain test: 3 nets through matched inline pairs; 3 continuity and 3 isolation" in out
