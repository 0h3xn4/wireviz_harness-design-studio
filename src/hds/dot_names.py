# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Names that Graphviz `dot` can read on Windows (roadmap R217, findings of R216).

`dot.exe` reads its command line and the folder of its own program in the ANSI code page of
Windows (1252 on a German or English Windows), not in Unicode. Python hands over the full name,
and Windows changes each letter that the code page lacks (`Č` to `C`, `Ω` to `O`, `Ł` to `L`) or
makes it `?`. Umlauts are in code page 1252 and pass. Two things broke:

- A harness file name with such a letter (`W101 Č Ω.yml`): WireViz writes the Graphviz source as
  `W101 Č Ω.tmp` and `dot` gets that name on its command line, so it could not open it
  (`dot: can't open W101 C O.tmp`). `PipedRender` gives `dot` the source on its standard input
  and writes its drawing (its standard output) to the file name that `-O` gives. The pictures of a
  harness reach Graphviz as full paths (WireViz finds them), so they do not need the folder. The
  same serves a folder too long to be the current folder of a program (PATHS-04: with long paths
  on, `[WinError 267] The directory name is invalid` past about 258 characters).
- Harness Design Studio in a folder with such a letter (the per-user setup installs under the
  account name, for example `C:\\Users\\Łukasz\\`): `dot` could not find its plug-ins
  (`There is no layout engine support for "dot"`). `readable_dot()` gives the short (8.3) name of
  its folder, which has only ASCII letters, and sets GVBINDIR (the plug-in folder that `dot`
  reads first) to it. When the disk keeps no short names, `folder_problem()` says why and what to
  do instead of the Graphviz text.

