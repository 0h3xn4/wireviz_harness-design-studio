# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The example project (src/hds/examples/project, roadmap R32): a block diagram with three
harnesses, so that Show draws a built link, open links and one problem on purpose. Each harness
is pure WireViz with a sidecar, all data is EXAMPLE, and the project checks as docs/EXAMPLES.md
states (blocks check, blocks verify, drc --project, the trace)."""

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
from hds.block_outputs import DONE, NOT_NEEDED, OPEN, PROBLEM, drawing
from hds.block_verify import link_status, verify
from hds.blocks import FILE_NAME, load_blocks
from hds.connection_list import load_views
from hds.drc import run_drc
from hds.example_copy import EXAMPLES, copy_example, copy_plan, list_examples
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
FOLDER = EXAMPLES / "project"
CONFIG = FOLDER / "config"
PAGE = ROOT / "docs" / "EXAMPLES.md"
HARNESSES = sorted(FOLDER.glob("*.yml"))
WIREVIZ_KEYS = {"metadata", "options", "tweak", "connectors", "cables", "connections"}

# The warnings of every harness: the example gives no part numbers (see EXAMPLES.md).
NUMBERS = {
    ("part-number-missing", "P1"),
    ("part-number-missing", "P2"),
    ("part-number-missing", "W1"),
}
# The state per interface and model that Show draws (docs/EXAMPLES.md, "The example project").
STATES = {
    "IF-1": {"FM": DONE, "EM": OPEN},
    "IF-2": {"FM": OPEN, "EM": OPEN},
    "IF-3": {"FM": OPEN, "EM": OPEN},
    "IF-4": {"FM": OPEN, "EM": OPEN},
    "IF-5": {"any": DONE},
}
# The line of each interface: with All models, with FM only and with QM only.
LINES = {
    None: {"IF-1": OPEN, "IF-2": OPEN, "IF-3": OPEN, "IF-4": PROBLEM, "IF-5": DONE},
    "FM": {"IF-1": DONE, "IF-2": OPEN, "IF-3": OPEN, "IF-4": PROBLEM, "IF-5": DONE},
    "QM": {"IF-1": NOT_NEEDED, "IF-2": NOT_NEEDED, "IF-3": NOT_NEEDED, "IF-4": NOT_NEEDED},
}

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def _id(p: Path) -> str:
    return p.stem


def test_the_project_is_an_example_and_ships_as_package_data() -> None:
    project = [e for e in list_examples() if e.project and e.name == "project"]
    assert [(e.name, e.label, e.path) for e in project] == [
        ("project", "project/", FOLDER / FILE_NAME)
    ]
    assert "links built, open and with a problem" in project[0].about
    assert [p.stem for p in HARNESSES] == ["W001", "W002", "W003"]
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    shipped = {p.relative_to(FOLDER).as_posix() for p in FOLDER.rglob("*") if p.is_file()}
    globs = ("*.yml", "*.yaml", "config/*.json", "config/*.csv")
    for pattern in globs:
        assert f'"examples/project/{pattern}"' in text
    assert all(
        any(Path(p).match(g) and p.count("/") == g.count("/") for g in globs) for p in shipped
    )


@pytest.mark.parametrize("path", HARNESSES, ids=_id)
def test_a_harness_of_the_project_is_pure_wireviz_and_marked_example(path: Path) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(data) <= WIREVIZ_KEYS
    harness = wireviz.parse(copy.deepcopy(data), return_types="harness")  # upstream, no hds
    assert harness.connectors and harness.cables
    assert data["metadata"]["title"].endswith("(EXAMPLE)")
    sidecar = path.with_suffix(".meta.yaml")
    assert "EXAMPLE" in sidecar.read_text(encoding="utf-8")
    doc = HarnessDoc.load(path)
    doc.check()
    assert doc.meta.harness.kind in ("FM", "EM", "QM")


def test_no_engineering_value_is_invented() -> None:
    """Rule 5: no currents and no masses; the config files are those of the other examples."""
    for path in HARNESSES:
        meta = yaml.safe_load(path.with_suffix(".meta.yaml").read_text(encoding="utf-8"))
        assert "current_a" not in json.dumps(meta) and "mass" not in json.dumps(meta)
    shared = EXAMPLES / "config"
    assert sorted(p.name for p in CONFIG.glob("*.json")) == sorted(
        p.name for p in shared.glob("*.json")
    )
    for p in CONFIG.glob("*.json"):
        assert p.read_bytes() == (shared / p.name).read_bytes(), p.name
    rows = list(csv.reader((CONFIG / "requirements.csv").read_text(encoding="utf-8").splitlines()))
    assert rows[0] == ["id", "title"]
    assert [r[0] for r in rows[1:]] == ["REQ-EX-001", "REQ-EX-002", "REQ-EX-003"]
    assert all(r[1].endswith("(EXAMPLE)") for r in rows[1:])


def test_the_block_diagram_has_no_finding_and_places_every_box() -> None:
    diagram = load_blocks(FOLDER / FILE_NAME)
    assert diagram.title.endswith("(EXAMPLE)")
    assert diagram.check() == []
    assert diagram.has_layout()
    assert sorted(b.name for b in diagram.blocks) == [
        "Bench power supply",
        "OBC",
        "PCDU",
        "Payload",
    ]
    assert [i.id for i in diagram.interfaces] == list(STATES)


def test_show_draws_built_open_and_one_problem() -> None:
    diagram = load_blocks(FOLDER / FILE_NAME)
    result = verify(diagram, load_views(FOLDER))
    states = {p.interface.id: {s.model: s.state for s in p.states} for p in result.planned}
    assert states == STATES
    assert [p.interface.id for p in result.planned if p.problem] == ["IF-4"]
    assert [(f.severity, f.code, f.target) for f in result.findings] == [
        ("error", "kind-not-model", "IF-4")
    ]
    for model, lines in LINES.items():
        status = link_status(result, model)
        assert {k: status[k].state for k in lines} == lines, model
    fm = link_status(result, "FM")
    assert fm["IF-1"].ends == ("J3", "J1") and "W001" in fm["IF-1"].text
    assert link_status(result)["IF-5"].ends == ("OUT", "J9")
    assert drawing(diagram, link_status(result)).shapes  # it draws


def test_blocks_verify_as_documented(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["blocks", "check", str(FOLDER)]) == 0
    assert "0 errors, 0 warnings" in capsys.readouterr().out
    assert cli.main(["blocks", "verify", str(FOLDER)]) == 1  # the problem on purpose
    out = capsys.readouterr().out
    page = PAGE.read_text(encoding="utf-8")
    for text in (
        "W001.yml (OBC J3 - Payload J1)",
        "W002.yml (Bench power supply OUT - PCDU J9)",
        "W003.yml is a QM harness, but the models that PCDU and OBC both have are: FM, EM.",
    ):
        assert text in out and f"`{text}`" in page, text
    assert "FM: W001.yml (OBC J3 - Payload J1); EM: open" in out
    assert cli.main(["blocks", "verify", str(FOLDER), "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert (data["done"], data["open"]) == (2, 7)
    assert data["harnesses"] == ["W001.yml", "W002.yml", "W003.yml"]


def test_the_rules_give_the_stated_result() -> None:
    expected = {
        "W001": set(),
        "W002": set(),
        "W003": {("interface-tie", "IF-4")},
    }
    for path in HARNESSES:
        report = run_drc(load_harness(path, None, CONFIG))
        found = {(f.rule_id, f.target) for f in report.findings}
        assert found == NUMBERS | expected[path.stem], path.stem
        errors = [(f.rule_id, f.target) for f in report.findings if f.severity == "error"]
        assert errors == sorted(expected[path.stem]), path.stem


def test_the_project_status_as_documented(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["drc", "--project", str(FOLDER), "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    rows = {h["file"]: h for h in data["harnesses"]}
    assert list(rows) == ["W001.yml", "W002.yml", "W003.yml"]
    assert {f: (h["kind"], h["counts"]["errors"]) for f, h in rows.items()} == {
        "W001.yml": ("FM", 0),
        "W002.yml": ("EM", 0),
        "W003.yml": ("QM", 1),
    }
    for f, h in rows.items():
        blockers = {b["rule_id"] for b in h["blockers"]}
        extra = {"interface-tie"} if f == "W003.yml" else set()
        assert blockers == {"config-placeholder"} | extra, f
        assert h["mass"]["complete"] is False


def test_the_trace_names_the_three_requirements(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "trace.csv"
    assert cli.main(["wires", "--project", str(FOLDER), "--trace", str(out)]) == 0
    capsys.readouterr()
    rows = list(csv.DictReader(out.read_text(encoding="utf-8").splitlines()))
    harness_rows = {(r["Requirement"], r["Harness"]) for r in rows if r["Item"] == "harness"}
    assert harness_rows == {
        ("REQ-EX-001", "W001.yml"),
        ("REQ-EX-002", "W003.yml"),
        ("REQ-EX-003", "W002.yml"),
    }
    # the interfaces of the block diagram carry them too (R27); no harness takes them over
    diagram_rows = [(r["Requirement"], r["Item"]) for r in rows if r["Harness"] == FILE_NAME]
    assert diagram_rows == [
        ("REQ-EX-001", "interface IF-1 (OBC ↔ Payload, RS422 data nominal)"),
        ("REQ-EX-001", "interface IF-2 (OBC ↔ Payload, RS422 data redundant)"),
        ("REQ-EX-002", "interface IF-3 (PCDU ↔ Payload, 28 V power)"),
        ("REQ-EX-002", "interface IF-4 (PCDU ↔ OBC, 28 V power)"),
        ("REQ-EX-003", "interface IF-5 (Bench power supply ↔ PCDU, Bench power)"),
    ]
    assert {r["Item"] for r in rows} - {i for _, i in diagram_rows} == {"harness"}


def test_a_copy_of_the_project_copies_every_file_and_checks_the_same(tmp_path: Path) -> None:
    project = next(e for e in list_examples() if e.project and e.name == "project")
    target = tmp_path / "work"
    plan = copy_plan(project, target)
    assert sorted(d.relative_to(target).as_posix() for _, d in plan) == sorted(
        p.relative_to(FOLDER).as_posix() for p in FOLDER.rglob("*") if p.is_file()
    )
    path, config = copy_example(project, target)
    assert path == target / FILE_NAME and config == target / "config"
    assert (target / "config" / "requirements.csv").is_file()
    diagram = load_blocks(path)
    got = verify(diagram, load_views(target))
    assert {p.interface.id: {s.model: s.state for s in p.states} for p in got.planned} == STATES
    # a second copy into the same folder changes nothing; a file of other content stops it
    assert copy_example(project, target) == (path, config)
    (target / "W002.yml").write_text("# mine\n", encoding="utf-8")
    with pytest.raises(OSError, match="is there already"):
        copy_example(project, target)


def test_a_lock_or_autosave_file_is_not_copied(tmp_path: Path) -> None:
    source = tmp_path / "examples" / "project"
    shutil.copytree(FOLDER, source)
    (source / ".system.blocks.yaml.lock").write_text("x", encoding="utf-8")
    (source / "system.blocks.yaml.autosave").write_text("x", encoding="utf-8")
    project = next(e for e in list_examples(source.parent) if e.project)  # the only one there
    names = {d.name for _, d in copy_plan(project, tmp_path / "work")}
    assert FILE_NAME in names
    assert not names & {".system.blocks.yaml.lock", "system.blocks.yaml.autosave"}


@needs_dot
@pytest.mark.parametrize("path", HARNESSES, ids=_id)
def test_two_exports_of_a_project_harness_are_byte_identical(
    path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = sorted(FOLDER.rglob("*"))
    outputs = []
    for name in ("a", "b"):
        out = tmp_path / name
        # the open interface-tie error of W003 is shown, and the export goes on (no --strict);
        # the plan of the QM harness W003 is made too (6.18 failed on the kind QM)
        assert cli.main(["export", str(path), "--config", str(CONFIG), "-o", str(out)]) == 0
        assert (out / f"{path.stem}.ods").is_file()
        outputs.append({p.name: p.read_bytes() for p in sorted(out.iterdir())})
    capsys.readouterr()
    assert outputs[0] == outputs[1]
    assert sorted(FOLDER.rglob("*")) == before, "an export wrote into the example project"


def test_the_pages_point_to_the_example_project() -> None:
    page = PAGE.read_text(encoding="utf-8")
    section = page.split("\n## The example project\n", 1)[1].split("\n## ", 1)[0]
    named = {line.split("|")[1].strip() for line in section.splitlines() if line.startswith("| `")}
    for name in [FILE_NAME, *(p.name for p in HARNESSES), "config/"]:
        assert f"`{name}`" in named, name
    guide = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    part_c = guide.split("\n## Part C", 1)[1].split("\n## ", 1)[0]
    assert "\n### Open the example project\n" in part_c
    assert "EXAMPLES.md#the-example-project" in part_c


def test_the_red_link_of_a_wrong_kind_counts_as_a_problem(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """IF-4 is red because W003 (QM) implements it and the OBC has no QM: no model state can
    hold that problem, but the counts of blocks verify must still name it, as the drawing does."""
    result = verify(load_blocks(FOLDER / FILE_NAME), load_views(FOLDER))
    for model in (None, "FM", "EM"):
        assert result.problems(model) == 1, model
        assert link_status(result, model)["IF-4"].state == PROBLEM
    assert result.problems("QM") == 0  # IF-4 is not needed for QM: not drawn red there
    assert link_status(result, "QM")["IF-4"].state == NOT_NEEDED
    assert "2 done and 7 open, 1 of them with a problem;" in result.text()
    assert cli.main(["blocks", "verify", str(FOLDER), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["problems"] == 1
