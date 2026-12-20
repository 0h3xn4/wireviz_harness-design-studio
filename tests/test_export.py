# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The one export of hds (`hds.export`, audit batch B4): the command line and the Workbench call
`export_harness`. A failed plan check is recorded and fails `export --check` (AUD-13, D12); open
rule errors are counted and `--strict` fails on them (AUD-12, D11); outputs changed after the
last export are not replaced without `--force` (AUD-25, D15); the provenance names Graphviz,
Python, the platform and the installation (AUD-44, D18); WireViz starts `dot` by its full path
(AUD-43); a foreign WireViz is reported (AUD-68, D21)."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

import hds
from hds import export as ex
from hds import provenance as prov
from hds.cli import main

FIX = Path(__file__).parent / "fixtures"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

# Two outputs that drive one wire: the rule wire-direction gives an open error.
DRIVEN_TWICE = """\
connectors:
  J1: {pins: [1, 2], pinlabels: [TX, B]}
  J2: {pins: [1, 2], pinlabels: [TX, B]}
cables:
  W1: {wirecount: 2, length: 1}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""
DRIVEN_TWICE_META = """\
pins:
  J1:
    "1": {direction: out}
  J2:
    "1": {direction: out}
"""


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


@pytest.fixture
def driven(tmp_path: Path) -> Path:
    yml = tmp_path / "driven.yml"
    yml.write_text(DRIVEN_TWICE, encoding="utf-8")
    yml.with_name("driven.meta.yaml").write_text(DRIVEN_TWICE_META, encoding="utf-8")
    return yml


def _prov(folder: Path, stem: str) -> dict[str, object]:
    return json.loads((folder / f"{stem}.provenance.json").read_text(encoding="utf-8"))


# ---- the plan check (AUD-13) --------------------------------------------------------------------
@needs_dot
def test_a_failed_plan_check_is_recorded_and_fails_the_check(
    bench: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import hds.ods

    monkeypatch.setattr(
        hds.ods, "verify_plan", lambda path, view, *_, **__: ["W1: 2 wires, plan has 1"]
    )
    out = tmp_path / "out"
    assert main(["export", str(bench), "-o", str(out)]) == 1
    assert "plan check: W1: 2 wires, plan has 1" in capsys.readouterr().err
    doc = _prov(out, "bench")
    assert doc["plan_check"] == {"status": "failed", "problems": ["W1: 2 wires, plan has 1"]}
    # the check of the folder does not say "current" for a plan that failed its own check
    assert main(["export", "--check", str(bench), "-o", str(out)]) == 1
    printed = capsys.readouterr().out
    assert "plan check failed at the export: W1: 2 wires, plan has 1" in printed
    assert "output(s) are current." not in printed


@needs_dot
def test_a_passed_plan_check_is_recorded(bench: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main(["export", str(bench), "-o", str(out)]) == 0
    doc = _prov(out, "bench")
    assert doc["plan_check"] == {"status": "passed", "problems": []}
    assert doc["rule_check"] == {
        "errors": 0,
        "warnings": doc["rule_check"]["warnings"],  # type: ignore[index]
        "waived": doc["rule_check"]["waived"],  # type: ignore[index]
        "not_checked": doc["rule_check"]["not_checked"],  # type: ignore[index]
    }
    assert main(["export", "--check", str(bench), "-o", str(out)]) == 0


# ---- open rule errors (AUD-12) ------------------------------------------------------------------
@needs_dot
def test_open_rule_errors_are_said_and_strict_fails(
    driven: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    assert main(["export", str(driven), "-o", str(out)]) == 0  # D11: the default stays 0
    err = capsys.readouterr().err
    assert "design rules: 1 open error(s)" in err and "export goes on" in err
    assert _prov(out, "driven")["rule_check"]["errors"] == 1  # type: ignore[index]
    assert main(["export", str(driven), "-o", str(out), "--strict"]) == 1
    assert "--strict" in capsys.readouterr().err
    assert (out / "driven.ods").is_file()  # the outputs are made, to be read
    assert main(["export", "--check", str(driven), "-o", str(out)]) == 0
    assert "design rules: 1 open error(s) at the export" in capsys.readouterr().out


@needs_dot
def test_strict_passes_without_open_errors(bench: Path, tmp_path: Path) -> None:
    assert main(["export", str(bench), "-o", str(tmp_path / "out"), "--strict"]) == 0


def test_check_does_not_go_with_strict_or_force(bench: Path) -> None:
    assert main(["export", str(bench), "--check", "--strict"]) == 2
    assert main(["export", str(bench), "--check", "--force"]) == 2


# ---- outputs changed after the export (AUD-25) --------------------------------------------------
@needs_dot
def test_a_filled_in_plan_is_not_replaced_without_force(
    bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    assert main(["export", str(bench), "-o", str(out)]) == 0
    plan = out / "bench.ods"
    filled = plan.read_bytes() + b"filled in"
    plan.write_bytes(filled)
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    capsys.readouterr()
    assert main(["export", str(bench), "-o", str(out)]) == 1
    err = capsys.readouterr().err
    assert "bench.ods was changed after the last export" in err and "--force" in err
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before  # nothing written
    assert main(["export", str(bench), "-o", str(out), "--force"]) == 0
    assert plan.read_bytes() != filled
    assert main(["export", "--check", str(bench), "-o", str(out)]) == 0


def test_the_check_advises_a_copy_of_a_modified_output(tmp_path: Path) -> None:
    r = prov.OutputCheck(current=["a.svg"], modified=["a.ods"])
    assert r.lines()[-1].startswith("1 of 2 output(s) are current. Save a copy")


@needs_dot
def test_modified_outputs(bench: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert ex.modified_outputs(out, "bench") == []  # no folder, no provenance file
    result = ex.export_harness(bench, out)
    assert result.ok and result.refused == []
    assert ex.modified_outputs(out, "bench") == []
    (out / "bench.drc.txt").write_text("edited\n", encoding="utf-8")
    (out / "bench.svg").unlink()  # missing is not modified
    assert ex.modified_outputs(out, "bench") == ["bench.drc.txt"]
    (out / "bench.provenance.json").write_text("{", encoding="utf-8")
    assert ex.modified_outputs(out, "bench") == []  # nothing known


# ---- one export for both front ends (AUD-36) ----------------------------------------------------
@needs_dot
def test_export_harness_returns_what_it_wrote_and_reports_each_step(
    bench: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    steps: list[str] = []
    result = ex.export_harness(bench, out, progress=steps.append)
    assert steps == list(ex.STEPS)
    assert [p.name for p in result.outputs] == ex.output_names("bench")
    assert result.provenance == out / "bench.provenance.json"
    assert result.files == result.outputs[:-1]
    assert result.ok and result.rules is not None and result.open_errors == 0


@needs_dot
def test_a_half_made_export_leaves_no_provenance_that_vouches_for_it(
    bench: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    assert ex.export_harness(bench, out).ok
    import hds.provenance

    def crash(*args: object, **kwargs: object) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(hds.provenance, "write_provenance", crash)
    result = ex.export_harness(bench, out)
    assert result.failed == ["provenance: disk full"] and result.provenance is None
    assert not (out / "bench.provenance.json").exists()  # the old one does not vouch for it


# ---- provenance: what the drawing depends on (AUD-44) -------------------------------------------
@needs_dot
def test_the_provenance_names_graphviz_python_platform_and_install(
    bench: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    assert ex.export_harness(bench, out).ok
    doc = _prov(out, "bench")
    assert doc["format_version"] == 2
    assert doc["graphviz_version"] == prov.graphviz_version() and doc["graphviz_version"]
    assert doc["python_version"] == ".".join(map(str, sys.version_info[:3]))
    assert doc["platform"] and doc["install"] in ("installer", "wheel", "source")


@needs_dot
def test_another_graphviz_makes_the_outputs_stale(
    bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    assert ex.export_harness(bench, out).ok
    path = out / "bench.provenance.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["graphviz_version"] = "0.1"
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert main(["export", "--check", str(bench), "-o", str(out)]) == 1
    assert f"made with Graphviz 0.1; this is Graphviz {prov.graphviz_version()}" in (
        capsys.readouterr().out
    )


def test_a_provenance_file_of_version_1_is_still_read(tmp_path: Path) -> None:
    path = tmp_path / "x.provenance.json"
    old = {
        "format": prov.FORMAT,
        "format_version": 1,
        "tool_version": hds.__version__,
        "wireviz_version": prov.wireviz_version(),
        "inputs": [],
        "outputs": [],
    }
    path.write_text(json.dumps(old), encoding="utf-8")
    assert prov.check_outputs(path, []).ok


# ---- Graphviz by its full path (AUD-43) ---------------------------------------------------------
def _fake_dot(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    dot = folder / ("dot.exe" if sys.platform == "win32" else "dot")
    dot.write_text("#!/bin/sh\n", encoding="utf-8")
    dot.chmod(0o755)
    return dot


def test_find_dot_skips_the_current_folder_and_empty_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    planted = _fake_dot(tmp_path / "received")
    real = _fake_dot(tmp_path / "graphviz" / "bin")
    monkeypatch.chdir(planted.parent)
    path = os.pathsep.join(["", ".", "received", str(real.parent)])
    assert ex.find_dot(path) == real
    assert ex.find_dot(os.pathsep.join(["", "."])) is None


def test_use_local_dot_gives_the_graphviz_package_a_full_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from graphviz.backend import dot_command

    real = _fake_dot(tmp_path / "bin")
    monkeypatch.setattr(dot_command, "DOT_BINARY", Path("dot"))
    monkeypatch.setenv("PATH", os.pathsep.join(["", str(real.parent)]))
    assert ex.use_local_dot() == real
    assert dot_command.DOT_BINARY == real
    # a full path set before (the frozen program sets its own Graphviz) stays
    other = _fake_dot(tmp_path / "other")
    monkeypatch.setattr(dot_command, "DOT_BINARY", other)
    assert ex.use_local_dot() == other and dot_command.DOT_BINARY == other


def test_the_command_line_sets_the_full_path_of_dot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    monkeypatch.setattr("hds.cli.use_local_dot", lambda: calls.append(1))
    assert main(["drc", str(tmp_path / "none.yml")]) == 1
    assert calls == [1]


# ---- the WireViz of the installation (AUD-68) ---------------------------------------------------
def test_wireviz_next_to_hds_is_fine() -> None:
    assert ex.wireviz_problem() is None


def test_a_foreign_wireviz_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import wireviz

    monkeypatch.setattr(wireviz, "__file__", str(tmp_path / "site" / "wireviz" / "__init__.py"))
    text = ex.wireviz_problem()
    assert text is not None and "PyPI package wireviz" in text
    assert main(["--version"]) == 0  # argparse ends before the check
    main(["drc", str(tmp_path / "none.yml")])
    assert "warning: WireViz is loaded from" in capsys.readouterr().err
