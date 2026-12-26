# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R217 (findings of R216): letters that Graphviz `dot` cannot read on Windows (`hds.dot_names`).

`dot.exe` reads its command line and its own folder in the ANSI code page of Windows (1252), and
Windows changes each letter outside it. A stand-in `dot` does here what Windows does there: it
passes each argument through code page 1252 (a lost letter becomes `?`) before the real `dot`
gets it. With the code page of Windows set, the harness `W101 Č Ω.yml` is drawn with every
output under its own name (the source goes to `dot` on its standard input), nothing else is left
in the folder, a folder too long to start a program in draws the same way, and a `dot` program
in a folder with such a letter goes by its short name or says why it cannot draw. On the true
Windows the roadmap proof runs it with the installed setup."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hds import dot_limit, dot_names
from hds.adapter import HarnessError
from hds.export import render_files

EXAMPLES = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

STEM = "W101 Č Ω"  # Č and Ω are not in code page 1252 (Czech, Greek)

# The stand-in: the command line as `dot.exe` reads it on a Windows with code page 1252, and a
# current folder that Windows refuses when it is too long (WinError 267)
ANSI_DOT = """
import os, subprocess, sys
args = [a.encode("cp1252", "replace").decode("cp1252") for a in sys.argv[1:]]
with open(os.environ["HDS_ANSI_DOT_LOG"], "a", encoding="utf-8") as log:
    log.write(repr([args, os.getcwd()]) + "\\n")
if len(os.getcwd()) > int(os.environ.get("HDS_ANSI_DOT_MAX_CWD", "100000")):
    sys.stderr.write("[WinError 267] The directory name is invalid\\n")
    sys.exit(1)
if os.environ.get("HDS_ANSI_DOT_FAIL"):
    sys.stderr.write("Error: <stdin>: syntax error in line 1\\n")
    sys.exit(1)
sys.exit(subprocess.run(["dot", *args]).returncode)
"""


