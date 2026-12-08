# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The `hds` command line, called as `main([...])` (no subprocess). Exit codes: 0 done,
1 findings or an error, 2 wrong use."""

from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path

import pytest

import hds
from hds import config as hds_config
from hds.cli import main

FIX = Path(__file__).parent / "fixtures"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


@pytest.fixture
def broken(tmp_path: Path) -> Path:
    p = tmp_path / "broken.yml"
    p.write_text("connections:\n  - - J9: [1]\n    - W9: [1]\n", encoding="utf-8")
    return p


# ---- general ------------------------------------------------------------------------------------
def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    out = capsys.readouterr().out
    assert hds.__version__ in out and "WireViz" in out


@pytest.mark.parametrize("argv", [[], ["nonsense"], ["render"], ["drc", "--json"]])
def test_wrong_use_is_exit_2(argv: list[str]) -> None:
    assert main(argv) == 2


def test_help_is_exit_0(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--help"]) == 0
    assert "render" in capsys.readouterr().out


# ---- render -------------------------------------------------------------------------------------
@needs_dot
def test_render_default_formats(bench: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main(["render", str(bench), "-o", str(out)]) == 0
    names = sorted(p.name for p in out.iterdir())
    assert names == ["bench.bom.tsv", "bench.html", "bench.png", "bench.svg"]
    assert (out / "bench.svg").read_text(encoding="utf-8").lstrip().startswith("<?xml")


@needs_dot
def test_render_chosen_formats_next_to_the_file(bench: Path) -> None:
    assert main(["render", str(bench), "--format", "svg, gv"]) == 0
    assert (bench.parent / "bench.svg").is_file() and (bench.parent / "bench.gv").is_file()
    assert not (bench.parent / "bench.png").exists()


@pytest.mark.parametrize("fmt", ["pdf", "docx", ","])
def test_render_unknown_format_is_wrong_use(bench: Path, fmt: str) -> None:
    assert main(["render", str(bench), "--format", fmt]) == 2


def test_render_missing_or_refused_file(
    tmp_path: Path, broken: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["render", str(tmp_path / "none.yml")]) == 1
    assert main(["render", str(broken), "-o", str(tmp_path / "o")]) == 1
    assert "WireViz" in capsys.readouterr().err


# ---- drc ----------------------------------------------------------------------------------------
def test_drc(bench: Path, capsys: pytest.CaptureFixture[str]) -> None:
    drc = pytest.importorskip("hds.drc")
    from hds.adapter import load_harness

    report = drc.run_drc(load_harness(bench))
    code = main(["drc", str(bench)])
    assert code == (0 if report.ok else 1)
    assert capsys.readouterr().out.strip() == report.to_text().strip()
    assert main(["drc", str(bench), "--json"]) == code
    assert json.loads(capsys.readouterr().out) == report.to_dict()


def test_drc_with_config_and_meta(bench: Path, tmp_path: Path) -> None:
    pytest.importorskip("hds.drc")
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    code = main(["drc", str(bench), "--config", str(cfg), "--meta", str(FIX / "bench.meta.yaml")])
    assert code in (0, 1)


def test_drc_error_is_exit_1(bench: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("hds.drc")
    meta = bench.parent / "bench.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    two_outputs = text.replace(
        '"1": {direction: in, level: 28V', '"1": {direction: out, level: 28V'
    )
    assert two_outputs != text
    meta.write_text(two_outputs, encoding="utf-8")
    assert main(["drc", str(bench), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert "wire-direction" in json.dumps(report)


def test_drc_bad_inputs(bench: Path, tmp_path: Path, broken: Path) -> None:
    assert main(["drc", str(tmp_path / "none.yml")]) == 1
    assert main(["drc", str(bench), "--config", str(tmp_path / "no-cfg")]) == 1
    assert main(["drc", str(bench), "--meta", str(tmp_path / "no.meta.yaml")]) == 1
    assert main(["drc", str(broken)]) == 1


# ---- plan ---------------------------------------------------------------------------------------
def test_plan_is_written_verified_and_repeatable(bench: Path, tmp_path: Path) -> None:
    pytest.importorskip("hds.ods")
    a, b = tmp_path / "a.ods", tmp_path / "sub" / "b.ods"
    assert main(["plan", str(bench), "-o", str(a)]) == 0
    assert main(["plan", str(bench), "-o", str(b)]) == 0
    assert a.read_bytes() == b.read_bytes()


def test_plan_default_name(bench: Path) -> None:
    pytest.importorskip("hds.ods")
    assert main(["plan", str(bench)]) == 0
    assert bench.with_suffix(".ods").is_file()


def test_plan_verifier_problems_are_exit_1(
    bench: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ods = pytest.importorskip("hds.ods")
    monkeypatch.setattr(ods, "verify_plan", lambda path, view: ["sheet missing (test)"])
    assert main(["plan", str(bench), "-o", str(tmp_path / "p.ods")]) == 1


def test_plan_bad_input(tmp_path: Path, broken: Path) -> None:
    assert main(["plan", str(tmp_path / "none.yml")]) == 1
    assert main(["plan", str(broken)]) == 1


# ---- export -------------------------------------------------------------------------------------
@needs_dot
def test_export_writes_everything(
    bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("hds.drc")
    pytest.importorskip("hds.ods")
    out = tmp_path / "out"
    assert main(["export", str(bench), "-o", str(out)]) == 0  # rule findings do not fail it
    names = {p.name for p in out.iterdir()}
    assert names >= {
        "bench.svg",
        "bench.png",
        "bench.html",
        "bench.bom.tsv",
        "bench.ods",
        "bench.drc.txt",
        "bench.drc.json",
    }
    json.loads((out / "bench.drc.json").read_text(encoding="utf-8"))
    printed = capsys.readouterr().out
    assert all(f"wrote {out / n}" in printed for n in names)


@needs_dot
def test_export_reports_a_step_that_fails_and_makes_the_others(
    bench: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(sys.modules, "hds.ods", None)  # the plan cannot be made
    out = tmp_path / "out"
    assert main(["export", str(bench), "-o", str(out)]) == 1
    assert (out / "bench.svg").is_file() and not (out / "bench.ods").exists()
    assert "harness plan" in capsys.readouterr().err


def test_export_refused_file(broken: Path) -> None:
    assert main(["export", str(broken)]) == 1


# ---- config -------------------------------------------------------------------------------------
def test_config_init(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d = tmp_path / "config"
    assert main(["config", str(d)]) == 0
    assert {p.stem for p in d.glob("*.json")} == set(hds_config.CONFIG_FILES)
    assert all(f.placeholder for f in hds_config.load_config(d).files.values())
    capsys.readouterr()
    assert main(["config", str(d)]) == 0  # again: nothing is overwritten
    assert "nothing to write" in capsys.readouterr().out


def test_config_profile_then_reviewed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    name = hds_config.PROFILES[0]
    d = tmp_path / "config"
    assert main(["config", str(d), "--apply-profile", name]) == 0
    cfg = hds_config.load_config(d)
    filled = [f for f in cfg.files.values() if f.values()]
    assert filled and all(f.placeholder for f in filled)  # not reviewed yet
    assert main(["config", str(d), "--apply-profile", name, "--reviewed"]) == 0
    cfg = hds_config.load_config(d)
    assert all(f.usable for f in cfg.files.values() if f.values())


def test_config_profile_keeps_a_value_a_person_set(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    name = hds_config.PROFILES[0]
    setting = hds_config.PROFILE_SETTINGS[name][0]
    d = tmp_path / "config"
    d.mkdir()
    (d / f"{setting.file}.json").write_text(
        json.dumps({"placeholder": False, setting.key: "EXAMPLE"}), encoding="utf-8"
    )
    assert main(["config", str(d), "--apply-profile", name]) == 0
    assert f"kept {setting.file}.{setting.key}" in capsys.readouterr().out
    data = json.loads((d / f"{setting.file}.json").read_text(encoding="utf-8"))
    assert data[setting.key] == "EXAMPLE"


@pytest.mark.parametrize("extra", [["--reviewed"], ["--apply-profile", "no-such-profile"]])
def test_config_wrong_use(tmp_path: Path, extra: list[str]) -> None:
    assert main(["config", str(tmp_path / "c"), *extra]) == 2
    assert not (tmp_path / "c").exists()


# ---- import-parts -------------------------------------------------------------------------------
def test_import_parts_bad_inputs(tmp_path: Path) -> None:
    src = tmp_path / "parts.csv"
    src.write_text("id\nEXAMPLE-1\n", encoding="utf-8")
    assert main(["import-parts", str(src)]) == 2  # --config is required
    assert main(["import-parts", str(tmp_path / "none.csv"), "--config", str(tmp_path)]) == 1
    assert main(["import-parts", str(src), "--config", str(tmp_path / "no-cfg")]) == 1


def test_import_parts_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command prints the result of `import_parts` and fails on its problems."""
    calls: list[tuple[Path, Path]] = []

    class Result:
        def __init__(self, problems: list[str]) -> None:
            self.problems = problems

        def summary(self) -> str:
            return "2 parts merged (EXAMPLE)"

    problems: list[str] = []

    def fake(source: Path, config_dir: Path) -> Result:
        calls.append((source, config_dir))
        return Result(problems)

    mod = types.ModuleType("hds.parts_import")
    mod.import_parts = fake  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "hds.drc.parts", None)
    monkeypatch.setitem(sys.modules, "hds.parts_import", mod)
    src = tmp_path / "parts.csv"
    src.write_text("id\nEXAMPLE-1\n", encoding="utf-8")
    assert main(["import-parts", str(src), "--config", str(tmp_path)]) == 0
    assert calls == [(src, tmp_path)]
    assert "2 parts merged" in capsys.readouterr().out
    problems.append("row 3: no part id")
    assert main(["import-parts", str(src), "--config", str(tmp_path)]) == 1
    assert "row 3" in capsys.readouterr().err


