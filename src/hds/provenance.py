# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Provenance of the outputs: which tool made them, from which input files.

    stamp(view)                                   # versions and input hashes (plan, rule report)
    write_provenance(view, out_dir, outputs)      # <stem>.provenance.json at export
    check_outputs(provenance_file, inputs_now)    # stale, modified and missing outputs
    modified_outputs(provenance_file)             # outputs changed after the export

The inputs are the WireViz `.yml`, the sidecar `.meta.yaml` (when there is one) and the files of
the config folder that exist. Each input is named relative to the harness folder (the folder of
the `.yml`); a file outside that folder is named by its file name only. The outputs are named by
their file name in the output folder. So the provenance holds no absolute path, user name or host
name. It holds no date either, unless `SOURCE_DATE_EPOCH` is set: the same inputs give the same
bytes on the same computer. It names the Graphviz version, the Python version, the platform and the
kind of installation, because the drawing depends on them (AUD-44), and the result of the plan check
and the rule counts of the export (AUD-12, AUD-13)."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from importlib import metadata
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

import hds
from hds.config import OUTPUT_FILES, Config

if TYPE_CHECKING:
    from hds.adapter import HarnessView

FORMAT = "harness-design-studio-provenance"
FORMAT_VERSION = 2
#: The versions that `read_provenance` reads: version 1 has no environment and no checks.
READ_VERSIONS = (1, 2)
TOOL = "harness-design-studio"
TOOL_NAME = "Harness Design Studio"
SUFFIX = ".provenance.json"
ROLES = {"harness": "Harness file", "sidecar": "Sidecar", "config": "Config file"}


def wireviz_version() -> str:
    from wireviz import __version__

    return str(__version__)


@lru_cache(maxsize=1)
def graphviz_version() -> str | None:
    """The version of the Graphviz `dot` that WireViz starts (`dot -V`, through the graphviz
    package), or None when it cannot run."""
    try:
        import graphviz

        return ".".join(str(n) for n in graphviz.version())
    except Exception:  # the graphviz package raises its own errors and OSError
        return None


def install_kind() -> str:
    """How this program is installed: `installer` (the frozen program of a package), `editable`
    (`pip install -e`), `wheel` (`pip install`) or `source` (no installed distribution)."""
    if getattr(sys, "frozen", False):
        return "installer"
    try:
        dist = metadata.distribution(TOOL)
    except metadata.PackageNotFoundError:
        return "source"
    try:
        direct = json.loads(dist.read_text("direct_url.json") or "{}")
    except ValueError:
        direct = {}
    editable = isinstance(direct, dict) and direct.get("dir_info", {}).get("editable")
    return "editable" if editable else "wheel"


def environment() -> dict[str, str | None]:
    """What the drawing depends on besides the inputs and the versions of the tool and WireViz:
    the Graphviz version (None when `dot` cannot run), Python, the platform and the kind of
    installation. No user or host name."""
    return {
        "graphviz_version": graphviz_version(),
        "python_version": platform.python_version(),
        "platform": f"{platform.system()} {platform.machine()}".strip(),
        "install": install_kind(),
    }


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def file_label(path: Path, base: Path | None) -> str:
    """`path` relative to `base` (with `/`), or its file name when it is outside `base`."""
    if base is not None:
        try:
            return Path(path).resolve().relative_to(Path(base).resolve()).as_posix()
        except ValueError:
            pass
    return Path(path).name


@dataclass(frozen=True)
class InputFile:
    """One input of the outputs: its name, its role and its SHA-256. `placeholder` is the flag
    of a config file (None for the other roles)."""

    file: str
    role: str  # "harness", "sidecar" or "config"
    sha256: str
    placeholder: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"file": self.file, "role": self.role, "sha256": self.sha256}
        if self.placeholder is not None:
            out["placeholder"] = self.placeholder
        return out


def input_files(
    yml: Path | None,
    meta_path: Path | None,
    config: Config | None,
    base: Path | None = None,
) -> tuple[InputFile, ...]:
    """The input files, hashed now: the `.yml`, the sidecar and each config file that exists.
    Names are relative to `base` (default: the folder of the `.yml`)."""
    if base is None and yml is not None:
        base = Path(yml).parent
    out: list[InputFile] = []
    if yml is not None:
        out.append(InputFile(file_label(yml, base), "harness", sha256_file(yml)))
    if meta_path is not None and Path(meta_path).is_file():
        out.append(InputFile(file_label(meta_path, base), "sidecar", sha256_file(meta_path)))
    if config is not None and config.directory is not None:
        for name in OUTPUT_FILES:
            f = config.file(name)
            path = f.path or config.directory / f"{name}.json"  # a file of a kind folder too
            if f.present and path.is_file():
                label = file_label(path, base)
                out.append(InputFile(label, "config", sha256_file(path), f.placeholder))
    return tuple(out)


