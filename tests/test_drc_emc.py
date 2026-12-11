# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""STD-04: the optional sidecar wire field `emc_class`, the rule emc-mixed that reads it, and the
EMC class in the outputs (the wire list, the Production and the Labels sheet of the plan) only
when a wire has a class. All classes and harnesses here are EXAMPLE values for the tests, not a
real design."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path
from typing import Any

import pytest
from test_drc_support import check, hits, reviewed, skipped
from test_ods_plan import sheets_of

from hds.adapter import load_harness
from hds.meta import Meta, MetaError
from hds.ods.plan import plan_bytes, write_plan
from hds.ods.verify import verify_plan
from hds.wires_io import (
    COLUMNS,
    EMC_COLUMN,
    READ_ONLY_COLUMNS,
    apply_rows,
    export_wires,
    header,
    parse_wire_text,
)
from hds.yaml_writer import HarnessDoc

FIX = Path(__file__).parent / "fixtures"
PAIRS = {"conflicting_class_pairs": [["EXAMPLE-A", "EXAMPLE-B"]]}


def classes(**by_wire: str) -> dict[str, Any]:
    """A sidecar that gives each wire `C:n` the class `by_wire["C_n"]`."""
    wires: dict[str, dict[str, Any]] = {}
    for key, cls in by_wire.items():
        cable, n = key.split("_")
        wires.setdefault(cable, {})[n] = {"emc_class": cls}
    return {"wires": wires}


# ---- the sidecar field ---------------------------------------------------------------------------


def test_the_emc_class_is_an_optional_strict_wire_field() -> None:
    m = Meta.from_dict({"wires": {"W1": {"1": {"emc_class": "EXAMPLE-A"}}}})
    assert m.wire("W1", 1).emc_class == "EXAMPLE-A" and m.wire("W1", 2).emc_class is None
    assert m.to_dict()["wires"]["W1"]["1"] == {"emc_class": "EXAMPLE-A"}
    for bad in ("", " EXAMPLE-A", True, ["EXAMPLE-A"]):
        with pytest.raises(MetaError, match=r"wires\.W1\.1\.emc_class"):
            Meta.from_dict({"wires": {"W1": {"1": {"emc_class": bad}}}})


# ---- emc-mixed -----------------------------------------------------------------------------------


def test_without_an_emc_class_the_rule_is_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, config=reviewed(emc=PAIRS))
    assert hits(r, "emc-mixed") == [] and r.status("emc-mixed") == "not_checked"
    assert skipped(r, "emc-mixed") == [
        "No wire has an EMC class (sidecar wires.<cable>.<wire>.emc_class)"
    ]


def test_two_classes_that_must_stay_apart_are_reported(tmp_path: Path) -> None:
    meta = classes(W1_1="EXAMPLE-A", W1_2="EXAMPLE-A", C1_1="example-b")
    r = check(tmp_path, meta=meta, config=reviewed(emc=PAIRS))
    [f] = hits(r, "emc-mixed")
    assert f.target == "EXAMPLE-A+EXAMPLE-B" and f.severity == "warning"
    assert f.message == (
        "The harness mixes the EMC classes EXAMPLE-A (W1:1 and W1:2) and example-b "
        "(C1:1), which the project keeps apart"
    )
    assert f.fix == "Put the wires of the two EMC classes into separate harnesses."
    assert any("have no EMC class (first: C1:2)" in s for s in skipped(r, "emc-mixed"))


def test_classes_that_may_share_a_harness_pass(tmp_path: Path) -> None:
    meta = classes(W1_1="EXAMPLE-A", W1_2="EXAMPLE-C")
    r = check(tmp_path, meta=meta, config=reviewed(emc=PAIRS))
    assert hits(r, "emc-mixed") == []
    meta = classes(W1_1="EXAMPLE-B", W1_2="EXAMPLE-B", C1_1="EXAMPLE-B")
    r = check(tmp_path, meta=meta, config=reviewed(emc=PAIRS))
    assert hits(r, "emc-mixed") == []


def test_without_the_pairs_the_classes_are_not_judged(tmp_path: Path) -> None:
    meta = classes(W1_1="EXAMPLE-A", C1_1="EXAMPLE-B")
    r = check(tmp_path, meta=meta, config=reviewed(emc={}))
    assert hits(r, "emc-mixed") == []
    assert skipped(r, "emc-mixed") == ["config/emc.json: conflicting_class_pairs is not set"]
    r = check(tmp_path, meta=meta, config=reviewed(emc={"conflicting_class_pairs": [["X", "x"]]}))
    assert hits(r, "emc-mixed") == []
    assert skipped(r, "emc-mixed")[0].startswith(
        "config/emc.json: conflicting_class_pairs must be a list of pairs of two different EMC "
        "classes"
    )


