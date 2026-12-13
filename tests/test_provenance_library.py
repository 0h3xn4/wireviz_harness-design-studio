# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The library files in the provenance (roadmap R12): the rule `library-drift` reads the library
entry of each connector whose sidecar names one (`connectors.<c>.library`), so the stamp of the
harness plan and the rule report and the provenance file of `export` list those entry files and
their sidecars (role `library`), and `export --check` sees a changed entry. A harness without a
library-linked connector gets the same inputs as before."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

import pytest
from test_library_drift import ENTRY_META, ENTRY_YML, edit_entry
from test_ods_plan import sheets_of

from hds import provenance as prov
from hds.adapter import load_harness
from hds.cli import main
from hds.config import load_config
from hds.drc import run_drc
from hds.library import add_entry, load_library
from hds.meta import load_meta
from hds.ods import verify_plan, write_plan
from hds.yaml_writer import HarnessDoc

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def sha(path: Path) -> str:
    return prov.sha256_file(path)


@pytest.fixture(autouse=True)
def _no_date(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    """A library folder in the harness folder: the entry D38 with its sidecar, and one more."""
    folder = tmp_path / "lib"
    folder.mkdir()
    (folder / "D38.yml").write_text(ENTRY_YML, encoding="utf-8")
    (folder / "D38.meta.yaml").write_text(ENTRY_META, encoding="utf-8")
    (folder / "Other.yml").write_text(ENTRY_YML, encoding="utf-8")
    return folder


@pytest.fixture
def config(tmp_path: Path, lib: Path) -> Path:
    folder = tmp_path / "config"
    folder.mkdir()
    (folder / "library.json").write_text(json.dumps({"folder": "../lib"}), encoding="utf-8")
    return folder


@pytest.fixture
def harness(tmp_path: Path, lib: Path) -> Path:
    """A harness with J1 from the library entry D38, wired to a plain connector X1."""
    doc = HarnessDoc()
    doc.add_connector("X1", "3")
    assert add_entry(doc, load_library(lib).find("D38")) == "J1"
    doc.add_wire(("X1", "1"), ("J1", "1"))
    path = tmp_path / "h.yml"
    doc.save(path)
    return path


def labels(inputs: list[dict[str, object]] | tuple[prov.InputFile, ...]) -> dict[str, str]:
    """file -> role of each input."""
    out: dict[str, str] = {}
    for i in inputs:
        d = i.to_dict() if isinstance(i, prov.InputFile) else i
        out[str(d["file"])] = str(d["role"])
    return out


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


# ---- R-LIB-34: the inputs -----------------------------------------------------------------------
def test_the_stamp_lists_the_entry_file_and_its_sidecar(
    harness: Path, config: Path, lib: Path
) -> None:
    view = load_harness(harness, config_dir=config)
    st = prov.stamp(view)
    library = [i for i in st["inputs"] if i["role"] == "library"]
    assert library == [
        {"file": "lib/D38.meta.yaml", "role": "library", "sha256": sha(lib / "D38.meta.yaml")},
        {"file": "lib/D38.yml", "role": "library", "sha256": sha(lib / "D38.yml")},
    ]
    assert [i["role"] for i in st["inputs"]][:2] == ["harness", "sidecar"]
    assert "lib/Other.yml" not in labels(st["inputs"])  # an entry no connector names
    assert "  lib/D38.yml: " + sha(lib / "D38.yml") in prov.stamp_lines(st)


def test_the_rule_report_carries_the_library_files(harness: Path, config: Path) -> None:
    view = load_harness(harness, config_dir=config)
    doc = run_drc(view).to_dict()
    assert labels(doc["provenance"]["inputs"])["lib/D38.yml"] == "library"


def test_without_a_linked_connector_or_library_folder_nothing_is_added(
    harness: Path, config: Path, tmp_path: Path
) -> None:
    view = load_harness(harness, config_dir=config)
    meta = load_meta(harness.with_name("h.meta.yaml"))
    unlinked = prov.input_files(harness, None, view.config, meta=None)
    assert "library" not in labels(unlinked).values()
    (config / "library.json").write_text("{}", encoding="utf-8")  # no folder
    plain = prov.input_files(harness, None, load_config(config), meta=meta)
    assert "library" not in labels(plain).values()
    (config / "library.json").write_text('{"folder": 5}', encoding="utf-8")  # a config error
    broken = prov.input_files(harness, None, load_config(config), meta=meta)
    assert "library" not in labels(broken).values()


def test_an_entry_the_library_lacks_adds_nothing(harness: Path, config: Path, lib: Path) -> None:
    (lib / "D38.yml").unlink()
    (lib / "D38.meta.yaml").unlink()
    view = load_harness(harness, config_dir=config)
    assert "library" not in labels(prov.view_inputs(view)).values()


def test_an_entry_file_that_cannot_be_read_is_listed(
    harness: Path, config: Path, lib: Path
) -> None:
    (lib / "D38.yml").write_text("connectors: [", encoding="utf-8")
    view = load_harness(harness, config_dir=config)
    assert labels(prov.view_inputs(view))["lib/D38.yml"] == "library"


def test_an_entry_of_a_file_with_several_items(harness: Path, config: Path, lib: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.meta.connectors["J1"] = replace(doc.meta.connectors["J1"], library="D38:J1")
    doc.save(harness)
    view = load_harness(harness, config_dir=config)
    found = {f: r for f, r in labels(prov.view_inputs(view)).items() if r == "library"}
    assert found == {"lib/D38.meta.yaml": "library", "lib/D38.yml": "library"}


def test_a_library_outside_the_harness_folder_is_named_by_file_name(
    tmp_path: Path, lib: Path
) -> None:
    folder = tmp_path / "harnesses"
    folder.mkdir()
    doc = HarnessDoc()
    assert add_entry(doc, load_library(lib).find("D38")) == "J1"
    doc.save(folder / "D38.yml")  # the same file name as the entry
    config = folder / "config"
    config.mkdir()
    (config / "library.json").write_text(json.dumps({"folder": str(lib)}), encoding="utf-8")
    view = load_harness(folder / "D38.yml", config_dir=config)
    inputs = prov.view_inputs(view)
    assert [(i.file, i.role) for i in inputs if i.file == "D38.yml"] == [
        ("D38.yml", "harness"),
        ("D38.yml", "library"),
    ]
    out = prov.write_provenance(view, folder, [])
    assert prov.check_outputs(out, inputs).ok  # the two inputs of one name do not mix
    edit_entry(lib, "pn: P-123", "pn: P-124")
    r = prov.check_outputs(out, prov.view_inputs(view))
    assert r.reasons == ["D38.yml (library): changed since the export"]


# ---- R-LIB-35: the check ------------------------------------------------------------------------
def test_check_sees_a_changed_new_and_gone_library_file(
    harness: Path, config: Path, lib: Path
) -> None:
    view = load_harness(harness, config_dir=config)
    out = prov.write_provenance(view, harness.parent, [])

    def now() -> tuple[prov.InputFile, ...]:
        return prov.view_inputs(load_harness(harness, config_dir=config))

    assert prov.check_outputs(out, now()).ok
    edit_entry(lib, "pn: P-123", "pn: P-124")
    assert prov.check_outputs(out, now()).reasons == [
        "lib/D38.yml (library): changed since the export"
    ]
    edit_entry(lib, "pn: P-124", "pn: P-123")
    (lib / "D38.meta.yaml").unlink()
    assert prov.check_outputs(out, now()).reasons == [
        "lib/D38.meta.yaml (library): was an input of the export, is not an input now"
    ]


@needs_dot
def test_export_check_sees_a_changed_library_entry(
    harness: Path, config: Path, lib: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    args = [str(harness), "--config", str(config), "-o", str(out)]
    code, printed = run("export", *args)
    assert code == 0, printed
    doc = json.loads((out / "h.provenance.json").read_text(encoding="utf-8"))
    assert labels(doc["inputs"])["lib/D38.yml"] == "library"
    code, printed = run("export", "--check", *args)
    assert code == 0, printed
    edit_entry(lib, "pn: P-123", "pn: P-124")
    code, printed = run("export", "--check", *args)
    assert code == 1
    assert "lib/D38.yml (library): changed since the export" in printed
    assert "stale: h.ods" in printed


# ---- R-LIB-36: the plan -------------------------------------------------------------------------
def test_the_plan_lists_the_library_files_and_its_check_passes(
    harness: Path, config: Path, lib: Path, tmp_path: Path
) -> None:
    view = load_harness(harness, config_dir=config)
    path = write_plan(view, tmp_path / "h.ods")
    rows = sheets_of(path.read_bytes())["Provenance"]
    found = [r[:3] for r in rows if r and r[0] == "Library file"]
    assert found == [
        ["Library file", "lib/D38.meta.yaml", sha(lib / "D38.meta.yaml")],
        ["Library file", "lib/D38.yml", sha(lib / "D38.yml")],
    ]
    assert verify_plan(path, view) == []
    with (lib / "D38.yml").open("a", encoding="utf-8") as fh:
        fh.write("# a note: the rule finds no drift, but the hash changes\n")
    later = load_harness(harness, config_dir=config)
    problems = verify_plan(path, later)
    assert problems and all(p.startswith("Provenance ") for p in problems), problems
