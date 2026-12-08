# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""All the texts of the Workbench are in one module, `hds/gui/strings.py` (REQ-I18N-01).

The test reads the GUI modules (AST, no display) and fails when a text is written in one of them
instead of in the strings module:
- a literal text (a string with a letter, an f-string with a letter) given to a Qt text call or
  constructor (`setText`, `setWindowTitle`, `QLabel(...)`, `QPushButton(...)`, `addMenu`,
  `setToolTip`, `setPlaceholderText`, the texts of a message box, ...) or to a call of the
  Workbench that shows a text (`show_message`, `message.emit`, the undo text of `store.apply`,
  the title of a dialog, `DocError`);
- a module constant that holds a sentence (two or more words).
A string without a letter (`""`, `":"`, `"\\n"`) is not a text. The exceptions are listed in
`ALLOWED` with the reason."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUI = ROOT / "src" / "hds" / "gui"
STRINGS = GUI / "strings.py"

# Qt calls that put a text on the screen
QT_TEXT_CALLS = {
    "setText", "setWindowTitle", "setToolTip", "setStatusTip", "setWhatsThis",
    "setPlaceholderText", "setAccessibleName", "setAccessibleDescription", "setTitle",
    "setIconText", "setHeaderLabels", "setHorizontalHeaderLabels", "setVerticalHeaderLabels",
    "setLabelText", "setInformativeText", "setDetailedText", "setHtml", "setPlainText",
    "setMarkdown", "setPrefix", "setSuffix", "setSpecialValueText", "setTabText",
    "setTabToolTip", "setItemText", "setItemData", "showMessage", "addMenu", "addAction",
    "addTab", "insertTab", "addItem", "addItems", "insertItem", "insertItems", "addButton",
    "addRow", "insertRow", "information", "warning", "critical", "question",
    "getOpenFileName", "getSaveFileName", "getExistingDirectory", "QLabel", "QPushButton",
    "QToolButton", "QCheckBox", "QRadioButton", "QGroupBox", "QAction", "QMenu", "QToolBar",
    "QListWidgetItem", "QTreeWidgetItem", "QTableWidgetItem", "QStandardItem", "QMessageBox",
    "QGraphicsSimpleTextItem", "QGraphicsTextItem",
}  # fmt: skip
# calls of the Workbench that show a text: the status bar, the undo text, a dialog title, a
# refused edit
HDS_TEXT_CALLS = {
    "show_message", "emit", "apply", "_action", "note_label", "TextDialog", "_FolderRow",
    "_group", "__init__", "DocError",
}  # fmt: skip
TEXT_CALLS = QT_TEXT_CALLS | HDS_TEXT_CALLS
# methods of a text whose arguments are parts of the text
STR_METHODS = {"join", "format", "strip", "rstrip", "lstrip", "replace"}

# (file, start of the text) -> why the text is not in strings.py. Keep this list short.
ALLOWED: dict[tuple[str, str], str] = {
    ("app.py", "usage: harness-design-studio-gui"): (
        "the command line output of the launcher, printed before Qt starts"
    ),
    ("__init__.py", "The Workbench needs the Qt binding"): (
        "the command line output of the launcher, printed when Qt is missing"
    ),
    ("theme/tokens.py", "JetBrains Mono"): "a font family, not a text",
    ("theme/style.py", "Fusion"): "the name of the Qt style that the theme style is based on",
}


def _allowed(where: str, text: str) -> bool:
    return any(where == w and text.startswith(start) for w, start in ALLOWED)


def _has_letter(text: str) -> bool:
    return any(c.isalpha() for c in text)


def _texts(node: ast.AST) -> list[str]:
    """The literal texts in an argument: strings with a letter, the literal parts of f-strings,
    and the texts inside a list, a choice (`a if c else b`), a sum or a text method."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value] if _has_letter(node.value) else []
    if isinstance(node, ast.JoinedStr):
        parts = [v.value for v in node.values if isinstance(v, ast.Constant)]
        text = "".join(str(p) for p in parts)
        return [ast.unparse(node)] if _has_letter(text) else []
    if isinstance(node, ast.List | ast.Tuple | ast.Set):
        return [t for e in node.elts for t in _texts(e)]
    if isinstance(node, ast.Starred):
        return _texts(node.value)
    if isinstance(node, ast.IfExp):
        return _texts(node.body) + _texts(node.orelse)
    if isinstance(node, ast.BoolOp):
        return [t for v in node.values for t in _texts(v)]
    if isinstance(node, ast.BinOp):
        return _texts(node.left) + _texts(node.right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr in STR_METHODS:
            args = [*node.args, *(k.value for k in node.keywords)]
            return _texts(node.func.value) + [t for a in args for t in _texts(a)]
    return []


def _call_name(node: ast.Call) -> str:
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def literal_texts(source: str) -> list[tuple[int, str, str]]:
    """(line, call, text) of each literal text given to a text call."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and _call_name(node) in TEXT_CALLS:
            for arg in [*node.args, *(k.value for k in node.keywords)]:
                found += [(node.lineno, _call_name(node), t) for t in _texts(arg)]
    return found


