# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The import boundaries of `src/hds` (CLAUDE.md, "Layout"). Each module of hds is in one layer of
`tools/components.py` (LAYERS) and imports only from its own layer entry and the layers below it:

      pictures    hds.block_icons (the pictures of the block types; standard library and
                  defusedxml only), below every other layer
    0 files       hds.files (safe writes, lock files, autosave copies), hds.pin_rows (the rows of
                  a connector face): standard library only; hds.colours (the colour tables of
                  WireViz, the only module of hds that reads them)
    1 base        hds, hds.meta, hds.config, hds.pins, hds.git_show, hds.git_author, hds.sexpr,
                  hds.odf_read (the safe reader of .ods tables), hds.pin_face (the places of the
                  pins on a picture of a connector face)
    2 reqs        hds.reqs (the known requirement IDs of config/requirements.csv)
    3 adapter     hds.adapter (the only entry to a harness: it calls wireviz.parse())
    4 provenance  hds.provenance (the stamp of the plan, the rule report and the export)
    5 model       hds.blocks (the block diagram model, the exception of rule 1; it reads no
                  harness)
    6 core        hds.yaml_writer, hds.drc.*, hds.diff, hds.pin_matrix (the Pin matrix rows),
                  hds.budget (the mass and length budget)
    7 plan        hds.ods.* (the harness plan holds the rule report of hds.drc)
    8 io          hds.wires_io, hds.schema, hds.library (a connector library), hds.example_copy,
                  hds.clipboard (the clipboard text of copy and paste), hds.block_outputs (the
                  drawing and the list of the block diagram), hds.block_changes (the block
                  diagram of now against a Git revision)
      overview    hds.overview (the connection overview of a harness, the second exception of
                  rule 1: nodes and grouped lines from the view)
    9 edit        hds.block_edit (the canvas edits of the block diagram)
   10 verify      hds.verify_icd (a harness against an ICD wire list or a KiCad netlist)
   11 project     hds.connection_list (the box pins that the harnesses of a folder reach),
                  hds.project_status (the status table of the harnesses of a folder)
   12 bench       hds.mate_sheet (the bench sheets of a folder: safe-to-mate, chain test)
   13 trace       hds.trace (the requirement trace matrix of a folder)
   14 interfaces  hds.interfaces (the interfaces between the devices of a folder)
   15 changes     hds.interface_changes (the interfaces of now against a Git revision)
      project diff  hds.project_diff (what changed in a project since a Git revision, R181)
   16 diagram     hds.block_verify (the harnesses of a folder against the block diagram)
      tie         hds.block_tie (the ties by name of a folder written as ties by id)
   17 connect     hds.block_harness (a new harness from interfaces of the block diagram)
   18 report      hds.project_report (the project report of the Workbench)
   19 import      hds.tool_import (the harness files and templates of the tool format)
      sheet       hds.harness_pdf (the harness drawing for print: WireViz's PNG and BOM rows on a
                  sheet with a title frame; it imports no WireViz and draws nothing of the harness)
      overview pdf  hds.overview_pdf (the PDF of the connection overview, with the PDF writer of
                  hds.block_outputs and the title frame of hds.harness_pdf)
   20 export      hds.export (every output of a harness, for the command line and the Workbench)
   21 cli         hds.cli
   22 gui         hds.gui.*

The core (layers 0 to 20) imports no Qt, no command line parser and no hds.gui or hds.cli. Only the
modules in WIREVIZ_IMPORTS import WireViz, and only what is listed there for them. Only the
modules in PARSE_CALLERS call `wireviz.parse()`. Outside `hds.drc`, `hds.ods` and `hds.yaml_writer`,
only their public modules are imported. The network boundary is in tests/test_offline.py."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def _components() -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module("components")


C = _components()
MODULES: dict[str, Path] = C.modules()

# The modules that import WireViz, and what they import. `wireviz.wireviz` is the module of
# `parse()`; the others are helpers that hds uses as WireViz has them (no copy of their code).
WIREVIZ_IMPORTS: dict[str, set[str]] = {
    # parse() for the Harness object; the colour lookup that finds unknown colour codes
    # and the keys of a connector and a cable, for a plain message on a wrong key (E2E-H-15)
    "hds.adapter": {
        "wireviz.wireviz",
        "wireviz.Harness",
        "wireviz.wv_colors",
        "wireviz.DataClasses",
    },
    "hds.cli": {"wireviz"},  # the version
    # its folder; parse() writes the outputs; the BOM rows of the PDF for print as WireViz
    # makes the rows of .bom.tsv (bom_list, tuplelist2tsv, R91)
    "hds.export": {"wireviz", "wireviz.wireviz", "wireviz.wv_bom", "wireviz.wv_helper"},
    "hds.yaml_writer.values": {
        "wireviz.DataClasses",
        "wireviz.wv_helper",
    },  # mates, connection sets
    "hds.yaml_writer.connectors": {"wireviz.wv_helper"},  # the arrows of a connection set
    "hds.clipboard": {"wireviz.wv_helper"},  # the arrows of a connection set
    # the colour codes with their hex values and names: the only reader of these private tables
    "hds.colours": {"wireviz.wv_colors"},
    "hds.ods.plan.part_sheets": {"wireviz.wv_bom"},  # the BOM
    "hds.ods.verify.wire_sheets": {"wireviz.wv_bom"},  # the BOM
    "hds.ods.verify.other_sheets": {"wireviz"},  # the version
    "hds.ods.verify.checking": {"wireviz"},  # the version
    "hds.provenance": {"wireviz"},  # the version in the stamp
    "hds.gui.preview_pane": {"wireviz.wireviz"},  # parse() draws the preview
    "hds.gui.dialogs": {"wireviz"},  # the version in About
    "hds.gui.metadata": {"wireviz"},  # the folder of its HTML templates
    "hds.tool_import.reading": {"wireviz.DataClasses"},  # the keys of a connector and a cable
    "hds.tool_import.building": {"wireviz.wv_helper"},  # the arrows of a connection set
}
# The modules that call wireviz.parse(): the adapter for the Harness object, the export (of the
# command line and the Workbench) for the output files, the preview for its SVG.
PARSE_CALLERS = {"hds.adapter", "hds.export", "hds.gui.preview_pane"}

