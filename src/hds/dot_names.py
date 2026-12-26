# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Names that Graphviz `dot` can read on Windows (roadmap R217, findings of R216).

`dot.exe` reads its command line and the folder of its own program in the ANSI code page of
Windows (1252 on a German or English Windows), not in Unicode. Python hands over the full name,
and Windows changes each letter that the code page lacks (`Č` to `C`, `Ω` to `O`, `Ł` to `L`) or
makes it `?`. Umlauts are in code page 1252 and pass. Two things broke:

- A harness file name with such a letter (`W101 Č Ω.yml`): WireViz writes the Graphviz source as
  `W101 Č Ω.tmp` and `dot` gets that name on its command line, so it could not open it
  (`dot: can't open W101 C O.tmp`). `plain_names()` gives `dot` a copy of the source under a
  plain ASCII name in the same folder (so that the pictures of the harness are found as before)
  and gives each output its real name afterwards. The output files keep the name the person gave.
- Harness Design Studio in a folder with such a letter (the per-user setup installs under the
  account name, for example `C:\\Users\\Łukasz\\`): `dot` could not find its plug-ins
  (`There is no layout engine support for "dot"`). `readable_dot()` gives the short (8.3) name of
  its folder, which has only ASCII letters, and sets GVBINDIR (the plug-in folder that `dot`
  reads first) to it. When the disk keeps no short names, `folder_problem()` says why and what to
  do instead of the Graphviz text.

Nothing changes on Linux, and nothing changes for names that the code page holds: then `dot`
gets the same command as before. `src/wireviz` is not changed (rule 2)."""

from __future__ import annotations

import contextlib
import itertools
import locale
import os
import shutil
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

# the plain names of the copies for `dot`: ASCII only, one per call (process and counter)
_PREFIX = "hds-dot-"
_numbers = itertools.count(1)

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


# ---- a harness file name with such a letter -----------------------------------------------------
class PlainNames:
    """The command of one `dot` call with ASCII names for its source and its output (`cmd`).
    After a finished call, `done()` gives the outputs their real names; `close()` removes the
    copies; `real()` puts the real names back into a text of `dot`."""

    def __init__(self, cmd: Sequence[Any], cwd: Any = None) -> None:
        self.cmd: list[Any] = list(cmd)
        self.folder = Path(cwd) if cwd else Path()
        self.tag = ""
        self._source: Path | None = None  # the copy of the source
        self._source_name = ""  # its real name
        self._derived = False  # `-O`: dot names the outputs after the source
        self._outputs: list[tuple[Path, Path]] = []  # (plain name, real name) of `-o`
        page = codepage()
        if page is None or len(self.cmd) < 2:
            return
        self.tag = self._free_tag()
        last = os.fspath(self.cmd[-1])
        if lost_letters(last, page) and (self.folder / last).is_file():
            self._source = self.folder / self.tag
            self._source_name = Path(last).name
            shutil.copyfile(self.folder / last, self._source)
            self.cmd[-1] = self._source.name
            self._derived = "-O" in (str(a) for a in self.cmd[1:-1])
        for i in range(1, len(self.cmd) - 1):
            out = os.fspath(self.cmd[i + 1])
            if str(self.cmd[i]) == "-o" and lost_letters(out, page):
                suffix = Path(out).suffix.encode("ascii", "ignore").decode()
                plain = self.folder / f"{self.tag}.out{suffix}"
                self._outputs.append((plain, self.folder / out))
                self.cmd[i + 1] = plain.name
        if self._source is None and not self._outputs:
            self.tag = ""

    @property
    def changed(self) -> bool:
        """True when `dot` gets other names than the command had."""
        return bool(self.tag)

    def _free_tag(self) -> str:
        while True:
            tag = f"{_PREFIX}{os.getpid()}-{next(_numbers)}"
            if not any(self.folder.glob(f"{tag}*")):
                return tag

    def _plain_outputs(self) -> list[tuple[Path, Path]]:
        """(plain name, real name) of each output that `dot` wrote."""
        pairs = list(self._outputs)
        if self._derived and self._source is not None:
            for made in sorted(self.folder.glob(f"{self.tag}.*")):
                rest = made.name[len(self.tag) :]
                pairs.append((made, self.folder / f"{self._source_name}{rest}"))
        return pairs

    def done(self) -> None:
        """Give each output of the finished `dot` call its real name."""
        for plain, real in self._plain_outputs():
            if plain.is_file():
                shutil.move(plain, real)

    def close(self) -> None:
        """Remove the copy of the source and each output that did not get its real name (a
        stopped or failed `dot`)."""
        if not self.changed:
            return
        left = [plain for plain, _ in self._plain_outputs()]
        if self._source is not None:
            left.append(self._source)
        for path in left:
            with contextlib.suppress(OSError):
                path.unlink()

    def real(self, text: Any) -> Any:
        """`text` (str or bytes, as `dot` wrote it) with the real names in place of the plain
        ones."""
        if not self.changed or not text:
            return text
        pairs = [(plain.name, real.name) for plain, real in self._outputs]
        if self._source is not None:
            pairs.append((self.tag, self._source_name))
        for plain, real in pairs:
            if isinstance(text, bytes):
                text = text.replace(plain.encode("ascii"), real.encode("utf-8"))
            else:
                text = text.replace(plain, real)
        return text


@contextlib.contextmanager
def plain_names(cmd: Sequence[Any], cwd: Any = None) -> Iterator[PlainNames]:
    """`PlainNames` of the `dot` command `cmd` run in the folder `cwd`; the copies go when the
    block ends. Call `done()` in the block after a finished `dot`."""
    names = PlainNames(cmd, cwd)
    try:
        yield names
    finally:
        names.close()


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
    "PlainNames",
    "codepage",
    "folder_problem",
    "lost_letters",
    "plain_names",
    "readable_dot",
    "short_name",
]