Nothing changes on Linux, and nothing changes for names that the code page holds: then `dot`
gets the same command as before. `src/wireviz` is not changed (rule 2)."""

from __future__ import annotations

import locale
import os
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

# Windows starts no program in a current folder longer than this (MAX_PATH, 260 characters with
# the end and a backslash; seen: 262 characters refused, 230 worked, also with long paths on)
MAX_CWD = 247

FOLDER_PROBLEM = (
    "Graphviz cannot read the name of its folder {folder}: Windows hands it over without the "
    "letters {letters}, which code page {codepage} does not hold, so Graphviz finds none of its "
    "plug-ins and draws nothing. Install Harness Design Studio in a folder whose name has none "
    "of these letters (for example C:\\HDS, or for all users in C:\\Program Files)."
)


def codepage() -> str | None:
    """The ANSI code page in which `dot` reads its command line (`cp1252`), or None where it
    reads Unicode (every system but Windows)."""
    if sys.platform != "win32":
        return None
    return locale.getencoding()  # the ANSI code page, also in Python's UTF-8 mode


def lost_letters(text: str, page: str | None = None) -> list[str]:
    """The letters of `text` that the ANSI code page `page` (default: `codepage()`) does not
    hold, each once in their order; [] when none or where `dot` reads Unicode."""
    page = page if page is not None else codepage()
    if page is None:
        return []
    lost: list[str] = []
    for letter in text:
        try:
            letter.encode(page)
        except UnicodeEncodeError:
            if letter not in lost:
                lost.append(letter)
        except LookupError:  # a code page that Python does not know: leave the name as it is
            return []
    return lost


# ---- a harness file name with such a letter, a folder too long --------------------------------
class PipedRender:
    """A render `dot ... -O FILE` (what `graph.render()` starts in the folder `cwd`) that `dot`
    cannot do by the name of the file on Windows: the name has a letter that the code page lacks,
    or the folder is too long to be the current folder of a program (MAX_CWD). Then `cmd` is the
    same `dot` without `-O FILE`, `input` the Graphviz source to give on its standard input,
    `cwd` a short folder to start it in, and `done()` writes what it drew (its standard output)
    to the file that `-O` names (`FILE.svg`). Otherwise `cmd` and `cwd` are as given and
    `input` is None."""

    def __init__(self, cmd: Sequence[Any], cwd: Any = None) -> None:
        self.cmd: list[Any] = list(cmd)
        self.cwd: Any = cwd
        self.input: bytes | None = None
        self.outfile: Path | None = None
        self.name = ""
        page = codepage()
        if page is None or len(self.cmd) < 3 or str(self.cmd[-2]) != "-O":
            return
        folder = Path(cwd) if cwd else Path.cwd()
        name = os.fspath(self.cmd[-1])
        source = folder / name
        too_long = len(str(folder.absolute())) > MAX_CWD
        formats = [str(a)[2:] for a in self.cmd[1:-2] if str(a).startswith("-T")]
        if not (lost_letters(name, page) or too_long) or len(formats) != 1:
            return
        try:
            self.input = source.read_bytes()
        except OSError:
            return  # dot says that it cannot open the file, as before
        self.name = source.name
        self.outfile = source.with_name(f"{source.name}.{formats[0].split(':')[0]}")
        self.cmd = self.cmd[:-2]
        program = os.fspath(self.cmd[0])
        self.cwd = os.path.dirname(program) if os.path.isabs(program) else tempfile.gettempdir()

    @property
    def piped(self) -> bool:
        """True when `dot` gets the source on its standard input."""
        return self.input is not None

    def done(self, proc: Any) -> None:
        """After `dot` (its completed process `proc`): write the drawing to the file that `-O`
        names when `dot` finished without an error, and name the file in its messages."""
        if not self.piped:
            return
        if proc.returncode == 0 and self.outfile is not None:
            self.outfile.write_bytes(proc.stdout or b"")
            proc.stdout = b""
        err = proc.stderr
        if isinstance(err, bytes):
            proc.stderr = err.replace(b"<stdin>", self.name.encode("utf-8"))
        elif isinstance(err, str):
            proc.stderr = err.replace("<stdin>", self.name)


# ---- Harness Design Studio in a folder with such a letter ---------------------------------------
def short_name(path: str) -> str | None:
    """The short (8.3) name of the existing `path` that Windows keeps for it, or None (not
    Windows, no such file, or a disk that keeps no short names)."""
    if sys.platform != "win32":
        return None
    import ctypes

    size = 32768
    buf = ctypes.create_unicode_buffer(size)
    got = ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, size)
    return buf.value if 0 < got < size else None


def readable_dot(dot: str | os.PathLike[str]) -> str:
    """The name of the `dot` program `dot` (a full path) that `dot` itself can read: the path
    as it is when its folder has no lost letter, else its short (8.3) name when that has none.
    Then GVBINDIR is set to the short folder too, so that `dot` finds its plug-ins (the
    programs that this process starts get it)."""
    text = os.fspath(dot)
    if not lost_letters(text):
        return text
    short = short_name(text)
    if short is None or lost_letters(short):
        return text  # `folder_problem()` says why the drawings fail
    os.environ["GVBINDIR"] = os.path.dirname(short)
    return short


def folder_problem(dot: Any) -> str | None:
    """Why the `dot` program `dot` (the first word of a command) cannot draw: its folder has
    letters that the code page lacks and no short name helped; None when that is not the case."""
    text = os.fspath(dot) if dot is not None else ""
    if not os.path.isabs(text):
        return None
    folder = os.path.dirname(text)
    lost = lost_letters(folder)
    if not lost:
        return None
    page = _number(codepage())
    return FOLDER_PROBLEM.format(folder=folder, letters=" ".join(lost), codepage=page)


def _number(page: str | None) -> str:
    """`1252` for `cp1252`."""
    page = page or ""
    return page[2:] if page.startswith("cp") and page[2:].isdigit() else page


__all__ = [
    "FOLDER_PROBLEM",
    "MAX_CWD",
    "PipedRender",
    "codepage",
    "folder_problem",
    "lost_letters",
    "readable_dot",
    "short_name",
]
