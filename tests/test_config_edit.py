# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`config --set` and `--unset` (the planner of `hds.config`), the strict keys of the config
files, the parts library record (`_library`, `_imports`) and the signal map (`naming.json`) of
the wire import."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from hds import config
from hds.cli import main
from hds.config import ConfigError, load_config, plan_edits, signal_map
from hds.drc.parts import import_parts
from hds.wires_io import WireRow, rename_signals

FIX = Path(__file__).parent / "fixtures"


def _read(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


# ---- config --set / --unset ---------------------------------------------------------------------
def test_set_and_unset_write_checked_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = tmp_path / "cfg"
    argv = ["config", str(cfg), "--set", "derating.contact_current_factor", "0.5"]
    argv += ["--set", "emc.shield_end_a", "pigtail", "--set", "parts._library.date", "2026-12-31"]
    assert main(argv) == 0
    out = capsys.readouterr().out
    assert "set derating.contact_current_factor = 0.5 (was not set)" in out
    assert 'set emc.shield_end_a = "pigtail" (was not set)' in out
    assert "derating.json is a placeholder" in out  # a typed value does not review the file
    assert _read(cfg / "derating.json") == {"placeholder": True, "contact_current_factor": 0.5}
    assert _read(cfg / "parts.json")["_library"] == {"date": "2026-12-31"}
    assert {p.stem for p in cfg.glob("*.json")} == set(config.CONFIG_FILES) - set(
        config.OPTIONAL_FILES
    )
    assert main(["config", str(cfg), "--set", "derating.placeholder", "false"]) == 0
    assert load_config(cfg).file("derating").usable
    assert main(["config", str(cfg), "--unset", "emc.shield_end_a", "--unset", "emc.x_y"]) == 2
    assert _read(cfg / "emc.json")["shield_end_a"] == "pigtail"  # all or nothing
    assert main(["config", str(cfg), "--unset", "emc.shield_end_a"]) == 0
    assert "shield_end_a" not in _read(cfg / "emc.json")
    capsys.readouterr()
    assert main(["config", str(cfg), "--set", "derating.contact_current_factor", "0.5"]) == 0
    assert "derating.contact_current_factor is already 0.5" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("argv", "code", "message"),
    [
        (["--set", "derating.contact_current_factor", "1.5"], 1, "give a number above 0"),
        (["--set", "plan.label_format", "standard"], 1, "give one of sidecar"),
        (["--set", "naming.signal_map", '{"A": "B", "B": "C"}'], 1, "chain"),
        (["--set", "parts._library.date", "31.12.2026"], 1, "a day in the form"),
        (["--set", "derating.placeholder", "null"], 1, "not null"),
        (["--set", "derating.contact_curent_factor", "0.5"], 2, "unknown key; the keys are"),
        (["--set", "wiring.colour", "RD"], 2, "unknown config file; the files are"),
        (["--set", "derating", "0.5"], 2, "give FILE.KEY"),
        (["--set", "parts._imports", "[]"], 2, "import-parts"),
        (["--set", "derating._sources", "{}"], 2, "config --apply-profile"),
        (["--unset", "parts._library.owner"], 2, "unknown key"),
        (["--apply-profile", "ecss-q-st-30-11c", "--set", "derating.x", "1"], 2, "do not go"),
    ],
)
def test_a_refused_edit_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], argv: list[str], code: int, message: str
) -> None:
    cfg = tmp_path / "cfg"
    assert main(["config", str(cfg), *argv]) == code
    assert message in capsys.readouterr().err
    assert not cfg.exists()


def test_the_planner_is_all_or_nothing_and_checks_the_file_as_the_loader(tmp_path: Path) -> None:
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "emc.json").write_text('{"placeholder": false, "shield_bondng": 1}\n')
    with pytest.raises(ConfigError, match="shield_bondng: unknown key.*Correct the file first"):
        plan_edits(bad, [("emc.shield_end_a", "pigtail")])
    with pytest.raises(ConfigError, match="max_mating_cycles: give a whole number"):
        plan_edits(
            tmp_path,
            [("derating.rf_power_factor", "0.5"), ("derating.max_mating_cycles", "2.5")],
        )
    assert not (tmp_path / "derating.json").exists()
    changes = [("naming.signal_map", '{"TEAM_TX": "UART1_TX"}'), ("naming.placeholder", "false")]
    plan = plan_edits(tmp_path, changes)
    assert [e.changed for e in plan.edits] == [True, True] and not plan.notes()
    assert plan.write() == [tmp_path / "naming.json"]
    assert signal_map(load_config(tmp_path)) == {"TEAM_TX": "UART1_TX"}