@pytest.fixture
def windows_dot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Code page 1252 as on Windows, and the stand-in `dot` that reads its arguments in it.
    Returns the log of the arguments that the real `dot` got."""
    from graphviz.backend import dot_command

    script = tmp_path / "ansi_dot.py"
    script.write_text(ANSI_DOT, encoding="utf-8")
    real = dot_command.command

    def command(*args: object, **kwargs: object) -> list[str]:
        cmd = real(*args, **kwargs)  # type: ignore[arg-type]
        return [sys.executable, str(script), *map(str, cmd[1:])]

    log = tmp_path / "dot_args.log"
    monkeypatch.setattr(dot_command, "command", command)
    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    monkeypatch.setenv("HDS_ANSI_DOT_LOG", str(log))
    monkeypatch.delenv("HDS_ANSI_DOT_FAIL", raising=False)
    return log


def _harness(tmp_path: Path, stem: str = STEM) -> Path:
    folder = tmp_path / "Kabel Č Ω"
    folder.mkdir()
    shutil.copy(EXAMPLES / "signal_pair.yml", folder / f"{stem}.yml")
    shutil.copy(EXAMPLES / "signal_pair.meta.yaml", folder / f"{stem}.meta.yaml")
    return folder / f"{stem}.yml"


# ---- a harness file name with such a letter -----------------------------------------------------
@needs_dot
def test_a_harness_name_outside_the_code_page_is_drawn_under_its_own_name(
    windows_dot: Path, tmp_path: Path
) -> None:
    """R-PATH-01: before R217, `dot: can't open W101 ? ?.tmp` and no drawing, BOM or HTML."""
    yml = _harness(tmp_path)
    written = render_files(yml, yml.parent, ("svg", "png", "html", "tsv"), warnings=[])
    names = sorted(p.name for p in yml.parent.iterdir())
    assert sorted(p.name for p in written) == sorted(
        f"{STEM}{end}" for end in (".svg", ".png", ".html", ".bom.tsv")
    )
    # the outputs as the person named the harness; no copy, no Graphviz source is left
    assert names == sorted(
        f"{STEM}{end}" for end in (".yml", ".meta.yaml", ".svg", ".png", ".html", ".bom.tsv")
    )
    assert "<svg" in (yml.parent / f"{STEM}.svg").read_text(encoding="utf-8")
    assert (yml.parent / f"{STEM}.png").read_bytes()[:4] == b"\x89PNG"
    # dot got no file name: the source came on its standard input
    got = windows_dot.read_text(encoding="utf-8")
    assert "?" not in got and ".tmp" not in got and "-O" not in got


@needs_dot
def test_names_the_code_page_holds_go_to_dot_as_they_are(windows_dot: Path, tmp_path: Path) -> None:
    """Umlauts are in code page 1252: dot gets the name itself, as before R217."""
    yml = _harness(tmp_path, "W101 Stecker Ä")
    render_files(yml, yml.parent, ("svg",), warnings=[])
    assert (yml.parent / "W101 Stecker Ä.svg").is_file()
    got = windows_dot.read_text(encoding="utf-8")
    assert "W101 Stecker Ä.tmp" in got and "'-O'" in got


@needs_dot
def test_a_failed_dot_leaves_neither_a_copy_nor_the_graphviz_source(
    windows_dot: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PATH-02: the stray `W101 Č Ω.tmp` stayed after a failed drawing; dot's message names
    the file, not its standard input."""
    monkeypatch.setenv("HDS_ANSI_DOT_FAIL", "1")
    yml = _harness(tmp_path)
    with pytest.raises(HarnessError) as caught:
        render_files(yml, yml.parent, ("svg", "png"), warnings=[])
    assert sorted(p.name for p in yml.parent.iterdir()) == [f"{STEM}.meta.yaml", f"{STEM}.yml"]
    err = caught.value.__cause__.stderr.decode("utf-8")  # type: ignore[union-attr]
    assert err.startswith(f"Error: {STEM}.tmp: syntax error in line 1")
    assert "<stdin>" not in str(caught.value)


