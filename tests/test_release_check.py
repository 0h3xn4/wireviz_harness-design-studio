# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The release readiness check (roadmap R2, decision D-R2; intent of REQ-CC-04, CC-06, CC-07,
CC-10): `drc --release` and `export --release` give code 1 while a blocker is open. Blockers are
an open error, a placeholder config file, `part-unapproved`, `wire-end-open` and
`connector-check-stale`; a waiver with a written reason clears a warning or a placeholder. The
check stores nothing. EXAMPLE values only."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_drc_support import reviewed

from hds.adapter import load_harness
from hds.cli import main
from hds.config import OUTPUT_FILES
from hds.drc import run_drc
from hds.drc.release import BLOCKING_RULES, MISSING, PLACEHOLDER, release_check
from hds.meta import MetaError

FIX = Path(__file__).parent / "fixtures"
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

# Two connectors, one wire J1:1 - J2:1 and a flying lead from J1:2 (an open wire end).
YML = """\
connectors:
  J1: {pins: [1, 2], pinlabels: [PWR, SIG]}
  J2: {pins: [1, 2], pinlabels: [PWR, SIG]}
cables:
  W1: {wirecount: 1, colors: [RD], gauge: 0.5 mm2, length: 1, length_unit: m}
  W2: {wirecount: 1, colors: [BK], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - J1: [1]
    - W1: [1]
    - J2: [1]
  - - J1: [2]
    - W2: [1]
"""
CLOSED = YML + "    - J2: [2]\n"
OPEN_END = "W2:1"
REASON = "Flying lead, terminated at integration (EXAMPLE)"
# a config folder with each file that the outputs read, reviewed and without values
FULL = reviewed(**{name: {} for name in OUTPUT_FILES})


def harness(
    tmp_path: Path,
    yml: str = YML,
    meta: dict[str, Any] | None = None,
    config: dict[str, dict[str, Any]] | None = FULL,
) -> list[str]:
    """Write the harness, its sidecar and its config folder (None: no folder); return the CLI
    arguments."""
    path = tmp_path / "harness.yml"
    path.write_text(yml, encoding="utf-8")
    (tmp_path / "harness.meta.yaml").write_text(yaml.safe_dump(meta or {}), encoding="utf-8")
    args = [str(path)]
    if config is not None:
        folder = tmp_path / "config"
        folder.mkdir(exist_ok=True)
        for name, data in config.items():
            (folder / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
        args += ["--config", str(folder)]
    return args


def check(tmp_path: Path, **kw: Any) -> Any:
    args = harness(tmp_path, **kw)
    config = Path(args[2]) if len(args) > 1 else None
    view = load_harness(Path(args[0]), config_dir=config)
    return release_check(view, run_drc(view))


def blockers(rc: Any) -> list[tuple[str, str]]:
    return [(b.rule_id, b.target) for b in rc.blockers]


def waiver(rule_id: str, target: str, reason: str = REASON) -> dict[str, Any]:
    return {"waivers": [{"rule_id": rule_id, "target": target, "reason": reason}]}


# ---- the blocker list ---------------------------------------------------------------------------
def test_the_blocking_warnings_are_those_of_decision_d_r2() -> None:
    assert BLOCKING_RULES == ("part-unapproved", "wire-end-open", "connector-check-stale")


def test_a_closed_harness_with_its_config_has_no_blocker(tmp_path: Path) -> None:
    rc = check(tmp_path, yml=CLOSED)
    assert rc.ready and rc.blockers == []
    assert "no blocker" in rc.to_text()


def test_a_harness_without_a_config_folder_is_blocked_until_waived(tmp_path: Path) -> None:
    rc = check(tmp_path, yml=CLOSED, config=None)
    assert blockers(rc) == [(MISSING, "config")]
    assert rc.blockers[0].message.startswith("The harness has no config folder")
    rc = check(tmp_path, yml=CLOSED, config=None, meta=waiver(MISSING, "config"))
    assert rc.ready
    assert [(b.rule_id, b.target, b.reason) for b in rc.cleared] == [(MISSING, "config", REASON)]


def test_a_missing_config_file_blocks_and_a_waiver_clears_it(tmp_path: Path) -> None:
    config = {k: v for k, v in FULL.items() if k != "plan"}
    rc = check(tmp_path, yml=CLOSED, config=config)
    assert blockers(rc) == [(MISSING, "config/plan.json")]
    assert rc.blockers[0].message.startswith("config/plan.json does not exist")
    rc = check(tmp_path, yml=CLOSED, config=config, meta=waiver(MISSING, "config/plan.json"))
    assert rc.ready


def test_a_config_waiver_names_its_kind_of_blocker(tmp_path: Path) -> None:
    """A config-placeholder waiver does not clear a missing file, and the other way round."""
    rc = check(tmp_path, yml=CLOSED, config=None, meta=waiver(PLACEHOLDER, "config"))
    assert blockers(rc) == [(MISSING, "config")]
    [ig] = rc.ignored_waivers
    assert ig.waiver.rule_id == PLACEHOLDER


def test_an_open_wire_end_blocks_and_a_waiver_with_a_reason_clears_it(tmp_path: Path) -> None:
    rc = check(tmp_path)
    assert blockers(rc) == [("wire-end-open", OPEN_END)]
    assert not rc.ready
    rc = check(tmp_path, meta=waiver("wire-end-open", OPEN_END))
    assert rc.ready and rc.blockers == []
    [(cleared, reason)] = [(b.rule_id, b.reason) for b in rc.cleared]
    assert (cleared, reason) == ("wire-end-open", REASON)
    assert REASON in rc.to_text()


def test_an_open_error_blocks_and_cannot_be_waived(tmp_path: Path) -> None:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    meta = tmp_path / "bench.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    meta.write_text(text.replace('"1": {direction: in, level: 28V', '"1": {direction: out, '
                                 'level: 28V'), encoding="utf-8")  # fmt: skip
    view = load_harness(tmp_path / "bench.yml")  # no config folder: one more blocker
    report = run_drc(view)
    assert report.errors
    rc = release_check(view, report)
    assert {(f.rule_id, f.target) for f in report.errors} <= set(blockers(rc))
    assert all(b.severity == "error" for b in rc.blockers if b.rule_id == "wire-direction")


