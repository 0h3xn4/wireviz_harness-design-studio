# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Provenance of the outputs: which tool made them, from which input files.

    stamp(view)                                   # versions and input hashes (plan, rule report)
    write_provenance(view, out_dir, outputs)      # <stem>.provenance.json at export
    check_outputs(provenance_file, inputs_now)    # stale, modified and missing outputs
    modified_outputs(provenance_file)             # outputs changed after the export

The inputs are the WireViz `.yml`, the sidecar `.meta.yaml` (when there is one), the files of the
config folder that exist (with `requirements.csv`, roadmap R20) and the library files that the rule
library-drift reads: the entry file of each connector whose sidecar names a library entry, and its
sidecar (roadmap R12). Each input is named relative to the harness folder (the folder of the
`.yml`); a file outside that folder is named by its file name only. The outputs are named by their
file name in the output folder. So the provenance holds no absolute path, user name or host name. It
holds no date either, unless `SOURCE_DATE_EPOCH` is set: the same inputs give the same bytes on the
same computer. It names the Graphviz version, the Python version, the platform and the kind of
installation, because the drawing depends on them (AUD-44), and the result of the plan check and the
rule counts of the export (AUD-12, AUD-13).

It also records the change register of the harness (`change_register`, HF7-01, HF7-04): the
latest change version (the last row of the sidecar `changes`, None without a register), the
SHA-256 of the harness as designed (`design_sha256`: the `.yml` and the sidecar without its
`changes` and `layout`, which do not change what is built) and the same SHA-256 at the first
export that carried this change version (`version_design_sha256`). So the next export can tell
that the harness changed while its latest change version did not, or did not move forward by
the version pattern (`register_not_moved`, HF8-02), and
that only the change register (or the layout) changed since the last export
(`register_only_change`). The key is optional: a provenance file without it is read as before."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
import threading
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

import hds
from hds import dot_limit
from hds.config import (
    OUTPUT_FILES,
    Config,
    ConfigError,
    change_version,
    library_entry_candidates,
    library_folder,
    pairs_names,
)
from hds.files import atomic_write
from hds.meta import meta_path_for, version_number
from hds.newer_files import is_newer
from hds.reqs import requirements_path

if TYPE_CHECKING:
    from hds.adapter import HarnessView
    from hds.meta import Meta

FORMAT = "harness-design-studio-provenance"
FORMAT_VERSION = 2
#: The versions that `read_provenance` reads: version 1 has no environment and no checks.
READ_VERSIONS = (1, 2)
TOOL = "harness-design-studio"
TOOL_NAME = "Harness Design Studio"
SUFFIX = ".provenance.json"
#: the outputs an export writes only when asked (the PDF for print, R91; the connection overview,
#: R102; the label list, R142): one in the folder that the last export did not list is from an
#: earlier export, and the check names it (`OutputCheck.old`, HF9-06, decision D3)
OPTIONAL_SUFFIXES = (".pdf", ".overview.pdf", ".labels.csv")
ROLES = {
    "harness": "Harness file",
    "sidecar": "Sidecar",
    "config": "Config file",
    "library": "Library file",
}


def wireviz_version() -> str:
    from wireviz import __version__

    return str(__version__)


#: The longest wait for the version of Graphviz (`dot -V`, HF10-02): a `dot` that answers gives it
#: in well under a second (the first `dot` of a computer reads its fonts: 4.9 s on a fresh Windows
#: runner, R215, but not for `-V`). A program setting, not an engineering value: a `dot` that does
#: not answer gives no version (None, "unknown"), never a wait of the drawing limit.
VERSION_LIMIT_S = 5.0
#: how long a caller waits for a read that runs already: one read and the end of its `dot`
_WAIT_FOR_READ_S = 2 * VERSION_LIMIT_S + 1.0

_version_lock = threading.Lock()  # one `dot -V` at a time
_state_lock = threading.Lock()
_versions: dict[str, str] = {}  # the version of each `dot` that answered, by its path
_reading = False  # a read in the background runs
_gui_thread_waits = True  # False once the Workbench reads the version in the background


def _dot_binary() -> str:
    try:
        from graphviz.backend import dot_command  # type: ignore[import-untyped,unused-ignore]
    except ImportError:  # pragma: no cover - the graphviz package comes with WireViz
        return "dot"
    return str(os.fspath(dot_command.DOT_BINARY))


