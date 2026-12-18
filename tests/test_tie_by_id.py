# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Tie by id (roadmap R54, HF2-10): the harnesses that the block diagram ties to their planned
interfaces by interface name only get `harness.implements` in their sidecars, after the list,
so that a renamed link or a typo no longer unties them (`hds.block_tie`, `blocks verify --tie`).
A harness that the names do not tie without doubt (two links of the same name, a link counted
without a name, a tie that the rule interface-tie would refuse) is listed and left. The sidecar
keeps its comments and its layout. EXAMPLE data only (a copy of the flatsat example)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from hds import project_rename
from hds.block_tie import offer_ties, with_implements
from hds.block_verify import verify
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.connection_list import load_views
from hds.meta import load_meta, meta_from_text

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
TIES = re.compile(r"implements: \[([^\]]*)\]")


def _untie(folder: Path) -> dict[str, tuple[str, ...]]:
    """Remove `implements` from each sidecar of the folder (as for harnesses imported from a
    tool). Returns what each held, by harness file name."""
    held: dict[str, tuple[str, ...]] = {}
    for f in sorted(folder.glob("*.meta.yaml")):
        text = f.read_text(encoding="utf-8")
        m = TIES.search(text)
        if m is None:
            continue
        held[f.name.replace(".meta.yaml", ".yml")] = tuple(m.group(1).split(", "))
        f.write_text(re.sub(r"\n  implements: \[[^\]]*\]", "", text), encoding="utf-8")
    return held


@pytest.fixture
def untied(tmp_path: Path) -> tuple[Path, dict[str, tuple[str, ...]]]:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder, _untie(folder)


def _offer(folder: Path):  # type: ignore[no-untyped-def]
    return offer_ties(folder, load_blocks(folder / FILE_NAME), load_views(folder))


def test_the_offer_ties_each_harness_to_the_links_its_names_tie_it_to(
    untied: tuple[Path, dict[str, tuple[str, ...]]],
) -> None:
    folder, held = untied
    assert held  # the flatsat ties every harness by id
    offer = _offer(folder)
    assert {t.harness: t.ids for t in offer.ties} == held
    assert offer.left == []
    assert offer.lines[0] == "W101.meta.yaml: harness.implements [IF-1, IF-2]"
    assert all(c.key == "implements" and c.old == "" for c in offer.plan.changes)


def test_writing_the_ties_keeps_the_comments_and_changes_one_line(
    untied: tuple[Path, dict[str, tuple[str, ...]]],
) -> None:
    folder, held = untied
    before = (folder / "W104.meta.yaml").read_text(encoding="utf-8")
    offer = _offer(folder)
    written = project_rename.apply(offer.plan)
    assert len(written) == len(held)
    after = (folder / "W104.meta.yaml").read_text(encoding="utf-8")
    assert after.splitlines()[0].startswith("# EXAMPLE")
    added = [line for line in after.splitlines() if line not in before.splitlines()]
    assert added == ["  implements: [IF-6, IF-7]"]
    assert (folder / "W104.meta.yaml.bak").read_text(encoding="utf-8") == before
    assert load_meta(folder / "W104.meta.yaml").harness.implements == ("IF-6", "IF-7")
    # now tied by id: nothing more to offer, and the state of each link is the same
    assert _offer(folder).ties == []
    result = verify(load_blocks(folder / FILE_NAME), load_views(folder))
    assert result.counts() == (16, 0) and result.errors == ()


def test_a_tie_by_id_survives_a_link_rename(
    untied: tuple[Path, dict[str, tuple[str, ...]]],
) -> None:
    """The point of the tie (HF2-10): a link renamed in the diagram stays built."""
    folder, _held = untied
    blocks = folder / FILE_NAME
    renamed = blocks.read_text(encoding="utf-8").replace("name: CAN bus", "name: CAN bus nominal")
    project_rename.apply(_offer(folder).plan)
    blocks.write_text(renamed, encoding="utf-8")
    result = verify(load_blocks(blocks), load_views(folder))
    assert result.planned_of("IF-6").harnesses == ("W104.yml",)  # type: ignore[union-attr]


def test_undo_writes_back_only_what_still_holds_the_tie(
    untied: tuple[Path, dict[str, tuple[str, ...]]],
) -> None:
    folder, _held = untied
    plan = _offer(folder).plan
    project_rename.apply(plan)
    w101, w102 = folder / "W101.meta.yaml", folder / "W102.meta.yaml"
    saved = w102.read_text(encoding="utf-8") + "# saved since\n"
    w102.write_text(saved, encoding="utf-8")
    done, left = project_rename.undo(plan)
    assert w101 in done and left == [w102]
    assert load_meta(w101).harness.implements == ()
    assert w102.read_text(encoding="utf-8") == saved  # left as it is


