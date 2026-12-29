# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The flatsat example project (src/hds/examples/flatsat): a complete, finished project. Its
block diagram plans every link of a flatsat and its EGSE bench, every link is built as a harness
with a sidecar, and the whole project checks clean: no error, no warning and no release blocker
in any harness, every interface done, every requirement traced, the mass complete. It shows the
project's own types (config/types.json), a kind folder, the connector library with its devices,
an inline pair and the check records of the box connectors. All data is EXAMPLE (fictitious).
These tests keep it so, as docs/EXAMPLES.md states."""

from __future__ import annotations

import copy
import csv
import json
import shutil
from pathlib import Path

import pytest
import yaml

from hds import cli
from hds.adapter import load_harness
from hds.block_harness import new_harness
from hds.block_outputs import DONE, drawing
from hds.block_verify import link_status, verify
from hds.blocks import FILE_NAME, load_blocks
from hds.budget import harness_budget
from hds.config import load_config
from hds.connection_list import load_views
from hds.drc import run_drc
from hds.example_copy import EXAMPLES, copy_example, copy_plan, list_examples
from hds.library import devices as devices_of
from hds.library import load_library
from hds.ods import TO_FILL
from hds.ods.layout53 import front_sheets
from hds.ods.plan import plan_workbook
from hds.project_report import read_report, write_report
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
FOLDER = EXAMPLES / "flatsat"
CONFIG = FOLDER / "config"
PAGE = ROOT / "docs" / "EXAMPLES.md"
HARNESSES = sorted(FOLDER.glob("*.yml"))
WIREVIZ_KEYS = {"metadata", "options", "tweak", "connectors", "cables", "connections"}

FLATSAT = ["W101", "W102", "W103", "W104", "W105", "W106", "W107"]
BENCH = ["W201", "W202", "W203", "W204", "W205", "W206", "W207"]
# The interfaces that each harness implements (docs/EXAMPLES.md, "The flatsat project").
IMPLEMENTS = {
    "W101": ["IF-1", "IF-2"],
    "W102": ["IF-3", "IF-4"],
    "W103": ["IF-5"],
    "W104": ["IF-6", "IF-7"],
    "W105": ["IF-8"],
    "W106": ["IF-9"],
    "W107": ["IF-10"],
    "W201": ["IF-12"],
    "W202": ["IF-13"],
    "W203": ["IF-14"],
    "W204": ["IF-15"],
    "W205": ["IF-15"],
    "W206": ["IF-16"],
    "W207": ["IF-11"],
}
# What stays "not checked" in a clean harness, and why (docs/EXAMPLES.md): the rules that need
# data no harness holds (the mating box connector, all harnesses between two units, routing, RF
# and thermal analyses), two notes on the method of the current rules, and the rules that need a
# power pin or a voltage where a SpaceWire or RF connector has none.
ALWAYS = {
    "mate-mismatch",  # the mating connector is on the box, outside the harness
    "connector-manufacturer",
    "emc-class-split",
    "bundle-separation",
    "multipactor",
    "thermal-analysis",
    "voltage-drop",  # each wire is judged alone
    "bundle-current",  # the factor L of partially loaded bundles is not applied
}
# no wired pin of role power: no net is checked for a short of power to return (R104 TPL-02)
NO_POWER = {"power-return-short"}
NOT_CHECKED = {
    **{p.stem: ALWAYS for p in HARNESSES},
    **{n: ALWAYS | NO_POWER for n in ("W104", "W105", "W106", "W204", "W205", "W206")},
    "W107": ALWAYS | NO_POWER | {"power-return-adjacent"},  # no power, return or ground pin
    "W207": ALWAYS | NO_POWER | {"connector-voltage", "wire-voltage", "power-return-adjacent"},
}
OWN_TYPES = {
    # the units by kind with a picture each (R36); egse: the shipped type with a picture
    "block_types": {
        "obc",
        "pcdu",
        "adcs",
        "wheel",
        "radio",
        "camera",
        "simulator",
        "lab",
        "breakout",
        "egse",
    },
    "models": {"Flatsat"},  # its own name; QM is hidden
    # data and power: shipped types with own fields (R48: Data rate, Protocol; R60: Power, added up)
    "interface_types": {"can", "spacewire", "umbilical", "debug", "data", "power"},
    "harness_kinds": {"Bench"},
    "terminations": {"IDC", "ferrule"},
    # the shipped MIL-STD-681 is used (OBC J2, R94); the own EX-MAKER-9 is hidden
    "colour_codes": set(),
}
# The shipped or own entries that the project hides (Types window: Hide): they stay readable for
# older files but are not offered in the lists.
HIDDEN = {
    "block_types": {"facility"},
    "models": {"QM"},
    "interface_types": {"analog"},
    "harness_kinds": {"TVAC"},
    "terminations": {"weld"},
    "colour_codes": {"EX-MAKER-9"},
}
# The findings that a harness waives on purpose (sidecar waivers, with the text accepted): the
# bench debug lead uses lab-only parts.
WAIVED = {
    "W206": [("part-unapproved", "FS-IDC10-F"), ("part-unapproved", "FS-RIB28")],
    # the remote sense line joins +SA at the solder joint S1 on purpose (R104 TPL-02)
    "W201": [("wire-signal-mismatch", "S1")],
}

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def _id(p: Path) -> str:
    return p.stem


def _meta(path: Path) -> dict:
    return yaml.safe_load(path.with_suffix(".meta.yaml").read_text(encoding="utf-8"))


def test_the_flatsat_is_an_example_project_and_ships_as_package_data() -> None:
    projects = {e.name: e for e in list_examples() if e.project}
    flatsat = projects["flatsat"]
    assert (flatsat.label, flatsat.path) == ("flatsat/", FOLDER / FILE_NAME)
    assert "complete flatsat" in flatsat.about
    assert [p.stem for p in HARNESSES] == FLATSAT + BENCH
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    globs = (
        "*.yml",
        "*.yaml",
        "config/*.json",
        "config/*.csv",
        "config/kinds/*/*.json",
        "config/icons/*.svg",
        "library/*.yml",
        "library/*.yaml",
        "logo/*.png",
        "inputs/*.csv",
        "inputs/*.net",
        "inputs/*.ods",
        "inputs/tool-format/*.yaml",
        "inputs/tool-format/templates/*.yaml",
    )
    for pattern in globs:
        assert f'"examples/flatsat/{pattern}"' in text, pattern
    shipped = [p.relative_to(FOLDER).as_posix() for p in FOLDER.rglob("*") if p.is_file()]
    for p in shipped:
        assert any(Path(p).match(g) and p.count("/") == g.count("/") for g in globs), p


@pytest.mark.parametrize("path", HARNESSES, ids=_id)
def test_a_flatsat_harness_is_pure_wireviz_and_marked_example(path: Path) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(data) <= WIREVIZ_KEYS
    harness = wireviz.parse(copy.deepcopy(data), return_types="harness")  # upstream, no hds
    assert harness.connectors and harness.cables
    assert data["metadata"]["title"].endswith("(EXAMPLE)")
    assert "EXAMPLE" in path.with_suffix(".meta.yaml").read_text(encoding="utf-8")
    doc = HarnessDoc.load(path)
    doc.check()
    kind = doc.meta.harness.kind
    assert kind == ("Flatsat" if path.stem in FLATSAT else "Bench")
    assert list(doc.meta.harness.implements) == IMPLEMENTS[path.stem]
    assert doc.meta.harness.reqs and doc.meta.harness.label


def test_every_file_of_the_library_and_the_config_is_marked_example() -> None:
    for p in (FOLDER / "library").glob("*.y*ml"):
        assert "EXAMPLE" in p.read_text(encoding="utf-8").splitlines()[0], p.name
    parts = json.loads((CONFIG / "parts.json").read_text(encoding="utf-8"))["parts"]
    assert all(r["description"].endswith("(EXAMPLE)") for r in parts.values())
    # a generic part of the materials list (R98) has no maker yet
    assert all(r.get("manufacturer") == "EXAMPLE" or r.get("generic") for r in parts.values())
    rows = list(csv.reader((CONFIG / "requirements.csv").read_text(encoding="utf-8").splitlines()))
    assert rows[0] == ["id", "title"] and all(r[1].endswith("(EXAMPLE)") for r in rows[1:])
    # a value that the config adds to the profile of the other examples says it is fictitious
    derating = json.loads((CONFIG / "derating.json").read_text(encoding="utf-8"))
    shared = json.loads((EXAMPLES / "config" / "derating.json").read_text(encoding="utf-8"))
    for key in set(derating) - set(shared):
        assert derating["_sources"][key].startswith("EXAMPLE: a fictitious value"), key
    for key in set(shared) - {"_sources"}:
        assert derating[key] == shared[key], key


def test_the_project_shows_its_own_types_and_uses_each_one() -> None:
    types = json.loads((CONFIG / "types.json").read_text(encoding="utf-8"))
    fields = types.pop("harness_fields")  # a list, not a section of names (R74)
    assert types.pop("joint_prefix") == "SJ"  # a text, not a section (R104 TPL-21)
    assert types.pop("splice_prefix") == "SP"  # a text, not a section (R111)
    assert [f["name"] for f in fields] == ["Serial number", "Cable maker", "Mass measured"]
    for p in HARNESSES:  # each harness gives a value to each field of its kind
        kind = _meta(p)["harness"]["kind"]
        wanted = {f["name"] for f in fields if kind in f.get("kinds", [kind])}
        assert set(_meta(p)["harness"]["fields"]) == wanted, p.stem
    hidden = {k: {n for n, e in v.items() if e.get("hidden")} for k, v in types.items()}
    assert {k: v for k, v in hidden.items() if v} == HIDDEN
    assert {k: set(v) - hidden[k] for k, v in types.items()} == OWN_TYPES
    diagram = load_blocks(FOLDER / FILE_NAME)
    assert OWN_TYPES["block_types"] <= {b.type for b in diagram.blocks}
    assert OWN_TYPES["interface_types"] <= {i.type for i in diagram.interfaces}
    kinds = {_meta(p)["harness"]["kind"] for p in HARNESSES}
    assert OWN_TYPES["harness_kinds"] <= kinds
    terminations = {
        pin.get("termination")
        for p in HARNESSES
        for pins in _meta(p)["pins"].values()
        for pin in pins.values()
    }
    assert OWN_TYPES["terminations"] <= terminations
    pigtails = {c.get("pigtail") for p in HARNESSES for c in _meta(p)["connectors"].values()}
    assert pigtails - {None} == {"MIL-STD-681"}  # the shipped code (R94)
    # the kind folder: a bench cable takes the label written in its sidecar (EGSE ...), its MPN
    # and the signals left open on purpose (R100); the flatsat cables the MPN form
    bench = load_config(CONFIG, "Bench")
    assert bench.file("plan").kind == "Bench"
    assert bench.file("plan").values()["label_format"] == "{label} ({mpn}) {no}"
    assert bench.file("plan").values()["label_not_connected"] == ["SHIELD"]
    flatsat_plan = load_config(CONFIG, "Flatsat").file("plan").values()
    assert flatsat_plan["label_format"] == "mpn_harness_device_connector"
    for p in HARNESSES:
        labels = [c.get("label") for c in _meta(p)["connectors"].values()]
        if p.stem in BENCH:
            assert all(label.startswith(f"EGSE {p.stem}/") for label in labels), p.stem
        else:
            assert labels == [None] * len(labels), p.stem
    assert load_config(CONFIG, "Flatsat").file("plan").kind is None


def test_the_block_diagram_is_clean_places_every_box_and_names_its_devices() -> None:
    diagram = load_blocks(FOLDER / FILE_NAME)
    assert diagram.title.endswith("(EXAMPLE)")
    assert diagram.has_layout()
    assert len(diagram.blocks) == 12 and len(diagram.interfaces) == 16
    assert [i.id for i in diagram.interfaces] == [f"IF-{n}" for n in range(1, 17)]
    library = load_library(FOLDER / "library")
    devices = {d.name for d in devices_of(library)}
    assert {b.library for b in diagram.blocks} == devices == {b.name for b in diagram.blocks}
    assert all(i.reqs for i in diagram.interfaces)


def test_blocks_check_and_verify_are_clean(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["blocks", "check", str(FOLDER)]) == 0
    out = capsys.readouterr().out
    assert "0 errors, 0 warnings; library links checked; requirement IDs checked" in out
    assert cli.main(["blocks", "verify", str(FOLDER), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["done"], data["open"], data["problems"]) == (16, 0, 0)
    assert data["harnesses"] == [p.name for p in HARNESSES]
    result = verify(load_blocks(FOLDER / FILE_NAME), load_views(FOLDER))
    assert list(result.findings) == []
    for model in (None, "Flatsat"):
        status = link_status(result, model)
        assert {k: s.state for k, s in status.items()} == {f"IF-{n}": DONE for n in range(1, 17)}
    status = link_status(result)
    assert status["IF-15"].ends == ("J1", "J5")  # the umbilical over two harnesses
    assert status["IF-15"].text == "W204, W205"
    assert drawing(load_blocks(FOLDER / FILE_NAME), status).shapes


@pytest.mark.parametrize("path", HARNESSES, ids=_id)
def test_a_harness_has_no_finding_and_is_ready_for_release(path: Path) -> None:
    view = load_harness(path, None, CONFIG)
    report = run_drc(view)
    assert [(f.severity, f.rule_id, f.target) for f in report.findings] == []
    # only what the example waives on purpose; each waiver records the finding it accepted
    assert [(f.rule_id, f.target) for f in report.waived] == WAIVED.get(path.stem, [])
    assert all(f.waiver_recorded for f in report.waived)
    assert report.ignored_waivers == []
    unchecked = {n.rule_id for n in report.not_checked}
    assert unchecked == NOT_CHECKED[path.stem], path.stem
    assert harness_budget(view).complete
    # every connector names its part, every box connector its library entry and its check
    meta = _meta(path)
    for cid, c in meta["connectors"].items():
        if c.get("joint") or cid.startswith("SP"):  # a node: its part, no face
            assert c["part_id"] and c["length_to"] == "rear", cid
            continue
        assert c["part_id"] and c["length_to"] and c["rows"], cid
        if "mates_device" in c:
            assert c["library"] and c["checked_sha256"] and c["icd_doc"], cid
        else:
            assert c["mates_harness"] and c["mates_connector"], cid


@pytest.mark.parametrize("path", HARNESSES, ids=_id)
def test_a_plan_has_no_value_to_fill_in(path: Path) -> None:
    """Every cell of the plan holds a value: the cover from config/plan.json (and the Bench kind
    folder), the box side of each CON sheet from the library device; only the notes and the
    headings of Start here name `to fill in`."""
    view = load_harness(path, None, CONFIG)
    assert [o for _, opened in front_sheets(view) for o in opened] == []
    words = {"Notes", "Start here", path.stem}  # the legend, the headings, the length note
    book = plan_workbook(view)
    left = [
        (sheet.name, cell.value)
        for sheet in book.sheets
        if sheet.name not in words
        for row in sheet.rows
        for cell in row
        if cell is not None and isinstance(cell.value, str) and TO_FILL in cell.value
    ]
    # the location of a splice or joint is written in at the bench (WireViz holds none, R97)
    nodes = sum(c.is_splice for c in view.connectors())
    # and the place of the splices of pigtail leads to harness wires (HF6-01)
    nodes += any(c.meta.pigtail and c.meta.pigtail_splice for c in view.connectors())
    review = [("Review", "values to fill in")] * bool(nodes)  # one row: the column Location
    assert left == [("Workmanship", TO_FILL)] * nodes + review
    if nodes:  # each one in the column Location
        sheet = next(sh for sh in book.sheets if sh.name == "Workmanship")
        locations = [r[3].value for r in sheet.rows[4:] if len(r) > 3 and r[3] is not None]
        assert locations.count(TO_FILL) == nodes
    cover = front_sheets(view)[0][0]
    prefix = "FS-HP" if path.stem in FLATSAT else "FS-EGSE"
    assert cover.rows[1][5].value == f"{prefix}-{path.stem}-A"
    for c in _meta(path)["connectors"].values():
        if "mates_device" in c:
            assert c["box_type"] and c["box_gender"]


def test_the_project_status_is_ready_and_the_mass_is_complete(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["drc", "--project", str(FOLDER), "--release", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ready"] and data["ok"]
    assert data["mass"]["complete"] and data["mass"]["mass_g"] == "787.15"
    rows = {h["file"]: h for h in data["harnesses"]}
    assert list(rows) == [p.name for p in HARNESSES]
    for name, h in rows.items():
        assert h["counts"]["errors"] == h["counts"]["warnings"] == 0, name
        assert h["counts"]["blockers"] == 0 and h["blockers"] == [], name
        assert h["mass"]["complete"], name
    assert "inline_pairs" not in data  # the umbilical pair W204 P2 - W205 J1 matches


def test_every_requirement_is_traced(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "trace.csv"
    assert cli.main(["wires", "--project", str(FOLDER), "--trace", str(out)]) == 0
    summary = capsys.readouterr().out
    assert "14 IDs traced" in summary and "0 of 14 known not traced" in summary
    assert "0 not in config/requirements.csv" in summary
    rows = list(csv.DictReader(out.read_text(encoding="utf-8").splitlines()))
    known = [
        r[0]
        for r in csv.reader((CONFIG / "requirements.csv").read_text(encoding="utf-8").splitlines())
    ][1:]
    assert {r["Requirement"] for r in rows} == set(known)
    assert {r["Harness"] for r in rows} == {FILE_NAME, *(p.name for p in HARNESSES)}


def test_the_project_report_has_every_sheet_and_no_open_point(tmp_path: Path) -> None:
    report = read_report(FOLDER)
    path = write_report(report, tmp_path / "report.ods")
    assert path.is_file() and path.stat().st_size > 0
    assert report.status.ready
    assert report.verification is not None
    assert report.verification.problems(None) == 0


def test_new_harness_from_the_diagram_takes_the_library_connectors() -> None:
    """The AIT way: select a link, New harness. The end connectors come from the library device
    of each block, with the names, parts and pin data of the harness that is there."""
    diagram = load_blocks(FOLDER / FILE_NAME)
    library = load_library(FOLDER / "library")
    doc = new_harness(diagram, ["IF-8"], "Flatsat", library=library)
    built = HarnessDoc.load(FOLDER / "W105.yml")
    assert sorted(doc.connectors) == sorted(built.connectors) == ["OBC_J3", "TRX_J2"]
    for cid in doc.connectors:
        assert doc.data["connectors"][cid] == built.data["connectors"][cid], cid


def test_a_copy_of_the_flatsat_checks_the_same(tmp_path: Path) -> None:
    flatsat = next(e for e in list_examples() if e.name == "flatsat")
    target = tmp_path / "work"
    plan = copy_plan(flatsat, target)
    assert sorted(d.relative_to(target).as_posix() for _, d in plan) == sorted(
        p.relative_to(FOLDER).as_posix() for p in FOLDER.rglob("*") if p.is_file()
    )
    path, config = copy_example(flatsat, target)
    assert path == target / FILE_NAME and config == target / "config"
    assert (target / "library" / "OBC.yml").is_file()
    assert (target / "config" / "kinds" / "Bench" / "plan.json").is_file()
    assert cli.main(["drc", "--project", str(target), "--release"]) == 0
    result = verify(load_blocks(path), load_views(target))
    assert result.problems(None) == 0 and all(s.state == DONE for s in link_status(result).values())


@needs_dot
@pytest.mark.parametrize("name", ["W101", "W104", "W204", "W207"])
def test_two_exports_of_a_flatsat_harness_are_byte_identical(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = FOLDER / f"{name}.yml"
    before = sorted(FOLDER.rglob("*"))
    outputs = []
    for sub in ("a", "b"):
        out = tmp_path / sub
        assert (
            cli.main(["export", str(path), "--config", str(CONFIG), "-o", str(out), "--release"])
            == 0
        )
        assert (out / f"{name}.ods").is_file()
        outputs.append(
            {p.relative_to(out).as_posix(): p.read_bytes() for p in sorted(out.rglob("*.*"))}
        )
        assert (out / "logo" / "example-logo.png").is_file()  # the logo of the drawing
    capsys.readouterr()
    assert outputs[0] == outputs[1]
    assert sorted(FOLDER.rglob("*")) == before, "an export wrote into the flatsat example"


def test_the_page_describes_the_flatsat_project() -> None:
    page = PAGE.read_text(encoding="utf-8")
    assert "\n## The flatsat project\n" in page
    section = page.split("\n## The flatsat project\n", 1)[1].split("\n## ", 1)[0]
    for name in [FILE_NAME, "config/", "library/", "config/types.json", "787.15"]:
        assert name in section, name
    for p in HARNESSES:
        assert p.stem in section, p.stem
    for rule in sorted(set().union(*NOT_CHECKED.values())):
        assert f"`{rule}`" in section, rule


def test_the_generator_makes_the_committed_files_again() -> None:
    """tools/flatsat_example.py keeps the many files of the example consistent; what it writes
    is what is committed, byte for byte (the block diagram and the other config files are
    written by hand and only copied)."""
    import subprocess
    import sys

    tool = ROOT / "tools" / "flatsat_example.py"
    done = subprocess.run(
        [sys.executable, str(tool), "--check"], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_inputs_import_cleanly(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """inputs/ holds what a team gets from elsewhere: the parts list (config/parts.json is its
    import), the CAN wire list with the team's signal names, the pin table of the breakout box,
    the KiCad netlist of the OBC board and a lead of the AIT team's own tool."""
    inputs = FOLDER / "inputs"
    parts = json.loads((CONFIG / "parts.json").read_text(encoding="utf-8"))
    assert [i["file"] for i in parts["_imports"]] == ["parts-list.csv", "materials-list.ods"]
    assert parts["parts"]["FS-IDC10-F"]["unverified"] is True
    icd = inputs / "W104-icd.csv"
    args = ["verify", str(FOLDER / "W104.yml"), "--against", str(icd), "--config", str(CONFIG)]
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "renamed: row 2: signal CANH -> CAN_H" in out and "matches the ICD" in out
    lib = tmp_path / "lib"
    table = str(inputs / "BOB-pinout.csv")
    assert cli.main(["library", "import-device", table, "--name", "BOB", "--dir", str(lib)]) == 0
    assert (lib / "BOB.yml").read_text(encoding="utf-8").count("type:") == 2
    net = str(inputs / "OBC-board.net")
    assert cli.main(["library", "import-kicad", net, "--config", str(CONFIG), "--list"]) == 0
    listed = capsys.readouterr().out
    assert "J9: ticked no (exclude_footprints of library.json)" in listed
    assert listed.count("ticked yes") == 6
    tool = str(inputs / "tool-format" / "W208-tool.yaml")
    out = str(tmp_path / "W208.yml")
    assert cli.main(["import-tool", tool, "-o", out]) == cli.BARE_LENGTHS  # length 1.0 (HF2-18)
    assert cli.main(["import-tool", tool, "--length-unit", "m", "-o", out]) == 0
    assert wireviz.parse(tmp_path / "W208.yml", return_types=("harness",))