def graphviz_version(wait: bool = False) -> str | None:
    """The version of the Graphviz `dot` that WireViz starts (`dot -V`), or None when it cannot
    run or does not answer within VERSION_LIMIT_S. Read once for each `dot` that answers.

    In the Workbench (after `read_graphviz_version_later`), the GUI thread does not wait for it
    unless `wait` (an export writes it): while it is not known yet, it is None there (a check of
    the outputs then says nothing about Graphviz) and a read starts in the background. A `dot`
    that hung froze the Workbench for over a minute when the Export window opened (HF10-02)."""
    exe = _dot_binary()
    known = _versions.get(exe)
    if known is not None:
        return known
    if not wait and not _gui_thread_waits and threading.current_thread() is threading.main_thread():
        read_graphviz_version_later()
        return None
    return _read_version(exe)


def _read_version(exe: str) -> str | None:
    """Run `exe -V` at most VERSION_LIMIT_S (`hds.dot_limit.run_limited`); its version or None.
    Waits for a read that runs already, not longer than one read takes."""
    if not _version_lock.acquire(timeout=_WAIT_FOR_READ_S):
        return None  # another read waits on a `dot` that does not answer
    try:
        if exe in _versions:
            return _versions[exe]
        try:
            done = dot_limit.run_limited([exe, "-V"], VERSION_LIMIT_S)
        except (OSError, ValueError, dot_limit.DotStopped):
            return None
        from graphviz.backend.upstream_version import (  # type: ignore[import-untyped,unused-ignore]
            VERSION_PATTERN,
        )

        text = b"".join(x for x in (done.stdout, done.stderr) if x).decode("ascii", "replace")
        found = VERSION_PATTERN.search(text)
        if done.returncode or found is None:
            return None
        version = ".".join(n for n in found.groups() if n is not None)
        _versions[exe] = version
        return version
    finally:
        _version_lock.release()


def read_graphviz_version_later() -> None:
    """Read the Graphviz version in a thread of its own (the Workbench, once it shows); from then
    on the GUI thread never waits for `dot -V` (HF10-02). Starts no second read while one runs."""
    global _gui_thread_waits, _reading
    exe = _dot_binary()
    with _state_lock:
        _gui_thread_waits = False
        if exe in _versions or _reading:
            return
        _reading = True

    def read() -> None:
        global _reading
        try:
            _read_version(exe)
        finally:
            with _state_lock:
                _reading = False

    threading.Thread(target=read, name="hds-graphviz-version", daemon=True).start()


def install_kind() -> str:
    """How this program is installed: `installer` (the frozen program of a package), `wheel`
    (installed by pip into `site-packages`) or `source` (a checkout, also `pip install -e`).
    Read from the place of the package, not from `importlib.metadata`: that loads the `email`
    package, which loads `socket` (rule 6, `tools/release_check.py`)."""
    if getattr(sys, "frozen", False):
        return "installer"
    parts = {p.lower() for p in Path(hds.__file__).resolve().parts}
    return "wheel" if parts & {"site-packages", "dist-packages"} else "source"


def environment() -> dict[str, str | None]:
    """What the drawing depends on besides the inputs and the versions of the tool and WireViz:
    the Graphviz version (None when `dot` cannot run), Python, the platform and the kind of
    installation. No user or host name."""
    return {
        "graphviz_version": graphviz_version(wait=True),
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
    role: str  # "harness", "sidecar", "config" or "library"
    sha256: str
    placeholder: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"file": self.file, "role": self.role, "sha256": self.sha256}
        if self.placeholder is not None:
            out["placeholder"] = self.placeholder
        return out


def library_files(meta: Meta | None, directory: Path | None) -> list[Path]:
    """The library files that the rule library-drift reads for the connectors of `meta` that
    name a library entry (`connectors.<c>.library`): the entry files that can hold the entry
    (`hds.config.library_entry_candidates`) and the sidecar of each, when it exists. Sorted by
    name, each once. Empty when no connector names an entry, or when `config/library.json` in the
    config folder `directory` gives no library folder that exists or cannot be read: then the
    rule reads no file either. An entry file that cannot be read is listed all the same."""
    names = sorted({c.library for c in meta.connectors.values() if c.library}) if meta else []
    if not names:
        return []
    try:
        folder = library_folder(directory)
    except ConfigError:
        return []
    if folder is None or not folder.is_dir():
        return []
    found: set[Path] = set()
    for name in names:
        for path in library_entry_candidates(folder, name):
            found.add(path)
            side = meta_path_for(path)
            if side.is_file():
                found.add(side)
    return sorted(found, key=lambda p: (p.name.casefold(), p.name))