def test_two_links_of_the_same_name_are_left_to_the_person(
    untied: tuple[Path, dict[str, tuple[str, ...]]],
) -> None:
    folder, _held = untied
    blocks = folder / FILE_NAME
    text = blocks.read_text(encoding="utf-8")
    twin = "- {id: IF-99, from: OBC, to: TRX, name: RS422 TM/TC, type: data}\n"
    blocks.write_text(text.rstrip("\n") + "\n" + twin, encoding="utf-8")
    assert load_blocks(blocks).interface("IF-99") is not None
    offer = _offer(folder)
    left = {x.harness: x.why for x in offer.left}
    assert "W105.yml" in left and "IF-8 and IF-99" in left["W105.yml"]
    assert "W105.yml" not in {t.harness for t in offer.ties}


def test_a_link_counted_without_a_name_is_left(
    untied: tuple[Path, dict[str, tuple[str, ...]]],
) -> None:
    folder, _held = untied
    side = folder / "W107.meta.yaml"
    side.write_text(
        side.read_text("utf-8").replace("\n    interface: SpaceWire", ""),
        encoding="utf-8",
    )
    assert "interface:" not in side.read_text(encoding="utf-8")
    offer = _offer(folder)
    left = {x.harness: x.why for x in offer.left}
    assert "one open link of the pair" in left["W107.yml"]


def test_a_tie_that_the_rule_would_refuse_is_left(
    untied: tuple[Path, dict[str, tuple[str, ...]]],
) -> None:
    """A harness whose kind is no model of both blocks would turn a warning into an error."""
    folder, _held = untied
    side = folder / "W105.meta.yaml"
    side.write_text(side.read_text("utf-8").replace("kind: Flatsat", "kind: QM"), "utf-8")
    left = {x.harness: x.why for x in _offer(folder).left}
    assert left["W105.yml"].startswith("a tie by id would not hold:")


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("harness:\n  label: W1\n", "harness:\n  implements: [IF-1]\n  label: W1\n"),
        ("harness: {label: W1}\n", "harness: {implements: [IF-1], label: W1}\n"),
        ("harness: {}\n", "harness: {implements: [IF-1]}\n"),
        ("harness:\n  implements: []\n", "harness:\n  implements: [IF-1]\n"),
        (
            "# head\nconnectors:\n  J1: {mates_device: OBC}\n",
            "# head\nharness:\n  implements: [IF-1]\nconnectors:\n  J1: {mates_device: OBC}\n",
        ),
        ("# only a comment\n", "# only a comment\nharness:\n  implements: [IF-1]\n"),
        ("# head\nharness:\n", "# head\nharness:\n  implements:\n  - IF-1\n"),  # a save's form
    ],
)
def test_the_implements_line_goes_into_any_form_of_sidecar(text: str, want: str) -> None:
    path = Path("W1.meta.yaml")
    got = with_implements(path, text, ["IF-1"])
    assert got == want
    assert meta_from_text(path, got).harness.implements == ("IF-1",)


# ---- the command line -----------------------------------------------------------------------
def test_blocks_verify_tie_lists_first_and_writes_with_a_bak(
    untied: tuple[Path, dict[str, tuple[str, ...]]], capsys: pytest.CaptureFixture[str]
) -> None:
    folder, held = untied
    before = (folder / "W101.meta.yaml").read_text(encoding="utf-8")
    assert main(["blocks", "verify", str(folder), "--tie", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "tie by id:\n  W101.meta.yaml: harness.implements [IF-1, IF-2]" in out
    assert out.rstrip().endswith("dry run: nothing written")
    assert (folder / "W101.meta.yaml").read_text(encoding="utf-8") == before
    assert main(["blocks", "verify", str(folder), "--tie"]) == 0
    out = capsys.readouterr().out
    assert f"tied {len(held)} harnesses by id (each sidecar has a .bak copy)" in out
    assert load_meta(folder / "W101.meta.yaml").harness.implements == ("IF-1", "IF-2")
    assert main(["blocks", "verify", str(folder), "--tie"]) == 0
    assert "every harness is tied by id already" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("args", "why"),
    [(["--dry-run"], "--dry-run goes with --tie"), (["--tie", "--json"], "without --json")],
)
def test_blocks_verify_tie_refuses_a_wrong_use(
    untied: tuple[Path, dict[str, tuple[str, ...]]],
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    why: str,
) -> None:
    folder, _held = untied
    assert main(["blocks", "verify", str(folder), *args]) == 2
    assert why in capsys.readouterr().err
