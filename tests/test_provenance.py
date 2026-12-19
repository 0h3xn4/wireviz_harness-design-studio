# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Provenance of the outputs (`hds.provenance`): the versions and the input hashes in the harness
plan and the rule report, `<stem>.provenance.json` at export, and `export --check` for stale,
modified and missing outputs."""

from __future__ import annotations

import getpass
import hashlib
import json
import platform
import shutil
from pathlib import Path

import pytest
from test_ods_plan import sheets_of

import hds
from hds import provenance as prov
from hds.adapter import load_harness, view_of
from hds.cli import main
from hds.config import init_config, load_config
from hds.drc import run_drc
from hds.ods import verify_plan, write_plan
from hds.ods.plan import plan_bytes
from wireviz import __version__ as WIREVIZ_VERSION

FIX = Path(__file__).parent / "fixtures"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def harness(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The bench lead with its sidecar and a config folder, in a harness folder."""
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    folder = tmp_path / "lead"
    folder.mkdir()
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, folder / name)
    init_config(folder / "config")
    return folder / "bench.yml"


# ---- the stamp ----------------------------------------------------------------------------------
def test_the_stamp_names_versions_and_hashes_each_input(harness: Path) -> None:
    view = load_harness(harness, None, harness.parent / "config")
    st = prov.stamp(view)
    assert st["tool"] == "harness-design-studio"
    assert st["tool_version"] == hds.__version__
    assert st["wireviz_version"] == WIREVIZ_VERSION
    files = {i["file"]: i for i in st["inputs"]}
    assert list(files)[:2] == ["bench.yml", "bench.meta.yaml"]
    assert files["bench.yml"]["sha256"] == sha(harness)
    assert files["bench.yml"]["role"] == "harness"
    assert files["bench.meta.yaml"]["role"] == "sidecar"
    for name in ("derating", "emc", "segregation", "parts", "plan"):
        f = files[f"config/{name}.json"]
        assert f["role"] == "config" and f["placeholder"] is True
        assert f["sha256"] == sha(harness.parent / "config" / f"{name}.json")


def test_a_harness_without_sidecar_or_config_has_one_input(tmp_path: Path) -> None:
    shutil.copy(FIX / "drc" / "power.yml", tmp_path / "power.yml")
    view = load_harness(tmp_path / "power.yml")
    assert view.meta_path is None
    assert [i["file"] for i in prov.stamp(view)["inputs"]] == ["power.yml"]


def test_a_harness_in_memory_has_no_input_files() -> None:
    view = view_of({"connectors": {"A": {"pincount": 1}}})
    assert prov.stamp(view)["inputs"] == []
    assert "no input files" in "\n".join(prov.stamp_lines(prov.stamp(view)))


def test_a_config_folder_outside_the_harness_folder_is_named_by_file_name(
    harness: Path, tmp_path: Path
) -> None:
    init_config(tmp_path / "team" / "settings")
    view = load_harness(harness, None, tmp_path / "team" / "settings")
    names = [i["file"] for i in prov.stamp(view)["inputs"]]
    assert "derating.json" in names
    assert not any("team" in n or "settings" in n for n in names)


def test_file_label() -> None:
    base = Path("/a/b")
    assert prov.file_label(Path("/a/b/c/d.json"), base) == "c/d.json"
    assert prov.file_label(Path("/x/y/d.json"), base) == "d.json"
    assert prov.file_label(Path("/x/y/d.json"), None) == "d.json"


# ---- the rule report and the plan ---------------------------------------------------------------
def test_the_rule_report_carries_the_stamp(harness: Path) -> None:
    view = load_harness(harness)
    report = run_drc(view)
    d = report.to_dict()
    assert d["provenance"] == prov.stamp(view)
    text = report.to_text()
    assert (
        f"Made by Harness Design Studio {hds.__version__} with WireViz {WIREVIZ_VERSION}." in text
    )
    assert f"  bench.yml: {sha(harness)}" in text
    assert f"  bench.meta.yaml: {sha(harness.with_name('bench.meta.yaml'))}" in text


