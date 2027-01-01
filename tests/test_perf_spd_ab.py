# SPDX-FileCopyrightText: 2027 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The speed fixes of batches A and B of the speed audit of 6.43.1 (SPD-03, SPD-04, SPD-05):

- SPD-03: the rule `pair-untwisted` finds the two wires of a pair by an index of the signals at
  each connector, not by comparing every two wires; the same pairs and partner counts as the old
  comparison (kept here as the oracle) on random wire groups; the rules look up the signal of a
  pin in an index made once per check, not through every pin of its connector;
- SPD-04: a run over the harnesses of a folder (`folder_run`: the status table, the values to fill
  in, the project report, `export --project`) reads each other harness of the folder once for the
  rules of all harnesses, not once for each; the same reports as the rules of each harness alone;
- SPD-05: one export runs the rules once (`rules_once`), and the plan, its check and the rule
  report get the same report as before.

All values are EXAMPLE data."""

from __future__ import annotations

import json
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

import hds.drc as drc
import hds.drc.diagram_rules as dr
from hds.adapter import load_harness, pin_key, snapshot
from hds.drc import folder_run, rules_once, run_drc
from hds.drc.context import PAIR_SUFFIXES, Ctx
from hds.drc.electrical import _pair_names, name_pair, partner_name
from hds.export import export_harness
from hds.open_values import read_open_values
from hds.project_status import read_status

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


# ---- SPD-03: pairs by an index ------------------------------------------------------------------
def _old_pair_names(ctx: Any, ends: frozenset[str], group: list[Any]) -> tuple[Any, Any, Any]:
    """`_pair_names` of 6.43.1: every two wires at a connector through `name_pair` (the oracle)."""
    at: dict[str, dict[str, str]] = {c: {} for c in ends}
    for w in group:
        for cid, pid in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            sig = ctx.view.signal_of(cid, pid)
            if cid is not None and sig:
                at[cid][w.id] = sig
    found: dict[str, set[tuple[str, str]]] = {c: set() for c in ends}
    partners: dict[str, dict[str, int]] = {c: defaultdict(int) for c in ends}
    for c in ends:
        here = [w.id for w in group if w.id in at[c]]
        for i, a in enumerate(here):
            for b in here[i + 1 :]:
                if name_pair(at[c][a], at[c][b]) is not None:
                    found[c].add((a, b))
                    partners[c][a] += 1
                    partners[c][b] += 1
    return at, found, partners


ENDINGS = [e for row in PAIR_SUFFIXES for e in row]


def test_partner_name_is_the_one_name_that_name_pair_pairs() -> None:
    names = ["", "+", "-", "P", "N", "H", "L", "X", "TX", "CAN_", "A+", "AP", "PP", "NN", "HL"]
    names += [a + e for a in ("TX", "CAN_", "P", "D") for e in [*ENDINGS, "X", "p", "n"]]
    names = list(dict.fromkeys(names))
    for a in names:
        partners = [b for b in names if name_pair(a, b) is not None]
        want = partner_name(a) if a else None
        assert partners == ([want] if want is not None and want in names else [])
        if want is not None:
            assert name_pair(a, want) is not None


def _random_group(rng: random.Random) -> tuple[Any, frozenset[str], list[Any]]:
    bases = ["TX", "RX", "CLK", "CAN_", "D", "P", "", "SPW_DIN"]
    signals = [b + e for b in bases for e in [*ENDINGS, "", "X", "1"]]
    signals = [s for s in signals if s] + [None]
    labels: dict[tuple[str, str], str | None] = {}
    group = []
    for n in range(rng.randint(0, 40)):
        ends = []
        for c in ("J1", "J2"):
            pin = str(rng.randint(1, 30))
            labels.setdefault((c, pin), rng.choice(signals))
            ends.append((c, pin))
        if rng.random() < 0.1:
            ends[1] = (None, None)  # a loose end
        wid = f"W{rng.randint(1, 60) if rng.random() < 0.1 else n + 1}"  # now and then a double
        group.append(
            SimpleNamespace(
                id=wid,
                from_connector=ends[0][0],
                from_pin=ends[0][1],
                to_connector=ends[1][0],
                to_pin=ends[1][1],
            )
        )
    view = SimpleNamespace(signal_of=lambda c, p: labels.get((c, p)))
    return SimpleNamespace(view=view, signal_of=view.signal_of), frozenset(("J1", "J2")), group


def test_pairs_by_index_are_those_of_every_two_wires_on_random_groups() -> None:
    rng = random.Random(20270101)
    for _ in range(3000):
        ctx, ends, group = _random_group(rng)
        at, found, partners = _pair_names(ctx, ends, group)
        old_at, old_found, old_partners = _old_pair_names(ctx, ends, group)
        assert at == old_at
        assert found == old_found
        assert {c: dict(v) for c, v in partners.items()} == {
            c: dict(v) for c, v in old_partners.items()
        }


def test_a_wire_with_two_partners_counts_both_as_before() -> None:
    labels = {("J1", "1"): "TX+", ("J1", "2"): "TX-", ("J1", "3"): "TX-"}
    view = SimpleNamespace(signal_of=lambda c, p: labels.get((c, p)))
    group = [
        SimpleNamespace(id=f"W{k}", from_connector="J1", from_pin=str(k), to_connector="J2",
                        to_pin=str(k))
        for k in (1, 2, 3)
    ]  # fmt: skip
    ctx = SimpleNamespace(view=view, signal_of=view.signal_of)
    _, found, partners = _pair_names(ctx, frozenset(("J1", "J2")), group)
    assert found["J1"] == {("W1", "W2"), ("W1", "W3")}
    assert dict(partners["J1"]) == {"W1": 2, "W2": 1, "W3": 1}


@pytest.mark.parametrize("yml", sorted(FLATSAT.glob("*.yml")), ids=lambda p: p.stem)
def test_the_signal_of_each_pin_by_the_index_is_that_of_the_view(yml: Path) -> None:
    view = load_harness(yml)
    ctx = Ctx(view)
    asked = [(None, "1"), ("J1", None), ("NO-SUCH", "1")]
    for cid, c in view.harness.connectors.items():
        asked += [(cid, pin_key(p)) for p in c.pins] + [(cid, "no-such-pin")]
    assert [ctx.signal_of(c, p) for c, p in asked] == [view.signal_of(c, p) for c, p in asked]
    assert any(ctx.signal_of(c, p) for c, p in asked)


# ---- SPD-04: the folder once for a run ----------------------------------------------------------
@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A generated project (block diagram, harnesses that implement its links and mate box
    connectors) and the flatsat example beside it."""
    sys.path.insert(0, str(ROOT / "tests"))
    import project_generator as gen

    folder = tmp_path / "project"
    gen.write(folder, gen.Size(blocks=8, subsystems=2, harnesses=12, pairs=2, open=1))
    return folder