def view_inputs(view: HarnessView) -> tuple[InputFile, ...]:
    """The input files of a view (none for the `.yml` of a harness held in memory)."""
    return input_files(view.path, view.meta_path, view.config)


def stamp(view: HarnessView) -> dict[str, Any]:
    """The tool, its version, the WireViz version and the input files of `view`: what the harness
    plan and the rule report carry."""
    return {
        "tool": TOOL,
        "tool_version": hds.__version__,
        "wireviz_version": wireviz_version(),
        "inputs": [i.to_dict() for i in view_inputs(view)],
    }


def stamp_lines(st: dict[str, Any]) -> list[str]:
    """The stamp for a person, one line each."""
    lines = [
        f"Made by {TOOL_NAME} {st['tool_version']} with WireViz {st['wireviz_version']}.",
    ]
    inputs = st.get("inputs") or []
    if not inputs:
        lines.append("Inputs: a harness held in memory (no input files).")
        return lines
    lines.append("Inputs (SHA-256):")
    for i in inputs:
        flag = " (placeholder)" if i.get("placeholder") else ""
        lines.append(f"  {i['file']}{flag}: {i['sha256']}")
    return lines


def source_date() -> str | None:
    """The date of `SOURCE_DATE_EPOCH` (UTC), or None when it is not set."""
    raw = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    if not raw:
        return None
    if not raw.isdigit():
        raise ValueError(f"SOURCE_DATE_EPOCH is {raw!r}; give a whole number of seconds.")
    return datetime.fromtimestamp(int(raw), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def provenance_path(out_dir: Path, stem: str) -> Path:
    return Path(out_dir) / f"{stem}{SUFFIX}"


@dataclass(frozen=True)
class Checks:
    """What the export found: `plan` is `passed`, `failed` or `not made` (the plan step failed),
    `plan_problems` the problems of the plan check, `rules` the counts of the rule report (None
    when the rule step failed)."""

    plan: str
    plan_problems: tuple[str, ...] = ()
    rules: dict[str, int] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "plan_check": {"status": self.plan, "problems": list(self.plan_problems)}
        }
        if self.rules is not None:
            out["rule_check"] = dict(self.rules)
        return out


def provenance(
    view: HarnessView, out_dir: Path, outputs: Iterable[Path], checks: Checks | None = None
) -> dict[str, Any]:
    """The provenance of the outputs of `view` in `out_dir`, with the checks of the export."""
    st = stamp(view)
    doc: dict[str, Any] = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "tool": st["tool"],
        "tool_version": st["tool_version"],
        "wireviz_version": st["wireviz_version"],
        **environment(),
        "harness": view.name,
    }
    date = source_date()
    if date is not None:
        doc["source_date"] = date
    own = provenance_path(out_dir, view.name).name
    files = sorted({file_label(p, out_dir) for p in outputs} - {own})
    doc["inputs"] = st["inputs"]
    doc["counts"] = {
        "connectors": len(view.connectors()),
        "cables": len(view.cables()),
        "wires": len(view.wires()),
    }
    if checks is not None:
        doc.update(checks.to_dict())
    doc["outputs"] = [{"file": f, "sha256": sha256_file(Path(out_dir) / f)} for f in files]
    return doc


def write_provenance(
    view: HarnessView, out_dir: Path, outputs: Iterable[Path], checks: Checks | None = None
) -> Path:
    """Write `<stem>.provenance.json` into `out_dir` and return its path."""
    out = provenance_path(out_dir, view.name)
    doc = provenance(view, out_dir, outputs, checks)
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, out)
    return out


def modified_outputs(path: Path) -> list[str]:
    """The outputs named in the provenance file at `path` that were changed after the export
    (filled in by hand, for example): an export into the folder would replace them (AUD-25).
    Empty when there is no provenance file or it cannot be read (nothing is known then)."""
    if not Path(path).is_file():
        return []
    try:
        doc = read_provenance(path)
    except (OSError, ValueError):
        return []
    folder = Path(path).parent
    return [
        x["file"]
        for x in doc["outputs"]
        if (folder / x["file"]).is_file() and sha256_file(folder / x["file"]) != x["sha256"]
    ]


# ---- the check of an output folder --------------------------------------------------------------


