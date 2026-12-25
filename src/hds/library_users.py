# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where the connectors of a library entry are used in a project, and their update in every
harness of the project at once (R68).

The users of an entry are the connectors of the harnesses of a project folder (the `.yml` files
in it, not in its subfolders, as a rename reads them) whose sidecar `library` names the entry.
The list comes from the files, never from what someone remembers. Each one has its state, the
side of the rule library-drift (R47):

- `same`: the connector matches the entry;
- `library changed`: the entry changed since the add; the connector was not edited here;
- `changed here`: the connector was edited in the harness; the entry is as it was at the add;
- `both`: both changed;
- `differs`: it differs, and the sidecar has no `library_hash` to tell which side changed;
- `not in the library`: the library has no entry of that name (any more).

`plan_update` reads the project and says, per harness, what an update of one entry would
change. A harness with a connector `changed here`, `both` or `differs` is not updated unless the
person asks for it (`force`, or its own tick in the Workbench): the update would undo an edit, or
(`differs`) the sidecar cannot tell whether it would (HF4-09). The
other harnesses are updated by `write_update`, each written once with its `.bak`
(`HarnessDoc.save`). Nothing is written by `library_users` or `plan_update`.

    lib = load_library(lib_dir)
    users = library_users(project, lib, "D38")
    plan = plan_update(project, lib, "D38")
    written = write_update(plan, pick={"harness_a", "harness_b"})"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from hds.library import Library, LibraryEntry, LibraryError, changed, drift, update_entry
from hds.yaml_writer import HarnessDoc

SAME = "same"
LIBRARY_CHANGED = "library changed"
CHANGED_HERE = "changed here"
BOTH = "both"
DIFFERS = "differs"
NOT_IN_LIBRARY = "not in the library"
# the states in the order a list shows them, and the side words of `hds.library.changed`
STATES = (SAME, LIBRARY_CHANGED, CHANGED_HERE, BOTH, DIFFERS, NOT_IN_LIBRARY)
_SIDES = {"library": LIBRARY_CHANGED, "here": CHANGED_HERE, "both": BOTH}
# a connector in one of these states was edited in the harness (the summary counts them)
EDITED = (CHANGED_HERE, BOTH)
# a connector in one of these states keeps what it has unless the person asks for the update:
# an edit here, or (`differs`, no `library_hash`) a difference that may be an edit here (HF4-09)
KEPT = (*EDITED, DIFFERS)


@dataclass(frozen=True)
class Use:
    """One connector of a harness of the project that names a library entry."""

    harness: str  # the file name without `.yml`
    path: Path  # the `.yml` file
    connector: str
    entry: str  # the sidecar `library`
    state: str  # one of STATES
    found: tuple[str, ...] = ()  # what differs, in the words of the rule library-drift

    def to_dict(self) -> dict[str, object]:
        return {
            "harness": self.harness,
            "file": self.path.name,
            "connector": self.connector,
            "entry": self.entry,
            "state": self.state,
            "differences": list(self.found),
        }


@dataclass
class Users:
    """The users of the library entries in a project folder, and the harnesses that cannot be
    read (file, reason)."""

    folder: Path
    uses: list[Use] = field(default_factory=list)
    problems: list[tuple[Path, str]] = field(default_factory=list)

    def harnesses(self, entry: str | None = None) -> list[str]:
        """The harnesses that use `entry` (any entry: None), each once, in file order."""
        return list(dict.fromkeys(u.harness for u in self.uses if entry in (None, u.entry)))

    def entries(self) -> list[str]:
        """The entries used, each once, in name order."""
        return sorted({u.entry for u in self.uses})

    def of(self, entry: str) -> list[Use]:
        return [u for u in self.uses if u.entry == entry]

    def edited(self, entry: str) -> list[str]:
        """The harnesses with a connector of `entry` that was changed here (or both sides)."""
        return list(dict.fromkeys(u.harness for u in self.of(entry) if u.state in EDITED))

    def summary(self, entry: str) -> str:
        """`Used in 6 harnesses (2 changed here)`: the count of harnesses that use `entry`, and
        how many of them have a connector changed here."""
        n = len(self.harnesses(entry))
        text = "Used in no harness" if n == 0 else f"Used in {n} harness{'' if n == 1 else 'es'}"
        edited = len(self.edited(entry))
        return text + (f" ({edited} changed here)" if edited else "")

    def to_dict(self) -> dict[str, object]:
        return {
            "folder": str(self.folder),
            "uses": [u.to_dict() for u in self.uses],
            "unreadable": [{"file": p.name, "reason": why} for p, why in self.problems],
        }


