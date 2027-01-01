# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`harness-design-studio drc --project DIR [--release]`: the status table of all harnesses of a
folder (roadmap R18; intent of REQ-CC-06, CC-07 and CC-10 at project level). One row per harness:
kind, revision, open errors, open warnings, rules not checked, release blockers and whether the
exported outputs are current. With `--release` the code is 1 while a harness has a blocker.
Nothing is stored and nothing is written next to the harnesses. EXAMPLE values only."""

from __future__ import annotations

import csv
import io
import json
import shutil
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_release_check import CLOSED, FULL, OPEN_END, YML

from hds import provenance as prov
from hds.adapter import load_harness
from hds.cli import main
from hds.drc import release_check, run_drc
from hds.project_status import (
    COLUMNS,
    EXPORT_SUFFIXES,
    ProjectError,
    read_status,
    status_ods,
    write_status,
)

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

REVISIONS = """\
metadata:
  revisions:
    A: {date: 2026-11-02, name: EXAMPLE}
    B: {date: 2026-12-01, name: EXAMPLE}
"""
# both ends of wire W1:1 drive the line: the rule wire-direction gives an open error
CLASH = "pins:\n  J1:\n    '1': {direction: out}\n  J2:\n    '1': {direction: out}\n"


def _write(folder: Path, name: str, yml: str, meta: dict[str, Any] | str | None = None) -> Path:
    path = folder / f"{name}.yml"
    path.write_text(yml, encoding="utf-8")
    if meta is not None:
        text = meta if isinstance(meta, str) else yaml.safe_dump(meta)
        (folder / f"{name}.meta.yaml").write_text(text, encoding="utf-8")
    return path


def _config(folder: Path, files: dict[str, dict[str, Any]] = FULL) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (folder / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """W001 ready (kind FM, revision B), W002 with an open wire end (a blocking warning), W003
    with an open error; a reviewed config folder `config/` next to them."""
    folder = tmp_path / "project"
    folder.mkdir()
    _write(folder, "W001", CLOSED + REVISIONS, {"harness": {"kind": "FM"}})
    _write(folder, "W002", YML)
    _write(folder, "W003", CLOSED, CLASH)
    _config(folder / "config")
    return folder


def files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def rows(status: Any) -> dict[str, dict[str, str]]:
    return {r.file: dict(zip(COLUMNS, r.cells(), strict=True)) for r in status.rows}


def export(folder: Path, name: str, out: Path | None = None) -> Path:
    """A provenance file for `name` with the outputs of every export, as `export` writes it
    (without WireViz; a provenance that lacks one calls it missing, V645-S-05)."""
    out = out or folder
    out.mkdir(parents=True, exist_ok=True)
    view = load_harness(folder / f"{name}.yml", config_dir=folder / "config")
    made = [out / f"{name}{suffix}" for suffix in EXPORT_SUFFIXES]
    for p in made:
        p.write_text(f"output {p.name}\n", encoding="utf-8")
    return prov.write_provenance(view, out, made)


# ---- the rows -----------------------------------------------------------------------------------
def test_each_harness_is_one_row_with_kind_revision_and_counts(project: Path) -> None:
    status = read_status(project)
    assert [r.file for r in status.rows] == ["W001.yml", "W002.yml", "W003.yml"]
    got = rows(status)
    assert got["W001.yml"]["Kind"] == "FM" and got["W001.yml"]["Revision"] == "B"
    assert got["W002.yml"]["Kind"] == "" and got["W002.yml"]["Revision"] == ""
    for name in ("W001", "W002", "W003"):  # the counts are those of drc and drc --release
        view = load_harness(project / f"{name}.yml", config_dir=project / "config")
        report = run_drc(view)
        rc = release_check(view, report)
        row = got[f"{name}.yml"]
        assert row["Errors"] == str(len(report.errors))
        assert row["Warnings"] == str(len(report.warnings))
        not_checked = sum(r.status == "not_checked" for r in report.rules)
        assert row["Not checked"] == str(not_checked)
        assert row["Blockers"] == str(len(rc.blockers))
    assert got["W001.yml"]["Blockers"] == "0"
    assert got["W002.yml"]["Errors"] == "0" and got["W002.yml"]["Blockers"] == "1"
    assert got["W003.yml"]["Errors"] == "1" and got["W003.yml"]["Blockers"] == "1"


def test_the_blockers_are_those_of_the_release_check(project: Path) -> None:
    by_file = {r.file: r for r in read_status(project).rows}
    assert [(b.rule_id, b.target) for b in by_file["W002.yml"].blockers] == [
        ("wire-end-open", OPEN_END)
    ]
    assert [b.rule_id for b in by_file["W003.yml"].blockers] == ["wire-direction"]
    assert by_file["W001.yml"].ready and not by_file["W002.yml"].ready


def test_the_config_folder_next_to_the_harnesses_is_used_by_default(
    project: Path, tmp_path: Path
) -> None:
    assert read_status(project).config == project / "config"
    shutil.rmtree(project / "config")
    status = read_status(project)  # no config folder: each harness has the config blocker
    assert status.config is None
    for row in status.rows:
        assert ("config-missing", "config") in [(b.rule_id, b.target) for b in row.blockers]
    other = _config(tmp_path / "elsewhere")
    status = read_status(project, config=other)
    assert status.config == other and status.rows[0].ready


def test_a_harness_that_cannot_be_read_is_a_row_and_the_others_are_listed(
    project: Path,
) -> None:
    (project / "W000.yml").write_text("connectors: [", encoding="utf-8")
    status = read_status(project)
    assert [r.file for r in status.rows] == ["W000.yml", "W001.yml", "W002.yml", "W003.yml"]
    bad = rows(status)["W000.yml"]
    assert bad["Errors"] == bad["Blockers"] == bad["Outputs"] == ""
    assert bad["Note"].startswith("cannot be read: ")
    assert not status.ready and not status.ok


def test_a_folder_without_a_harness_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ProjectError, match="no .yml file"):
        read_status(tmp_path)
    with pytest.raises(ProjectError, match="no folder"):
        read_status(tmp_path / "none")


# ---- the outputs --------------------------------------------------------------------------------
def test_the_outputs_are_current_stale_modified_missing_or_not_exported(project: Path) -> None:
    export(project, "W001")
    export(project, "W002")
    export(project, "W003")
    got = rows(read_status(project))
    assert [got[f"W00{n}.yml"]["Outputs"] for n in (1, 2, 3)] == ["current"] * 3
    (project / "W002.meta.yaml").write_text("{}\n", encoding="utf-8")  # a new input
    (project / "W003.svg").write_text("changed by hand\n", encoding="utf-8")
    (project / "W001.ods").unlink()
    got = rows(read_status(project))
    assert got["W001.yml"]["Outputs"] == "missing"
    assert got["W001.yml"]["Note"] == "missing: W001.ods"
    assert got["W002.yml"]["Outputs"] == "stale"
    assert "W002.meta.yaml: is a new input since the export" in got["W002.yml"]["Note"]
    assert got["W003.yml"]["Outputs"] == "modified"
    assert "W003.svg" in got["W003.yml"]["Note"]
    (project / "W001.provenance.json").unlink()
    assert rows(read_status(project))["W001.yml"]["Outputs"] == "not exported"


def test_a_damaged_provenance_file_is_unreadable(project: Path) -> None:
    (project / "W001.provenance.json").write_text("{", encoding="utf-8")
    row = rows(read_status(project))["W001.yml"]
    assert row["Outputs"] == "unreadable" and "not valid JSON" in row["Note"]


def test_the_outputs_folder_can_be_given(project: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    export(project, "W001", out)
    assert rows(read_status(project))["W001.yml"]["Outputs"] == "not exported"
    assert rows(read_status(project, outputs=out))["W001.yml"]["Outputs"] == "current"


# ---- the table ----------------------------------------------------------------------------------
def test_the_text_table_and_the_summary(project: Path) -> None:
    status = read_status(project)
    text = status.to_text()
    lines = text.splitlines()
    assert lines[0].startswith(f"Status of the harnesses in {project}")
    head = next(n for n, line in enumerate(lines) if line.startswith("Harness"))
    for col in COLUMNS:  # Note goes under the table; Sub-Version is the last column (HF7-22)
        assert (col in lines[head]) == (col != "Note")
    assert lines[head].rstrip().endswith("Sub-Version")
    assert lines[head + 1].startswith("W001.yml") and " FM " in lines[head + 1]
    assert "-" in lines[head + 2].split()  # W002 gives no kind
    assert status.summary() in text
    assert status.summary().startswith("3 harnesses: 1 without a blocker, 2 with blockers.")
    assert "Blockers of" not in text
    release = status.to_text(release=True)  # with --release: each blocker under the table
    assert f"W002.yml: WARNING wire-end-open {OPEN_END}" in release.replace("  ", " ")


def test_the_csv_tsv_and_ods_exports(project: Path, tmp_path: Path) -> None:
    status = read_status(project)
    for suffix, delimiter in ((".csv", ","), (".tsv", "\t")):
        path = write_status(status, tmp_path / f"status{suffix}")
        table = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8")), delimiter=delimiter))
        assert table[0] == list(COLUMNS)
        assert [r[0] for r in table[1:]] == ["W001.yml", "W002.yml", "W003.yml"]
    first = write_status(status, tmp_path / "a.ods").read_bytes()
    assert first == status_ods(read_status(project))  # the same bytes each time
    with zipfile.ZipFile(io.BytesIO(first)) as z:
        content = z.read("content.xml").decode("utf-8")
    for text in (*COLUMNS, "W003.yml", "FM", "to fill in", 'table:name="Status"'):
        assert text in content, text
    with pytest.raises(ProjectError, match=r"\.ods, \.csv or \.tsv"):
        write_status(status, tmp_path / "status.xlsx")


def test_the_json(project: Path) -> None:
    doc = read_status(project).to_dict()
    assert doc["format"] == "hds-project-status" and doc["format_version"] == 1
    assert doc["config"] == "config" and doc["ready"] is False
    [w1, w2, _w3] = doc["harnesses"]
    assert w1["file"] == "W001.yml" and w1["kind"] == "FM" and w1["revision"] == "B"
    assert w1["outputs"] == {"status": "not exported", "notes": []}
    assert w2["kind"] is None and w2["blockers"][0]["rule_id"] == "wire-end-open"
    assert w2["counts"]["blockers"] == 1 and w2["ready"] is False


# ---- the command --------------------------------------------------------------------------------
def test_the_command_prints_the_table(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["drc", "--project", str(project)]) == 1  # W003 has an open error
    out = capsys.readouterr().out
    assert "W001.yml" in out and "3 harnesses" in out
    shutil.copy(project / "W003.yml", project / "W004.yml")
    (project / "W003.yml").unlink()
    (project / "W003.meta.yaml").unlink()
    assert main(["drc", "--project", str(project)]) == 0  # blockers, but no open error


def test_release_gives_1_while_a_harness_has_a_blocker(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["drc", "--project", str(project), "--release"]) == 1
    out = capsys.readouterr().out
    assert "Blockers of W002.yml" in out
    for name in ("W002", "W003"):
        (project / f"{name}.yml").unlink()
    assert main(["drc", "--project", str(project), "--release"]) == 0


def test_a_harness_that_cannot_be_read_gives_1(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("W002", "W003"):
        (project / f"{name}.yml").unlink()
    (project / "W009.yml").write_text("connectors: [", encoding="utf-8")
    assert main(["drc", "--project", str(project), "--release"]) == 1
    assert main(["drc", "--project", str(project)]) == 1
    assert "cannot be read" in capsys.readouterr().out


def test_the_command_json_export_and_config(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    main(["drc", "--project", str(project), "--json"])
    doc = json.loads(capsys.readouterr().out)
    assert [h["file"] for h in doc["harnesses"]] == ["W001.yml", "W002.yml", "W003.yml"]
    out = tmp_path / "status.ods"
    main(["drc", "--project", str(project), "--export", str(out)])
    printed = capsys.readouterr().out
    assert f"wrote {out}" in printed and "3 harnesses" in printed and out.is_file()
    other = _config(tmp_path / "other", {})  # an empty config folder: every file is missing
    main(["drc", "--project", str(project), "--config", str(other), "--json"])
    doc = json.loads(capsys.readouterr().out)
    assert doc["harnesses"][0]["counts"]["blockers"] > 0


def test_the_command_writes_nothing_next_to_the_harnesses(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export(project, "W001")
    before = files(project)
    main(["drc", "--project", str(project), "--release"])
    main(["drc", "--project", str(project), "--json"])
    main(["drc", "--project", str(project), "--export", str(tmp_path / "s.csv")])
    assert files(project) == before


@pytest.mark.parametrize(
    "extra",
    [
        ["W001.yml"],
        ["--meta", "W001.meta.yaml"],
        ["--connector-hash", "J1"],
        ["--since", "HEAD"],
        ["--release", "--since", "HEAD"],
    ],
)
def test_wrong_use_of_project_gives_2(
    project: Path, extra: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    extra = [str(project / e) if e.endswith(".yml") else e for e in extra]
    assert main(["drc", "--project", str(project), *extra]) == 2
    assert "--project" in capsys.readouterr().err


@pytest.mark.parametrize("extra", [["--export", "s.csv"], ["--outputs", "out"]])
def test_project_options_without_project_give_2(
    project: Path, extra: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["drc", str(project / "W001.yml"), *extra]) == 2
    assert "--project" in capsys.readouterr().err


def test_drc_without_a_file_or_a_folder_gives_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["drc"]) == 2
    assert "--project" in capsys.readouterr().err


def test_a_missing_folder_gives_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["drc", "--project", str(tmp_path / "none")]) == 1
    assert "no folder" in capsys.readouterr().err


@needs_dot
def test_after_an_export_the_outputs_are_current_and_a_change_makes_them_stale(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = str(project / "config")
    assert main(["export", str(project / "W001.yml"), "--config", config]) == 0
    assert rows(read_status(project))["W001.yml"]["Outputs"] == "current"
    yml = project / "W001.yml"
    yml.write_text(yml.read_text(encoding="utf-8") + "# EXAMPLE note\n", encoding="utf-8")
    row = rows(read_status(project))["W001.yml"]
    assert row["Outputs"] == "stale" and "W001.yml: changed since the export" in row["Note"]
