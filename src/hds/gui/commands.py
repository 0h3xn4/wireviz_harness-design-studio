"""One undo stack for the whole editor.

The editor state is one `HarnessDoc` (a pure WireViz dict plus its `Meta`). Every change is a
function that edits a copy of the document; `DocStore.apply` runs it and pushes one undo step
that holds the document before and after. Undo and redo swap the whole document, so every action
(a drag of a wire, a paste of 40 rows, a rename) is exactly one step.

An undo step does not keep the documents as objects: it keeps each one as a `Snapshot` (the
document packed into bytes, about 170 KB for 20,000 wires instead of about 18 MB of objects that
the garbage collector must walk). An edit packs the document, unpacks it as the copy to change,
and packs the result; undo and redo unpack one snapshot (REQ-PERF-01). A document in the store is
never changed in place: read `doc`; change it only through `apply`.

Selection ids are text:
  ``conn:J1``     a connector or splice
  ``pin:J1:3``    a pin
  ``wire:W1:2``   wire 2 of cable W1
  ``cable:W1``    cable W1 (its shield)

The store also keeps the state of the files: the content hash of the `.yml` and `.meta.yaml` at
the last open or save (to see a change on disk) and the sidecar as it was then (packed), so that
rows that another program added to the change register (`changes --add`) can be taken in under
the person's edits (HF8-07), the autosave copies
(`<file>.autosave`, `hds.files`) of work that is not saved yet, and whether the file is
read-only (it cannot be written: a save needs a new name, and no autosave copy is written next to
it). An autosave copy that was offered and kept ("Not now") belongs to no session: nothing removes
or overwrites it until the person restores or deletes it (E2E-H-01).
"""

from __future__ import annotations

import contextlib
import gc
import hashlib
import pickle
import re
import zlib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any, TypeVar

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QUndoCommand, QUndoStack

from hds.adapter import HarnessError, file_words
from hds.drawn_texts import new_text_problems
from hds.files import (
    PairError,
    autosave_paths,
    can_write,
    disk_message,
    disk_state,
    read_autosave_base,
    remove_autosave,
    write_autosave,
    write_files,
)
from hds.gui import strings as S
from hds.meta import Change, HarnessMeta, Meta, MetaError, meta_from_text, meta_path_for
from hds.pigtail import Applied, apply_pigtail, fill_wires
from hds.project_rename import follow as follow_rename
from hds.vocabulary import SHIPPED, Types
from hds.yaml_words import MisreadWord, quote_conflicts, quoted
from hds.yaml_writer import DocError, HarnessDoc, Wire

T = TypeVar("T")

#: The errors an edit can raise. `apply` reports them and changes nothing.
EDIT_ERRORS = (DocError, HarnessError, MetaError, ValueError, KeyError)


def refuse_undrawable(before: dict[str, Any], after: dict[str, Any]) -> None:
    """A `DocError` when an edit gives a connector or cable a text that Graphviz cannot draw
    (`Smith & Sons`, E2E-H-04): neither upstream WireViz nor the Preview could draw the harness
    any more. A text that the file held already (written by hand) does not stop the edit; the
    rule text-not-drawable names it."""
    problems = new_text_problems(before, after)
    if problems:
        raise DocError(problems[0].message() + ".")


def conn_id(cid: str) -> str:
    return f"conn:{cid}"


def pin_id(cid: str, pin: object) -> str:
    return f"pin:{cid}:{pin}"


def wire_id(cable: str, wire: int) -> str:
    return f"wire:{cable}:{wire}"


def cable_id(cable: str) -> str:
    return f"cable:{cable}"


def _sha(raw: bytes) -> str:
    """The content hash of a file as `hds.files.disk_state` gives it."""
    return hashlib.sha256(raw).hexdigest()


def _without_changes(meta: Meta) -> dict[str, Any]:
    """The sidecar `meta` without its change register, to compare the rest."""
    return replace(meta, changes=[]).to_dict()


_BARE_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_IN_METRES = re.compile(r"(\d+(?:\.\d+)?)\s*m")


def length_unit(cable: dict[str, Any]) -> str:
    """The unit of the length of a cable: its `length_unit`, or m (the WireViz default)."""
    return str(cable.get("length_unit") or "m")


def length_text(cable: dict[str, Any]) -> str:
    """The length of a cable with its unit ("1.2 m", "300 mm"); "" when it has none."""
    value = cable.get("length")
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return value
    number = int(value) if isinstance(value, float) and value.is_integer() else value
    return f"{number} {length_unit(cable)}"