def harness_files(folder: str | Path) -> list[Path]:
    """The harnesses of the project folder: its `.yml` files, by name (not its subfolders)."""
    root = Path(folder)
    return sorted((p for p in root.glob("*.yml") if p.is_file()), key=lambda p: p.name)


def _named(path: Path) -> set[str]:
    """The library entries that the sidecar of the harness `path` names (a fast first look; an
    unreadable sidecar names none here, and the full read says why)."""
    meta = path.with_name(path.name.removesuffix(".yml") + ".meta.yaml")
    try:
        data = yaml.safe_load(meta.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return set() if not meta.exists() else {""}
    connectors = data.get("connectors") if isinstance(data, dict) else None
    if not isinstance(connectors, dict):
        return set()
    out = set()
    for record in connectors.values():
        name = record.get("library") if isinstance(record, dict) else None
        if isinstance(name, str) and name.strip():
            out.add(name.strip())
    return out


def state_of(doc: HarnessDoc, cid: str, entry: LibraryEntry | None) -> tuple[str, list[str]]:
    """The state of the connector `cid` of `doc` against its library entry (None: the library
    has no such entry), and what differs."""
    if entry is None:
        return NOT_IN_LIBRARY, []
    found = drift(doc, cid, entry)
    if not found:
        return SAME, []
    side = changed(doc, cid, entry)
    return (_SIDES[side] if side else DIFFERS), found


def _entry(lib: Library, name: str) -> LibraryEntry | None:
    try:
        return lib.find(name)
    except LibraryError:
        return None


def library_users(
    folder: str | Path,
    lib: Library,
    entry: str | None = None,
    docs: Mapping[str, HarnessDoc] | None = None,
) -> Users:
    """The connectors of the harnesses of `folder` whose sidecar `library` names `entry` (each
    entry: None), with their state. `docs` gives the document to read in place of the file for
    a harness (by its name without `.yml`): the open harness of the Workbench as it is now."""
    out = Users(Path(folder))
    docs = docs or {}
    for path in harness_files(folder):
        stem = path.name.removesuffix(".yml")
        doc = docs.get(stem)
        if doc is None:
            named = _named(path)
            if not named or (entry is not None and entry not in named and "" not in named):
                continue
            try:
                doc = HarnessDoc.load(path)
            except (OSError, ValueError) as exc:
                out.problems.append((path, str(exc)))
                continue
        for cid in doc.connectors:
            name = doc.meta.connector(cid).library
            if not name or (entry is not None and name != entry):
                continue
            state, found = state_of(doc, cid, _entry(lib, name))
            out.uses.append(Use(stem, path, cid, name, state, tuple(found)))
    return out


# the states in which the rule library-drift reports a connector (a library version to take)
DRIFTS = (LIBRARY_CHANGED, CHANGED_HERE, BOTH, DIFFERS)


def device_drift(folder: str | Path, lib: Library, device: str) -> list[str]:
    """The harnesses of `folder` (by name without `.yml`) with a connector of the library
    device `device` that differs from its entry now, so that their Check shows library-drift
    (CHK-A04: Save as device… named every harness that uses the device, also those that match
    it). A harness that cannot be read is left out."""
    out: list[str] = []
    for path in harness_files(folder):
        named = _named(path)
        if not any(n.split(":", 1)[0].strip() == device for n in named):
            continue
        try:
            doc = HarnessDoc.load(path)
        except (OSError, ValueError):
            continue
        for cid in doc.connectors:
            name = doc.meta.connector(cid).library
            if not name or name.split(":", 1)[0].strip() != device:
                continue
            if state_of(doc, cid, _entry(lib, name))[0] in DRIFTS:
                out.append(path.name.removesuffix(".yml"))
                break
    return out


@dataclass
class HarnessUpdate:
    """What an update of one entry changes in one harness: per connector that differs, its
    state and what differs. `ticked` is the default choice: False when a connector was changed
    here (the update would undo that edit) or differs with no `library_hash` (`KEPT`), `why`
    says so."""

    harness: str
    path: Path
    uses: list[Use]
    ticked: bool = True
    why: str = ""

    @property
    def connectors(self) -> list[str]:
        return [u.connector for u in self.uses]

    def lines(self) -> list[str]:
        """What the update changes, one line per difference, each with its connector."""
        return [f"{u.connector}: {line}" for u in self.uses for line in u.found]


@dataclass
class UpdatePlan:
    """The update of the entry `entry` in the harnesses of `folder`: the harnesses that change
    (`updates`), those that match already (`same`) and those that cannot be read."""

    folder: Path
    entry: LibraryEntry
    updates: list[HarnessUpdate] = field(default_factory=list)
    same: list[str] = field(default_factory=list)
    problems: list[tuple[Path, str]] = field(default_factory=list)


def plan_update(
    folder: str | Path,
    lib: Library,
    entry: str,
    docs: Mapping[str, HarnessDoc] | None = None,
) -> UpdatePlan:
    """What an update of the entry `entry` would change in each harness of `folder`. Raises
    `LibraryError` when the library has no such entry. Nothing is written."""
    found = lib.find(entry)
    users = library_users(folder, lib, entry, docs)
    plan = UpdatePlan(Path(folder), found, problems=list(users.problems))
    for harness in users.harnesses(entry):
        uses = [u for u in users.uses if u.harness == harness]
        differ = [u for u in uses if u.state != SAME]
        if not differ:
            plan.same.append(harness)
            continue
        edited = [u.connector for u in differ if u.state in EDITED]
        unknown = [u.connector for u in differ if u.state == DIFFERS]
        whys = []
        if edited:
            whys.append(
                f"{', '.join(edited)} {'was' if len(edited) == 1 else 'were'} changed in this "
                "harness since the add; the update would undo that edit"
            )
        if unknown:
            whys.append(
                f"{', '.join(unknown)} {'differs' if len(unknown) == 1 else 'differ'} from the "
                "entry and the sidecar has no library_hash, so it cannot tell which side changed: "
                "look at the lines"
            )
        kept = bool(edited or unknown)
        plan.updates.append(
            HarnessUpdate(harness, differ[0].path, differ, not kept, "; ".join(whys))
        )
    return plan


@dataclass
class UpdateResult:
    """What `write_update` did: the harnesses updated (with what differed and the files
    written), the harnesses left as they were and why."""

    updated: list[tuple[str, list[str], list[Path]]] = field(default_factory=list)
    left: list[tuple[str, str]] = field(default_factory=list)


def write_update(
    plan: UpdatePlan,
    pick: Collection[str] | None = None,
    *,
    force: bool = False,
    skip: Mapping[str, str] | None = None,
) -> UpdateResult:
    """Update the harnesses of `plan` and write each one once (its `.yml` and sidecar, each with
    its `.bak`). `pick` names the harnesses to update (default: the ticked ones, and with
    `force` also the others). `skip` names harnesses not to touch and why (the open harness
    with unsaved edits). A harness that cannot take the update is left with its reason; the
    others are still written."""
    result = UpdateResult()
    skip = skip or {}
    for item in plan.updates:
        chosen = (item.ticked or force) if pick is None else item.harness in pick
        if item.harness in skip:
            result.left.append((item.harness, skip[item.harness]))
            continue
        if not chosen:
            result.left.append((item.harness, item.why or "not ticked"))
            continue
        try:
            doc = HarnessDoc.load(item.path)
            lines = [
                f"{cid}: {line}"
                for cid in item.connectors
                for line in update_entry(doc, cid, plan.entry, force=True)
            ]
            written = [p for p in [*doc.save(item.path), *doc.copied] if p is not None]
        except (OSError, ValueError) as exc:
            result.left.append((item.harness, str(exc)))
            continue
        result.updated.append((item.harness, lines, written))
    return result