@dataclass
class OutputCheck:
    """What `check_outputs` found. `reasons` say why every output is stale (an input or a
    version changed); `modified` outputs were changed after the export; `missing` are gone.
    `failed` are the checks that failed at the export (the plan check): the outputs are as the
    export made them, but the export found them wrong. `notes` are for the reader only (open
    rule errors at the export) and do not make the result fail."""

    reasons: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    current: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)
    modified: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.reasons or self.failed or self.stale or self.modified or self.missing)

    def lines(self) -> list[str]:
        out = list(self.reasons) + list(self.failed)
        out += [f"stale: {f}" for f in self.stale]
        out += [f"modified: {f} (changed after the export)" for f in self.modified]
        out += [f"missing: {f}" for f in self.missing]
        out += list(self.notes)
        total = len(self.current) + len(self.stale) + len(self.modified) + len(self.missing)
        if self.ok:
            out.append(f"{total} output(s) are current.")
        elif self.modified:
            out.append(
                f"{len(self.current)} of {total} output(s) are current. Save a copy of each "
                "modified output before you export again: the export replaces it."
            )
        elif self.failed and not (self.reasons or self.stale or self.missing):
            out.append(
                f"{total} output(s) are as the export made them, but its plan check failed. "
                "Fix the harness and export again."
            )
        else:
            out.append(f"{len(self.current)} of {total} output(s) are current. Export again.")
        return out


def _plain_name(name: object) -> bool:
    if not isinstance(name, str) or not name or "\\" in name:
        return False
    p = PurePosixPath(name)
    return not p.is_absolute() and ".." not in p.parts


def read_provenance(path: Path) -> dict[str, Any]:
    """The provenance file at `path`; ValueError when it is not one."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{Path(path).name}: not valid JSON ({exc.msg}).") from exc
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ValueError(f"{Path(path).name}: not a provenance file of {TOOL_NAME}.")
    if doc.get("format_version") not in READ_VERSIONS:
        raise ValueError(
            f"{Path(path).name}: format version {doc.get('format_version')!r}; "
            f"this tool reads versions {', '.join(map(str, READ_VERSIONS))}."
        )
    for key in ("inputs", "outputs"):
        items = doc.get(key)
        if not isinstance(items, list) or not all(
            isinstance(x, dict) and _plain_name(x.get("file")) and isinstance(x.get("sha256"), str)
            for x in items
        ):
            raise ValueError(f"{Path(path).name}: the list '{key}' is not valid.")
    return doc


def check_outputs(path: Path, inputs_now: Sequence[InputFile]) -> OutputCheck:
    """Compare the provenance file at `path` with the inputs as they are now and with the output
    files next to it. ValueError when the file cannot be read as a provenance file."""
    doc = read_provenance(path)
    result = OutputCheck()
    made = (doc.get("tool_version"), doc.get("wireviz_version"))
    now = (hds.__version__, wireviz_version())
    if made != now:
        result.reasons.append(
            f"made by {TOOL_NAME} {made[0]} with WireViz {made[1]}; "
            f"this is {TOOL_NAME} {now[0]} with WireViz {now[1]}"
        )
    dot_then, dot_now = doc.get("graphviz_version"), graphviz_version()
    if dot_then and dot_now and dot_then != dot_now:  # the drawing depends on it (AUD-44)
        result.reasons.append(f"made with Graphviz {dot_then}; this is Graphviz {dot_now}")
    plan = doc.get("plan_check")
    if isinstance(plan, dict) and plan.get("status") == "failed":
        problems = [str(p) for p in plan.get("problems") or []] or ["no reason recorded"]
        result.failed += [f"plan check failed at the export: {p}" for p in problems]
    rules = doc.get("rule_check")
    if isinstance(rules, dict) and isinstance(rules.get("errors"), int) and rules["errors"]:
        result.notes.append(
            f"design rules: {rules['errors']} open error(s) at the export; see the rule report"
        )
    then = {x["file"]: x["sha256"] for x in doc["inputs"]}
    current = {i.file: i.sha256 for i in inputs_now}
    for name, sha in then.items():
        if name not in current:
            result.reasons.append(f"{name}: was an input of the export, is not an input now")
        elif current[name] != sha:
            result.reasons.append(f"{name}: changed since the export")
    for name in current:
        if name not in then:
            result.reasons.append(f"{name}: is a new input since the export")
    folder = Path(path).parent
    for x in doc["outputs"]:
        name, out = x["file"], folder / x["file"]
        if not out.is_file():
            result.missing.append(name)
        elif sha256_file(out) != x["sha256"]:
            result.modified.append(name)
        elif result.reasons:
            result.stale.append(name)
        else:
            result.current.append(name)
    return result


__all__ = [
    "FORMAT",
    "FORMAT_VERSION",
    "Checks",
    "InputFile",
    "OutputCheck",
    "check_outputs",
    "environment",
    "file_label",
    "graphviz_version",
    "input_files",
    "install_kind",
    "modified_outputs",
    "provenance",
    "provenance_path",
    "read_provenance",
    "sha256_bytes",
    "sha256_file",
    "stamp",
    "stamp_lines",
    "view_inputs",
    "write_provenance",
]
