# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where a library entry is used in a project, and its update in every harness (R68,
R-LIB-70 to R-LIB-77): `hds.library_users`, `library used` and `library update --project`.

Task: a connector part number changed in the ICD and several harnesses use it. Likely error: one
harness is forgotten, and an old part goes into a flight harness BOM. The list comes from the
files; a harness changed here is never overwritten without `--force` (or its own tick).
The connectors and values are EXAMPLE data."""

from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from hds.cli import main
from hds.library import add_entry, load_library
from hds.library_users import (
    BOTH,
    CHANGED_HERE,
    DIFFERS,
    LIBRARY_CHANGED,
    NOT_IN_LIBRARY,
    SAME,
    library_users,
    plan_update,
    write_update,
)
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

ENTRY_YML = """\
connectors:
  J1:
    type: D38999 (EXAMPLE)
    subtype: female
    pn: P-123
    pins: [1, 2, 3]
    pinlabels: [PWR, RTN, '']
connections:
- [J1]
"""
OTHER_YML = """\
connectors:
  P1:
    type: Micro-D (EXAMPLE)
    pins: [1, 2]
connections:
- [P1]
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A library (D38, MD2) and a project of four harnesses: a, b, c use D38, d uses MD2 only."""
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "D38.yml").write_text(ENTRY_YML, encoding="utf-8")
    (lib / "MD2.yml").write_text(OTHER_YML, encoding="utf-8")
    folder = tmp_path / "proj"
    folder.mkdir()
    library = load_library(lib)
    for name in "abc":
        doc = HarnessDoc()
        add_entry(doc, library.find("D38"))
        if name == "c":
            add_entry(doc, library.find("D38"))  # J1 and J2
        doc.save(folder / f"{name}.yml")
    doc = HarnessDoc()
    add_entry(doc, library.find("MD2"))
    doc.save(folder / "d.yml")
    return folder


def _lib(project: Path) -> Path:
    return project.parent / "lib"


def _change_library(project: Path) -> None:
    """The part number of D38 changes in the library (an ICD change)."""
    path = _lib(project) / "D38.yml"
    path.write_text(path.read_text(encoding="utf-8").replace("P-123", "P-124"), encoding="utf-8")


def _edit_here(project: Path, harness: str) -> None:
    """The subtype of J1 is edited in the harness (a deliberate local fix)."""
    path = project / f"{harness}.yml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("subtype: female", "subtype: male"),
        encoding="utf-8",
    )


def _run(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


# ---- R-LIB-70: the users of an entry, from the files ---------------------------------------------
def test_the_users_of_an_entry_come_from_the_files(project: Path) -> None:
    users = library_users(project, load_library(_lib(project)), "D38")
    assert [(u.harness, u.connector, u.state) for u in users.uses] == [
        ("a", "J1", SAME),
        ("b", "J1", SAME),
        ("c", "J1", SAME),
        ("c", "J2", SAME),
    ]
    assert users.harnesses("D38") == ["a", "b", "c"]
    assert users.summary("D38") == "Used in 3 harnesses"
    every = library_users(project, load_library(_lib(project)))
    assert every.entries() == ["D38", "MD2"]
    assert every.harnesses("MD2") == ["d"]


def test_subfolders_are_not_read(project: Path) -> None:
    sub = project / "old"
    sub.mkdir()
    for suffix in (".yml", ".meta.yaml"):
        (sub / f"a{suffix}").write_bytes((project / f"a{suffix}").read_bytes())
    assert library_users(project, load_library(_lib(project)), "D38").harnesses() == [
        "a",
        "b",
        "c",
    ]


# ---- R-LIB-71: the drift state of each user ----------------------------------------------------
def test_each_user_has_its_drift_state(project: Path) -> None:
    _change_library(project)
    _edit_here(project, "b")
    _edit_here(project, "c")
    path = project / "c.yml"  # only J1 of c is edited here: J2 gets its subtype back
    text = path.read_text(encoding="utf-8")
    first = text.index("subtype: male") + len("subtype: male")
    path.write_text(text[:first] + text[first:].replace("subtype: male", "subtype: female"))
    users = library_users(project, load_library(_lib(project)), "D38")
    states = {(u.harness, u.connector): u.state for u in users.uses}
    assert states == {
        ("a", "J1"): LIBRARY_CHANGED,
        ("b", "J1"): BOTH,
        ("c", "J1"): BOTH,
        ("c", "J2"): LIBRARY_CHANGED,
    }
    assert users.edited("D38") == ["b", "c"]
    assert users.summary("D38") == "Used in 3 harnesses (2 changed here)"
    assert any("P-124" in line for line in users.of("D38")[0].found)


def test_changed_here_differs_and_not_in_the_library(project: Path) -> None:
    _edit_here(project, "a")
    meta = project / "b.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    meta.write_text("\n".join(x for x in text.splitlines() if "library_hash" not in x) + "\n")
    _edit_here(project, "b")
    (_lib(project) / "MD2.yml").unlink()
    lib = load_library(_lib(project))
    users = library_users(project, lib)
    states = {(u.harness, u.connector): u.state for u in users.uses}
    assert states[("a", "J1")] == CHANGED_HERE
    assert states[("b", "J1")] == DIFFERS
    assert states[("d", "P1")] == NOT_IN_LIBRARY


def test_an_unreadable_harness_is_named(project: Path) -> None:
    (project / "e.yml").write_text("connectors: [\n", encoding="utf-8")
    (project / "e.meta.yaml").write_text("connectors:\n  J1: {library: D38}\n", encoding="utf-8")
    users = library_users(project, load_library(_lib(project)), "D38")
    assert [p.name for p, _ in users.problems] == ["e.yml"]
    assert users.harnesses() == ["a", "b", "c"]


def test_the_open_document_is_read_in_place_of_its_file(project: Path) -> None:
    _change_library(project)
    lib = load_library(_lib(project))
    doc = HarnessDoc.load(project / "a.yml")
    doc.connectors["J1"]["subtype"] = "male"  # an unsaved edit of the open harness
    users = library_users(project, lib, "D38", {"a": doc})
    assert users.of("D38")[0].state == BOTH


# ---- R-LIB-72, R-LIB-73: the update of every harness ---------------------------------------------
def test_the_plan_unticks_a_harness_changed_here(project: Path) -> None:
    _change_library(project)
    _edit_here(project, "b")
    plan = plan_update(project, load_library(_lib(project)), "D38")
    assert [(u.harness, u.ticked) for u in plan.updates] == [("a", True), ("b", False), ("c", True)]
    assert "J1 was changed in this harness" in plan.updates[1].why
    assert plan.updates[2].connectors == ["J1", "J2"]
    assert plan.same == []


def test_the_update_writes_the_ticked_harnesses_once_with_a_bak(project: Path) -> None:
    _change_library(project)
    _edit_here(project, "b")
    lib = load_library(_lib(project))
    before_b = (project / "b.yml").read_bytes()
    result = write_update(plan_update(project, lib, "D38"))
    assert [h for h, _, _ in result.updated] == ["a", "c"]
    assert result.left == [("b", plan_update(project, lib, "D38").updates[0].why)]
    assert (project / "b.yml").read_bytes() == before_b
    for name in ("a", "c"):
        assert "P-124" in (project / f"{name}.yml").read_text(encoding="utf-8")
        assert "P-123" in (project / f"{name}.yml.bak").read_text(encoding="utf-8")
        wireviz.parse(project / f"{name}.yml", return_types="harness")  # still pure WireViz
    after = library_users(project, lib, "D38")
    assert {u.harness: u.state for u in after.uses} == {"a": SAME, "b": BOTH, "c": SAME}


def test_force_and_pick_update_a_harness_changed_here(project: Path) -> None:
    _change_library(project)
    _edit_here(project, "b")
    lib = load_library(_lib(project))
    result = write_update(plan_update(project, lib, "D38"), pick={"b"})
    assert [h for h, _, _ in result.updated] == ["b"]
    assert "subtype: female" in (project / "b.yml").read_text(encoding="utf-8")
    assert {h for h, _ in result.left} == {"a", "c"}
    assert [
        h for h, _, _ in write_update(plan_update(project, lib, "D38"), force=True).updated
    ] == [
        "a",
        "c",
    ]


def test_a_skipped_harness_is_left_with_its_reason_and_the_others_written(
    project: Path,
) -> None:
    _change_library(project)
    before = (project / "a.yml").read_bytes()
    plan = plan_update(project, load_library(_lib(project)), "D38")
    result = write_update(plan, skip={"a": "open with unsaved edits"})
    assert result.left == [("a", "open with unsaved edits")]
    assert [h for h, _, _ in result.updated] == ["b", "c"]
    assert (project / "a.yml").read_bytes() == before


def test_a_harness_that_cannot_be_written_is_left_and_the_others_written(project: Path) -> None:
    _change_library(project)
    plan = plan_update(project, load_library(_lib(project)), "D38")
    (project / "a.yml").unlink()  # gone after the plan was read
    result = write_update(plan)
    assert [h for h, _ in result.left] == ["a"]
    assert [h for h, _, _ in result.updated] == ["b", "c"]


# ---- R-LIB-74: the command line ---------------------------------------------------------------
def test_library_used_lists_the_users_with_their_state(project: Path) -> None:
    _change_library(project)
    _edit_here(project, "b")
    code, out, _ = _run(
        "library", "used", "D38", "--project", str(project), "--dir", str(_lib(project))
    )
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == f"D38: Used in 3 harnesses (1 changed here) of {project.name}"
    assert "  a J1: library changed" in lines
    assert "  b J1: both" in lines
    code, out, _ = _run(
        "library", "used", "--project", str(project), "--dir", str(_lib(project)), "--json"
    )
    data = json.loads(out)
    assert code == 0
    assert {u["entry"] for u in data["uses"]} == {"D38", "MD2"}
    assert data["unreadable"] == []


def test_library_used_gives_1_for_an_unreadable_harness(project: Path) -> None:
    (project / "e.yml").write_text("connectors: [\n", encoding="utf-8")
    (project / "e.meta.yaml").write_text("connectors:\n  J1: {library: D38}\n", encoding="utf-8")
    code, _, err = _run("library", "used", "--project", str(project), "--dir", str(_lib(project)))
    assert code == 1
    assert "e.yml: cannot be read" in err


def test_library_update_project_dry_run_writes_nothing(project: Path) -> None:
    _change_library(project)
    _edit_here(project, "b")
    before = {p.name: p.read_bytes() for p in project.iterdir()}
    code, out, _ = _run(
        "library",
        "update",
        "--project",
        str(project),
        "D38",
        "--dir",
        str(_lib(project)),
        "--dry-run",
    )
    assert code == 0
    assert "a: would update J1:" in out
    assert "b: would keep (J1 was changed in this harness" in out
    assert {p.name: p.read_bytes() for p in project.iterdir()} == before


def test_library_update_project_keeps_a_harness_changed_here_without_force(project: Path) -> None:
    _change_library(project)
    _edit_here(project, "b")
    args = ("library", "update", "--project", str(project), "D38", "--dir", str(_lib(project)))
    code, out, _ = _run(*args)
    assert code == 1
    assert "a: updated from the library entry D38:" in out
    assert "b: left as it was: J1 was changed in this harness" in out
    assert "1 harness left as it was; --force updates a harness changed here" in out
    code, out, _ = _run(*args, "--force")
    assert code == 0
    assert "b: updated from the library entry D38:" in out
    assert "a: matches the library entry D38; nothing to update" in out
    code, out, _ = _run(*args)
    assert code == 0
    assert out.count("nothing to update") == 3


def test_library_update_project_refuses_connectors_and_unknown_entries(project: Path) -> None:
    lib = str(_lib(project))
    assert _run("library", "update", "--project", str(project), "D38", "J1", "--dir", lib)[0] == 2
    assert (
        _run("library", "update", "--project", str(project), "D38", "--all", "--dir", lib)[0] == 2
    )
    code, _, err = _run("library", "update", "--project", str(project), "NOPE", "--dir", lib)
    assert code == 1
    assert "has no entry NOPE" in err
    code, _, err = _run("library", "update", "--project", str(project / "no"), "D38", "--dir", lib)
    assert code == 1
    assert "There is no project folder" in err