# The public modules of the packages of the core; the others are internal to them.
PUBLIC = {
    "hds.drc": {"hds.drc", "hds.drc.parts"},
    "hds.ods": {"hds.ods"},
    # the layers of HarnessDoc (R50): the others import the document and its values from the
    # package
    "hds.yaml_writer": {"hds.yaml_writer"},
    # the three split modules of R82: the others import their names from the package
    "hds.block_outputs": {"hds.block_outputs"},
    "hds.library": {"hds.library"},
    "hds.tool_import": {"hds.tool_import"},
    # the split modules of R108
    "hds.config": {"hds.config"},
    "hds.ods.verify": {"hds.ods.verify"},
    # the split modules of R120
    "hds.ods.plan": {"hds.ods.plan"},
    "hds.ods.layout53": {"hds.ods.layout53"},
    "hds.ods.verify53": {"hds.ods.verify53"},
    # the block diagram model, split by R132
    "hds.blocks": {"hds.blocks"},
    # the names a project can extend, split by R137
    "hds.vocabulary": {"hds.vocabulary"},
    # the sidecar and the canvas edits of the block diagram, split by R160
    "hds.meta": {"hds.meta"},
    "hds.block_edit": {"hds.block_edit"},
    # Propose harnesses… (R222)
    "hds.proposal": {"hds.proposal"},
}
CORE_FORBIDDEN = ("PySide6", "argparse", "hds.gui", "hds.cli")
CORE = sorted(n for n in MODULES if C.layer(n) < C.layer("hds.cli"))


def _imports(name: str) -> set[str]:
    return set(C.imports(MODULES[name]))


def _of(name: str, top: str) -> set[str]:
    return {m for m in _imports(name) if m.split(".")[0] == top and C.is_module(m)}


def test_each_module_is_in_a_layer() -> None:
    members = {m for _, layer in C.LAYERS for m in layer}
    assert members <= set(MODULES)
    for name in MODULES:
        assert C.entry(name) in members, f"{name} is in no layer: add it to LAYERS"


@pytest.mark.parametrize("name", sorted(MODULES))
def test_a_module_imports_only_from_lower_layers(name: str) -> None:
    here = C.layer(name)
    for mod in _of(name, "hds"):
        if C.entry(mod) == C.entry(name) or (C.entry(name), C.entry(mod)) in C.UPWARD:
            continue
        assert C.layer(mod) < here, f"{name} (layer {here}) imports {mod} (layer {C.layer(mod)})"


@pytest.mark.parametrize("name", CORE)
def test_the_core_imports_no_gui_and_no_command_line(name: str) -> None:
    for mod in _imports(name):
        for bad in CORE_FORBIDDEN:
            assert mod != bad and not mod.startswith(bad + "."), f"{name} imports {mod}"


def test_the_workbench_does_not_import_the_command_line() -> None:
    """The Workbench and the command line share the export through `hds.export` (AUD-36): no
    module of the Workbench imports `hds.cli`."""
    for name in MODULES:
        if name.startswith("hds.gui"):
            bad = {m for m in _imports(name) if m == "hds.cli" or m.startswith("hds.cli.")}
            assert not bad, f"{name} imports {sorted(bad)}"


def test_the_gui_package_itself_is_qt_free() -> None:
    """`hds.cli` imports `hds.gui` for a text: the package must not pull in Qt."""
    assert not _imports("hds.gui")


def test_only_the_gui_imports_qt() -> None:
    for name in MODULES:
        if any(m.split(".")[0] == "PySide6" for m in _imports(name)):
            assert name.startswith("hds.gui."), f"{name} imports Qt"


@pytest.mark.parametrize("name", sorted(MODULES))
def test_only_the_allowed_modules_import_wireviz(name: str) -> None:
    got = _of(name, "wireviz")
    allowed = WIREVIZ_IMPORTS.get(name, set())
    assert got <= allowed, f"{name} imports {sorted(got - allowed)} of WireViz"


