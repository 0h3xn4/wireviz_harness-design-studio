# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The kind of a harness (sidecar `harness.kind`: FM, EM, QM, Flatsat or TVAC) and the config
files of each kind (`config/kinds/<KIND>/`): a reviewed file there changes the keys that it
holds, and the other keys come from the base file of the same name (6.48.0; before, it replaced
the base file as a whole). The adapter chooses the files by the kind; the rule report, the plan
and the command line say which files were used. The new strict sidecar fields `interface`,
`description` and `shared`.

The config values here are EXAMPLE values for the tests; the tool ships no values for a kind."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from test_ods_plan import sheets_of
from test_ods_verify import rewrite, sub

from hds import blocks, config, meta, schema, vocabulary
from hds.adapter import config_for, load_harness
from hds.cli import main
from hds.config import ConfigError, check_config, kind_folders, load_config
from hds.diff import diff_views
from hds.drc import run_drc
from hds.meta import Meta, MetaError
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.plan import plan_bytes
from hds.provenance import input_files

FIX = Path(__file__).parent / "fixtures"


def write(path: Path, data: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def cfg(tmp_path: Path) -> Path:
    """A config folder: a base derating.json and emc.json, and an FM derating.json (EXAMPLE)."""
    d = tmp_path / "config"
    write(d / "derating.json", {"placeholder": False, "contact_current_factor": 0.5,
                                "wire_voltage_factor": 0.5})  # fmt: skip
    write(d / "emc.json", {"placeholder": True})
    write(d / "kinds" / "FM" / "derating.json", {"placeholder": False,
                                                 "contact_current_factor": 0.4})  # fmt: skip
    return d


@pytest.fixture
def bench(tmp_path: Path, cfg: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


def set_kind(bench: Path, kind: str | None) -> None:
    side = bench.with_name("bench.meta.yaml")
    data = yaml.safe_load(side.read_text(encoding="utf-8"))
    data["harness"] = {"kind": kind} if kind else {}
    side.write_text(yaml.safe_dump(data), encoding="utf-8")


# ---- the sidecar fields -------------------------------------------------------------------------


def test_the_new_sidecar_fields_are_strict() -> None:
    raw = {
        "harness": {"label": "W001 (EXAMPLE)", "kind": "TVAC"},
        "connectors": {"J1": {"interface": "UART1 (EXAMPLE)"}},
        "pins": {"J1": {"1": {"description": "Transmit (EXAMPLE)", "shared": True}}},
    }
    m = Meta.from_dict(raw)
    assert m.harness.kind == "TVAC" and m.connector("J1").interface == "UART1 (EXAMPLE)"
    assert m.pin("J1", "1").shared is True and m.pin("J1", "1").description == "Transmit (EXAMPLE)"
    assert m.to_dict() == raw
    for bad, message in (
        ({"harness": {"kind": "P/FM"}}, r"harness.kind: give a name .*folder name"),
        ({"harness": {"kind": " FM"}}, "harness.kind: give a name that is not empty"),
        ({"harness": {"kind": 3}}, "harness.kind: give a name as a text"),
        ({"pins": {"J1": {"1": {"shared": 1}}}}, "pins.J1.1.shared: give true or false"),
        ({"pins": {"J1": {"1": {"shared": "true"}}}}, "pins.J1.1.shared: give true or false"),
        # a list of names is allowed (decision D4), each of them a text
        ({"connectors": {"J1": {"interface": [["A"]]}}}, r"connectors.J1.interface\[0\]: give"),
    ):
        with pytest.raises(MetaError, match=message):
            Meta.from_dict(bad)


def test_the_schema_and_the_kinds_follow_the_code() -> None:
    assert meta.KINDS == config.KINDS == tuple(meta.KIND_NAMES)
    assert set(blocks.MODELS) <= set(meta.KINDS)  # each model of a block is a harness kind
    props = schema.meta_schema()["properties"]
    kind = props["harness"]["properties"]["kind"]["anyOf"][0]
    assert kind["type"] == "string" and kind["pattern"] == vocabulary.KIND_PATTERN
    pin = props["pins"]["additionalProperties"]["additionalProperties"]["properties"]
    assert pin["shared"]["anyOf"][0] == {"type": "boolean"}
    assert "description" in pin
    conn = props["connectors"]["additionalProperties"]["properties"]
    assert "interface" in conn


def test_the_diff_lists_the_new_fields(bench: Path) -> None:
    old = load_harness(bench)
    set_kind(bench, "EM")
    changes = diff_views(old, load_harness(bench), "old", "new").changes
    assert [(c.kind, c.change) for c in changes] == [("sidecar harness", "added")]
    assert [(f.name, f.new) for f in changes[0].fields] == [("kind", "EM")]


# ---- the config files of a kind -----------------------------------------------------------------


def test_a_kind_file_changes_the_keys_it_holds_over_the_base_file(cfg: Path) -> None:
    base = load_config(cfg)
    assert base.kind is None and base.file("derating").values()["contact_current_factor"] == 0.5
    assert base.file("derating").source == "derating.json" and base.file("derating").kind is None
    fm = load_config(cfg, "FM")
    d = fm.file("derating")
    assert fm.kind == "FM" and d.kind == "FM" and d.path == cfg / "kinds" / "FM" / "derating.json"
    # 6.48.0: key by key, the kind value over the base value (it replaced the file as a whole)
    assert d.values() == {"contact_current_factor": 0.4, "wire_voltage_factor": 0.5}
    assert d.source == "kinds/FM/derating.json"
    assert d.label == "config/kinds/FM/derating.json over config/derating.json"
    assert d.from_kind("contact_current_factor") and not d.from_kind("wire_voltage_factor")
    assert fm.file("emc").kind is None and fm.file("emc").placeholder  # no FM file: the base


def test_a_kind_without_a_folder_uses_the_base_files(cfg: Path, tmp_path: Path) -> None:
    em = load_config(cfg, "EM")  # no folder kinds/EM
    assert em.kind == "EM" and em.file("derating").kind is None
    assert em.file("derating").values()["contact_current_factor"] == 0.5
    shutil.rmtree(cfg / "kinds")
    assert load_config(cfg, "FM").file("derating").kind is None  # no folder kinds at all
    assert load_config(None, "FM").kind == "FM" and not load_config(None, "FM").files
    assert load_config(cfg, "QM").kind == "QM"  # QM and Flatsat are kinds (R24)
    assert load_config(cfg, "Flatsat").file("derating").kind is None
    with pytest.raises(ConfigError, match="PFM: unknown harness kind"):
        load_config(cfg, "PFM")


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda d: (d / "kinds" / "PFM").mkdir(parents=True), "kinds/PFM: not a kind folder"),
        # lower case: not a kind (the fixture has no TVAC folder, so this also holds on Windows,
        # where "fm" would be the folder "FM" of the fixture)
        (lambda d: write(d / "kinds" / "tvac" / "emc.json", {}), "kinds/tvac: not a kind folder"),
        (lambda d: write(d / "kinds" / "FM" / "library.json", {}), "kinds/FM/library.json: not a"),
        (lambda d: write(d / "kinds" / "FM" / "emc.yaml", {}), "kinds/FM/emc.yaml: not a"),
        (lambda d: write(d / "kinds" / "EM", {}), "kinds/EM: not a kind folder"),
        (lambda d: write(d / "kinds" / "TVAC" / "emc.json", {"x": 1}), "kinds/TVAC/emc.json: x:"),
        (
            lambda d: write(d / "kinds" / "TVAC" / "plan.json", {"label_format": "x"}),
            "kinds/TVAC/plan.json: label_format: give one of",
        ),
    ],
)
def test_the_kind_folders_are_strict(cfg: Path, make: object, message: str) -> None:
    make(cfg)  # type: ignore[operator]
    with pytest.raises(ConfigError, match=message):
        if "TVAC" in message:
            load_config(cfg, "TVAC")
        else:
            load_config(cfg)
    with pytest.raises(ConfigError, match=message):
        check_config(cfg)  # `config DIR` checks every kind folder


