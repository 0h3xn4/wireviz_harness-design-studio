# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Golden outputs: `harness-design-studio export` of three reference harnesses, compared with the
files checked in under `tests/fixtures/golden/<name>/`.

For each harness the test compares:

- `<stem>.plan.json`: the cells of each sheet of the harness plan (`.ods`);
- `<stem>.drc.json` and `<stem>.drc.txt`: the rule report;
- `<stem>.bom.tsv`: the WireViz BOM;
- `<stem>.svg.txt`: the text labels of the WireViz diagram, sorted (the drawing itself depends on
  the Graphviz version, the labels do not);
- `<stem>.provenance.json`: the provenance file. The output hashes are masked here, because the
  diagram depends on the Graphviz version; a separate check compares each one with its file.

The versions of Harness Design Studio and WireViz are masked as `<version>`, so a new release
does not change the golden files. The inputs are copied with LF line ends first, so the input
hashes are the same on every platform.

To refresh the golden files after a deliberate change of an output, run

    HDS_UPDATE_GOLDEN=1 python -m pytest tests/test_golden.py

then review the change with `git diff tests/fixtures/golden` and commit it."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from test_ods_plan import sheets_of

import hds
from hds.cli import main
from wireviz import __version__ as WIREVIZ_VERSION

FIX = Path(__file__).parent / "fixtures"
GOLDEN = FIX / "golden"
UPDATE = os.environ.get("HDS_UPDATE_GOLDEN") == "1"
VERSION = "<version>"
HASH = "<sha256 of the output>"

# name -> the WireViz file (its sidecar `<stem>.meta.yaml` goes with it when it exists)
REFERENCES = {
    "bench": FIX / "bench.yml",  # a sidecar with pin data and a waiver
    "power": FIX / "drc" / "power.yml",  # a spare contact, no sidecar
    "fanout": FIX / "drc" / "fanout.yml",  # a splice and a link
}
GOLDEN_FILES = (".plan.json", ".drc.json", ".drc.txt", ".bom.tsv", ".svg.txt", ".provenance.json")

pytestmark = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


# The versions and the computer: they differ between the platforms of CI
MASKED_KEYS = (
    "tool_version",
    "wireviz_version",
    "graphviz_version",
    "python_version",
    "platform",
    "install",
)


def _mask_text(text: str) -> str:
    text = text.replace(
        f"Harness Design Studio {hds.__version__}", f"Harness Design Studio {VERSION}"
    )
    return text.replace(f"WireViz {WIREVIZ_VERSION}", f"WireViz {VERSION}")


def _mask(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: VERSION if k in MASKED_KEYS else _mask(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_mask(v) for v in obj]
    if isinstance(obj, str):
        return _mask_text(obj)
    return obj


def _json(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def _plan_json(sheets: dict[str, list[Any]]) -> str:
    """The cells of the plan as JSON, one row per line (short diffs)."""
    blocks = []
    for name, rows in sheets.items():
        body = ",\n".join(f"    {json.dumps(r, ensure_ascii=False)}" for r in rows)
        blocks.append(f"  {json.dumps(name)}: [\n{body}\n  ]")
    return "{\n" + ",\n".join(blocks) + "\n}\n"


def svg_labels(svg: str) -> str:
    """The text labels of an SVG, one per line, sorted."""
    texts = (html.unescape(t).strip() for t in re.findall(r"<text\b[^>]*>(.*?)</text>", svg, re.S))
    return "".join(f"{t}\n" for t in sorted(t for t in texts if t))


def export(yml: Path, folder: Path) -> Path:
    """Copy `yml` (and its sidecar) with LF line ends into `folder`, export it into
    `folder/out` and return that folder."""
    folder.mkdir(parents=True)
    for src in (yml, yml.with_name(f"{yml.stem}.meta.yaml")):
        if src.is_file():
            text = src.read_text(encoding="utf-8")
            (folder / src.name).write_text(text, encoding="utf-8", newline="\n")
    out = folder / "out"
    assert main(["export", str(folder / yml.name), "-o", str(out)]) == 0
    return out


def outputs(out: Path, stem: str) -> dict[str, str]:
    """The compared form of each output, by golden file suffix."""
    plan = sheets_of((out / f"{stem}.ods").read_bytes())
    prov = json.loads((out / f"{stem}.provenance.json").read_text(encoding="utf-8"))
    for o in prov["outputs"]:
        o["sha256"] = HASH
    return {
        ".plan.json": _plan_json(_mask(plan)),
        ".drc.json": _json(_mask(json.loads((out / f"{stem}.drc.json").read_text("utf-8")))),
        ".drc.txt": _mask_text((out / f"{stem}.drc.txt").read_text(encoding="utf-8")),
        ".bom.tsv": (out / f"{stem}.bom.tsv").read_text(encoding="utf-8"),
        ".svg.txt": svg_labels((out / f"{stem}.svg").read_text(encoding="utf-8")),
        ".provenance.json": _json(_mask(prov)),
    }


@pytest.fixture(scope="module", params=sorted(REFERENCES))
def made(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> tuple[str, Path]:
    name = request.param
    with pytest.MonkeyPatch.context() as mp:
        mp.delenv("SOURCE_DATE_EPOCH", raising=False)
        out = export(REFERENCES[name], tmp_path_factory.mktemp(name) / name)
    return name, out


@pytest.mark.parametrize("suffix", GOLDEN_FILES)
def test_the_output_matches_the_golden_file(made: tuple[str, Path], suffix: str) -> None:
    name, out = made
    stem = REFERENCES[name].stem
    got = outputs(out, stem)[suffix]
    golden = GOLDEN / name / f"{stem}{suffix}"
    if UPDATE:
        golden.parent.mkdir(parents=True, exist_ok=True)
        golden.write_text(got, encoding="utf-8", newline="\n")
    assert golden.is_file(), f"{golden} is missing: run HDS_UPDATE_GOLDEN=1 pytest {__file__}"
    assert got == golden.read_text(encoding="utf-8"), (
        f"{name}{suffix} differs from {golden.relative_to(FIX.parent.parent)}; if the change is "
        "deliberate, refresh it with HDS_UPDATE_GOLDEN=1 (see the docstring of this test)"
    )


def test_the_provenance_hashes_each_output(made: tuple[str, Path]) -> None:
    name, out = made
    prov = json.loads((out / f"{REFERENCES[name].stem}.provenance.json").read_text("utf-8"))
    assert len(prov["outputs"]) == 7
    for o in prov["outputs"]:
        assert o["sha256"] == hashlib.sha256((out / o["file"]).read_bytes()).hexdigest()


def test_each_reference_has_its_golden_files() -> None:
    for name, yml in REFERENCES.items():
        names = sorted(p.name for p in (GOLDEN / name).iterdir())
        assert names == sorted(f"{yml.stem}{s}" for s in GOLDEN_FILES), name