def test_an_unapproved_or_example_part_blocks(tmp_path: Path) -> None:
    parts = {"parts": {"CONN-A": {"approval": "approved"},
                       "EX-1": {"approval": "approved", "unverified": True}}}  # fmt: skip
    meta = {"connectors": {"J1": {"part_id": "CONN-A"}, "J2": {"part_id": "EX-1"}}}
    rc = check(tmp_path, yml=CLOSED, meta=meta, config={**FULL, **reviewed(parts=parts)})
    assert blockers(rc) == [("part-unapproved", "EX-1")]


def test_each_blocker_needs_its_own_written_reason(tmp_path: Path) -> None:
    """REQ-CC-07 and REQ-CC-10 of 5.3: a waiver of an unapproved part clears that part only, not
    an open wire end (and the other way round); a waiver without a written reason is refused."""
    parts = {"parts": {"EX-1": {"approval": "approved", "unverified": True}}}
    config = {**FULL, **reviewed(parts=parts)}
    connectors = {"connectors": {"J1": {"part_id": "EX-1"}}}
    rc = check(tmp_path, meta=connectors, config=config)
    assert set(blockers(rc)) == {("part-unapproved", "EX-1"), ("wire-end-open", OPEN_END)}
    part_waiver = {**connectors, **waiver("part-unapproved", "EX-1")}
    rc = check(tmp_path, meta=part_waiver, config=config)
    assert blockers(rc) == [("wire-end-open", OPEN_END)]  # the part reason does not cover it
    assert [(b.rule_id, b.reason) for b in rc.cleared] == [("part-unapproved", REASON)]
    end_waiver = waiver("wire-end-open", OPEN_END)["waivers"]
    both = {**connectors, "waivers": [*part_waiver["waivers"], *end_waiver]}
    assert check(tmp_path, meta=both, config=config).ready
    no_reason = {**connectors, **waiver("part-unapproved", "EX-1", reason=" ")}
    with pytest.raises(MetaError, match="needs a written reason"):
        check(tmp_path, meta=no_reason, config=config)


def test_a_stale_connector_check_blocks(tmp_path: Path) -> None:
    meta = {"connectors": {"J1": {"checked_by": "A. Person", "checked_on": "2026-12-01",
                                  "checked_sha256": "0" * 64}}}  # fmt: skip
    rc = check(tmp_path, yml=CLOSED, meta=meta)
    assert blockers(rc) == [("connector-check-stale", "J1")]


def test_other_warnings_do_not_block(tmp_path: Path) -> None:
    args = harness(tmp_path, yml=CLOSED)
    view = load_harness(Path(args[0]), config_dir=Path(args[2]))
    report = run_drc(view)
    assert report.warnings  # part-number-missing, for example
    assert release_check(view, report).blockers == []


def test_a_placeholder_config_file_blocks_and_a_waiver_clears_it(tmp_path: Path) -> None:
    config = {**FULL, "derating": {"placeholder": True}}
    rc = check(tmp_path, yml=CLOSED, config=config)
    assert blockers(rc) == [(PLACEHOLDER, "config/derating.json")]
    [b] = rc.blockers
    assert b.message.startswith("config/derating.json is a placeholder")
    assert "the tool uses none of its values" in b.message
    rc = check(tmp_path, yml=CLOSED, config=config,
               meta=waiver(PLACEHOLDER, "config/derating.json"))  # fmt: skip
    assert rc.ready
    assert [(b.target, b.reason) for b in rc.cleared] == [("config/derating.json", REASON)]