def input_files(
    yml: Path | None,
    meta_path: Path | None,
    config: Config | None,
    base: Path | None = None,
    meta: Meta | None = None,
) -> tuple[InputFile, ...]:
    """The input files, hashed now: the `.yml`, the sidecar, each config file that exists (and
    `config/requirements.csv`, `hds.reqs`) and, with the sidecar data `meta`, the library files
    of `library_files`. Names are relative to `base` (default: the folder of the `.yml`)."""
    if base is None and yml is not None:
        base = Path(yml).parent
    out: list[InputFile] = []
    if yml is not None:
        out.append(InputFile(file_label(yml, base), "harness", sha256_file(yml)))
    if meta_path is not None and Path(meta_path).is_file():
        out.append(InputFile(file_label(meta_path, base), "sidecar", sha256_file(meta_path)))
    if config is not None and config.directory is not None:
        for name in OUTPUT_FILES:
            # a file of a kind folder, and the base file under it or beside it (6.48.0: a kind
            # file changes only the keys that it holds; a placeholder kind file is not used)
            for f in config.file(name).read:
                if f.path is not None and f.path.is_file():
                    label = file_label(f.path, base)
                    out.append(InputFile(label, "config", sha256_file(f.path), f.placeholder))
        naming = config.file("naming")  # the rules read it only for how names pair
        if pairs_names(naming):
            for f in naming.read:
                if f.path is not None and f.path.is_file():
                    label = file_label(f.path, base)
                    out.append(InputFile(label, "config", sha256_file(f.path), f.placeholder))
    directory = config.directory if config is not None else None
    known = requirements_path(directory)  # the rule req-unknown reads it
    if known is not None:
        out.append(InputFile(file_label(known, base), "config", sha256_file(known)))
    for path in library_files(meta, directory):
        out.append(InputFile(file_label(path, base), "library", sha256_file(path)))
    return tuple(out)


def view_inputs(view: HarnessView) -> tuple[InputFile, ...]:
    """The input files of a view (none for the `.yml` of a harness held in memory)."""
    return input_files(view.path, view.meta_path, view.config, meta=view.meta)


def design_sha256(view: HarnessView) -> str | None:
    """The SHA-256 of the harness as designed: the bytes of its `.yml` and its sidecar data
    without the change register (`changes`) and the layout of the connection overview
    (`layout`), which do not change what is built (HF7-01, HF7-04). None for a harness held in
    memory (no `.yml` file) or a `.yml` that cannot be read."""
    if view.path is None:
        return None
    try:
        harness = Path(view.path).read_bytes()
    except OSError:
        return None
    side = view.meta.to_dict()
    side.pop("changes", None)
    side.pop("layout", None)
    text = json.dumps(side, sort_keys=True, ensure_ascii=False, default=str)
    h = hashlib.sha256()
    h.update(sha256_bytes(harness).encode("ascii"))
    h.update(b"\n")
    h.update(text.encode("utf-8"))
    return h.hexdigest()


def latest_version(view: HarnessView) -> str | None:
    """The version of the latest row of the change register of `view`, None without one."""
    latest = view.meta.latest_change
    return latest.version if latest is not None else None


def register_record(view: HarnessView, before: dict[str, Any] | None = None) -> dict[str, Any]:
    """The key `change_register` of the provenance of `view` (see the module). `before` is the
    provenance of the last export into the folder: when it carried the same latest change
    version, its `version_design_sha256` is kept, so the warning of `register_not_moved` stays
    until the register has a new row."""
    design = design_sha256(view)
    version = latest_version(view)
    first = design
    old = (before or {}).get("change_register")
    if (
        version is not None
        and isinstance(old, dict)
        and isinstance(old.get("version_design_sha256"), str)
        and (old.get("latest_version") == version or _not_newer(view, old) is not None)
    ):
        # the same version, or one that does not move forward (HF8-02): the harness is still
        # compared with the one of the version exported before
        first = old["version_design_sha256"]
    return {"latest_version": version, "design_sha256": design, "version_design_sha256": first}


def read_quietly(path: Path) -> dict[str, Any] | None:
    """The provenance file at `path`, or None when there is none or it cannot be read."""
    if not Path(path).is_file():
        return None
    try:
        return read_provenance(path)
    except (OSError, ValueError):
        return None


REGISTER_NOT_MOVED = (
    "{name} changed since {version} was exported, but the change register has no new row: add "
    "one in Design > Change register… (Suggest from Git… can write it)"
)


