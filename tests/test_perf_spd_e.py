# SPDX-FileCopyrightText: 2027 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The speed fixes of batch E of the speed audit of 6.43.1 (SPD-07, SPD-09, SPD-10, SPD-11,
SPD-14):

- SPD-07: an export of several harnesses (`export --project`, File > Export project) writes a few
  harnesses at the same time, in threads of the one program; the files, the lines and the count
  of second tries of a stopped `dot` (CHKH-02) are those of one harness after another;
- SPD-09: an `.ods` package is written part by part, piece by piece (the same bytes as the whole
  text at once); a long cell text is not kept by the cache of the writer; a project report empties
  the caches of cell texts when it is written;
- SPD-10: a save does not read the file before again when the save before read it already;
- SPD-11: the pin keys of a sidecar are judged on the nodes of the C parser when it read the text,
  with the same errors, lines and columns as on the nodes of the Python parser;
- SPD-14: after a save the Check gathers the links and sorts the pins of the saved harness only;
  the rows between two devices follow from the links of each harness, the same rows.

All values are EXAMPLE data."""

from __future__ import annotations

import io
import random
import shutil
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

import hds.project_export as pe
from hds.cli import main
from hds.meta import loading
from hds.meta.loading import meta_from_text
from hds.ods import fit, odf
from hds.ods.odf import Cell, Page, Sheet, Workbook, write_ods

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
needs_c = pytest.mark.skipif(loading._FAST is None, reason="PyYAML has no C parser here")


# ---- SPD-11: pin keys on the nodes of the C parser ---------------------------------------------
@needs_c
def test_a_clean_sidecar_with_pins_is_not_composed_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """A sidecar with pin data was read a second time by the pure-Python composer for its pin
    keys (110 ms for the 14 sidecars of the example, the C read 17 ms)."""
    composed: list[str] = []
    real = yaml.compose

    def spy(text: str, *args: Any, **kwargs: Any) -> Any:
        composed.append(text)
        return real(text, *args, **kwargs)

    monkeypatch.setattr(yaml, "compose", spy)
    sides = sorted(FLATSAT.glob("*.meta.yaml"))
    assert any("pins:" in p.read_text(encoding="utf-8") for p in sides)
    for path in sides:
        meta_from_text(path, path.read_text(encoding="utf-8"))
    assert composed == []


_KEYS = ["1", "01", '"1"', "'1'", "010", "0o10", "1_0", "10", "true", "null", "~", "1.0",
         "+1", "-1", "0x1", '"01"', "a", "é", '"é"', "2", "02", "0b1", "yes", "No", "1e0", ".5",
         '"10"']  # fmt: skip
_VALUES = ["x", "{}", "{role: gnd}", "[1, 2]", "null", '"ü text"']


def _sidecar(r: random.Random) -> str:
    lines = ["# sidecar ünïcode", 'notes: "ä"', "pins:"]
    for _ in range(r.randint(1, 3)):
        cid = r.choice(["J1", "X2", '"J 3"', "P1é"])
        if r.random() < 0.3:
            items = ", ".join(f"{r.choice(_KEYS)}: x" for _ in range(r.randint(1, 4)))
            lines.append(f"  {cid}: {{{items}}}")
        else:
            lines.append(f"  {cid}:")
            lines += [f"    {r.choice(_KEYS)}: {r.choice(_VALUES)}" for _ in range(r.randint(1, 5))]
    if r.random() < 0.2:
        lines.insert(0, "base: &b {signal: ä}")
    return "\n".join(lines) + "\n"


@needs_c
def test_pin_key_errors_on_the_c_nodes_are_those_of_the_python_nodes() -> None:
    """The same error text (file, line, column, the keys as written) or none, for random
    sidecars with keys that YAML reads as numbers, octal numbers, text, true and null."""
    r = random.Random(11)
    fast = errors = 0
    for _ in range(3000):
        text = _sidecar(r)
        python = loading._pin_key_error("x.meta.yaml", text)
        got: list[str | None] = []

        def judge(root: Any, got: list[str | None] = got) -> None:
            got.append(loading._pin_key_error_of("x.meta.yaml", root))

        data = loading._fast_load(text, judge)
        if data is loading._SLOW:
            continue
        fast += 1
        errors += python is not None
        assert got == [python], text
    assert fast > 1000 and errors > 100  # both kinds were met


def test_meta_from_text_gives_the_pin_key_error_as_before(tmp_path: Path) -> None:
    text = "pins:\n  J1:\n    01: {signal: A}\n    1: {signal: B}\n"
    path = tmp_path / "W1.meta.yaml"
    with pytest.raises(loading.MetaError) as err:
        meta_from_text(path, text)
    assert str(err.value) == loading._pin_key_error(path.name, text)
    assert "line 4, column 5" in str(err.value)


# ---- SPD-07: export project by threads ----------------------------------------------------------
def _item(k: int, folder: Path) -> Any:
    """A stand-in harness of `folder` (its output folder, which the run locks, V645-S-05)."""
    return SimpleNamespace(file=f"W{k:03d}.yml", stem=f"W{k:03d}", out_dir=folder, readable=True)


def test_export_items_uses_threads_and_gives_the_list_order(tmp_path: Path) -> None:
    """Before: one harness after another in one thread. The first harness ends only after the
    third ended (in another thread), yet its result comes first."""
    seen: list[str] = []
    third_done = threading.Event()
    waited: list[bool] = []

    def export(item: Any, **_kw: Any) -> Any:
        seen.append(threading.current_thread().name)
        if item.file == "W000.yml":
            waited.append(third_done.wait(timeout=30))
        if item.file == "W002.yml":
            third_done.set()
        return SimpleNamespace(item=item, result=None)

    items = [_item(k, tmp_path) for k in range(8)]
    got = list(pe.export_items(items, threads=3, export=export))
    assert waited == [True]
    assert [g.done.item for g in got] == items
    assert len(set(seen)) > 1 and all(name.startswith("hds-export") for name in seen)


def _serial_retries(stops: list[tuple[bool, bool]]) -> tuple[list[bool], list[bool]]:
    """The count of CHKH-02 one after another: for each harness whether it tries again and
    whether its drawing ends stopped (`stops`: stopped on the first try, on the second)."""
    twice, retries, stopped = 0, [], []
    for first, second in stops:
        retry = twice < pe.DOT_RETRY_HARNESSES
        end = first and (second if retry else True)
        if retry and end:
            twice += 1
        retries.append(retry)
        stopped.append(end)
    return retries, stopped


def test_the_retry_count_by_threads_is_that_of_one_after_another(tmp_path: Path) -> None:
    """A harness whose dot stops asks then, after the harnesses before it ended: the same
    second tries as one after another, over random patterns of stops and random times."""
    r = random.Random(7)
    for _ in range(40):
        n = r.randint(1, 9)
        stops = [(r.random() < 0.5, r.random() < 0.7) for _ in range(n)]
        work = [r.randint(0, 200_000) for _ in range(n)]  # the harnesses end in any order
        asked: dict[int, bool] = {}

        def export(
            item: Any,
            dot_retry: Any,
            work: list[int] = work,
            stops: list[tuple[bool, bool]] = stops,
            asked: dict[int, bool] = asked,
            **_kw: Any,
        ) -> Any:
            k = int(item.file[1:4])
            sum(range(work[k]))
            first, second = stops[k]
            end = False
            if first:
                asked[k] = dot_retry()
                end = second if asked[k] else True
            return SimpleNamespace(item=item, result=SimpleNamespace(dot_stopped=end))

        items = [_item(k, tmp_path) for k in range(n)]
        got = list(pe.export_items(items, threads=3, export=export))
        retries, stopped = _serial_retries(stops)
        assert [g.retry for g in got] == retries
        assert [g.done.result.dot_stopped for g in got] == stopped
        assert all(asked[k] == retries[k] for k in asked)


def test_export_threads_are_at_most_the_processors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pe.os, "cpu_count", lambda: 2)
    assert pe.export_threads() == 2
    monkeypatch.setattr(pe.os, "cpu_count", lambda: None)
    assert pe.export_threads() == 1
    monkeypatch.setattr(pe.os, "cpu_count", lambda: 16)
    assert pe.export_threads() == pe.EXPORT_THREADS == 3


def _files(folder: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()
    }


@needs_dot
def test_export_project_by_threads_writes_the_files_and_lines_of_one_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = {}
    for threads in (1, 3):
        monkeypatch.setattr(pe, "EXPORT_THREADS", threads)
        folder = shutil.copytree(FLATSAT, tmp_path / f"t{threads}" / "flatsat")
        args = ["export", "--project", str(folder), "--all", "--pdf", "--labels", "--strict"]
        code = main(args)
        out = capsys.readouterr()
        text = (out.out + "\n--\n" + out.err).replace(str(folder), "FOLDER")
        runs[threads] = (code, text, _files(folder))
    assert runs[1][0] == runs[3][0]
    assert runs[1][1] == runs[3][1]
    assert runs[1][2] == runs[3][2]


# ---- SPD-09: the .ods package in pieces, smaller caches ----------------------------------------
def _whole_text_ods(book: Workbook) -> bytes:
    """`write_ods` of 6.43.1: each part as one text (the oracle)."""
    styles = odf._Styles()
    content = "".join(odf._content(book, styles))
    parts = {"meta.xml": odf._meta(book), "styles.xml": odf._styles(styles), "content.xml": content}
    if any(sh.freeze_rows for sh in book.sheets):
        parts["settings.xml"] = odf._settings(book)
    manifest = odf._manifest(list(parts))
    entries = {"mimetype": odf.MIMETYPE, "META-INF/manifest.xml": manifest, **parts}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, text in entries.items():
            info = zipfile.ZipInfo(name, date_time=odf.ZIP_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o644 << 16
            z.writestr(info, text.encode("utf-8"))
    return out.getvalue()


def _sheet(name: str, rows: int, head: tuple[int, int] | None, r: random.Random) -> Sheet:
    words = ["J1", "to fill in", "rear", "PWR → RET", "ä ü", "a  b", "x\ty", "line\nnext", ""]
    body = tuple(
        tuple(Cell(r.choice(words) * r.randint(1, 30)) for _ in range(4)) for _ in range(rows)
    )
    return Sheet(
        name, body, (20.0, 30.0, 40.0, 50.0), page=Page(header=name), repeat_rows=head,
        freeze_rows=1 if head else 0,
    )  # fmt: skip


def test_the_package_in_pieces_has_the_bytes_of_the_whole_text() -> None:
    r = random.Random(3)
    books = [
        Workbook("small", (_sheet("A", 3, (0, 0), r),)),
        Workbook("heads", (_sheet("A", 6, (1, 3), r), _sheet("B", 4, (3, 3), r))),
        Workbook("no head", (_sheet("A", 0, None, r), _sheet("B", 5, None, r))),
        # content.xml of several pieces of `_PIECE_CHARS`
        Workbook("big", (_sheet("A", 6000, (0, 0), r), _sheet("B", 3000, None, r))),
    ]
    assert sum(len(p) for p in odf._content(books[-1], odf._Styles())) > 2 * odf._PIECE_CHARS
    for book in books:
        assert write_ods(book) == _whole_text_ods(book), book.title


def test_a_long_cell_text_is_not_kept_by_the_writer() -> None:
    """A long text (a list of harnesses in a cell of a project report) was kept with its XML by
    a cache of 65,536 texts: 160 MB after a report of 150 harnesses, until the Workbench closed."""
    odf._kept_paragraphs.cache_clear()
    long = "H001, H002, H003 " * 20
    assert odf.paragraphs(long) == odf._paragraphs(long)
    assert odf._kept_paragraphs.cache_info().currsize == 0
    assert odf.paragraphs("to fill in") == "<text:p>to fill in</text:p>"
    assert odf._kept_paragraphs.cache_info().currsize == 1


def test_a_project_report_empties_the_caches_of_cell_texts(tmp_path: Path) -> None:
    from hds.pin_rows import natural_key
    from hds.project_report import read_report, write_report

    folder = shutil.copytree(FLATSAT, tmp_path / "flatsat")
    report = read_report(folder)
    write_report(report, tmp_path / "report.ods")
    for kept in (fit._units, fit.word_mm, fit.lines, odf._kept_paragraphs, natural_key):
        assert kept.cache_info().currsize == 0, kept
    again = tmp_path / "again.ods"
    write_report(read_report(folder), again)  # the same bytes with or without the caches
    assert again.read_bytes() == (tmp_path / "report.ods").read_bytes()


# ---- SPD-10: a save reads the file before once ---------------------------------------------------
def test_a_save_does_not_read_the_file_before_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file before a save is the text that the save before wrote and read: the second save
    reads only its own new text (before: both texts, 35-50 ms each for 1,244 wires)."""
    from hds.yaml_writer import HarnessDoc
    from hds.yaml_writer import document as d

    folder = shutil.copytree(FLATSAT, tmp_path / "flatsat")
    path = folder / "W101.yml"
    doc = HarnessDoc.load(path)
    read: list[int] = []
    real = d.safe_load
    monkeypatch.setattr(d, "safe_load", lambda text: read.append(len(text)) or real(text))
    d._READ.clear()
    doc.data.setdefault("metadata", {})["title"] = "EXAMPLE one"
    doc.save(path)
    first = len(read)
    doc.data["metadata"]["title"] = "EXAMPLE two"
    doc.save(path)
    assert len(read) - first == 1
    assert "EXAMPLE two" in path.read_text(encoding="utf-8")