def length_entry(doc: HarnessDoc, cable: str, text: object) -> object:
    """The length a person typed for `cable`, as `HarnessDoc.set_wire` takes it. A bare number
    for a cable whose length is not in metres is refused (the person writes the unit: D3 of the
    audit); "1.5 m" for a cable in metres is the number. Any other text goes to `set_wire` as it
    was typed, so that its message quotes it."""
    if not isinstance(text, str):
        return text
    t = text.strip()
    c = doc.cables.get(cable, {})
    unit = length_unit(c)
    if _BARE_NUMBER.fullmatch(t) and unit != "m":
        raise DocError(S.LENGTH_NEEDS_UNIT.format(text=t, cable=cable, unit=unit))
    m = _IN_METRES.fullmatch(t)
    if m and unit == "m":
        return m.group(1)
    return t


def cable_field_message(doc: HarnessDoc, cable: str, field: str) -> str:
    """After a gauge or length edit through one wire: the text that says that all wires of the
    cable changed ("" for a cable of one wire)."""
    c = doc.cables.get(cable)
    if c is None:
        return ""
    n = max(int(c.get("wirecount") or 0), sum(1 for w in doc.wires() if w.cable == cable))
    if n <= 1:
        return ""
    value = length_text(c) if field == "length" else str(c.get(field) or "")
    name = S.FIELD_LABELS.get(field, field.capitalize())
    if not value:
        return S.CABLE_FIELD_CLEARED.format(field=name, n=n, cable=cable)
    return S.CABLE_FIELD_SET.format(field=name, n=n, cable=cable, value=value)


def change_joint_pins(store: DocStore, cid: str, side: str, add: bool) -> str | None:
    """Add one input or output (`side` "input" or "output") to joint `cid`, or remove its last
    one (`add` False): one undo step, and a message with the counts after it. Returns the pin
    added or removed, or None (the store reported why)."""
    action = S.JOINT_PIN_ACTIONS[(side, add)]

    def edit(doc: HarnessDoc) -> str:
        return doc.add_joint_pin(cid, side) if add else doc.remove_joint_pin(cid, side)

    pin = store.apply(S.UNDO_JOINT_PIN.format(action=action, cid=cid), edit)
    if pin is None:
        return None
    sides = store.doc.joint_sides(cid)
    n, m = (len(sides[0]), len(sides[1])) if sides is not None else (0, 0)
    store.message.emit(S.JOINT_PIN_DONE[add].format(pin=pin, cid=cid, n=n, m=m))
    return pin


def split_id(item: str) -> tuple[str, ...]:
    """``"wire:W1:2"`` -> ``("wire", "W1", "2")``. Connector and cable ids hold no colon (a new
    name cannot hold one); a pin name can (``"pin:X1:A:1"`` -> ``("pin", "X1", "A:1")``,
    E2E-H-10)."""
    kind, _, rest = item.partition(":")
    if kind in ("conn", "cable"):
        return (kind, rest)
    head, _, tail = rest.partition(":")
    return (kind, head, tail)


# Python runs a full collection of reference cycles when 10 younger collections (the third value
# of `gc.get_threshold()`) have passed and the objects made since the last one are a quarter of the
# rest. Each edit makes a whole new document (`Snapshot.doc`): on a big harness (20,000 wires)
# hundreds of thousands of dicts and lists, so a full collection, about 0.3 s over everything the
# Workbench holds, came in most edits (REQ-PERF-01). The old document is freed by reference
# counting at once (a document holds no cycles), so the Workbench waits for 100 younger
# collections instead: a full collection then comes about once in ten edits of a big harness.
FULL_COLLECTION_AFTER = 100


def collect_cycles_less_often() -> None:
    """Raise the third threshold of the cycle collector to `FULL_COLLECTION_AFTER` (never lower
    it; the other two thresholds stay). The collector stays on."""
    young, middle, old = gc.get_threshold()
    if old < FULL_COLLECTION_AFTER:
        gc.set_threshold(young, middle, FULL_COLLECTION_AFTER)


_GONE = object()  # a key that a mapping does not hold (`merged_values`)


def merged_values(base: object, theirs: object, mine: object) -> Any:
    """The three-way merge of sidecar values (E2E-H-03): `mine` with each value that `theirs`
    changed from `base` where `mine` still holds the `base` value; where both changed a value,
    `mine` stays. Mappings are merged key by key (a key removed in `theirs` and not changed in
    `mine` goes; a key added in `theirs` comes); every other value (a text, a list) is one
    value."""
    maps = isinstance(theirs, dict) and isinstance(mine, dict)
    if maps and (base is _GONE or isinstance(base, dict)):
        assert isinstance(theirs, dict) and isinstance(mine, dict)
        old = base if isinstance(base, dict) else {}
        out = {}
        for key in [*mine, *(k for k in theirs if k not in mine)]:
            value = merged_values(old.get(key, _GONE), theirs.get(key, _GONE), mine.get(key, _GONE))
            if value is not _GONE:
                out[key] = value
        return out
    if theirs == base:
        return mine
    return theirs if mine == base else mine