def test_hidden_files_in_a_kind_folder_are_left_out(cfg: Path) -> None:
    (cfg / "kinds" / "FM" / ".gitkeep").write_text("", encoding="utf-8")
    assert kind_folders(cfg) == {"FM": cfg / "kinds" / "FM"}
    assert check_config(cfg) == [cfg / "kinds" / "FM" / "derating.json"]


def test_the_adapter_chooses_the_files_of_the_sidecar_kind(bench: Path, cfg: Path) -> None:
    assert load_harness(bench, None, cfg).config.kind is None
    set_kind(bench, "FM")
    view = load_harness(bench, None, cfg)
    assert view.config.kind == "FM" and view.config.file("derating").kind == "FM"
    assert config_for(cfg, view.meta) == view.config
    labels = [i.file for i in input_files(bench, None, view.config)]
    # both files make the values (6.48.0): a change of the base file is a change too
    assert "config/kinds/FM/derating.json" in labels and "config/derating.json" in labels


def test_the_rule_report_says_which_config_files_were_used(bench: Path, cfg: Path) -> None:
    set_kind(bench, "FM")
    report = run_drc(load_harness(bench, None, cfg))
    assert report.to_dict()["config"] == {
        "kind": "FM",
        "files": {
            "derating.json": "kinds/FM/derating.json",
            "emc.json": "emc.json",
            "segregation.json": None,
            "parts.json": None,
            "plan.json": None,
            "naming.json": None,
            "colours.json": None,
        },
        "over": {"derating.json": "derating.json"},
    }
    text = report.to_text()
    assert "Config files (harness kind FM: a file of kinds/FM/ changes the keys that it" in text
    assert "  derating.json: kinds/FM/derating.json (kind FM) over derating.json (base)\n" in text
    assert "  emc.json: emc.json (base)\n" in text and "  plan.json: none\n" in text
    # a value left out of the FM file comes from the base file, it is no longer "not set"
    assert "wire_voltage_factor is not set" not in text
    assert "config" not in run_drc(load_harness(bench)).to_dict()  # no config folder