REGISTER_NOT_NEWER = (
    "{name} changed since {exported} was exported, but the latest row of the change register, "
    "{version}, is not newer than {newer}: add a row with a newer version in Design > Change "
    "register… (Suggest from Git… can write it)"
)
#: the same when the version exported last is that latest row (HF9-17): the harness did not change
#: since that export, the order did not move forward
REGISTER_OLDER_EXPORTED = (
    "{name}: the latest row of the change register, {version}, is not newer than {newer} (the "
    "highest version of the register), so the outputs carry an older Sub-Version than an "
    "earlier export: add a row with a newer version in Design > Change register… (Suggest from "
    "Git… can write it)"
)
REGISTER_OFF_PATTERN = (
    "{name} changed since {exported} was exported, but the latest row of the change register, "
    "{version}, does not follow the pattern {pattern}, so the cable maker cannot tell that it "
    "is newer: add a row in Design > Change register… (Suggest from Git… can write it)"
)


def _not_newer(view: HarnessView, old: dict[str, Any]) -> tuple[str, str] | None:
    """Why the latest version of the change register of `view` does not move forward from the
    register record `old` of the last export (HF8-02): ("older", the newer version) when its
    number by the pattern (`plan.json` `change_version`, letters without case) is not above
    the highest one of the rows before it and, when it is another version, of the version
    exported; ("pattern", the pattern) when it is another version than the one exported and
    does not follow the pattern. None when it moves forward, or without a register."""
    changes = view.meta.changes
    exported = old.get("latest_version")
    if not changes or not isinstance(exported, str):
        return None
    version = changes[-1].version
    try:
        pattern = change_version(view.config)
    except (ConfigError, OSError, ValueError):
        return None
    earlier = [c.version for c in changes[:-1]]
    if exported != version:
        if version_number(version, pattern, ignore_case=False) is None:
            return ("pattern", pattern)
        earlier.append(exported)
    number = version_number(version, pattern)
    numbered = [(n, v) for v in earlier if (n := version_number(v, pattern)) is not None]
    if number is None or not numbered:
        return None
    highest, newer = max(numbered, key=lambda item: item[0])
    return ("older", newer) if number <= highest else None


def register_not_moved(doc: dict[str, Any] | None, view: HarnessView) -> str | None:
    """The warning when the harness `view` changed since its latest change version was first
    exported and the change register has no new row (HF7-01), or its latest row does not move
    forward: a number not above the highest one of the register and of the version exported,
    or another version off the pattern (HF8-02; `REGISTER_NOT_NEWER`, `REGISTER_OFF_PATTERN`).
    None when the harness did not change, when it has no change register, or when the
    provenance `doc` of the last export does not record the register (an export made before)."""
    version = latest_version(view)
    old = (doc or {}).get("change_register")
    if version is None or not isinstance(old, dict):
        return None
    exported = old.get("latest_version")
    if not isinstance(exported, str):
        return None
    then, now = old.get("version_design_sha256"), design_sha256(view)
    if not isinstance(then, str) or now is None or then == now:
        return None
    why = _not_newer(view, old)
    if why is not None and why[0] == "older":
        if exported == version:  # not "changed since SV000 was exported" (HF9-17)
            return REGISTER_OLDER_EXPORTED.format(name=view.name, version=version, newer=why[1])
        return REGISTER_NOT_NEWER.format(
            name=view.name, exported=exported, version=version, newer=why[1]
        )
    if why is not None:
        return REGISTER_OFF_PATTERN.format(
            name=view.name, exported=exported, version=version, pattern=why[1]
        )
    if exported != version:
        return None
    return REGISTER_NOT_MOVED.format(name=view.name, version=version)


# the reasons of `design_difference`: the export that wrote a plan made it from another harness
DESIGN_CHANGED = "the harness changed after the export that wrote this plan"
INPUT_CHANGED = "{files} changed after the export that wrote this plan"
PLAN_CHECK_FAILED = "the check of this plan failed at the export that wrote it"
NO_RECORD = "the export that wrote this plan recorded no SHA-256 of the design"