class Snapshot:
    """A document packed into bytes (pickle, then zlib). `doc()` gives a new document that is
    equal to the one packed, with all its values (the same as `copy.deepcopy`). The bytes are
    made by this program in memory and never read from a file."""

    def __init__(self, doc: HarnessDoc) -> None:
        self._data = zlib.compress(pickle.dumps(doc, protocol=pickle.HIGHEST_PROTOCOL), 1)

    def doc(self) -> HarnessDoc:
        doc = pickle.loads(zlib.decompress(self._data))
        assert isinstance(doc, HarnessDoc)
        return doc

    def __len__(self) -> int:
        return len(self._data)

    def same(self, other: Snapshot) -> bool:
        """True when both hold the same bytes: the same document, with its values in the same
        order. (Equal documents can still pack differently; then this is False.)"""
        return self._data == other._data


class _Swap(QUndoCommand):
    """One undo step: the document before and after, as snapshots. The first redo (the push)
    puts the edited document itself in place and packs it.

    The step also keeps the selection (UX-CANVAS-07): Undo selects again what was selected when
    the change was made (after Undo of a delete: the items that came back), and Redo selects what
    was selected when the step was undone. Both send `DocStore.restored` with it, so that the
    canvas can bring those items into view."""

    def __init__(
        self,
        store: DocStore,
        text: str,
        before: Snapshot,
        after: HarnessDoc,
        packed: Snapshot | None = None,
    ) -> None:
        super().__init__(text)
        self._store = store
        self._before = before
        self._edited: HarnessDoc | None = after
        self._after: Snapshot | None = packed  # `after` packed already (by `apply`)
        self._selection_before = store.selection
        self._selection_after: list[str] = []
        # a connector rename (old, new) that the other sidecars of the folder follow (R43):
        # Undo and Redo change the renames to carry at the next save with it (E2E-H-05)
        self.carried: tuple[str, str] | None = None

    def redo(self) -> None:
        if self._edited is not None:
            doc, self._edited = self._edited, None
            if self._after is None:
                self._after = Snapshot(doc)
            self._store._set(doc)
        else:
            assert self._after is not None
            if self.carried is not None:
                self._store.carry = follow_rename(self._store.carry, *self.carried)
            self._store._set(self._after.doc())
            self._store._restore_selection(self._selection_after)

    def undo(self) -> None:
        self._selection_after = self._store.selection
        if self.carried is not None:
            old, new = self.carried
            self._store.carry = follow_rename(self._store.carry, new, old)
        self._store._set(self._before.doc())
        self._store._restore_selection(self._selection_before)

    def rewrite(self, edit: Callable[[HarnessDoc], object]) -> None:
        """Run `edit` on the document before and after this step (`DocStore.follow`)."""
        before = self._before.doc()
        edit(before)
        self._before = Snapshot(before)
        if self._edited is not None:
            edit(self._edited)
        if self._after is not None:
            after = self._after.doc()
            edit(after)
            self._after = Snapshot(after)