def test_a_placeholder_waiver_is_no_rule_waiver(tmp_path: Path) -> None:
    """The design rule report does not list a placeholder waiver as one without effect; the
    release check lists it when the file is not a placeholder."""
    meta = waiver(PLACEHOLDER, "config/derating.json")
    args = harness(tmp_path, yml=CLOSED, meta=meta)
    view = load_harness(Path(args[0]), config_dir=Path(args[2]))
    report = run_drc(view)
    assert report.ignored_waivers == []
    rc = release_check(view, report)
    assert rc.ready
    [ig] = rc.ignored_waivers
    assert ig.waiver.target == "config/derating.json" and "not a placeholder" in ig.why


def test_the_check_is_json_ready_and_stable(tmp_path: Path) -> None:
    rc = check(tmp_path)
    d = rc.to_dict()
    assert d["ready"] is False
    assert d["blockers"] == [b.to_dict() for b in rc.blockers]
    assert d["blockers"][0]["rule_id"] == "wire-end-open"
    assert check(tmp_path).to_dict() == d


# ---- drc --release ------------------------------------------------------------------------------
def test_drc_without_release_is_unchanged(tmp_path: Path, capsys: Any) -> None:
    args = harness(tmp_path)
    assert main(["drc", *args]) == 0  # wire-end-open is a warning
    out = capsys.readouterr().out
    assert "Release check" not in out
    assert main(["drc", *args, "--json"]) == 0
    assert "release" not in json.loads(capsys.readouterr().out)


def test_drc_release_gives_1_while_a_blocker_is_open(tmp_path: Path, capsys: Any) -> None:
    args = harness(tmp_path)
    assert main(["drc", *args, "--release"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("Design rule check of harness")
    assert "Release check of harness: 1 blocker" in out
    assert f"wire-end-open {OPEN_END}" in out
    assert main(["drc", *args, "--release", "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["release"]["ready"] is False
    assert [b["target"] for b in data["release"]["blockers"]] == [OPEN_END]


def test_drc_release_gives_0_when_every_blocker_is_cleared(tmp_path: Path, capsys: Any) -> None:
    args = harness(tmp_path, meta=waiver("wire-end-open", OPEN_END))
    assert main(["drc", *args, "--release"]) == 0
    assert "Release check of harness: no blocker" in capsys.readouterr().out


def test_drc_release_writes_nothing(tmp_path: Path) -> None:
    args = harness(tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    main(["drc", *args, "--release"])
    after = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert after == before


@pytest.mark.parametrize(
    "extra",
    [["--since", "HEAD"], ["--release", "--connector-hash", "J1"]],
)
def test_drc_release_wrong_use_is_2(tmp_path: Path, extra: list[str]) -> None:
    assert main(["drc", *harness(tmp_path), *extra]) == 2


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid",
         "-c", "commit.gpgsign=false", "-C", str(repo), *args],
        check=True,
        capture_output=True,
    )  # fmt: skip


@needs_git
def test_drc_release_since_prints_the_changes_since_a_revision(tmp_path: Path, capsys: Any) -> None:
    args = harness(tmp_path, yml=CLOSED)
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "baseline")
    git(tmp_path, "tag", "v1")
    Path(args[0]).write_text(CLOSED.replace("length: 1,", "length: 2,", 1), encoding="utf-8")
    assert main(["drc", *args, "--release", "--since", "v1"]) == 0
    out = capsys.readouterr().out
    assert "Changes since v1:" in out
    assert "0 added, 0 removed, 1 changed" in out
    assert main(["drc", *args, "--release", "--since", "v1", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["since"]["counts"]["changed"] == 1
    assert main(["drc", *args, "--release", "--since", "no-such-rev"]) == 2


# ---- export --release ---------------------------------------------------------------------------
@needs_dot
def test_export_release_makes_the_outputs_and_gives_1_on_a_blocker(
    tmp_path: Path, capsys: Any
) -> None:
    args = harness(tmp_path)
    out_dir = tmp_path / "out"
    assert main(["export", *args, "-o", str(out_dir)]) == 0
    capsys.readouterr()
    drc_txt = (out_dir / "harness.drc.txt").read_text(encoding="utf-8")
    assert main(["export", *args, "-o", str(out_dir), "--release"]) == 1
    err = capsys.readouterr().err
    assert "release check: 1 blocker" in err
    assert f"wire-end-open {OPEN_END}" in err
    assert (out_dir / "harness.drc.txt").read_text(encoding="utf-8") == drc_txt  # nothing added
    assert main(["export", *args, "-o", str(out_dir), "--check", "--release"]) == 2


@needs_dot
def test_export_release_gives_0_without_a_blocker(tmp_path: Path, capsys: Any) -> None:
    args = harness(tmp_path, meta=waiver("wire-end-open", OPEN_END))
    assert main(["export", *args, "-o", str(tmp_path / "out"), "--strict", "--release"]) == 0
    assert "release check" not in capsys.readouterr().err