def test_the_wireviz_list_is_current() -> None:
    """Each module in WIREVIZ_IMPORTS imports each WireViz module named for it (no stale entry)."""
    for name, allowed in WIREVIZ_IMPORTS.items():
        got = _of(name, "wireviz")
        assert allowed <= got, f"{name}: {sorted(allowed - got)} is no longer imported"


# The modules that may read a private name (`_color_hex`) of WireViz: one place, so a WireViz
# update that renames one changes one file (audit AUD-84).
WIREVIZ_PRIVATE = {"hds.colours"}


def _private_wireviz_names(path: Path) -> set[str]:
    """The private names that `path` imports from WireViz or reads as an attribute of it."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "wireviz":
            out |= {a.name for a in node.names if a.name.startswith("_")}
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            base = node.value
            while isinstance(base, ast.Attribute):
                base = base.value
            if isinstance(base, ast.Name) and base.id in {"wireviz", "wv_colors", "wv_helper"}:
                out.add(node.attr)
    return {n for n in out if not n.startswith("__")}


@pytest.mark.parametrize("name", sorted(MODULES))
def test_only_hds_colours_reads_private_wireviz_names(name: str) -> None:
    got = _private_wireviz_names(MODULES[name])
    if name in WIREVIZ_PRIVATE:
        assert got, f"{name} no longer reads a private name of WireViz: drop it from the list"
    else:
        assert not got, f"{name} reads {sorted(got)} of WireViz: import it from hds.colours"


def test_the_private_name_reader(tmp_path: Path) -> None:
    mod = tmp_path / "x.py"
    mod.write_text(
        "from wireviz.wv_colors import _color_hex, get_color_hex\n"
        "from wireviz import wv_helper\n"
        "x = wv_helper._secret\n"
        "y = wireviz.__version__\n",
        encoding="utf-8",
    )
    assert _private_wireviz_names(mod) == {"_color_hex", "_secret"}


def test_the_rules_read_the_harness_only_through_the_adapter() -> None:
    for name in MODULES:
        if name.startswith("hds.drc"):
            assert not _of(name, "wireviz"), name


def test_only_the_named_modules_call_wireviz_parse() -> None:
    for name, path in MODULES.items():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        calls = [
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and n.func.attr == "parse"
            and isinstance(n.func.value, ast.Name)
            and n.func.value.id == "wireviz"
        ]
        assert bool(calls) == (name in PARSE_CALLERS), name


@pytest.mark.parametrize("package", sorted(PUBLIC))
def test_outside_a_core_package_only_its_public_modules_are_imported(package: str) -> None:
    for name in MODULES:
        if name == package or name.startswith(package + "."):
            continue
        for mod in _of(name, "hds"):
            if mod == package or mod.startswith(package + "."):
                assert mod in PUBLIC[package], f"{name} imports {mod}, an internal module"


def test_the_lists_name_real_modules() -> None:
    for name in [*WIREVIZ_IMPORTS, *PARSE_CALLERS]:
        assert name in MODULES, name
    for mods in PUBLIC.values():
        assert mods <= set(MODULES)


def test_the_import_reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The reader sees plain, relative and lazy imports, so a forbidden import cannot hide."""
    pkg = tmp_path / "hds" / "drc"
    pkg.mkdir(parents=True)
    (tmp_path / "hds" / "gui").mkdir()
    for p in ("__init__.py", "drc/__init__.py", "drc/report.py", "gui/__init__.py", "gui/app.py"):
        (tmp_path / "hds" / p).write_text("", encoding="utf-8")
    mod = pkg / "x.py"
    mod.write_text(
        "import PySide6.QtCore\n"
        "from .report import Finding\n"
        "from hds import drc\n"
        "def f():\n"
        "    import importlib\n"
        "    for name in ('hds.gui.app', 'hds.nothing'):\n"
        "        return importlib.import_module(name)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(C, "SRC", tmp_path)
    got = C.imports(mod)
    assert {"PySide6.QtCore", "hds.drc.report", "hds.drc", "hds.gui.app", "importlib"} <= got
    assert "hds" not in got  # `from hds import drc` imports the package hds.drc
    assert "hds.nothing" not in got  # no such module


# The most decision points that one function of the core may have (cyclomatic complexity as radon
# counts it: rank D, 21 to 30, is the most; E and F are refused). Audit AUD-80, roadmap R13.
MAX_COMPLEXITY = 30


def complexity(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """1 + the decision points of `fn` (if, elif, a conditional expression, assert, a loop and
    its else, each except and the else of a try, each extra operand of `and`/`or`, each for and
    if of a comprehension, each case), as radon counts them. A function or class defined inside
    `fn` counts on its own."""
    n = 1
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        stack.extend(ast.iter_child_nodes(node))
        if isinstance(node, (ast.If, ast.IfExp, ast.Assert, ast.match_case)):
            n += 1
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            n += 1 + bool(node.orelse)
        elif isinstance(node, ast.Try):
            n += len(node.handlers) + bool(node.orelse)
        elif isinstance(node, ast.BoolOp):
            n += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            n += 1 + len(node.ifs)
    return n


def test_the_complexity_count() -> None:
    tree = ast.parse(
        "def f(a, b):\n"
        "    if a and b or a:\n"
        "        return [x for x in a if x]\n"
        "    for x in b:\n"
        "        pass\n"
        "    else:\n"
        "        pass\n"
        "    try:\n"
        "        pass\n"
        "    except ValueError:\n"
        "        pass\n"
        "    def g():\n"
        "        if a:\n"
        "            pass\n"
        "    return 1 if a else 2\n"
    )
    fn = tree.body[0]
    assert isinstance(fn, ast.FunctionDef)
    # 1 + if + 2 (and, or) + comprehension (for, if) + for with else + except + if-expression
    assert complexity(fn) == 1 + 1 + 2 + 2 + 2 + 1 + 1


def _too_complex(name: str) -> list[str]:
    tree = ast.parse(MODULES[name].read_text(encoding="utf-8"))
    return [
        f"{node.name} (line {node.lineno}): {complexity(node)}"
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and complexity(node) > MAX_COMPLEXITY
    ]


@pytest.mark.parametrize("name", CORE)
def test_no_function_of_the_core_is_too_complex(name: str) -> None:
    """Each function of the core (layers 0 to 19) has at most `MAX_COMPLEXITY` decision points;
    split a function that grows past it (audit AUD-80)."""
    too = _too_complex(name)
    assert not too, f"{name}: split {', '.join(too)} (at most {MAX_COMPLEXITY})"


@pytest.mark.parametrize("name", sorted(n for n in MODULES if n not in CORE))
def test_no_function_of_the_command_line_or_the_workbench_is_too_complex(name: str) -> None:
    """The same limit for the command line and each module of the Workbench (R41, the rest of
    AUD-80). The limit is on functions; the length of the classes of the main window, the
    harness document and the block diagram editor has its own guard (R50, R56)."""
    too = _too_complex(name)
    assert not too, f"{name}: split {', '.join(too)} (at most {MAX_COMPLEXITY})"


def test_the_workbench_is_checked_for_complexity() -> None:
    """The guard reaches the modules that R41 split (a rename must not drop them)."""
    rest = {n for n in MODULES if n not in CORE}
    assert {
        "hds.cli",
        "hds.gui.dialogs",
        "hds.gui.inspector",
        "hds.gui.harness_canvas",
        "hds.gui.harness_canvas_base",
        "hds.gui.harness_canvas_sync",
        "hds.gui.inspector_base",
        "hds.gui.inspector_sections",
    } <= rest


# The layers of the main window and of the harness document (R50): one class per module, each
# on top of the one below it. A layer calls only methods of itself and of the layers below it;
# a call upward is declared under TYPE_CHECKING in the layer that makes it (UPWARD_CALLS).
WINDOW_LAYERS = (
    ("hds.gui.window_base", "WindowBase"),
    ("hds.gui.file_commands", "FileCommands"),
    ("hds.gui.project_commands", "ProjectCommands"),
    ("hds.gui.edit_commands", "EditCommands"),
    ("hds.gui.dialog_commands", "DialogCommands"),
    ("hds.gui.window_actions", "WindowActions"),
    ("hds.gui.main_window", "MainWindow"),
)
DOC_LAYERS = (
    ("hds.yaml_writer.document", "DocBase"),
    ("hds.yaml_writer.wires", "WireEdits"),
    ("hds.yaml_writer.connectors", "ConnectorEdits"),
    ("hds.yaml_writer", "HarnessDoc"),
)
# The layers of the block diagram editor on the System tab (R56), built the same way
EDITOR_LAYERS = (
    ("hds.gui.block_editor_base", "EditorBase"),
    ("hds.gui.block_canvas_commands", "CanvasCommands"),
    ("hds.gui.block_harness_commands", "HarnessCommands"),
    ("hds.gui.block_port_commands", "PortCommands"),
    ("hds.gui.block_file_commands", "DiagramFileCommands"),
    ("hds.gui.block_editor_actions", "EditorActions"),
    ("hds.gui.block_editor", "BlockEditor"),
)
# The layers of the Harness tab canvas (R108), built the same way; its items are
# hds.gui.harness_canvas_items (no layer)
CANVAS_LAYERS = (
    ("hds.gui.harness_canvas_base", "CanvasBase"),
    ("hds.gui.harness_canvas_sync", "CanvasSync"),
    ("hds.gui.harness_canvas", "HarnessCanvas"),
)
# The layers of the Inspector (R132), built the same way; its fields are hds.gui.inspector_fields
# and its widgets hds.gui.inspector_widgets (no layer)
INSPECTOR_LAYERS = (
    ("hds.gui.inspector_base", "InspectorBase"),
    ("hds.gui.inspector_sections", "InspectorSections"),
    ("hds.gui.inspector", "Inspector"),
)
# The layers of the System tab canvas (R137), built the same way; its items are
# hds.gui.block_canvas_items (no layer)
BLOCK_CANVAS_LAYERS = (
    ("hds.gui.block_canvas_base", "BlockCanvasBase"),
    ("hds.gui.block_canvas_view", "BlockCanvasView"),
    ("hds.gui.block_canvas", "BlockCanvas"),
)
# (layer, method of a higher layer): Open of a system.blocks.yaml opens its project
UPWARD_CALLS = {("hds.gui.file_commands", "open_project")}
# the longest class of a layer, in lines (MainWindow had 2,755 lines, HarnessDoc 1,319,
# BlockEditor 2,071, HarnessCanvas 1,255, Inspector 1,044 and BlockCanvas 1,315)
MAX_LAYER_LINES = 900


def _layer_classes(layers: tuple[tuple[str, str], ...]) -> list[tuple[str, ast.ClassDef]]:
    out = []
    for mod, cls in layers:
        tree = ast.parse(MODULES[mod].read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
        out.append((mod, node))
    return out


def _upward_calls(layers: tuple[tuple[str, str], ...]) -> list[str]:
    """The calls `self.m` of a layer to a method that only a higher layer defines (a method
    declared under TYPE_CHECKING is no definition)."""
    classes = _layer_classes(layers)
    owner: dict[str, int] = {}
    for i, (_, node) in enumerate(classes):
        for n in node.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                owner.setdefault(n.name, i)
    bad = []
    for i, (mod, node) in enumerate(classes):
        for n in ast.walk(node):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
                j = owner.get(n.attr, -1) if n.value.id == "self" else -1
                if j > i and (mod, n.attr) not in UPWARD_CALLS:
                    bad.append(f"{mod} calls {n.attr} of {classes[j][0]}")
    return sorted(set(bad))


ALL_LAYERS = pytest.mark.parametrize(
    "layers",
    [
        WINDOW_LAYERS,
        DOC_LAYERS,
        EDITOR_LAYERS,
        CANVAS_LAYERS,
        INSPECTOR_LAYERS,
        BLOCK_CANVAS_LAYERS,
    ],
    ids=["window", "document", "editor", "canvas", "inspector", "block canvas"],
)


@ALL_LAYERS
def test_each_layer_is_built_on_the_one_below(layers: tuple[tuple[str, str], ...]) -> None:
    classes = _layer_classes(layers)
    for (_, below), (mod, node) in zip(classes, classes[1:], strict=False):
        bases = [b.id for b in node.bases if isinstance(b, ast.Name)]
        assert bases == [below.name], f"{mod}.{node.name} is not built on {below.name}"


@ALL_LAYERS
def test_a_layer_calls_only_itself_and_the_layers_below(
    layers: tuple[tuple[str, str], ...],
) -> None:
    bad = _upward_calls(layers)
    assert not bad, "move the method down a layer, or declare it: " + "; ".join(bad)


def test_the_upward_calls_are_current() -> None:
    """Each entry of UPWARD_CALLS is still called (no stale exception)."""
    for mod, method in UPWARD_CALLS:
        text = MODULES[mod].read_text(encoding="utf-8")
        assert f"self.{method}(" in text, f"{mod} no longer calls {method}: drop it"


def test_the_layer_checker_finds_an_upward_call(tmp_path: Path) -> None:
    low = "class Low:\n    def a(self) -> None:\n        self.b()\n"
    high = "class High(Low):\n    def b(self) -> None:\n        self.a()\n"
    (tmp_path / "low.py").write_text(low, encoding="utf-8")
    (tmp_path / "high.py").write_text(high, encoding="utf-8")
    old = dict(MODULES)
    try:
        MODULES.update({"x.low": tmp_path / "low.py", "x.high": tmp_path / "high.py"})
        assert _upward_calls((("x.low", "Low"), ("x.high", "High"))) == ["x.low calls b of x.high"]
    finally:
        MODULES.clear()
        MODULES.update(old)


@ALL_LAYERS
def test_no_layer_class_is_too_long(layers: tuple[tuple[str, str], ...]) -> None:
    for mod, node in _layer_classes(layers):
        size = (node.end_lineno or node.lineno) - node.lineno + 1
        assert size <= MAX_LAYER_LINES, f"{mod}.{node.name} has {size} lines: split it"


# the base of the block diagram editor keeps room for a fix of the System tab (R172: it was at 898
# of 900 lines, and four features had to put their code elsewhere); its head and the state line
# of the highlight are functions of hds.gui.block_editor_head that it calls
EDITOR_BASE_ROOM = 750


def test_the_base_of_the_editor_keeps_room() -> None:
    (mod, node), *_ = _layer_classes(EDITOR_LAYERS)
    size = (node.end_lineno or node.lineno) - node.lineno + 1
    assert size <= EDITOR_BASE_ROOM, f"{mod}.{node.name} has {size} lines: move a group out"
    head = ast.parse(MODULES["hds.gui.block_editor_head"].read_text(encoding="utf-8"))
    classes = [n.name for n in head.body if isinstance(n, ast.ClassDef)]
    assert not classes, "the head module holds functions of the editor, no layer"


# every layer of the block diagram editor keeps the same room (R183: EditorActions was at 887 and
# CanvasCommands at 844 of 900 lines): a new command group goes into the layer that it belongs
# to, and a layer that grows past this moves a whole group up into a layer that uses it
EDITOR_LAYER_ROOM = 750


def test_every_layer_of_the_editor_keeps_room() -> None:
    for mod, node in _layer_classes(EDITOR_LAYERS):
        size = (node.end_lineno or node.lineno) - node.lineno + 1
        assert size <= EDITOR_LAYER_ROOM, f"{mod}.{node.name} has {size} lines: move a group out"


def test_the_editor_layers_are_all_of_the_block_editor() -> None:
    """Every class of the chain of the block diagram editor is a base of `BlockEditor`, in the
    order of EDITOR_LAYERS, and the Properties at the right are no layer (R56)."""
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    mro = [
        f"{k.__module__}.{k.__name__}"
        for k in importlib.import_module("hds.gui.block_editor").BlockEditor.__mro__
    ]
    chain = [f"{m}.{c}" for m, c in EDITOR_LAYERS][::-1]
    assert mro[: len(chain)] == chain
    assert "hds.gui.block_properties.Properties" not in mro


# The command line (R77): the package hds.cli. Its base holds what every command shares; each
# command module imports only the base of hds.cli and adds its own part of the parser; hds.cli
# builds the parser from them (in the order of the commands) and runs the command.
CLI_BASE = "hds.cli.base"
CLI_COMMANDS = (
    "hds.cli.harness_commands",
    "hds.cli.config_commands",
    "hds.cli.wires_commands",
    "hds.cli.library_commands",
    "hds.cli.parts_commands",
    "hds.cli.signal_commands",
    "hds.cli.import_commands",
    "hds.cli.blocks_commands",
    "hds.cli.types_commands",
    "hds.cli.changes_commands",
)
# The parts of a large command module (R183: blocks_commands.py was at 898 and
# harness_commands.py at 890 of 900 lines), each a chain lowest first: what its commands share,
# then the commands moved out of it (blocks: `export`, the actions that change the project;
# harness: `export`). Each part imports only hds.cli.base and the parts before it; only its
# command module imports it.
BLOCKS_PARTS = (
    "hds.cli.blocks_base",
    "hds.cli.blocks_drawing",
    "hds.cli.blocks_edits",
    "hds.cli.blocks_propose",  # R222
)
HARNESS_PARTS = ("hds.cli.harness_base", "hds.cli.harness_export")
COMMAND_PARTS = {"hds.cli.blocks_commands": BLOCKS_PARTS, "hds.cli.harness_commands": HARNESS_PARTS}
ALL_PARTS = (*BLOCKS_PARTS, *HARNESS_PARTS)
# The dialogs (R77): hds.gui.dialogs is their base; each larger window has a module of its own,
# built on the base and on no other window module.
DIALOG_BASE = "hds.gui.dialogs"
DIALOG_MODULES = (
    "hds.gui.add_connector_dialog",
    "hds.gui.check_dialog",
    "hds.gui.icd_dialog",
    "hds.gui.export_dialog",
    "hds.gui.report_dialog",
    "hds.gui.config_dialog",
    "hds.gui.project_export_dialog",
    "hds.gui.project_parts_dialog",
    "hds.gui.signal_rename_dialog",
)
# The device windows (R137): hds.gui.device_window_base holds what they share and imports none
# of them; the window of a whole device and the KiCad import are built on it and on no other
# device window; the devices window opens both (device_window.py had 1,466 lines).
DEVICE_BASE = "hds.gui.device_window_base"
DEVICE_PAGES = ("hds.gui.new_device_dialog", "hds.gui.kicad_import_dialog")
DEVICE_WINDOW = "hds.gui.device_window"
# the longest module of the split, in lines (cli.py had 2,866 lines and dialogs.py 2,320)
MAX_SPLIT_LINES = 900


def _of_package(name: str, package: str) -> set[str]:
    return {m for m in _of(name, "hds") if m == package or m.startswith(package + ".")}


def test_the_command_modules_import_only_the_base_of_the_command_line() -> None:
    assert not _of_package(CLI_BASE, "hds.cli"), "the base imports no other module of hds.cli"
    for name in CLI_COMMANDS:
        got = _of_package(name, "hds.cli")
        allowed = {CLI_BASE, *COMMAND_PARTS.get(name, ())}
        assert got <= allowed, f"{name} imports {sorted(got - allowed)}"
    users = {n for n in MODULES if set(CLI_COMMANDS) & _of_package(n, "hds.cli")}
    assert users == {"hds.cli"}, f"only hds.cli imports the command modules, not {users}"


@pytest.mark.parametrize("command", sorted(COMMAND_PARTS))
def test_the_parts_of_a_command_module_are_a_chain(command: str) -> None:
    """R183: each part of `blocks` and of the harness commands imports only the base of hds.cli
    and the parts before it, and only its command module imports a part."""
    parts = COMMAND_PARTS[command]
    for i, name in enumerate(parts):
        got = _of_package(name, "hds.cli")
        allowed = {CLI_BASE, *parts[:i]}
        assert got <= allowed, f"{name} imports {sorted(got - allowed)}"
    users = {n for n in MODULES if set(parts) & _of_package(n, "hds.cli")}
    assert users - set(parts) == {command}, users


def test_the_command_line_is_all_in_the_listed_modules() -> None:
    """A new module of hds.cli is added to the lists above (and so to the guards)."""
    got = {n for n in MODULES if n.startswith("hds.cli.")}
    assert got == {CLI_BASE, *CLI_COMMANDS, *ALL_PARTS, "hds.cli.__main__"}


def test_each_dialog_module_is_built_on_the_base_only() -> None:
    base = _imports(DIALOG_BASE)
    assert not base & set(DIALOG_MODULES), "the base of the dialogs imports no window module"
    for name in DIALOG_MODULES:
        got = _imports(name)
        assert DIALOG_BASE in got, f"{name} is not built on {DIALOG_BASE}"
        other = got & set(DIALOG_MODULES)
        assert not other, f"{name} imports {sorted(other)}: move the shared part to the base"


def test_each_device_window_module_is_built_on_the_base_only() -> None:
    family = {DEVICE_BASE, *DEVICE_PAGES, DEVICE_WINDOW}
    assert not _imports(DEVICE_BASE) & family, "the base imports no device window module"
    for name in DEVICE_PAGES:
        got = _imports(name) & family
        assert got == {DEVICE_BASE}, f"{name} imports {sorted(got - {DEVICE_BASE})}"
    assert _imports(DEVICE_WINDOW) & family == {DEVICE_BASE, *DEVICE_PAGES}
    users = {n for n in MODULES if _imports(n) & {DEVICE_BASE, *DEVICE_PAGES}} - family
    assert not {n for n in users if n.startswith("hds.")} - {"hds.gui.device_window"}, users


@pytest.mark.parametrize(
    "name",
    [
        "hds.cli",
        CLI_BASE,
        *CLI_COMMANDS,
        *ALL_PARTS,
        DIALOG_BASE,
        *DIALOG_MODULES,
        DEVICE_BASE,
        *DEVICE_PAGES,
        DEVICE_WINDOW,
        "hds.gui.block_canvas_items",
        *(m for m, _ in BLOCK_CANVAS_LAYERS),
    ],
)
def test_no_module_of_the_split_is_too_long(name: str) -> None:
    size = len(MODULES[name].read_text(encoding="utf-8").splitlines())
    assert size <= MAX_SPLIT_LINES, f"{name} has {size} lines: split it"


def test_the_command_line_keeps_its_commands_and_names() -> None:
    """The split keeps the commands in their order, each run by the function of its module, and
    the names that scripts import from hds.cli (`hds.cli:main` is the entry point)."""
    import argparse

    cli = importlib.import_module("hds.cli")
    sub = next(a for a in cli.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    commands = {
        "render": "harness",
        "drc": "harness",
        "plan": "harness",
        "export": "harness_export",
        "config": "config",
        "import-parts": "config",
        "wires": "wires",
        "schema": "harness",
        "diff": "harness",
        "verify": "harness",
        "changes": "changes",
        "library": "library",
        "parts": "parts",
        "import-tool": "import",
        "blocks": "blocks",
        "rename-connector": "signal",
        "rename-signal": "signal",
        "types": "types",
        "standard": "types",
        "gui": None,
    }
    assert list(sub.choices) == list(commands)
    for name, group in commands.items():
        fn = sub.choices[name].get_default("fn")
        parts = {None: "hds.cli", "harness_export": "hds.cli.harness_export"}  # R183
        want = parts.get(group, f"hds.cli.{group}_commands")
        assert fn.__module__ == want, (name, fn.__module__)
    assert (cli.OK, cli.FAIL, cli.USAGE, cli.BARE_LENGTHS) == (0, 1, 2, 3)
    assert callable(cli.main) and set(cli.__all__) >= {"main", "build_parser", "OK", "USAGE"}


def test_python_m_hds_cli_runs_the_command_line() -> None:
    import subprocess

    run = subprocess.run(
        [sys.executable, "-m", "hds.cli", "--version"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert run.returncode == 0 and run.stdout.startswith("harness-design-studio "), run


# The three largest core modules split by R82 (block_outputs.py had 3,272 lines, library.py 2,188
# and tool_import.py 2,069): each package is a chain of modules, lowest first. A module imports
# only modules before it in its chain (so the first, the base, imports none of the package), the
# package itself only re-exports their public names, and no module is longer than the split
# limit. R108 split config.py (2,359 lines) and ods/verify.py (2,124) the same way, R120
# ods/layout53.py (2,062), ods/verify53.py (1,894) and ods/plan.py (1,796), R132 blocks.py
# (1,695), R137 vocabulary.py (1,552) and R160 meta.py (1,410) and block_edit.py (1,278).
SPLIT_PACKAGES = {
    "hds.block_outputs": (
        "base",
        "placement",
        "lanes",
        "router",
        "routes",
        "jumps",
        "label_cells",
        "labels",
        "picture",
        "render",
        "pdf_writer",
        "lists",
    ),
    "hds.library": ("reading", "writing", "device_data", "device_import"),
    "hds.tool_import": ("reading", "building", "reimport_merge", "batch", "templates"),
    "hds.config": ("base", "labels", "value_checks", "library_config", "loading", "edits"),
    "hds.ods.verify": ("base", "wire_sheets", "other_sheets", "reading", "checking"),
    "hds.ods.plan": ("base", "wire_rows", "part_sheets", "labels_list", "net_sheets", "workbook"),
    "hds.ods.layout53": (
        "base",
        "connector_sheets",
        "sheet_frame",
        "harness_sheet",
        "cover_notes",
    ),
    "hds.ods.verify53": ("base", "ends_and_labels", "harness_rows", "cover_notes"),
    "hds.blocks": ("base", "items", "structure", "problems", "model", "files"),
    "hds.vocabulary": ("base", "reading", "writing", "edits"),
    "hds.meta": ("base", "records", "changes", "document", "loading"),
    "hds.block_edit": (
        "base",
        "links",
        "folding",
        "placing",
        "copies",
        "pasting",
        "many_edits",
        "merging",  # R175 CHKF-11: a change put on a file that changed on the disk
    ),
}
SPLIT_MODULES = [f"{p}.{m}" for p, chain in SPLIT_PACKAGES.items() for m in chain]


@pytest.mark.parametrize("package", sorted(SPLIT_PACKAGES))
def test_each_split_package_is_all_in_its_chain(package: str) -> None:
    got = {n for n in MODULES if n.startswith(package + ".")}
    assert got == {f"{package}.{m}" for m in SPLIT_PACKAGES[package]}


@pytest.mark.parametrize("package", sorted(SPLIT_PACKAGES))
def test_a_module_of_a_split_package_imports_only_the_ones_before_it(package: str) -> None:
    chain = [f"{package}.{m}" for m in SPLIT_PACKAGES[package]]
    for n, name in enumerate(chain):
        got = _of_package(name, package)
        assert got <= set(chain[:n]), f"{name} imports {sorted(got - set(chain[:n]))}"


@pytest.mark.parametrize("package", sorted(SPLIT_PACKAGES))
def test_a_split_package_only_re_exports_the_public_names_of_its_modules(package: str) -> None:
    """The package keeps every public name of its modules (the names that were importable from
    the one module before the split) and defines nothing of its own."""
    init = importlib.import_module(package)
    tree = ast.parse(MODULES[package].read_text(encoding="utf-8"))
    own = [
        n
        for n in tree.body
        if not isinstance(n, (ast.Import, ast.ImportFrom, ast.Expr))
        and not (isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "__all__")
    ]
    assert not own, f"{package} defines {[ast.unparse(n)[:40] for n in own]}"
    want: set[str] = set()
    for m in SPLIT_PACKAGES[package]:
        module = importlib.import_module(f"{package}.{m}")
        names = {
            k for k, v in vars(module).items() if getattr(v, "__module__", None) == module.__name__
        }
        tree = ast.parse(MODULES[f"{package}.{m}"].read_text(encoding="utf-8"))
        for node in tree.body:
            targets = node.targets if isinstance(node, ast.Assign) else []
            if isinstance(node, ast.AnnAssign):
                targets = [node.target]
            for target in targets:
                names |= {x.id for x in ast.walk(target) if isinstance(x, ast.Name)}
        want |= {k for k in names if not k.startswith("_")}
        for k in names - {"annotations"}:
            if not k.startswith("_"):
                assert getattr(init, k) is getattr(module, k), (package, k)
    assert set(init.__all__) == want


@pytest.mark.parametrize("package", sorted(SPLIT_PACKAGES))
def test_no_module_of_a_split_package_has_the_name_of_a_name_it_exports(package: str) -> None:
    """The import reader takes `from package import x` for a module when `package/x.py` exists,
    and Windows finds `checks.py` for `x = CHECKS` too (its file names ignore the case): so no
    module of a split package is named as one of its names, in any case (R108)."""
    names = {n.lower() for n in importlib.import_module(package).__all__}
    clash = sorted(m for m in SPLIT_PACKAGES[package] if m.lower() in names)
    assert not clash, f"{package}: rename the modules {clash}"


@pytest.mark.parametrize("name", [*SPLIT_PACKAGES, *SPLIT_MODULES])
def test_no_module_of_the_r82_split_is_too_long(name: str) -> None:
    size = len(MODULES[name].read_text(encoding="utf-8").splitlines())
    assert size <= MAX_SPLIT_LINES, f"{name} has {size} lines: split it"


def test_the_frame_of_the_harness_sheet_calls_no_method_of_its_rows() -> None:
    """The harness sheet of the 5.3 layout is two layers (R120): _HarnessFrame (the state, title,
    widths, lead and part tables, sums, reference) and _HarnessSheet on it (the pin rows and the
    blocks). The frame calls only its own methods, so each layer stays under the split limit."""
    from hds.ods.layout53 import harness_sheet, sheet_frame

    frame, rows = sheet_frame._HarnessFrame, harness_sheet._HarnessSheet
    assert rows.__mro__[1] is frame
    tree = ast.parse(MODULES["hds.ods.layout53.sheet_frame"].read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == frame.__name__)
    called = {
        n.attr
        for n in ast.walk(cls)
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self"
    }
    own = set(vars(frame))
    row_methods = {k for k, v in vars(rows).items() if callable(v)}
    assert not called & (row_methods - own), sorted(called & (row_methods - own))