def _each(folder: Path) -> dict[str, Any]:
    """The rule report of each harness of `folder` on its own (no folder run), as JSON."""
    conf = folder / "config" if (folder / "config").is_dir() else None
    return {
        p.name: run_drc(load_harness(p, None, conf)).to_dict() for p in sorted(folder.glob("*.yml"))
    }


def _count_reads(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    reads: dict[str, int] = defaultdict(int)
    real = dr.read_utf8

    def counted(path: Path, error: type[ValueError]) -> str:
        reads[Path(path).name] += 1
        return real(path, error)

    monkeypatch.setattr(dr, "read_utf8", counted)
    return reads


@pytest.mark.parametrize("which", ["project", "flatsat"])
def test_the_status_table_reads_each_other_harness_once_with_the_same_reports(
    which: str, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = project if which == "project" else shutil.copytree(FLATSAT, tmp_path / "flatsat")
    alone = _each(folder)
    reads = _count_reads(monkeypatch)
    reports: dict[str, Any] = {}
    read_status(folder, reports=reports)
    assert {k: r.to_dict() for k, r in reports.items()} == alone
    n = len(list(folder.glob("*.yml")))
    assert n >= 12 and reads, "the sibling rules ran"
    # each sidecar once for each of the readers (kind and ties, mates, the .yml connectors), not
    # once for each harness whose rules ran
    assert max(reads.values()) <= 3, dict(reads)


def test_the_values_to_fill_in_read_each_other_harness_once(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads = _count_reads(monkeypatch)
    read_open_values(project)
    assert reads and max(reads.values()) <= 3, dict(reads)


def test_the_project_report_reads_each_other_harness_once(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.project_report import read_report

    reads = _count_reads(monkeypatch)
    read_report(project)
    assert reads and max(reads.values()) <= 3, dict(reads)


def test_export_project_reads_each_other_harness_once_and_writes_the_same_rule_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sys.path.insert(0, str(ROOT / "tests"))
    import project_generator as gen

    from hds.cli import main

    folder = tmp_path / "small"
    gen.write(folder, gen.Size(blocks=4, subsystems=1, harnesses=7, pairs=1, open=0))
    alone = _each(folder)
    reads = _count_reads(monkeypatch)
    assert main(["export", "--project", str(folder), "--strict"]) in (0, 1)
    capsys.readouterr()
    assert reads and max(reads.values()) <= 3, dict(reads)  # 6 others: 6 reads each before
    written = {
        p.name.replace(".drc.json", ".yml"): json.loads(p.read_text(encoding="utf-8"))
        for p in folder.glob("*.drc.json")
    }
    assert written == alone


def test_outside_a_folder_run_each_harness_reads_the_others_again(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads = _count_reads(monkeypatch)
    _each(project)
    assert max(reads.values()) > 3  # the Workbench's own rules see each edit at once


def test_an_edit_after_a_folder_run_is_seen_by_the_next_one(project: Path) -> None:
    """A sidecar that changes between two runs: the second run reads it again (a second
    harness of the same kind now implements the same links: claimed twice)."""
    ymls = sorted(project.glob("*.yml"))
    conf = project / "config"
    with folder_run():
        before = {p.name: run_drc(load_harness(p, None, conf)).to_dict() for p in ymls}
    side = next(
        p.with_suffix(".meta.yaml")
        for p in ymls
        if "implements:" in p.with_suffix(".meta.yaml").read_text(encoding="utf-8")
    )
    claimed = load_harness(side.with_name(side.name.replace(".meta.yaml", ".yml")))
    mine = side.read_text(encoding="utf-8")
    other = next(  # not of its inline chain: those implement a link together
        p
        for p in ymls
        if p.stem != claimed.name
        and claimed.name not in p.with_suffix(".meta.yaml").read_text(encoding="utf-8")
        and p.stem not in mine
    )
    other_side = other.with_suffix(".meta.yaml")
    data = yaml.safe_load(other_side.read_text(encoding="utf-8"))
    data["harness"]["implements"] = list(claimed.meta.harness.implements)
    data["harness"]["kind"] = claimed.meta.harness.kind
    other_side.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    with folder_run():
        after = run_drc(load_harness(project / f"{claimed.name}.yml", None, conf)).to_dict()
    assert after == _each(project)[f"{claimed.name}.yml"]
    assert " both implement " in json.dumps(after)  # claimed twice
    assert " both implement " not in json.dumps(before[f"{claimed.name}.yml"])


def test_a_folder_run_is_per_thread_and_nests(project: Path) -> None:
    import threading

    seen: list[object] = []
    with folder_run():
        outer = dr._RUN.get()
        with folder_run():
            assert dr._RUN.get() is outer  # the outer run counts
        t = threading.Thread(target=lambda: seen.append(dr._RUN.get()))
        t.start()
        t.join()
    assert seen == [None] and dr._RUN.get() is None


# ---- SPD-05: the rules once for an export -------------------------------------------------------
def _counted_runs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str | None, bool]]:
    runs: list[tuple[str | None, bool]] = []
    real = drc._run_drc

    def counted(view: Any, paper: str | None, drawing: bool) -> Any:
        runs.append((paper, drawing))
        return real(view, paper, drawing)

    monkeypatch.setattr(drc, "_run_drc", counted)
    return runs


@pytest.mark.parametrize(
    ("pdf", "paper", "runs"), [(False, "A3", 1), (True, "A3", 1), (True, "A1", 2)]
)
def test_one_export_runs_the_rules_once_for_each_paper(
    pdf: bool,
    paper: str,
    runs: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = shutil.copytree(FLATSAT, tmp_path / "flatsat")
    yml = folder / "W101.yml"
    counted = _counted_runs(monkeypatch)
    result = export_harness(
        yml, tmp_path / "out", config_dir=folder / "config", force=True, pdf=pdf, paper=paper
    )
    assert not result.failed and not result.plan_problems
    assert len(counted) == runs, counted
    written = json.loads((tmp_path / "out" / "W101.drc.json").read_text(encoding="utf-8"))
    view = load_harness(yml, None, folder / "config")
    assert written == run_drc(view, paper if pdf else None).to_dict()


def test_rules_once_gives_each_caller_its_own_copy_of_one_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = load_harness(FLATSAT / "W101.yml", None, FLATSAT / "config")
    counted = _counted_runs(monkeypatch)
    with rules_once():
        first = run_drc(view)
        first.not_checked.clear()
        second = run_drc(snapshot(view))  # the plan's snapshot of the same view
        third = run_drc(view, "A3")  # the default paper
        other = run_drc(view, "A0")
        undrawn = run_drc(view, drawing=False)
    assert counted == [(None, True), ("A0", True), (None, False)]
    assert second.not_checked and second.to_dict() == third.to_dict() == run_drc(view).to_dict()
    assert other.to_dict()["harness"] == undrawn.to_dict()["harness"] == "W101"
    assert drc._ONCE.get() is None
