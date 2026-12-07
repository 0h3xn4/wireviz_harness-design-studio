"""One undo stack for the whole editor.

The editor state is one `HarnessDoc` (a pure WireViz dict plus its `Meta`). Every change is a
function that edits a copy of the document; `DocStore.apply` runs it and pushes one undo step
that holds the document before and after. Undo and redo swap the whole document, so every action
(a drag of a wire, a paste of 40 rows, a rename) is exactly one step.

Selection ids are text:
  ``conn:J1``     a connector or splice
  ``pin:J1:3``    a pin
  ``wire:W1:2``   wire 2 of cable W1
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TypeVar

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QUndoCommand, QUndoStack

from hds.adapter import HarnessError
from hds.meta import MetaError
from hds.yaml_writer import DocError, HarnessDoc

T = TypeVar("T")

#: The errors an edit can raise. `apply` reports them and changes nothing.
EDIT_ERRORS = (DocError, HarnessError, MetaError, ValueError, KeyError)


def conn_id(cid: str) -> str:
    return f"conn:{cid}"


def pin_id(cid: str, pin: object) -> str:
    return f"pin:{cid}:{pin}"


def wire_id(cable: str, wire: int) -> str:
    return f"wire:{cable}:{wire}"


def split_id(item: str) -> tuple[str, ...]:
    """``"wire:W1:2"`` -> ``("wire", "W1", "2")``. Connector ids hold no colon."""
    kind, _, rest = item.partition(":")
    if kind == "conn":
        return (kind, rest)
    head, _, tail = rest.rpartition(":")
    return (kind, head, tail)


class _Swap(QUndoCommand):
    def __init__(self, store: DocStore, text: str, before: HarnessDoc, after: HarnessDoc) -> None:
        super().__init__(text)
        self._store = store
        self._before = before
        self._after = after

    def redo(self) -> None:
        self._store._set(self._after.copy())

    def undo(self) -> None:
        self._store._set(self._before.copy())


class DocStore(QObject):
    """Owns the document, the file path, the undo stack and the selection."""

    changed = Signal()  # the document changed (edit, undo, redo, new, open)
    selection_changed = Signal(list)  # list[str] of selection ids
    message = Signal(str)  # one line for the status bar
    path_changed = Signal()  # file name or saved state changed

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._doc = HarnessDoc()
        self._path: Path | None = None
        self._selection: list[str] = []
        self.undo_stack = QUndoStack(self)
        self.undo_stack.cleanChanged.connect(self.path_changed)

    # ---- state ------------------------------------------------------------------------------
    @property
    def doc(self) -> HarnessDoc:
        """The live document. Read it; change it only through `apply`."""
        return self._doc

    @property
    def path(self) -> Path | None:
        return self._path

    @property
    def is_empty(self) -> bool:
        return not self._doc.connectors and not self._doc.cables

    @property
    def is_saved(self) -> bool:
        return self.undo_stack.isClean()

    def title(self) -> str:
        name = self._path.name if self._path else "Untitled"
        return name if self.is_saved else f"{name} *"

    def _set(self, doc: HarnessDoc) -> None:
        self._doc = doc
        self._prune_selection()
        self.changed.emit()

    # ---- edits ------------------------------------------------------------------------------
    def apply(self, text: str, edit: Callable[[HarnessDoc], T]) -> T | None:
        """Run `edit` on a copy of the document. On success push one undo step and return the
        result of `edit`; on error report it, change nothing and return None."""
        before = self._doc.copy()
        work = self._doc.copy()
        try:
            result = edit(work)
        except EDIT_ERRORS as exc:
            self.message.emit(f"{text}: {exc}")
            return None
        self.undo_stack.push(_Swap(self, text, before, work))
        return result

    # ---- files ------------------------------------------------------------------------------
    def new(self) -> None:
        self._path = None
        self.undo_stack.clear()
        self._set(HarnessDoc())
        self.path_changed.emit()

    def open(self, path: str | Path) -> None:
        """Load a `.yml` (and its `.meta.yaml`). Raises DocError, HarnessError or MetaError."""
        p = Path(path)
        doc = HarnessDoc.load(p)
        doc.check()
        self._path = p
        self.undo_stack.clear()
        self._set(doc)
        self.path_changed.emit()

    def save(self, path: str | Path | None = None) -> Path:
        """Write the `.yml` and `.meta.yaml`. Raises on a document WireViz refuses."""
        p = Path(path) if path is not None else self._path
        if p is None:
            raise DocError("Give a file name.")
        self._doc.save(p)
        self._path = p
        self.undo_stack.setClean()
        self.path_changed.emit()
        return p

    # ---- selection --------------------------------------------------------------------------
    @property
    def selection(self) -> list[str]:
        return list(self._selection)

    def select(self, items: Iterable[str]) -> None:
        new = list(dict.fromkeys(items))
        if new != self._selection:
            self._selection = new
            self.selection_changed.emit(list(new))

    def _exists(self, item: str) -> bool:
        parts = split_id(item)
        doc = self._doc
        if parts[0] == "conn":
            return parts[1] in doc.connectors
        if parts[0] == "pin":
            return parts[1] in doc.connectors and parts[2] in doc.pins(parts[1])
        if parts[0] == "wire":
            return any(w.cable == parts[1] and str(w.wire) == parts[2] for w in doc.wires())
        return False

    def _prune_selection(self) -> None:
        kept = [s for s in self._selection if self._exists(s)]
        if kept != self._selection:
            self._selection = kept
            self.selection_changed.emit(list(kept))