def design_difference(doc: dict[str, Any] | None, view: HarnessView) -> str | None:
    """Why the harness `view` is not the one that the export of the provenance `doc` made its
    plan from, for a person (`DESIGN_CHANGED`, `INPUT_CHANGED` naming the files, ...); None
    when it is the same (HF7-04, V645-U-01): the same `design_sha256` (the `.yml` and the
    sidecar without its change register and layout), the same files with the same SHA-256 for
    every other input (config, library), and a plan check that did not fail. The versions of
    the tool, WireViz and Graphviz are not compared here (`version_change`). None also without
    a provenance `doc` (nothing to compare)."""
    if doc is None:
        return None
    old = doc.get("change_register")
    now = design_sha256(view)
    if not isinstance(old, dict) or not isinstance(old.get("design_sha256"), str):
        return NO_RECORD
    if now is None or old.get("design_sha256") != now:
        return DESIGN_CHANGED
    # the sidecar may differ, or be new (a register added to a harness without one): its
    # design is compared by `design_sha256`; every other input is the same file
    then = {
        (str(x.get("role", "")), str(x.get("file"))): x.get("sha256")
        for x in doc.get("inputs") or []
        if isinstance(x, dict) and x.get("role") != "sidecar"
    }
    current = {(i.role, i.file): i.sha256 for i in view_inputs(view) if i.role != "sidecar"}
    if then != current:
        keys = then.keys() | current.keys()
        files = sorted({f for key in keys if then.get(key) != current.get(key) for f in [key[1]]})
        shown = ", ".join(files[:3]) + (f" and {len(files) - 3} more" if len(files) > 3 else "")
        return INPUT_CHANGED.format(files=shown)
    plan = doc.get("plan_check")
    if isinstance(plan, dict) and plan.get("status") == "failed":
        return PLAN_CHECK_FAILED
    return None


def version_change(doc: dict[str, Any] | None) -> str:
    """The programs that made the export of the provenance `doc` when they are not those of now:
    `Harness Design Studio 6.43.1` (the tool), or `WireViz 0.4.0`, `Graphviz 2.43.0` when only
    those differ (joined by `, `); empty when they are the same or there is no `doc`."""
    if doc is None:
        return ""
    out = []
    tool = doc.get("tool_version")
    if tool != hds.__version__:
        out.append(f"{TOOL_NAME} {tool}")
    wire = doc.get("wireviz_version")
    if wire != wireviz_version():
        out.append(f"WireViz {wire}")
    dot_then, dot_now = doc.get("graphviz_version"), graphviz_version()
    if dot_then and dot_now and dot_then != dot_now:
        out.append(f"Graphviz {dot_then}")
    return ", ".join(out)