def test_a_mixed_class_warning_can_be_waived(tmp_path: Path) -> None:
    meta: dict[str, Any] = classes(W1_1="EXAMPLE-A", C1_1="EXAMPLE-B")
    meta["waivers"] = [
        {"rule_id": "emc-mixed", "target": "EXAMPLE-A+EXAMPLE-B", "reason": "EXAMPLE reason."}
    ]
    r = check(tmp_path, meta=meta, config=reviewed(emc=PAIRS))
    assert hits(r, "emc-mixed") == [] and r.ignored_waivers == []
    [f] = r.waived
    assert f.rule_id == "emc-mixed" and f.waiver_reason == "EXAMPLE reason."


# ---- the outputs ---------------------------------------------------------------------------------


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    """The bench lead (EXAMPLE) with its sidecar."""
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


def give_class(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    doc.set_wire("W1", 1, emc_class="EXAMPLE-A")
    doc.save(bench)


def table(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def heading(rows: list[list[str]]) -> int:
    """The index of the column heading row of a sheet (its first cell is "Pin")."""
    return next(i for i, r in enumerate(rows) if r and r[0] == "Pin")


def test_without_a_class_the_outputs_have_no_emc_column(bench: Path, tmp_path: Path) -> None:
    rows = sheets_of(plan_bytes(load_harness(bench)))["Production"]
    head = rows[heading(rows)]
    assert "EMC class" not in head and head[-1] == "Done"
    out = export_wires(HarnessDoc.load(bench), tmp_path / "w.csv")
    assert tuple(table(out.read_text(encoding="utf-8"))[0]) == tuple(
        header(c) for c in (*COLUMNS, *READ_ONLY_COLUMNS)
    )


def test_the_plan_gives_the_class_of_each_wire(bench: Path, tmp_path: Path) -> None:
    give_class(bench)
    assert "emc_class: EXAMPLE-A" in bench.with_name("bench.meta.yaml").read_text("utf-8")
    view = load_harness(bench)
    rows = sheets_of(plan_bytes(view))["Production"]
    h = heading(rows)
    col = len(rows[h]) - 1
    assert rows[h][col] == "EMC class" and rows[h][col - 1] == "Done"
    by_wire = {r[2]: r[col] for r in rows[h + 1 :] if len(r) > col}
    assert by_wire["W1:1"] == "EXAMPLE-A" and by_wire["W2:1"] == "to fill in"
    out = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(out, view) == []


def test_the_verifier_finds_a_wrong_or_a_missing_class(bench: Path, tmp_path: Path) -> None:
    give_class(bench)
    out = write_plan(load_harness(bench), tmp_path / "bench.ods")
    doc = HarnessDoc.load(bench)
    doc.set_wire("W1", 1, emc_class="EXAMPLE-B")
    doc.save(bench)
    problems = verify_plan(out, load_harness(bench))
    assert any("EXAMPLE-B" in p for p in problems), problems
    doc.set_wire("W1", 1, emc_class=None)
    doc.save(bench)
    assert verify_plan(out, load_harness(bench)) != []  # the plan has a column too many


def test_the_labels_give_the_class_only_when_a_wire_has_one(bench: Path, tmp_path: Path) -> None:
    rows = sheets_of(plan_bytes(load_harness(bench)))["Labels"]
    assert rows[2] == ["Item", "Kind", "End", "At", "Label"]
    give_class(bench)
    view = load_harness(bench)
    rows = sheets_of(plan_bytes(view))["Labels"]
    assert rows[2] == ["Item", "Kind", "End", "At", "Label", "EMC class"]
    ends = {(r[0], r[2]): r[5] for r in rows[3:] if r[1] == "wire"}
    assert ends[("W1:1", "A")] == ends[("W1:1", "B")] == "EXAMPLE-A"
    assert ends[("W2:1", "A")] == "to fill in"
    assert all(len(r) <= 5 or r[5] == "" for r in rows[3:] if r[1] != "wire")
    out = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(out, view) == []
    doc = HarnessDoc.load(bench)
    doc.set_wire("W1", 1, emc_class="EXAMPLE-B")
    doc.save(bench)
    problems = verify_plan(out, load_harness(bench))
    assert any(p.startswith("Labels F") and "EXAMPLE-B" in p for p in problems), problems


def test_the_wire_list_exports_and_imports_the_class(bench: Path, tmp_path: Path) -> None:
    give_class(bench)
    doc = HarnessDoc.load(bench)
    out = export_wires(doc, tmp_path / "w.csv")
    lines = table(out.read_text(encoding="utf-8"))
    assert tuple(lines[0]) == (
        *tuple(header(c) for c in (*COLUMNS, *READ_ONLY_COLUMNS)),
        EMC_COLUMN,
    )
    assert {(r[0], r[1]): r[-1] for r in lines[1:]}[("J1:1", "J2:1")] == "EXAMPLE-A"
    result = apply_rows(doc, parse_wire_text("From,To,EMC class\nJ1:2,J2:2,EXAMPLE-B\n"))
    assert result.ok and result.updated == 1
    assert doc.meta.wire("W2", 1).emc_class == "EXAMPLE-B"
    result = apply_rows(doc, parse_wire_text("From,To,EMC class\nJ1:1,J2:1,\n"))
    assert result.ok and doc.meta.wire("W1", 1).emc_class is None
