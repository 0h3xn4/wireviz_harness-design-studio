# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The independent verifier of the harness plan (`hds.ods.verify`): a plan as written passes; a
plan changed after writing, or checked against another harness, does not."""

from __future__ import annotations

import ast
import io
import re
import zipfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from hds.adapter import HarnessView, load_harness, view_of
from hds.meta import ConnectorMeta
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.verify.checking import _check

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "tests" / "fixtures" / "bench.yml"
EXAMPLES = [
    BENCH,
    ROOT / "examples" / "ex01.yml",
    ROOT / "examples" / "demo02.yml",
    ROOT / "examples" / "ex13.yml",
    ROOT / "examples" / "ex08.yml",
    ROOT / "tutorial" / "tutorial08.yml",
]


@pytest.fixture(scope="module")
def bench() -> HarnessView:
    return load_harness(BENCH)


@pytest.fixture()
def plan(bench: HarnessView, tmp_path: Path) -> Path:
    return write_plan(bench, tmp_path / "bench_plan.ods")


def rewrite(path: Path, name: str, change: Callable[[str], str]) -> None:
    """Change one entry of the package and keep the rest as it is."""
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for info, data in items:
            if info.filename == name:
                new = change(data.decode("utf-8"))
                assert new != data.decode("utf-8"), "the tamper changed nothing"
                data = new.encode("utf-8")
            z.writestr(info, data)
    path.write_bytes(out.getvalue())


def sub(pattern: str, repl: str, count: int = 1) -> Callable[[str], str]:
    return lambda s: re.sub(pattern, repl, s, count=count)


# ---- positive ---------------------------------------------------------------------------------


@pytest.mark.parametrize("yml", EXAMPLES, ids=lambda p: p.stem)
def test_a_plan_as_written_passes(yml: Path, tmp_path: Path) -> None:
    view = load_harness(yml)
    assert verify_plan(write_plan(view, tmp_path / "plan.ods"), view) == []


def test_a_plan_from_a_harness_in_memory_passes(tmp_path: Path) -> None:
    view = view_of(
        {
            "connectors": {"A": {"pincount": 3}, "B": {"pincount": 3, "pinlabels": ["x", "y"]}},
            "cables": {"W": {"wirecount": 2}},
            "connections": [[{"A": [1, 2]}, {"W": [1, 2]}, {"B": [1, 2]}]],
        }
    )
    assert verify_plan(write_plan(view, tmp_path / "m.ods"), view) == []


# ---- negative: the cells ------------------------------------------------------------------------


def test_a_changed_value_is_found(plan: Path, bench: HarnessView) -> None:
    rewrite(plan, "content.xml", sub(r">WIRE-EX-01<", ">WIRE-EX-99<", count=0))
    problems = verify_plan(plan, bench)
    assert any("Production" in p and "WIRE-EX-01" in p and "WIRE-EX-99" in p for p in problems)


def test_an_invented_value_in_place_of_to_fill_in_is_found(plan: Path, bench: HarnessView) -> None:
    rewrite(plan, "content.xml", sub(rf">{TO_FILL}<", ">0.5 mm<"))
    problems = verify_plan(plan, bench)
    assert any(f"expected '{TO_FILL}', found '0.5 mm'" in p for p in problems)


def test_a_number_written_as_text_is_found(plan: Path, bench: HarnessView) -> None:
    rewrite(
        plan,
        "content.xml",
        sub(
            r'office:value-type="float" office:value="1.2"><text:p>1.2</text:p>',
            'office:value-type="string"><text:p>1.2</text:p>',
            count=0,
        ),
    )
    assert any("expected 1.2, found '1.2'" in p for p in verify_plan(plan, bench))


def test_a_missing_wire_row_is_found(plan: Path, bench: HarnessView) -> None:
    def drop(s: str) -> str:
        test = s[s.index('table:name="Test"') :]
        row = re.search(
            r"<table:table-row>(?:(?!</table:table-row>).)*>C1:2<.*?</table:table-row>", test
        )
        assert row is not None
        return s.replace(row.group(0), "", 1)

    rewrite(plan, "content.xml", drop)
    problems = verify_plan(plan, bench)
    assert "Test: pin J2.4 of wire C1:2 is in no test" in problems


def test_an_extra_cell_is_found(plan: Path, bench: HarnessView) -> None:
    extra = '<table:table-cell office:value-type="string"><text:p>EXTRA</text:p></table:table-cell>'
    rewrite(
        plan,
        "content.xml",
        sub(r"(<text:p>bench · Production</text:p></table:table-cell>)", r"\1" + extra),
    )
    assert "Production B1: holds 'EXTRA', where the plan has nothing" in verify_plan(plan, bench)


def test_renamed_or_reordered_sheets_are_found(plan: Path, bench: HarnessView) -> None:
    rewrite(plan, "content.xml", sub(r'table:name="BOM"', 'table:name="Parts"'))
    want = (
        "not Cover, Change_Register, bench, Notes, CON_OBC (EXAMPLE)-J5, Start here, Production, "
        "Pin matrix, Cut list, BOM, Budget, Pinout, Labels, Test, Review, Provenance"
    )
    assert any(want in p for p in verify_plan(plan, bench))


def test_a_plan_of_another_harness_is_found(plan: Path, bench: HarnessView) -> None:
    meta = replace(bench.meta, connectors=dict(bench.meta.connectors))
    meta.connectors["J2"] = ConnectorMeta(part_id="CONN-EX-02", length_to="face")
    other = replace(bench, meta=meta)
    problems = _check(plan, other)  # every problem, not the first 50
    assert any("length to: face" in p for p in problems)
    assert any(f"expected 'face', found '{TO_FILL}'" in p for p in problems)


def test_the_messages_are_capped(plan: Path) -> None:
    other = load_harness(ROOT / "examples" / "demo02.yml")
    problems = verify_plan(plan, other)
    assert len(problems) == 51 and problems[-1].startswith("... and ")


# ---- negative: settings, search boxes, print set-up ----------------------------------------


@pytest.mark.parametrize(
    "change, message",
    [
        (sub(r"<table:calculation-settings[^>]*/>", ""), "use-regular-expressions=false"),
        (sub(r'table:use-wildcards="false"', 'table:use-wildcards="true"'), "use-wildcards=false"),
        (sub(r'table:use-regular-expressions="false"', ""), "use-regular-expressions=false"),
        (sub(r"<style:map [^>]*/>", "", count=0), "lack the search format"),
        (sub(r"ISNUMBER\(SEARCH", "ISNUMBER(FIND", count=0), "lack the search format"),
        (
            sub(r"</?table:table-header-rows>", "", count=2),
            "repeats no rows on every printed page",
        ),
        (
            sub(r"Production\.A1:Production\.P\d+", "Production.A1:Production.C3"),
            "prints the range",
        ),
    ],
)
def test_content_tampering_is_found(
    plan: Path, bench: HarnessView, change: Callable[[str], str], message: str
) -> None:
    rewrite(plan, "content.xml", change)
    assert any(message in p for p in verify_plan(plan, bench)), verify_plan(plan, bench)


@pytest.mark.parametrize(
    "change, message",
    [
        (sub(r'style:scale-to="100%"', 'style:scale-to="50%"'), "prints at 50%, not 100%"),
        (sub(r'style:scale-to="100%"', 'style:scale-to-pages="1"'), "is fitted to pages"),
        (sub(r'style:print-orientation="landscape"', 'style:print-orientation="portrait"'),
         "not A4 landscape"),
        (sub(r'fo:page-width="297mm"', 'fo:page-width="420mm"'), "not A4 landscape"),
    ],
)  # fmt: skip
def test_print_set_up_tampering_is_found(
    plan: Path, bench: HarnessView, change: Callable[[str], str], message: str
) -> None:
    rewrite(plan, "styles.xml", change)
    assert any(message in p for p in verify_plan(plan, bench)), verify_plan(plan, bench)


def test_a_column_width_changed_changes_the_scale(plan: Path, bench: HarnessView) -> None:
    rewrite(plan, "content.xml", sub(r'style:column-width="14mm"', 'style:column-width="140mm"'))
    assert any("not 6" in p and "one page wide" in p for p in verify_plan(plan, bench))


# ---- negative: the package ----------------------------------------------------------------------


def test_a_compressed_or_misplaced_mimetype_is_found(plan: Path, bench: HarnessView) -> None:
    with zipfile.ZipFile(plan) as z:
        items = [(i.filename, z.read(i.filename)) for i in z.infolist()]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in reversed(items):
            z.writestr(name, data)
    plan.write_bytes(out.getvalue())
    problems = verify_plan(plan, bench)
    assert "package: mimetype is not the first entry" in problems
    assert "package: mimetype is compressed; it must be stored" in problems


def test_a_file_that_is_no_zip_is_found(tmp_path: Path, bench: HarnessView) -> None:
    bad = tmp_path / "bad.ods"
    bad.write_bytes(b"not a zip")
    assert any("not a readable zip" in p for p in verify_plan(bad, bench))
    missing = verify_plan(tmp_path / "missing.ods", bench)
    assert missing == ["the plan cannot be read (FileNotFoundError)"]


def test_an_entity_declaration_is_refused(plan: Path, bench: HarnessView) -> None:
    rewrite(
        plan,
        "content.xml",
        lambda s: s.replace(
            '<?xml version="1.0" encoding="UTF-8"?>\n',
            '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE x [<!ENTITY e "boom">]>',
        ),
    )
    assert any("content.xml cannot be read as safe XML" in p for p in verify_plan(plan, bench))


def test_a_manifest_that_lists_other_entries_is_found(plan: Path, bench: HarnessView) -> None:
    rewrite(plan, "META-INF/manifest.xml", sub(r'"meta.xml"', '"other.xml"'))
    assert any(p.startswith("manifest:") for p in verify_plan(plan, bench))


# ---- independence -------------------------------------------------------------------------------


def test_the_verifier_imports_nothing_of_the_writer() -> None:
    files = sorted((ROOT / "src" / "hds" / "ods" / "verify").glob("*.py"))  # the package (R108)
    assert len(files) > 1
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules = {
            n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module
        } | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not {m for m in modules if m.startswith(("hds.ods.plan", "hds.ods.odf"))}, path
        assert not any(isinstance(n, ast.ImportFrom) and n.level for n in ast.walk(tree)), path


def test_the_5_3_check_imports_nothing_of_the_writer_or_the_layout() -> None:
    """The package hds.ods.verify53 (R120) states the 5.3 sheets again on its own: none of its
    modules imports the writer, the plan or the 5.3 layout, or the shared rule of the two ends."""
    files = sorted((ROOT / "src" / "hds" / "ods" / "verify53").glob("*.py"))
    assert len(files) > 1
    writer = ("hds.ods.plan", "hds.ods.layout53", "hds.ods.odf", "hds.harness_sides")
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules = {
            n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module
        } | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not {m for m in modules if m.startswith(writer)}, path
        assert not any(isinstance(n, ast.ImportFrom) and n.level for n in ast.walk(tree)), path