def register_only_change(doc: dict[str, Any] | None, view: HarnessView) -> bool:
    """True when the provenance `doc` of the last export records the harness as designed, and
    only the change register or the layout changed since (HF7-04): the same versions of the tool,
    WireViz and Graphviz (`version_change`), the same input files with the same SHA-256 except
    the sidecar, the same `design_sha256`, and a plan check that did not fail
    (`design_difference`). The tests of the plan are then the same."""
    if doc is None:
        return False
    return design_difference(doc, view) is None and not version_change(doc)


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
    return datetime.fromtimestamp(int(raw), tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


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
    view: HarnessView,
    out_dir: Path,
    outputs: Iterable[Path],
    checks: Checks | None = None,
    before: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The provenance of the outputs of `view` in `out_dir`, with the checks of the export.
    `before`: the provenance of the last export into the folder (`register_record`)."""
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
    doc["change_register"] = register_record(view, before)
    doc["outputs"] = [{"file": f, "sha256": sha256_file(Path(out_dir) / f)} for f in files]
    return doc


def write_provenance(
    view: HarnessView,
    out_dir: Path,
    outputs: Iterable[Path],
    checks: Checks | None = None,
    before: dict[str, Any] | None = None,
) -> Path:
    """Write `<stem>.provenance.json` into `out_dir` and return its path (`before`: see
    `provenance`)."""
    out = provenance_path(out_dir, view.name)
    doc = provenance(view, out_dir, outputs, checks, before)
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    atomic_write(out, text, backup=False)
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


#: why a file of an earlier export beside the outputs is named (HF9-06)
OLD_OUTPUT = "not written by the last export: from an earlier one"


@dataclass
class OutputCheck:
    """What `check_outputs` found. `reasons` say why every output is stale (an input or a
    version changed); `modified` outputs were changed after the export; `missing` are gone.
    `failed` are the checks that failed at the export (the plan check): the outputs are as the
    export made them, but the export found them wrong. `notes` are for the reader only (open
    rule errors at the export) and do not make the result fail. `old` are files of an earlier
    export beside the outputs that the last export did not write (`<stem>.labels.csv`, a PDF):
    printed from, they show an older harness, so the outputs are not called current (HF9-06)."""

    reasons: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    current: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)
    modified: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    old: list[str] = field(default_factory=list)
    # the version of HDS that made the outputs when it is newer than this one (UPG-14): an export
    # here would replace them with older ones, so the check does not say "Export again"
    newer: str = ""

    @property
    def ok(self) -> bool:
        return not (
            self.reasons or self.failed or self.stale or self.modified or self.missing or self.old
        )

    def lines(self) -> list[str]:
        out = list(self.reasons) + list(self.failed)
        out += [f"stale: {f}" for f in self.stale]
        out += [f"modified: {f} (changed after the export)" for f in self.modified]
        out += [f"missing: {f}" for f in self.missing]
        out += [f"old: {f} ({OLD_OUTPUT})" for f in self.old]
        out += list(self.notes)
        total = len(self.current) + len(self.stale) + len(self.modified) + len(self.missing)
        if self.ok:
            out.append(f"{total} output(s) are current.")
        elif self.modified:
            out.append(
                f"{len(self.current)} of {total} output(s) are current. Save a copy of each "
                "modified output before you export again: the export replaces it."
            )
        elif self.old and not (self.reasons or self.failed or self.stale or self.missing):
            out.append(
                f"{total} output(s) are current, but {len(self.old)} file(s) of an earlier "
                "export lie beside them. Delete them, or export with them again."
            )
        elif self.failed and not (self.reasons or self.stale or self.missing):
            out.append(
                f"{total} output(s) are as the export made them, but its plan check failed. "
                "Fix the harness and export again."
            )
        elif self.newer:
            out.append(
                f"{len(self.current)} of {total} output(s) are current. They were made by a "
                f"newer version ({self.newer}): export with that version, or update HDS on this "
                "PC."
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


def _input_name(key: tuple[str, str]) -> str:
    """The name of an input in a line of the check: a library file says so."""
    role, name = key
    return f"{name} (library)" if role == "library" else name


def check_outputs(path: Path, inputs_now: Sequence[InputFile]) -> OutputCheck:
    """Compare the provenance file at `path` with the inputs as they are now and with the output
    files next to it. ValueError when the file cannot be read as a provenance file."""
    doc = read_provenance(path)
    result = OutputCheck()
    made = (doc.get("tool_version"), doc.get("wireviz_version"))
    now = (hds.__version__, wireviz_version())
    if is_newer(made[0], now[0]):
        result.newer = str(made[0])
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
    # An input is its role and its name: a library file outside the harness folder is named by
    # its file name only, which can be the name of the harness file too.
    then = {(str(x.get("role", "")), x["file"]): x["sha256"] for x in doc["inputs"]}
    current = {(i.role, i.file): i.sha256 for i in inputs_now}
    for key, sha in then.items():
        if key not in current:
            result.reasons.append(
                f"{_input_name(key)}: was an input of the export, is not an input now"
            )
        elif current[key] != sha:
            result.reasons.append(f"{_input_name(key)}: changed since the export")
    for key in current:
        if key not in then:
            result.reasons.append(f"{_input_name(key)}: is a new input since the export")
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
    stem = Path(path).name.removesuffix(SUFFIX)
    listed = {x["file"] for x in doc["outputs"]}
    result.old = [
        f"{stem}{s}"
        for s in OPTIONAL_SUFFIXES
        if f"{stem}{s}" not in listed and (folder / f"{stem}{s}").is_file()
    ]
    return result


__all__ = [
    "FORMAT",
    "FORMAT_VERSION",
    "Checks",
    "InputFile",
    "OutputCheck",
    "OLD_OUTPUT",
    "OPTIONAL_SUFFIXES",
    "REGISTER_NOT_MOVED",
    "REGISTER_NOT_NEWER",
    "REGISTER_OLDER_EXPORTED",
    "REGISTER_OFF_PATTERN",
    "check_outputs",
    "design_difference",
    "design_sha256",
    "environment",
    "file_label",
    "graphviz_version",
    "input_files",
    "install_kind",
    "latest_version",
    "library_files",
    "modified_outputs",
    "provenance",
    "provenance_path",
    "read_provenance",
    "read_quietly",
    "register_not_moved",
    "register_only_change",
    "version_change",
    "register_record",
    "sha256_bytes",
    "sha256_file",
    "stamp",
    "stamp_lines",
    "view_inputs",
    "write_provenance",
]