class DocStore(QObject):
    """Owns the document, the file path, the undo stack and the selection."""

    changed = Signal()  # the document changed (edit, undo, redo, new, open)
    selection_changed = Signal(list)  # list[str] of selection ids
    message = Signal(str)  # one line for the status bar
    failed = Signal(str)  # an edit was refused: its message (it is also sent as `message`)
    path_changed = Signal()  # file name or saved state changed
    restored = Signal(list)  # Undo or Redo selected these ids again (to bring them into view)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        collect_cycles_less_often()
        self._doc = HarnessDoc()
        self._canon: Snapshot | None = None  # `_doc` packed (`_packed`), None: not yet
        self._path: Path | None = None
        self._disk: tuple[str | None, ...] = ()
        # the sidecar as this store read or wrote it last (zlib), b"" for none (HF8-07)
        self._sidecar = b""
        # the file that the last save replaced under a new name (Save as over another harness):
        # its old content is only in `<file>.bak` now (HF8-01); None after any other save
        self.replaced: Path | None = None
        self._read_only = False
        self._selection: list[str] = []
        self._wires: list[Wire] | None = None  # `doc.wires()`, read once per document
        # The connector renames that the other sidecars of the folder follow at the next save
        # (R43): the name on disk -> the name now. A new, opened or saved document has none.
        self.carry: dict[str, str] = {}
        self.undo_stack = QUndoStack(self)
        self.undo_stack.cleanChanged.connect(self.path_changed)
        # the types of the config folder of the harness (its pigtail colour codes, R94); the
        # window sets it
        self.types: Callable[[], Types] = lambda: SHIPPED
        # why config/types.json cannot be read, else None (UPG-09): while it is set, `types`
        # gives the shipped types, so the edits that take a name or a choice from them are
        # refused with this text (`types_refusal`); the window sets it
        self.types_problem: Callable[[], str | None] = lambda: None
        # in an edit (the document given), move the blocks under the blocks of connectors down
        # for the pin rows added to them (connector -> rows), so that a block does not grow
        # over the one below (V645-B-02); the Harness tab sets it, "+ pin" and the Pins field
        # of the Inspector call it
        self.room_for_pins: Callable[[HarnessDoc, Mapping[str, int]], None] = lambda _d, _r: None
        # an edit in progress that is not in the document yet (a run of arrow keys on the
        # Harness tab, R109): put in at the next change, save or saved-state question
        self._pending: Callable[[], object] | None = None
        # the words of the files on disk that YAML reads as something else (R167), as of the
        # last open or save
        self.yaml_words: tuple[MisreadWord, ...] = ()
        # True while the files on disk are the ones this store read or wrote last: False after
        # `accept_disk` (Keep mine, a file gone from the disk), so that Save writes (UPG-02)
        self.as_read = False
        # the autosave copy next to the file was offered and kept (Not now), or cannot be read:
        # it is not the copy of this work, so nothing removes or overwrites it (E2E-H-01)
        self._kept_copy = False
        # the state of the files on disk that Save must ask about before it writes over them
        # (`disk_unasked`): a restored copy that is older than the file (E2E-H-02), a reload
        # that failed (E2E-H-11); None: none
        self._unasked: tuple[str | None, ...] | None = None

    # ---- state ------------------------------------------------------------------------------
    @property
    def doc(self) -> HarnessDoc:
        """The live document. Read it; change it only through `apply`."""
        return self._doc

    def wires(self) -> list[Wire]:
        """`doc.wires()`, read once for each document (it is never changed in place). Read the
        list; do not change it."""
        if self._wires is None:
            self._wires = self._doc.wires()
        return self._wires

    @property
    def path(self) -> Path | None:
        return self._path

    @property
    def read_only(self) -> bool:
        """True when the open file cannot be written (Save needs a new name)."""
        return self._read_only

    @property
    def is_empty(self) -> bool:
        return not self._doc.connectors and not self._doc.cables

    @property
    def has_work(self) -> bool:
        """True when the document holds work that a person made: a connector or a cable, or an
        edit that is not saved, such as the title or the notes of a new harness (CHK-B13: the
        crash autosave did not keep those)."""
        return not self.is_empty or not self.undo_stack.isClean()

    @property
    def is_saved(self) -> bool:
        self.finish_pending()  # a move still in progress counts as a change (R109)
        return self.undo_stack.isClean()

    def set_pending(self, finish: Callable[[], object] | None) -> None:
        """`finish` puts an edit in progress into the document (with `apply`); the store calls
        it once before the next change, save, open, Undo or question of the saved state, so that
        nothing reads the document without it. None: no edit in progress."""
        self._pending = finish

    def finish_pending(self) -> None:
        """Put the edit in progress (`set_pending`) into the document now."""
        finish, self._pending = self._pending, None
        if finish is not None:
            finish()

    def title(self) -> str:
        name = self._path.name if self._path else S.UNTITLED
        if self._read_only:
            name += S.READ_ONLY_SUFFIX
        return name if self.is_saved else S.UNSAVED_SUFFIX.format(name=name)

    def _set(self, doc: HarnessDoc) -> None:
        self._doc = doc
        self._canon = None
        self._wires = None
        self._prune_selection()
        self.changed.emit()

    # ---- edits ------------------------------------------------------------------------------
    def apply(self, text: str, edit: Callable[[HarnessDoc], T]) -> T | None:
        """Run `edit` on a copy of the document. On success push one undo step and return the
        result of `edit`; on error report it, change nothing and return None."""
        self.finish_pending()
        before = self._packed()
        work = before.doc()  # the copy to change
        try:
            result = edit(work)
            refuse_undrawable(self._doc.data, work.data)
        except EDIT_ERRORS as exc:
            message = S.EDIT_FAILED.format(what=text, error=exc)
            self.message.emit(message)
            self.failed.emit(message)
            return None
        after = Snapshot(work)
        if after.same(before):  # a value entered again as it was: no step, no "*" (E2E-H-12)
            return result
        self.undo_stack.push(_Swap(self, text, before, work, after))
        self._canon = after  # the document now is `work`, packed as `after`
        return result

    def _packed(self) -> Snapshot:
        """The document packed so that the same document packs to the same bytes again: a
        document read from a file packs differently the first time (the names of its values are
        other objects than after a first unpack), so it is packed, unpacked and packed once."""
        if self._canon is None:
            self._canon = Snapshot(Snapshot(self._doc).doc())
        return self._canon

    def apply_wiring(self, text: str, edit: Callable[[HarnessDoc], T]) -> T | None:
        """`apply` for an edit that adds wires: each new wire without a colour that ends on a pin
        of a connector with a pigtail colour code gets the colour of that pin, in the same undo
        step (R94). A colour typed in the same edit stays."""
        types = self.types()

        def run(doc: HarnessDoc) -> T:
            before = {(w.cable, w.wire) for w in doc.wires()}
            result = edit(doc)
            new = [(w.cable, w.wire) for w in doc.wires() if (w.cable, w.wire) not in before]
            fill_wires(doc, types, new)
            return result

        return self.apply(text, run)

    def follow(self, edit: Callable[[HarnessDoc], object]) -> None:
        """Run `edit` on the document and on every state of the undo stack, without a step of
        its own: a change that another window wrote into the file on disk (a requirement renamed
        in Design > Requirements…) goes under the unsaved steps, so that Undo takes back the
        person's own edits and keeps it, and the saved state stays the file on disk (HF3-12).
        `edit` changes the values it is given in place and must not fail on any state."""
        self.finish_pending()
        work = Snapshot(self._doc).doc()
        edit(work)
        swaps = [self.undo_stack.command(i) for i in range(self.undo_stack.count())]
        for swap in swaps:
            assert isinstance(swap, _Swap)
            swap.rewrite(edit)
        self._set(work)

    # ---- files ------------------------------------------------------------------------------
    def new(self, kind: str | None = None) -> None:
        """An empty document; `kind` is its sidecar `harness.kind` (one of `hds.meta.KINDS`;
        None: not set). It is a part of the new document, not an undo step. The autosave copy of
        the file before is removed (its work was saved or discarded). Raises `MetaError` for a
        kind that is not one of `hds.meta.KINDS`; then nothing changes."""
        self.finish_pending()
        doc = HarnessDoc()
        if kind is not None:
            doc.meta.harness = HarnessMeta.read("harness", {"kind": kind})
        self.drop_autosave()
        self._path = None
        self._disk = ()
        self._sidecar = b""
        self.replaced = None
        self._read_only = False
        self._kept_copy = False
        self._unasked = None
        self.carry = {}
        self.yaml_words = ()
        self.undo_stack.clear()
        self._set(doc)
        self.path_changed.emit()

    def new_from(self, doc: HarnessDoc, text: str) -> None:
        """`doc` as a new document without a file name (an import): an empty document, then
        `doc` as one undo step `text`, so it is not saved and Undo empties it. The document is
        kept as it is, with its folder and pictures: the first save copies the pictures of an
        import next to the new file."""
        self.new()
        self.undo_stack.push(_Swap(self, text, Snapshot(self._doc), doc))

    def open(self, path: str | Path) -> None:
        """Load a `.yml` (and its `.meta.yaml`). Raises DocError, HarnessError or MetaError."""
        p = Path(path)
        doc = HarnessDoc.load(p, checked=True)
        self.finish_pending()
        self.drop_autosave()
        self._kept_copy = self._kept_copy and p == self._path  # a reload keeps it kept
        self._unasked = None
        self._path = p
        self._note_disk()
        self.replaced = None
        self._read_only = not can_write(*self._files(p))
        self.carry = {}
        self._note_words()
        self.undo_stack.clear()
        self._set(doc)
        self.path_changed.emit()

    def reload(self) -> None:
        """Read the file again from the disk; the changes that are not saved go."""
        if self._path is None:
            raise DocError(S.NO_FILE_YET)
        self.open(self._path)

    def save(self, path: str | Path | None = None) -> Path:
        """Write the `.yml` and `.meta.yaml`. Raises on a document WireViz refuses."""
        self.finish_pending()
        p = Path(path) if path is not None else self._path
        if p is None:
            raise DocError(S.GIVE_FILE_NAME)
        if self._read_only and p == self._path:
            raise DocError(S.FILE_READ_ONLY.format(name=p.name))
        replaced = p != self._path and p.is_file()
        numbers = {f.name for f in self.types().harness_fields if f.number}
        self._doc.save(p, self._kept_words(p), numbers)
        self.drop_autosave()  # the copy of the old name (Save as)
        self._kept_copy = self._kept_copy and p == self._path
        self._unasked = None
        self._path = p
        self._note_disk()
        self.replaced = p if replaced else None
        self._read_only = False
        self.carry = {}
        self._note_words()
        self.drop_autosave()  # the copy of the new name
        self.undo_stack.setClean()
        self.path_changed.emit()
        return p

    def _kept_words(self, path: Path) -> tuple[MisreadWord, ...]:
        """The words of the files read last that YAML reads as something else, named for the
        files of `path` (a Save as): a save writes each as the file wrote it, in quotes, where
        the value is still the one read (CHKF-04: Not now, then a save, lost a contact `NO`)."""
        if self._path is None or not self.yaml_words:
            return ()
        before, after = self._files(self._path), self._files(path)
        names = {b.name: a.name for b, a in zip(before, after, strict=True)}
        return tuple(replace(w, file=names.get(w.file, w.file)) for w in self.yaml_words)

    def _note_words(self) -> None:
        """Note the words of the files on disk that YAML reads as something else."""
        assert self._path is not None
        yml, mp = self._files(self._path)
        try:
            text = yml.read_bytes().decode("utf-8")
            self.yaml_words = file_words(yml, text, mp, self.types())
        except (OSError, UnicodeDecodeError):
            self.yaml_words = ()

    def quote_words(self) -> int:
        """Write the files of the open harness with each word of `yaml_words` in quotes
        (`hds.yaml_words.quoted`: nothing else of the files changes, the files before stay as
        `<file>.bak`) and read them again as one undo step: Undo gives back the document as it
        was read before, not saved. Returns the count of words quoted. Raises `DocError` (the
        disk) or what `open` raises; the files are then as they were."""
        self.finish_pending()
        assert self._path is not None
        files = self._files(self._path)
        writes: dict[Path, str] = {}
        before: dict[Path, str] = {}
        for path in files:
            own = [w for w in self.yaml_words if w.file == path.name]
            if own:
                before[path] = path.read_bytes().decode("utf-8")  # its line ends stay
                writes[path] = quoted(before[path], own)
        if files[0] in before:  # a pin that a connection names as read (CHKF-05): say so
            why = quote_conflicts(before[files[0]], self.yaml_words)
            if why:
                raise DocError(S.QUOTE_CONFLICT.format(why="; ".join(why)))
        try:
            write_files(writes)
        except PairError as exc:
            error = disk_message(exc.cause, exc.path)
            raise DocError(S.QUOTE_DISK_FAILED.format(error=error)) from exc
        n = len(self.yaml_words)
        try:
            doc = HarnessDoc.load(files[0])
        except EDIT_ERRORS:
            write_files(before)  # the files as they were: they opened
            raise
        self.undo_stack.push(_Swap(self, S.UNDO_QUOTE_WORDS, Snapshot(self._doc), doc))
        self._note_disk()
        self._note_words()
        self.undo_stack.setClean()
        self.path_changed.emit()
        return n

    @staticmethod
    def _files(path: Path) -> tuple[Path, Path]:
        return path, meta_path_for(path)

    # ---- a change on disk -------------------------------------------------------------------
    def disk_changed(self) -> bool:
        """True when the `.yml` or `.meta.yaml` on disk is not what this store read or wrote
        last (another program changed, removed or wrote it)."""
        if self._path is None:
            return False
        return disk_state(self._files(self._path)) != self._disk

    def accept_disk(self, unread: bool = False) -> None:
        """Take the files on disk as seen: the next check compares with them. They are not
        what the document holds (`as_read`), so the next Save writes them. `unread`: they could
        not be read (a reload failed), so the next Save still asks before it writes over them
        (`disk_unasked`, E2E-H-11)."""
        if self._path is not None:
            self._note_disk()
            self.as_read = False
            if unread:
                self._unasked = self._disk

    def disk_unasked(self) -> bool:
        """True when Save must ask before it writes over the files on disk, although they are
        the ones seen last: they could not be read (E2E-H-11), or a restored autosave copy is
        older than them (E2E-H-02). False once the files changed again, or after a save or an
        open."""
        if self._unasked is None or self._path is None:
            return False
        return disk_state(self._files(self._path)) == self._unasked

    def _note_disk(self) -> None:
        """Note the files of the open harness as they are on disk now (see `disk_changed`)."""
        assert self._path is not None
        yml, mp = self._files(self._path)
        try:
            raw = mp.read_bytes()
        except OSError:
            raw = None
        self._disk = (disk_state([yml])[0], None if raw is None else _sha(raw))
        self._sidecar = b"" if raw is None else zlib.compress(raw)
        self.as_read = True

    def changed_on_disk(self) -> list[Path]:
        """The files of the open harness (the `.yml`, the `.meta.yaml`) that are not on disk
        what this store read or wrote last."""
        if self._path is None or not self._disk:
            return []
        files = self._files(self._path)
        states = zip(files, disk_state(files), self._disk, strict=True)
        return [f for f, now, was in states if now != was]

    def take_new_changes(self) -> list[Change] | None:
        """HF8-07: when the only change on disk is rows that another program added at the end of
        the change register in the sidecar (`harness-design-studio changes --add`), and the
        register of this document is still as it was read, take those rows into the document
        under the person's own edits (`follow`: Undo takes back the person's edits, not the
        rows), take the files on disk as seen and return the rows that came in. None when that
        is not the case: then nothing changes and the person is asked."""
        path = self._path
        if path is None:
            return None
        yml, mp = self._files(path)
        if self.changed_on_disk() != [mp]:
            return None
        try:
            raw = mp.read_bytes()
            disk = meta_from_text(mp, raw.decode("utf-8"))
            text = zlib.decompress(self._sidecar).decode("utf-8") if self._sidecar else ""
            base = meta_from_text(mp, text) if text else Meta()
        except (OSError, UnicodeDecodeError, MetaError):
            return None
        old = list(base.changes)
        if (
            len(disk.changes) <= len(old)
            or disk.changes[: len(old)] != old
            or self._doc.meta.changes != old
            or _without_changes(disk) != _without_changes(base)
        ):
            return None
        rows = list(disk.changes)

        def take(doc: HarnessDoc) -> None:
            if doc.meta.changes == old:  # a state with a register edit of its own keeps it
                doc.meta.changes = list(rows)

        self.follow(take)
        self._disk = (self._disk[0], _sha(raw))
        self._sidecar = zlib.compress(raw)
        return rows[len(old) :]

    def follow_sidecar(self) -> bool:
        """E2E-H-03: when the only change on disk is the sidecar, which another window of this
        Workbench wrote (a rename in Design > Types), take each value that it changed into the
        document and into every state of the undo stack where that value is still as read
        (`follow`, `merged_values`): the person's unsaved edits and Undo stay, a value that the
        person changed too keeps the person's value, and the saved state is the file on disk.
        Returns False, and changes nothing, when that cannot be done (the `.yml` changed too,
        a sidecar that cannot be read): then the person is asked."""
        path = self._path
        if path is None:
            return False
        mp = self._files(path)[1]
        if self.changed_on_disk() != [mp]:
            return False
        try:
            raw = mp.read_bytes() if mp.is_file() else b""
            disk = meta_from_text(mp, raw.decode("utf-8")).to_dict() if raw else {}
            text = zlib.decompress(self._sidecar).decode("utf-8") if self._sidecar else ""
            base = meta_from_text(mp, text).to_dict() if text else {}
        except (OSError, UnicodeDecodeError, MetaError):
            return False

        def take(doc: HarnessDoc) -> None:
            with contextlib.suppress(MetaError, ValueError, TypeError):
                doc.meta = Meta.from_dict(merged_values(base, disk, doc.meta.to_dict()))

        self.follow(take)
        self._note_disk()
        return True

    # ---- autosave ---------------------------------------------------------------------------
    def autosave_files(self) -> tuple[Path, Path] | None:
        """The autosave copies of the open file (they need not exist)."""
        return autosave_paths(*self._files(self._path)) if self._path is not None else None

    @property
    def copy_next_to_file(self) -> bool:
        """True when the autosave copy of this work can go next to the file: it has a name, it
        can be written, and no kept copy of other work is there (E2E-H-01, E2E-H-07)."""
        return self._path is not None and not self._read_only and not self._kept_copy

    def write_autosave(self, report: bool = True) -> bool:
        """Write the autosave copy of work that is not saved next to the file, with the record
        of the file state that the work was read from (E2E-H-02); remove it when all is saved.
        Returns True when a copy was written. A file that has no name yet, a read-only file and
        a file whose kept copy waits (`copy_next_to_file`) get no copy here. `report`: an error
        of the disk is said in the status line."""
        if not self.copy_next_to_file:
            return False
        assert self._path is not None
        if self.is_saved:
            self.drop_autosave()
            return False
        try:
            write_autosave(
                *self._files(self._path), self._doc.to_yaml(), self._doc.to_meta(), self._disk
            )
        except OSError as exc:
            if report:
                self.message.emit(S.NO_AUTOSAVE.format(error=disk_message(exc, self._path)))
            return False
        return True

    def drop_autosave(self) -> None:
        """Remove the autosave copy of this work. A kept copy (`keep_autosave`) stays."""
        if self.copy_next_to_file:
            assert self._path is not None
            remove_autosave(*self._files(self._path))

    def keep_autosave(self) -> None:
        """The autosave copy next to the file was offered and the person keeps it for later (Not
        now), or it cannot be read: it is not the copy of this work, so no save, open, close or
        autosave of this work removes or overwrites it (E2E-H-01). The next open of the file
        offers it again."""
        if self._path is not None:
            self._kept_copy = True

    def delete_autosave(self) -> None:
        """Remove the autosave copy next to the file, also a kept one (the person deletes it)."""
        self._kept_copy = False
        self.drop_autosave()

    def read_autosave(self) -> HarnessDoc | None:
        """The autosave copy of the open file, when there is one that differs from the file.
        A copy that is the same as the file is removed. Raises DocError, HarnessError or
        MetaError for a damaged copy."""
        files = self.autosave_files()
        if files is None or self._path is None or not files[0].is_file():
            return None
        a_yml, a_meta = files
        doc = HarnessDoc.load(a_yml, a_meta, name=a_yml.name)
        if doc.to_yaml() == self._doc.to_yaml() and doc.to_meta() == self._doc.to_meta():
            self.delete_autosave()
            return None
        return doc

    def autosave_is_older(self) -> bool:
        """True when the files on disk changed after the autosave copy was made from them
        (E2E-H-02): the copy records the state it was made from. A copy without that record (of
        HDS 6.43 or older) is older when the file was written after the copy."""
        files = self.autosave_files()
        if files is None or self._path is None:
            return False
        base = read_autosave_base(self._path)
        if base is not None:
            return tuple(self._disk) != base
        try:
            copy = files[0].stat().st_mtime
            return any(f.stat().st_mtime > copy for f in self._files(self._path) if f.exists())
        except OSError:
            return False

    def restore(self, doc: HarnessDoc, text: str = S.UNDO_RESTORE, older: bool = False) -> None:
        """Put `doc` in place of the document as one undo step (not saved). The copy next to the
        file is the copy of this work from now on. `older`: the copy was made from an older
        state of the files on disk (`autosave_is_older`), so the next Save asks before it
        writes over them (E2E-H-02)."""
        self.finish_pending()
        self._kept_copy = False
        self.undo_stack.push(_Swap(self, text, Snapshot(self._doc), doc.copy()))
        if older and self._path is not None:
            self._unasked = self._disk
            self.as_read = False

    def mark_carried(self, old: str, new: str) -> None:
        """The last undo step renamed connector `old` to `new`, and the other sidecars of the
        folder follow it at the next save: Undo and Redo of that step change the renames to carry
        with it, also after the save that carried it (E2E-H-05)."""
        stack = self.undo_stack
        step = stack.command(stack.index() - 1)
        if isinstance(step, _Swap):
            step.carried = (old, new)

    # ---- selection --------------------------------------------------------------------------
    @property
    def selection(self) -> list[str]:
        return list(self._selection)

    def select(self, items: Iterable[str]) -> None:
        new = list(dict.fromkeys(items))
        if new != self._selection:
            self._selection = new
            self.selection_changed.emit(list(new))

    def _restore_selection(self, items: list[str]) -> None:
        """Select the items of `items` that the document has (after Undo or Redo) and send
        `restored` with them."""
        kept = self._existing(items)
        self.select(kept)
        self.restored.emit(list(kept))

    def exists(self, item: str) -> bool:
        """True when the selection id `item` names an item of the document."""
        return self._exists(item)

    def _exists(self, item: str) -> bool:
        parts = split_id(item)
        doc = self._doc
        if parts[0] == "conn":
            return parts[1] in doc.connectors
        if parts[0] == "pin":
            return parts[1] in doc.connectors and parts[2] in doc.pins(parts[1])
        if parts[0] == "wire":
            return any(w.cable == parts[1] and str(w.wire) == parts[2] for w in self.wires())
        if parts[0] == "cable":
            return parts[1] in doc.cables
        return False

    def _existing(self, items: Iterable[str]) -> list[str]:
        """The ids of `items` that name an item of the document, in their order."""
        wires: set[tuple[str, str]] | None = None  # read once, not once per selected wire
        kept = []
        for s in items:
            parts = split_id(s)
            if parts[0] == "wire":
                if wires is None:
                    wires = {(w.cable, str(w.wire)) for w in self.wires()}
                if (parts[1], parts[2]) in wires:
                    kept.append(s)
            elif self._exists(s):
                kept.append(s)
        return kept

    def _prune_selection(self) -> None:
        kept = self._existing(self._selection)
        if kept != self._selection:
            self._selection = kept
            self.selection_changed.emit(list(kept))