def test_a_text_key_takes_the_text_as_typed(tmp_path: Path) -> None:
    plan = plan_edits(tmp_path, [("parts._library.version", "3"), ("emc.shield_end_b", '"true"')])
    assert [e.new for e in plan.edits] == ["3", "true"]
    plan.write()
    assert config.current_value(tmp_path, "parts._library.version") == "3"
    assert config.library_record(tmp_path) == ({"version": "3"}, [])


# ---- the loader is strict on keys ----------------------------------------------------------------
@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("derating", {"contact_curent_factor": 0.5}, "contact_curent_factor: unknown key"),
        ("naming", {"signal_map": {"A ": "B"}}, "signal_map: give a mapping"),
        ("naming", {"signal_map": ["A", "B"]}, "signal_map: give a mapping"),
        ("parts", {"_library": {"owner": "EXAMPLE"}}, "_library.owner: unknown key"),
        ("parts", {"_library": {"name": ""}}, "_library.name: give a text"),
        ("parts", {"_imports": [{"file": "p.csv"}]}, "exactly file and sha256"),
        ("parts", {"_imports": [{"file": "p.csv", "sha256": "AB" * 32}]}, "lower case"),
    ],
)
def test_the_loader_refuses_unknown_keys_and_bad_strict_values(
    tmp_path: Path, name: str, data: dict[str, object], message: str
) -> None:
    (tmp_path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_config(tmp_path)


# ---- the parts library record --------------------------------------------------------------------
def test_import_parts_records_the_file_once_and_never_writes_the_library(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "parts.csv"
    src.write_text("Part ID,Manufacturer\nEX-1,EXAMPLE\n", encoding="utf-8")
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    cfg = tmp_path / "cfg"
    assert main(["config", str(cfg), "--set", "parts._library.name", "EXAMPLE library"]) == 0
    capsys.readouterr()
    assert main(["import-parts", str(src), "--config", str(cfg)]) == 0
    assert f"recorded parts.csv (sha256 {digest}) in _imports" in capsys.readouterr().out
    data = _read(cfg / "parts.json")
    assert data["_imports"] == [{"file": "parts.csv", "sha256": digest}]
    assert data["_library"] == {"name": "EXAMPLE library"}
    before = (cfg / "parts.json").read_bytes()
    result = import_parts(src, cfg)
    assert not result.recorded and (cfg / "parts.json").read_bytes() == before
    src.write_text("Part ID,Manufacturer\nEX-1,EXAMPLE\nEX-2,EXAMPLE\n", encoding="utf-8")
    assert import_parts(src, cfg).recorded
    assert len(_read(cfg / "parts.json")["_imports"]) == 2  # type: ignore[arg-type]
    load_config(cfg)  # the file stays valid


# ---- the signal map -----------------------------------------------------------------------------
def test_rename_signals_lists_each_rename() -> None:
    rows = [WireRow("J1:1", "J2:1", signal=" TEAM_TX ", line=2), WireRow("J1:2", "J2:2", line=3)]
    renamed, lines = rename_signals(rows, {"TEAM_TX": "UART1_TX"})
    assert [r.signal for r in renamed] == ["UART1_TX", None]
    assert lines == ["Row 2: signal TEAM_TX -> UART1_TX"]
    assert rename_signals(rows, {}) == (rows, [])


def _naming(folder: Path, placeholder: bool) -> Path:
    folder.mkdir(exist_ok=True)
    data = {"placeholder": placeholder, "signal_map": {"EXAMPLE_CANH": "CAN_H"}}
    (folder / "naming.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def test_the_wire_import_renames_with_the_signal_map(
    bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tsv = tmp_path / "w.tsv"
    tsv.write_text("From\tTo\tSignal\nJ1:3\tJ2:3\tEXAMPLE_CANH\n", encoding="utf-8")
    cfg = _naming(tmp_path / "cfg", placeholder=False)
    assert main(["wires", str(bench), "--import", str(tsv), "--config", str(cfg)]) == 0
    out = capsys.readouterr().out
    assert "renamed: Row 2: signal EXAMPLE_CANH -> CAN_H" in out
    text = bench.read_text(encoding="utf-8")
    assert "CAN_H" in text and "EXAMPLE_CANH" not in text


@pytest.mark.parametrize("given", ["none", "placeholder", "no file"])
def test_no_rename_without_a_reviewed_signal_map(
    bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], given: str
) -> None:
    tsv = tmp_path / "w.tsv"
    tsv.write_text("From\tTo\tSignal\nJ1:3\tJ2:3\tEXAMPLE_CANH\n", encoding="utf-8")
    argv = ["wires", str(bench), "--import", str(tsv)]
    if given == "placeholder":
        argv += ["--config", str(_naming(tmp_path / "cfg", placeholder=True))]
    elif given == "no file":
        (tmp_path / "empty").mkdir()
        argv += ["--config", str(tmp_path / "empty")]
    assert main(argv) == 0
    assert "renamed" not in capsys.readouterr().out
    assert "EXAMPLE_CANH" in bench.read_text(encoding="utf-8")


def test_the_signal_map_is_no_input_of_an_export(tmp_path: Path) -> None:
    from hds.provenance import input_files

    assert set(config.CONFIG_FILES) - set(config.OUTPUT_FILES) == {"naming"}
    _naming(tmp_path, placeholder=False)
    config.init_config(tmp_path)
    files = input_files(None, None, load_config(tmp_path), base=tmp_path)
    wanted = [n for n in config.OUTPUT_FILES if n not in config.OPTIONAL_FILES]
    assert sorted(f.file for f in files) == sorted(f"{n}.json" for n in wanted)


def test_config_goes_with_import_only(bench: Path, tmp_path: Path) -> None:
    out = tmp_path / "w.csv"
    assert main(["wires", str(bench), "--export", str(out), "--config", str(tmp_path)]) == 2


def test_the_source_of_a_value_and_library_json_are_set_as_the_other_keys(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`FILE._sources.KEY` sets the source of a value (not of `placeholder` or an unknown key);
    `library.KEY` and `library.kicad.KEY` edit `library.json` with the checks of its loader."""
    cfg = tmp_path / "cfg"
    argv = ["config", str(cfg), "--set", "derating.max_voltage_drop_v", "0.5"]
    argv += ["--set", "derating._sources.max_voltage_drop_v", "EXAMPLE: our value"]
    argv += ["--set", "library.folder", "../library", "--set", "library.kicad.pn_field", "PN"]
    assert main(argv) == 0
    derating = json.loads((cfg / "derating.json").read_text(encoding="utf-8"))
    assert derating["_sources"] == {"max_voltage_drop_v": "EXAMPLE: our value"}
    library = json.loads((cfg / "library.json").read_text(encoding="utf-8"))
    assert library == {"folder": "../library", "kicad": {"pn_field": "PN"}}
    assert config.library_folder(cfg) == cfg / "../library"
    assert config.source_target("derating.max_voltage_drop_v") == (
        "derating._sources.max_voltage_drop_v"
    )
    assert config.source_target("library.folder") is None
    assert config.source_target("parts._library.name") is None
    capsys.readouterr()
    for target, value in (
        ("derating._sources.placeholder", "x"),
        ("derating._sources.no_such_key", "x"),
        ("library.kicad.no_such_key", "x"),
        ("library.kicad.references", "[]"),
        ("library.exclude", '[" J1"]'),
    ):
        before = (cfg / "library.json").read_bytes()
        assert main(["config", str(cfg), "--set", target, value]) in (1, 2), target
        assert (cfg / "library.json").read_bytes() == before