def test_the_plan_has_a_provenance_sheet(harness: Path) -> None:
    view = load_harness(harness, None, harness.parent / "config")
    rows = sheets_of(plan_bytes(view))["Provenance"]
    assert rows[0] == ["bench · Provenance"]
    assert rows[2] == ["Item", "Value", "SHA-256"]
    assert rows[3] == ["Made by", f"Harness Design Studio {hds.__version__}"]
    assert rows[4] == ["WireViz", f"WireViz {WIREVIZ_VERSION}"]
    assert rows[5] == ["Harness file", "bench.yml", sha(harness)]
    assert rows[6] == ["Sidecar", "bench.meta.yaml", sha(harness.with_name("bench.meta.yaml"))]
    assert rows[7][:2] == ["Config file", "config/derating.json (placeholder)"]
    assert rows[13] == ["Config set", "the base files (no harness kind)"]
    assert len(rows) == 3 + 2 + 2 + 6 + 1


def test_the_verifier_checks_the_provenance_sheet(harness: Path, tmp_path: Path) -> None:
    view = load_harness(harness)
    plan = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(plan, view) == []
    harness.write_text(harness.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
    problems = verify_plan(plan, view)
    assert any(p.startswith("Provenance C6:") for p in problems), problems


# ---- the provenance file ------------------------------------------------------------------------
def _outputs(folder: Path) -> list[Path]:
    paths = [folder / "bench.ods", folder / "bench.drc.json"]
    view = load_harness(folder / "bench.yml")
    write_plan(view, paths[0])
    paths[1].write_text(json.dumps(run_drc(view).to_dict()), encoding="utf-8")
    return paths


def test_the_provenance_file(harness: Path) -> None:
    folder = harness.parent
    view = load_harness(harness, None, folder / "config")
    path = prov.write_provenance(view, folder, _outputs(folder))
    assert path == folder / "bench.provenance.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert list(doc) == [
        "format",
        "format_version",
        "tool",
        "tool_version",
        "wireviz_version",
        "graphviz_version",
        "python_version",
        "platform",
        "install",
        "harness",
        "inputs",
        "counts",
        "change_register",
        "outputs",
    ]
    assert doc["format"] == "harness-design-studio-provenance" and doc["format_version"] == 2
    assert doc["inputs"] == prov.stamp(view)["inputs"]
    assert doc["counts"] == {"connectors": 3, "cables": 4, "wires": 5}
    assert doc["outputs"] == [
        {"file": "bench.drc.json", "sha256": sha(folder / "bench.drc.json")},
        {"file": "bench.ods", "sha256": sha(folder / "bench.ods")},
    ]
    again = prov.write_provenance(view, folder, _outputs(folder))
    assert again.read_bytes() == path.read_bytes()  # no date: the same inputs, the same bytes
    assert not list(folder.glob("*.tmp"))


def test_no_absolute_path_user_or_host_name(harness: Path, tmp_path: Path) -> None:
    init_config(tmp_path / "elsewhere")
    folder = harness.parent
    view = load_harness(harness, None, tmp_path / "elsewhere")
    text = prov.write_provenance(view, folder, _outputs(folder)).read_text(encoding="utf-8")
    assert str(tmp_path) not in text and tmp_path.as_posix() not in text
    assert "elsewhere" not in text and "lead" not in text
    for name in (getpass.getuser(), platform.node()):
        if len(name) >= 3 and not all(c in "0123456789abcdef" for c in name.lower()):
            assert name not in text


def test_a_date_only_from_source_date_epoch(harness: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    view = load_harness(harness)
    assert "source_date" not in prov.provenance(view, harness.parent, [])
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    assert prov.provenance(view, harness.parent, [])["source_date"] == "2023-11-14T22:13:20Z"
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "yesterday")
    with pytest.raises(ValueError, match="SOURCE_DATE_EPOCH"):
        prov.provenance(view, harness.parent, [])


# ---- the check ----------------------------------------------------------------------------------
@pytest.fixture
def exported(harness: Path) -> Path:
    """The provenance file of the bench lead with two outputs."""
    folder = harness.parent
    view = load_harness(harness, None, folder / "config")
    return prov.write_provenance(view, folder, _outputs(folder))


def _now(harness: Path) -> tuple[prov.InputFile, ...]:
    folder = harness.parent
    return prov.input_files(harness, folder / "bench.meta.yaml", load_config(folder / "config"))


def test_check_all_current(harness: Path, exported: Path) -> None:
    r = prov.check_outputs(exported, _now(harness))
    assert r.ok and r.current == ["bench.drc.json", "bench.ods"]
    assert r.lines() == ["2 output(s) are current."]