# ---- SPD-14: after a save, the links of the saved harness only ----------------------------------
def test_after_a_save_the_links_of_the_saved_harness_only_are_gathered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A save of one harness gathered the links of the pins of all harnesses again and worked out
    the sort keys of all pins again (about 0.5 s in a project of 400 harnesses)."""
    import hds.interfaces as interfaces
    from hds.block_verify import PartsCache, view_parts
    from hds.connection_list import ViewCache

    folder = shutil.copytree(FLATSAT, tmp_path / "flatsat")
    reader, cache = ViewCache(), PartsCache()
    cache.parts(reader.load(folder))
    gathered: list[set[str]] = []
    keyed: list[str] = []
    real_gather, real_key = interfaces._gather, interfaces._pin_key
    monkeypatch.setattr(
        interfaces,
        "_gather",
        lambda pins, *rest: gathered.append({p.harness for p in pins}) or real_gather(pins, *rest),
    )
    monkeypatch.setattr(
        interfaces, "_pin_key", lambda r, n: keyed.append(r.harness) or real_key(r, n)
    )
    path = folder / "W102.yml"
    path.write_text(path.read_text(encoding="utf-8") + "\n# saved\n", encoding="utf-8")
    views = reader.load(folder)
    kept = cache.parts(views)
    assert gathered == [{"W102.yml"}]
    assert set(keyed) == {"W102.yml"}
    monkeypatch.undo()
    assert kept == view_parts(views)


def test_the_links_of_each_harness_give_the_rows_of_all_harnesses(tmp_path: Path) -> None:
    """R-PERF-166: for random sets and orders of the harnesses, and after edits that change the
    pins, the kept parts equal `view_parts` worked out again from all pins."""
    from hds.block_verify import PartsCache, view_parts
    from hds.connection_list import ViewCache

    folder = shutil.copytree(FLATSAT, tmp_path / "flatsat")
    reader, cache = ViewCache(), PartsCache()
    rng = random.Random(14)
    names = sorted(p.name for p in folder.glob("*.yml"))
    views = list(reader.load(folder))
    for _ in range(40):
        kind = rng.choice(["subset", "order", "edit"])
        if kind == "edit":
            x, y = rng.sample(names, 2)  # a harness with the wires of another one
            shutil.copyfile(folder / y, folder / x)
            meta_x, meta_y = (folder / n.replace(".yml", ".meta.yaml") for n in (x, y))
            if meta_y.exists():
                shutil.copyfile(meta_y, meta_x)
            else:
                meta_x.unlink(missing_ok=True)
            views = list(reader.load(folder))
            now = views
        elif kind == "subset":
            now = [v for v in views if rng.random() < 0.7]
        else:
            now = rng.sample(views, len(views))
        assert cache.parts(now) == view_parts(now), kind