def test_import_parts_real(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    parts = pytest.importorskip("hds.drc.parts")
    if not hasattr(parts, "import_parts"):
        pytest.skip("import_parts is not there yet")
    cfg = tmp_path / "config"
    cfg.mkdir()
    src = tmp_path / "parts.csv"
    src.write_text("IPN,Description,Status\nEXAMPLE-1,EXAMPLE contact,Approved\n", encoding="utf-8")
    assert main(["import-parts", str(src), "--config", str(cfg)]) == 0
    out = capsys.readouterr().out
    assert "1 added" in out and "parts.json" in out
    stored = json.loads((cfg / "parts.json").read_text(encoding="utf-8"))["parts"]
    assert "EXAMPLE-1" in stored
    # A file with no part ID column is a problem: exit 1 and nothing written.
    bad = tmp_path / "bad.csv"
    bad.write_text("Description\nno id\n", encoding="utf-8")
    assert main(["import-parts", str(bad), "--config", str(cfg)]) == 1


# ---- wires --------------------------------------------------------------------------------------
def test_wires_export_then_import(bench: Path, tmp_path: Path) -> None:
    csv_file = tmp_path / "w.csv"
    assert main(["wires", str(bench), "--export", str(csv_file)]) == 0
    before = bench.read_text(encoding="utf-8")
    assert main(["wires", str(bench), "--import", str(csv_file)]) == 0
    assert bench.read_text(encoding="utf-8") == before  # same values: file not rewritten


def test_wires_import_changes_and_saves(
    bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from hds.adapter import load_harness

    tsv = tmp_path / "w.tsv"
    tsv.write_text("From\tTo\tColour\tPart\nJ1:2\tJ2:2\tBU\tWIRE-EX-02\n", encoding="utf-8")
    assert main(["wires", str(bench), "--import", str(tsv)]) == 0
    assert "0 wires added, 1 changed" in capsys.readouterr().out
    view = load_harness(bench)
    w2 = next(w for w in view.wires() if w.cable == "W2")
    assert w2.colour == "BU" and w2.meta.part_id == "WIRE-EX-02"
    assert view.meta.wire("W1", "1").part_id == "WIRE-EX-01"  # sidecar kept


def test_wires_import_xlsx(bench: Path, tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    wb.active.append(["From", "To", "Cable", "Colour"])
    wb.active.append(["J1:4", "J2:5", None, "VT"])
    f = tmp_path / "w.xlsx"
    wb.save(f)
    assert main(["wires", str(bench), "--import", str(f)]) == 0
    assert "W4" in bench.read_text(encoding="utf-8")


def test_wires_bad_row_changes_nothing(
    bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = bench.read_text(encoding="utf-8"), (bench.parent / "bench.meta.yaml").read_bytes()
    csv_file = tmp_path / "w.csv"
    csv_file.write_text("From,To,Colour\nJ1:1,J2:1,BU\nJ1:1,J7:1,RD\n", encoding="utf-8")
    assert main(["wires", str(bench), "--import", str(csv_file)]) == 1
    err = capsys.readouterr().err
    assert "Row 3" in err and "J7" in err
    after = bench.read_text(encoding="utf-8"), (bench.parent / "bench.meta.yaml").read_bytes()
    assert after == before


def test_wires_wrong_use_and_bad_files(bench: Path, tmp_path: Path) -> None:
    assert main(["wires", str(bench)]) == 2
    assert main(["wires", str(bench), "--import", "a.csv", "--export", "b.csv"]) == 2
    assert main(["wires", str(bench), "--import", str(tmp_path / "none.csv")]) == 1
    assert main(["wires", str(bench), "--export", str(tmp_path / "w.ods")]) == 1
    bad = tmp_path / "bad.csv"
    bad.write_text("From,To,Wire ID\nJ1:1,J2:1,1\n", encoding="utf-8")
    assert main(["wires", str(bench), "--import", str(bad)]) == 1


# ---- gui ----------------------------------------------------------------------------------------
def test_gui_starts_empty_or_with_the_given_file(
    bench: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []
    app = types.ModuleType("hds.gui.app")
    app.main = lambda argv=None: seen.append(list(argv or [])) or 0  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "hds.gui.app", app)
    assert main(["gui"]) == 0
    assert main(["gui", str(bench)]) == 0
    assert seen == [[], [str(bench)]]


def test_gui_without_qt_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(sys.modules, "hds.gui.app", None)
    assert main(["gui"]) == 2
    assert "gui" in capsys.readouterr().err


@pytest.mark.parametrize(
    "command",
    [["render"], ["drc"], ["plan"], ["export"], ["wires", "--export", "w.csv"]],
)
def test_yaml_syntax_error_is_a_message(
    command: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A YAML syntax error in the harness gives exit 1 and one line, not a traceback."""
    bad = tmp_path / "bad.yml"
    bad.write_text("connectors:\n  J1: [\n", encoding="utf-8")
    args = [
        command[0],
        str(bad),
        *[str(tmp_path / a) if a.endswith(".csv") else a for a in command[1:]],
    ]
    assert main(args) == 1
    err = capsys.readouterr().err
    assert "not valid YAML" in err and "bad.yml" in err
    assert "Traceback" not in err


def test_sidecar_syntax_error_is_a_message(bench: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bench.with_name("bench.meta.yaml").write_text("connectors: {J1: [\n", encoding="utf-8")
    assert main(["drc", str(bench)]) == 1
    err = capsys.readouterr().err
    assert "bench.meta.yaml" in err and "not valid YAML" in err


def test_gui_app_without_qt_says_how_to_install(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`harness-design-studio-gui` without PySide6: exit 2 and the pip command, no traceback."""
    from hds.gui import app

    monkeypatch.setitem(sys.modules, "PySide6.QtWidgets", None)
    assert app.main([]) == 2
    err = capsys.readouterr().err
    assert 'pip install "harness-design-studio[gui]"' in err
    assert "-e" not in err.split("Install it with:")[1].split("(")[0]


def test_gui_missing_file(tmp_path: Path) -> None:
    assert main(["gui", str(tmp_path / "none.yml")]) == 1