def sentence_constants(source: str) -> list[tuple[int, str, str]]:
    """(line, name, text) of each module constant that holds two or more words."""
    found = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = ", ".join(ast.unparse(t) for t in targets)
            for text in _texts(node.value):
                if len(text.split()) >= 2:
                    found.append((node.lineno, names, text))
    return found


def _gui_files() -> list[Path]:
    return sorted(p for p in GUI.rglob("*.py") if p != STRINGS)


def _where(path: Path) -> str:
    return path.relative_to(GUI).as_posix()


def test_the_scan_finds_texts_and_leaves_names_and_symbols() -> None:
    source = """
label = QLabel("Hello")
button.setText(f"Saved {name}.")
box.setToolTip(TIP if ok else "Not ready")
status.showMessage(" ".join(["Added", name]))
store.apply(f"Add {cid}", edit)
self.store.message.emit(S.SAVED.format(name=name))
item.setText(f"{cid}:{pin}")
combo.addItem("", data)
w.setObjectName("main_toolbar")
QLabel(rec.get("type"))
TITLE = "Two words"
NAME = "word"
"""
    texts = [t for _, _, t in literal_texts(source)]
    assert texts == ["Hello", "f'Saved {name}.'", "Not ready", "Added", "f'Add {cid}'"]
    assert [t for _, _, t in sentence_constants(source)] == ["Two words"]


def test_no_text_outside_the_strings_module() -> None:
    files = _gui_files()
    assert len(files) > 10
    found = []
    for path in files:
        source = path.read_text(encoding="utf-8")
        for line, call, text in literal_texts(source):
            if not _allowed(_where(path), text):
                found.append(f"{_where(path)}:{line}: {call}({text!r})")
        for line, name, text in sentence_constants(source):
            if not _allowed(_where(path), text):
                found.append(f"{_where(path)}:{line}: {name} = {text!r}")
    assert not found, "move these texts to hds/gui/strings.py:\n" + "\n".join(found)


def test_the_exceptions_are_few_and_still_there() -> None:
    assert len(ALLOWED) <= 5
    for (where, start), why in ALLOWED.items():
        assert why
        assert start in (GUI / where).read_text(encoding="utf-8"), (where, start)


def _module_names() -> list[str]:
    tree = ast.parse(STRINGS.read_text(encoding="utf-8"))
    names = []
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.append(node.target.id)
        elif isinstance(node, ast.Assign):
            names += [t.id for t in node.targets if isinstance(t, ast.Name)]
    return names


def test_the_strings_module_holds_texts_only() -> None:
    tree = ast.parse(STRINGS.read_text(encoding="utf-8"))
    imports = [n for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom)]
    assert {m.module for m in imports if isinstance(m, ast.ImportFrom)} <= {"__future__", "typing"}
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.ClassDef)]
    names = _module_names()
    assert len(names) == len(set(names)), "a name is defined twice"
    assert all(n.isupper() or n == "__future__" for n in names), names


@pytest.mark.parametrize("name", _module_names())
def test_each_text_is_used(name: str) -> None:
    """No text in strings.py is left over: each one is used by a GUI module."""
    uses = (f"S.{name}", f" {name}\n", f" {name},", f"({name})", f"= {name}\n", f"import {name}")
    for path in _gui_files():
        source = path.read_text(encoding="utf-8")
        if any(u in source for u in uses):
            return
    pytest.fail(f"{name} is not used by a GUI module")


def test_the_texts_have_no_qt_markup() -> None:
    """Plain text only: no HTML that Qt would render (an image or a link would load)."""
    import hds.gui.strings as strings

    for name in _module_names():
        value = getattr(strings, name)
        values = value.values() if isinstance(value, dict) else value
        texts = [value] if isinstance(value, str) else list(values)
        for t in texts:
            text = t if isinstance(t, str) else " ".join(t)
            assert "<a " not in text and "<img" not in text and "href" not in text, name
