# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""5.2.0, pull request 10 (design section 10, owner answer G7): `import-connections` adds the
connections of a table, one row per pair, the rows of one pair of connectors as one connection
(`links.plan_add_link`); `--create-harness` also makes the harness of each (`links.plan_create_harness`);
all or nothing; headings required; `--dry-run` changes nothing; no import record."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness_design_studio.cli.main import main
from harness_design_studio.core.connection_import import heading_mapping, plan_connection_import
from harness_design_studio.core.imports import read_table
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.io.saver import save_project
from harness_design_studio.core.samples import mini3

HEAD = "From connector,From pin,To connector,To pin,Connection\n"
TWO = HEAD + "OBC-J01,1,RW1-J02,1,Wheel data\nOBC-J01,2,RW1-J02,2,Wheel data\n"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    f = tmp_path / "mini"
    save_project(mini3(), f)
    return f


def table(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "connections.csv"
    path.write_text(text, encoding="utf-8")
    return path


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_the_rows_of_one_pair_of_connectors_are_one_connection(tmp_path: Path) -> None:
    rows = read_table(table(tmp_path, TWO))
    mapping, missing = heading_mapping(rows[0])
    assert not missing
    plan = plan_connection_import(mini3(), rows, mapping)
    assert plan.bad_count == 0 and len(plan.connections) == 1 and not plan.harnesses
    assert all(r.connection == plan.connections[0] for r in plan.rows)


def test_import_connections_with_their_harnesses(
    folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = table(tmp_path, TWO)
    code, out, _ = run(capsys, "import-connections", str(folder), str(path), "--create-harness", "--json")  # fmt: skip
    doc = json.loads(out)
    assert code == 0 and doc["changed"] is True
    (lid,) = doc["connections"]
    (hid,) = doc["harnesses"]
    project = load_project(folder).project
    link = project.links[lid]
    assert link.name == "Wheel data" and len(link.pairs) == 2 and link.harness_id == hid
    assert hid in project.harnesses
    assert not project.import_records  # no import record (design section 10)


def test_a_refused_row_changes_nothing(
    folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = table(tmp_path, TWO + "OBC-J99,1,RW1-J02,3,Other\n")
    code, out, _ = run(capsys, "import-connections", str(folder), str(path))
    assert code == 1 and "row 4: ERROR" in out and "Nothing was changed." in out
    assert not load_project(folder).project.links


def test_dry_run_and_headings(
    folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = {p: p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}
    code, out, _ = run(capsys, "import-connections", str(folder), str(table(tmp_path, TWO)), "--dry-run")  # fmt: skip
    assert code == 0 and "Dry run: nothing was changed." in out
    assert {p: p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()} == before
    bare = table(tmp_path, "a,b,c,d\nOBC-J01,1,RW1-J02,1\n")
    code, _, err = run(capsys, "import-connections", str(folder), str(bare))
    assert code == 2 and "no column is headed From connector" in err
    code, _, err = run(capsys, "import-connections", str(folder), str(table(tmp_path, TWO)), "--splice-part", "X")  # fmt: skip
    assert code == 2 and "--splice-part needs --create-harness" in err
