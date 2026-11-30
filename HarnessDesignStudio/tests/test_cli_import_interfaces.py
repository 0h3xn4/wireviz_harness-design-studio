# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""5.2.0, pull request 7 (design section 5.3): `import-interfaces` reads the template
`interfaces.csv`; headings are required; all or nothing, or `--skip-bad-rows`; the import is
recorded; `--dry-run` changes nothing; the same rows give the same interfaces as the wizard's plan
(`imports.plan_interface_import` with the wizard's guess of the columns)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from harness_design_studio.cli.main import main
from harness_design_studio.core import imports, templates
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.resources import examples_path


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    f = tmp_path / "fs"
    templates.create_project(f, "first-steps")
    return f


@pytest.fixture
def template(tmp_path: Path) -> Path:
    root = examples_path()
    assert root is not None
    dest = tmp_path / "interfaces.csv"
    shutil.copyfile(root / "templates" / "interfaces.csv", dest)
    return dest


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_the_template_is_imported_and_recorded(
    folder: Path, template: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = set(load_project(folder).project.interfaces)
    code, out, _ = run(capsys, "import-interfaces", str(folder), str(template))
    assert code == 0, out
    assert "row 2: OK IF-010" in out and "2 added, 0 refused." in out
    project = load_project(folder).project
    assert set(project.interfaces) - before == {"IF-010", "IF-011"}
    assert any(r.kind == "interfaces" for r in project.import_records.values())


def test_the_command_gives_the_interfaces_the_wizard_gives(
    folder: Path, template: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = load_project(folder).project
    table = imports.read_table(template)
    wizard = imports.plan_interface_import(project, table, imports.guess_mapping(table[0]))
    assert main(["import-interfaces", str(folder), str(template)]) == 0
    after = load_project(folder).project
    from harness_design_studio.core.edit import clone_with

    expected = clone_with(project, wizard.ops)
    for iid in ("IF-010", "IF-011"):
        assert after.interfaces[iid] == expected.interfaces[iid]


def test_dry_run_changes_nothing(
    folder: Path, template: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = {p: p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}
    code, out, _ = run(
        capsys, "import-interfaces", str(folder), str(template), "--dry-run", "--json"
    )
    doc = json.loads(out)
    assert code == 0 and doc["dry_run"] is True and doc["counts"] == {"added": 2, "refused": 0}
    assert {p: p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()} == before


def test_headings_are_required(
    folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bare = tmp_path / "bare.csv"
    bare.write_text("a1,b1,c1,d1\nIF-020,RS-422,OBC1,PCDU1\n", encoding="utf-8")
    code, _, err = run(capsys, "import-interfaces", str(folder), str(bare))
    assert code == 2 and "no column is headed Interface ID, Interface type" in err
    assert "IF-020" not in load_project(folder).project.interfaces


def test_all_or_nothing_and_skip_bad_rows(
    folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mixed = tmp_path / "mixed.csv"
    mixed.write_text(
        "Interface ID,Interface type,From device,To device\n"
        "IF-030,RS-422,OBC1,PCDU1\n"
        "IF-031,warp-link,OBC1,PCDU1\n",
        encoding="utf-8",
    )
    code, out, _ = run(capsys, "import-interfaces", str(folder), str(mixed))
    assert code == 1 and "row 3: ERROR Unknown interface type 'warp-link'" in out
    assert "Nothing was changed." in out
    assert "IF-030" not in load_project(folder).project.interfaces
    code, out, _ = run(capsys, "import-interfaces", str(folder), str(mixed), "--skip-bad-rows")
    assert code == 0 and "1 added, 1 refused." in out
    assert "IF-030" in load_project(folder).project.interfaces
    code, out, _ = run(capsys, "import-interfaces", str(folder), str(mixed), "--skip-bad-rows")
    assert "row 2: ERROR ID IF-030 is already used" in out  # adds, never changes