def test_the_plan_shows_the_kind_and_the_config_set(bench: Path, cfg: Path, tmp_path: Path) -> None:
    view = load_harness(bench, None, cfg)
    sheets = sheets_of(plan_bytes(view))
    assert sheets["Labels"][4] == ["bench", "harness kind", "", "", TO_FILL]
    assert sheets["Provenance"][-1] == ["Config set", "the base files (no harness kind)"]
    set_kind(bench, "FM")
    view = load_harness(bench, None, cfg)
    sheets = sheets_of(plan_bytes(view))
    assert sheets["Labels"][4] == ["bench", "harness kind", "", "", "FM (flight model harness)"]
    prov = sheets["Provenance"]
    assert ["Config file", "config/kinds/FM/derating.json"] == prov[7][:2]
    assert ["Config file", "config/derating.json"] == prov[8][:2]  # the base file under it
    assert prov[-1] == [
        "Config set",
        "harness kind FM: kinds/FM/derating.json over the base files (the keys they hold)",
    ]
    out = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(out, view) == []
    rewrite(out, "content.xml", sub(r">harness kind FM: kinds/FM/derating.json", ">base"))
    assert any(p.startswith("Provenance B") for p in verify_plan(out, view))
    out = write_plan(view, tmp_path / "bench.ods")
    rewrite(out, "content.xml", sub(r">FM \(flight model harness\)<", ">TVAC<", count=0))
    assert any(p.startswith("Labels E5:") for p in verify_plan(out, view))
    set_kind(bench, "EM")  # the plan of FM is not the plan of an EM harness
    problems = verify_plan(write_plan(view, tmp_path / "fm.ods"), load_harness(bench, None, cfg))
    assert any(p.startswith("Labels E5: expected 'EM (EM, test") for p in problems), problems


def test_the_command_line_names_the_config_files(
    bench: Path, cfg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    set_kind(bench, "FM")
    main(["drc", str(bench), "--config", str(cfg)])
    assert "  derating.json: kinds/FM/derating.json (kind FM) over" in capsys.readouterr().out
    assert main(["plan", str(bench), "--config", str(cfg)]) == 0
    out = capsys.readouterr().out
    assert "Config files (harness kind FM:" in out
    assert "  derating.json: kinds/FM/derating.json (kind FM) over derating.json (base)" in out
    assert main(["config", str(cfg)]) == 0
    out = capsys.readouterr().out
    assert "checked kinds/FM/derating.json: its keys replace those of derating.json" in out
    write(cfg / "kinds" / "TVAC" / "emc.json", {"shield_endA": "x"})
    assert main(["config", str(cfg)]) == 1
    assert "kinds/TVAC/emc.json: shield_endA: unknown key" in capsys.readouterr().err


def test_export_check_hashes_the_files_of_the_kind(
    bench: Path, cfg: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    set_kind(bench, "FM")
    out = tmp_path / "out"
    if shutil.which("dot") is None:
        pytest.skip("Graphviz dot is missing")
    assert main(["export", str(bench), "--config", str(cfg), "-o", str(out)]) == 0
    prov = json.loads((out / "bench.provenance.json").read_text(encoding="utf-8"))
    assert "config/kinds/FM/derating.json" in [i["file"] for i in prov["inputs"]]
    assert main(["export", str(bench), "--config", str(cfg), "-o", str(out), "--check"]) == 0
    write(cfg / "kinds" / "FM" / "derating.json", {"placeholder": False})
    capsys.readouterr()
    assert main(["export", str(bench), "--config", str(cfg), "-o", str(out), "--check"]) == 1
    assert "config/kinds/FM/derating.json: changed since the export" in capsys.readouterr().out