@needs_dot
def test_a_folder_too_long_to_start_a_program_in_is_drawn(
    windows_dot: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PATH-07 (PATHS-04): with long paths on, a harness folder past about 258 characters gave
    `[WinError 267] The directory name is invalid` for every drawing: Windows starts no program
    in such a current folder. dot now starts in its own folder and gets the source as input."""
    deep = tmp_path / ("OneDrive - Firma GmbH" + "x" * 40) / ("Prüfstand Kabelbäume" + "y" * 40)
    deep.mkdir(parents=True)
    monkeypatch.setattr(dot_names, "MAX_CWD", len(str(deep)) - 1)
    monkeypatch.setenv("HDS_ANSI_DOT_MAX_CWD", str(len(str(deep)) - 1))
    yml = deep / "W101.yml"
    shutil.copy(EXAMPLES / "signal_pair.yml", yml)
    render_files(yml, deep, ("svg", "png"), warnings=[])
    assert sorted(p.name for p in deep.iterdir()) == ["W101.png", "W101.svg", "W101.yml"]
    # a folder within the limit: dot starts there with the file name, as before
    monkeypatch.setattr(dot_names, "MAX_CWD", len(str(deep)) + 1)
    monkeypatch.setenv("HDS_ANSI_DOT_MAX_CWD", str(len(str(deep)) + 1))
    render_files(yml, deep, ("svg",), warnings=[])
    assert "'-O', 'W101.tmp'" in windows_dot.read_text(encoding="utf-8").splitlines()[-1]


def test_only_a_render_by_a_name_that_dot_cannot_read_is_piped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    (tmp_path / "Č.tmp").write_text("digraph { a -> b }", encoding="utf-8")
    dot = str(tmp_path / "gv" / "dot")  # a full path on every system
    piped = dot_names.PipedRender([dot, "-Kdot", "-Tpng", "-O", "Č.tmp"], tmp_path)
    assert piped.piped and piped.cmd == [dot, "-Kdot", "-Tpng"]
    assert piped.input == b"digraph { a -> b }" and piped.cwd == str(tmp_path / "gv")
    assert piped.outfile == tmp_path / "Č.tmp.png"
    done = subprocess.CompletedProcess([], 0, b"PNG", b"Warning: <stdin>: font")
    piped.done(done)
    assert (tmp_path / "Č.tmp.png").read_bytes() == b"PNG"
    assert done.stderr == "Warning: Č.tmp: font".encode()
    # a failed dot writes no file
    (tmp_path / "Č.tmp.png").unlink()
    piped.done(subprocess.CompletedProcess([], 1, b"", b""))
    assert not (tmp_path / "Č.tmp.png").exists()
    # a name the code page holds, a pipe (no file), a missing file: as they are
    (tmp_path / "Ä.tmp").write_text("digraph {}", encoding="utf-8")
    for cmd in (
        ["dot", "-Tsvg", "-O", "Ä.tmp"],
        ["dot", "-Tsvg"],
        ["dot", "-Tsvg", "-O", "Ω.tmp"],
    ):
        assert not dot_names.PipedRender(cmd, tmp_path).piped
    # outside Windows nothing is piped
    monkeypatch.setattr(dot_names, "codepage", lambda: None)
    assert not dot_names.PipedRender(["dot", "-Tsvg", "-O", "Č.tmp"], tmp_path).piped


def test_the_lost_letters_of_a_name() -> None:
    assert dot_names.lost_letters("W101 Č Ω Č.yml", "cp1252") == ["Č", "Ω"]
    assert dot_names.lost_letters("Prüfstand Kabelbäume ß é", "cp1252") == []
    assert dot_names.lost_letters("Łukasz", "cp1250") == []  # a Polish Windows holds it
    assert dot_names.lost_letters("Łukasz", "cp1252") == ["Ł"]
    assert dot_names.lost_letters("Ω", "utf-8") == []  # Windows with UTF-8 as code page


def test_a_stopped_piped_dot_writes_no_drawing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The time limit (R200) ends a piped `dot` as any other; no drawing file is written."""
    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    (tmp_path / "Č.tmp").write_text("digraph {}", encoding="utf-8")
    cmd = [sys.executable, "-c", "import time; time.sleep(60)", "-Tsvg", "-O", "Č.tmp"]
    from graphviz.backend import execute

    dot_limit.install()
    monkeypatch.setattr(dot_limit, "limit", lambda _size=0: 1.0)
    with pytest.raises(dot_limit.DotStopped):
        execute.run_check(cmd, cwd=tmp_path, capture_output=True, quiet=True)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Č.tmp"]


# ---- Harness Design Studio in a folder with such a letter ---------------------------------------
def _no_gvbindir(monkeypatch: pytest.MonkeyPatch) -> None:
    """No GVBINDIR now, and none after the test: `readable_dot` sets it in `os.environ`, and a
    GVBINDIR left behind would send the real `dot` of later tests to a folder without plug-ins."""
    monkeypatch.setenv("GVBINDIR", "")  # remembered, so that the end of the test removes it
    monkeypatch.delenv("GVBINDIR")


def test_dot_in_such_a_folder_goes_by_its_short_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """R-PATH-03: in `C:\\Alati Č Ω\\HDS` dot found no plug-ins ("There is no layout engine
    support for dot"). Its short name has ASCII letters only, and GVBINDIR points dot there."""
    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    _no_gvbindir(monkeypatch)
    long = str(tmp_path / "Alati Č Ω" / "HDS" / "graphviz" / "bin" / "dot.exe")
    short = str(tmp_path / "ALATI~1" / "HDS" / "graphviz" / "bin" / "dot.exe")
    monkeypatch.setattr(dot_names, "short_name", lambda path: short if path == long else None)
    assert dot_names.readable_dot(long) == short
    assert os.environ["GVBINDIR"] == os.path.dirname(short)
    assert dot_names.folder_problem(short) is None


def test_a_plain_folder_keeps_its_name_and_graphviz_its_own_plugin_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    _no_gvbindir(monkeypatch)
    dot = str(tmp_path / "Werkzeuge Prüfstand" / "dot.exe")
    monkeypatch.setattr(dot_names, "short_name", lambda path: pytest.fail("not asked"))
    assert dot_names.readable_dot(dot) == dot
    assert "GVBINDIR" not in os.environ


def test_without_a_short_name_the_failed_drawing_says_why(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A disk that keeps no 8.3 names: dot keeps the long name, and the message of a failed
    drawing says that the folder name is the cause and what to do."""
    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    _no_gvbindir(monkeypatch)
    monkeypatch.setattr(dot_names, "short_name", lambda path: None)
    folder = tmp_path / "Alati Č Ω" / "graphviz" / "bin"
    folder.mkdir(parents=True)
    dot = str(folder / "dot.exe")
    assert dot_names.readable_dot(dot) == dot and "GVBINDIR" not in os.environ
    text = dot_names.folder_problem(dot)
    assert text == (
        f"Graphviz cannot read the name of its folder {folder}: Windows hands it over without "
        "the letters Č Ω, which code page 1252 does not hold, so Graphviz finds none of its "
        "plug-ins and draws nothing. Install Harness Design Studio in a folder whose name has "
        "none of these letters (for example C:\\HDS, or for all users in C:\\Program Files)."
    )
    assert dot_names.folder_problem("dot") is None  # a bare name: no folder to blame
    assert dot_names.folder_problem(None) is None


def test_the_graphviz_error_of_such_a_folder_gets_the_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from graphviz.backend import execute

    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    folder = tmp_path / "Alati Č Ω"
    folder.mkdir()
    fake = folder / "dot.py"
    fake.write_text(
        "import sys; sys.stderr.write('There is no layout engine support for \"dot\"'); "
        "sys.exit(1)",
        encoding="utf-8",
    )
    dot_limit.install()
    # the folder of the first word is what dot reads as its own: here the stand-in's folder
    real = dot_names.folder_problem
    monkeypatch.setattr(dot_names, "folder_problem", lambda _first: real(str(fake)))
    with pytest.raises(execute.CalledProcessError) as caught:
        execute.run_check([sys.executable, str(fake)], capture_output=True, quiet=True)
    err = caught.value.stderr.decode("utf-8")
    assert err.startswith('There is no layout engine support for "dot"\n')
    assert "Graphviz cannot read the name of its folder" in err and "Č Ω" in err


def test_off_windows_no_short_name_is_asked() -> None:
    if sys.platform != "win32":
        assert dot_names.short_name("/tmp") is None
        assert dot_names.codepage() is None


def test_the_workbench_check_draws_and_names_the_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """R-PATH-04: `dot -V` runs without the plug-ins, so the start check said that all was well
    and the first Export failed; the check asks for a format now, and the Preview names the
    folder when it is the cause."""
    from hds.gui import graphviz_check

    asked: list[list[str]] = []

    def no_plugins(cmd: list[str], _seconds: float) -> subprocess.CompletedProcess[bytes]:
        asked.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, b"", b'Format: "svg" not recognized.')

    dot = str(tmp_path / "Alati Č Ω" / "dot.exe")
    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    monkeypatch.setattr(graphviz_check.shutil, "which", lambda _name: dot)
    monkeypatch.setattr(dot_limit, "run_limited", no_plugins)
    assert graphviz_check.dot_available(2.0) is False and asked == [[dot, "-Tsvg"]]
    assert graphviz_check.problem_text().startswith("Graphviz cannot read the name of its folder")
    monkeypatch.setattr(graphviz_check.shutil, "which", lambda _name: str(tmp_path / "dot"))
    assert graphviz_check.problem_text() == graphviz_check.INSTALL_HINT