def test_check_a_changed_input_makes_every_output_stale(harness: Path, exported: Path) -> None:
    harness.write_text(harness.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
    r = prov.check_outputs(exported, _now(harness))
    assert not r.ok
    assert r.reasons == ["bench.yml: changed since the export"]
    assert r.stale == ["bench.drc.json", "bench.ods"] and r.current == []
    assert r.lines()[-1] == "0 of 2 output(s) are current. Export again."


def test_check_new_and_removed_inputs(harness: Path, exported: Path) -> None:
    (harness.parent / "config" / "emc.json").unlink()
    now = [*_now(harness), prov.InputFile("extra.json", "config", "0" * 64)]
    r = prov.check_outputs(exported, now)
    assert "config/emc.json: was an input of the export, is not an input now" in r.reasons
    assert "extra.json: is a new input since the export" in r.reasons


def test_check_modified_and_missing_outputs(harness: Path, exported: Path) -> None:
    (harness.parent / "bench.ods").write_bytes(b"changed")
    (harness.parent / "bench.drc.json").unlink()
    r = prov.check_outputs(exported, _now(harness))
    assert not r.ok and r.reasons == []
    assert r.modified == ["bench.ods"] and r.missing == ["bench.drc.json"]
    assert "modified: bench.ods (changed after the export)" in r.lines()
    assert "missing: bench.drc.json" in r.lines()


def test_check_another_tool_version_is_stale(
    harness: Path, exported: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hds, "__version__", "0.0.0")
    r = prov.check_outputs(exported, _now(harness))
    assert not r.ok and r.reasons[0].startswith("made by Harness Design Studio ")
    assert "this is Harness Design Studio 0.0.0" in r.reasons[0]


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '{"format": "other"}',
        '{"format": "harness-design-studio-provenance", "format_version": 99}',
        '{"format": "harness-design-studio-provenance", "format_version": 1, "inputs": [],'
        ' "outputs": [{"file": "../../secret", "sha256": "0"}]}',
        '{"format": "harness-design-studio-provenance", "format_version": 1, "inputs": [],'
        ' "outputs": [{"file": "/etc/passwd", "sha256": "0"}]}',
    ],
)
def test_check_refuses_a_file_that_is_not_a_provenance_file(tmp_path: Path, text: str) -> None:
    path = tmp_path / "x.provenance.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=r"x\.provenance\.json"):
        prov.check_outputs(path, [])


# ---- the command line ---------------------------------------------------------------------------
@needs_dot
def test_export_writes_the_provenance_and_check_finds_stale_outputs(
    harness: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    args = [str(harness), "--config", str(harness.parent / "config"), "-o", str(out)]
    assert main(["export", *args]) == 0
    doc = json.loads((out / "bench.provenance.json").read_text(encoding="utf-8"))
    made = {"svg", "png", "html", "bom.tsv", "ods", "drc.txt", "drc.json"}
    assert [o["file"] for o in doc["outputs"]] == sorted(f"bench.{x}" for x in made)
    for o in doc["outputs"]:
        assert o["sha256"] == sha(out / o["file"])
    assert f"wrote {out / 'bench.provenance.json'}" in capsys.readouterr().out

    before = {p.name: p.read_bytes() for p in out.iterdir()}
    assert main(["export", "--check", *args]) == 0
    assert capsys.readouterr().out.strip() == "7 output(s) are current."
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before  # --check writes nothing

    (harness.parent / "config" / "derating.json").write_text(
        '{"placeholder": false}\n', encoding="utf-8"
    )
    assert main(["export", "--check", *args]) == 1
    printed = capsys.readouterr().out
    assert "config/derating.json: changed since the export" in printed
    assert "stale: bench.ods" in printed and "0 of 7 output(s) are current" in printed

    assert main(["export", *args]) == 0
    assert main(["export", "--check", *args]) == 0


def test_export_check_without_provenance_file(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["export", "--check", str(harness)]) == 1
    assert "there is no provenance file" in capsys.readouterr().out
    assert main(["export", "--check", str(harness), "--meta", "none.meta.yaml"]) == 1
    assert main(["export", "--check", str(harness.with_name("none.yml"))]) == 1


def test_export_check_of_a_damaged_provenance_file(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    harness.with_name("bench.provenance.json").write_text("{", encoding="utf-8")
    assert main(["export", "--check", str(harness)]) == 1
    assert "not valid JSON" in capsys.readouterr().err