def apply_pigtail_colours(store: DocStore, cid: str) -> Applied | None:
    """Apply pigtail colours (R94): every wire on the connector `cid` gets the colour of its pin
    in the pigtail colour code of the connector, in one undo step; the status line says how many
    wires changed and which. None when refused (no code; the message says why) or when nothing
    changed (no undo step then)."""
    problem = store.types_problem()
    if problem is not None:  # the codes of the project are not known (UPG-09)
        store.message.emit(problem)
        return None
    types = store.types()
    name = store.doc.meta.connector(cid).pigtail if cid in store.doc.connectors else None
    if not name:
        store.message.emit(S.PIGTAIL_NO_CODE.format(cid=cid))
        return None
    try:
        preview = apply_pigtail(store.doc.copy(), types, cid)
    except ValueError as exc:
        store.message.emit(S.EDIT_FAILED.format(what=S.APPLY_PIGTAIL, error=exc))
        return None
    if preview.spliced:  # the leads are spliced: the wire colours are free (R104 TPL-04)
        store.message.emit(S.PIGTAIL_SPLICED.format(code=name, cid=cid))
        return None
    skipped = S.PIGTAIL_SKIPPED.format(pins=", ".join(preview.skipped)) if preview.skipped else ""
    if not preview.changed:
        store.message.emit(S.PIGTAIL_APPLIED_NONE.format(code=name, cid=cid, skipped=skipped))
        return None
    done = store.apply(S.UNDO_APPLY_PIGTAIL.format(cid=cid), lambda d: apply_pigtail(d, types, cid))
    if done is None:
        return None
    shown = [c.text for c in done.changed[:4]]
    more = ", …" if len(done.changed) > 4 else ""
    store.message.emit(
        S.PIGTAIL_APPLIED.format(
            code=name,
            cid=cid,
            n=len(done.changed),
            changes=f" ({', '.join(shown)}{more})",
            skipped=skipped,
        )
    )
    return done
