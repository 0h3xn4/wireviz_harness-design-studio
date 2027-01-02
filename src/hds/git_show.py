# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Read one file of a Git revision with the local `git show` (for `harness-design-studio diff`),
read the files of one folder of a revision at once (`git_folder`, the project diff: one
`git ls-tree` and one `git cat-file --batch` for any number of harnesses, PERF-02), name the
revision a file is at (`git_revision`, the title line of a block diagram PDF), list
the tags of the repository (`git_tags`, the revisions offered by Highlight > Changed since…), and
tell whether a folder is in a Git work tree at all (`git_work_tree`, Design > Change register…
> Suggest from Git…).

This module holds these five functions and nothing else. It is one of the two hds modules that
start a process (the other is `hds.dot_limit`: Graphviz `dot`, for the drawings and the check of
`hds.gui.graphviz_check`); `tests/test_offline.py` checks both.
The call is local: `git show REV:PATH` (and `ls-tree`, `cat-file`) reads the object store of
the repository on disk. It
cannot reach a remote: the protocol of every transport is off (`protocol.allow=never`), and a
partial clone does not fetch a missing object (`GIT_NO_LAZY_FETCH`)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path


class GitError(OSError):
    """Git is not installed, or it cannot give the file. The message says why."""


def _commit(rev: str, cwd: Path) -> tuple[str, str]:
    """The Git program and the commit of revision `rev` in the folder `cwd`; GitError when Git
    is missing, `cwd` is not in a repository, or `rev` is not a revision."""
    if not rev or rev.startswith("-"):
        raise GitError(f"'{rev}' is not a Git revision.")
    exe = shutil.which("git")
    if exe is None:
        raise GitError("Git is not installed (or not on the PATH), so a revision cannot be read.")

    commit = _run(
        exe, cwd, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{rev}^{{commit}}"
    )
    if commit.returncode != 0:
        why = commit.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GitError(why[-1] if why else f"'{rev}' is not a Git revision here ({cwd}).")
    return exe, commit.stdout.decode().strip()


def git_show(rev: str, path: str, cwd: Path) -> str | None:
    """The text of `path` at revision `rev`, read in the folder `cwd` (a path that starts with
    `./` is relative to `cwd`, any other is relative to the top of the repository, as in Git).

    None when the revision is valid but has no such file. GitError when Git is missing, `cwd`
    is not in a repository, or `rev` is not a revision."""
    exe, commit = _commit(rev, cwd)
    done = _run(exe, cwd, "show", f"{commit}:{path}")
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8")


def git_folder(rev: str, cwd: Path, suffixes: Sequence[str]) -> dict[str, bytes | None] | None:
    """The files of the folder `cwd` (not of its subfolders) at revision `rev` whose names end
    with one of `suffixes`, name -> content, read with one `git ls-tree` and one `git cat-file
    --batch` whatever their number (PERF-02); the content is the bytes that `git show` gives
    (decode them as it does), None for an entry that is not a file (a submodule). None when the
    revision has no such folder. GitError as `git_show`."""
    exe, commit = _commit(rev, cwd)
    # the tree of the folder itself: `--full-tree`, else Git looks for `cwd` again inside it
    listing = _run(exe, cwd, "ls-tree", "-z", "--full-tree", f"{commit}:./")
    if listing.returncode != 0:
        return None
    out: dict[str, bytes | None] = {}
    blobs: dict[str, list[str]] = {}  # object -> the names of the files that hold it
    for entry in listing.stdout.decode("utf-8").split("\0"):
        head, _, name = entry.partition("\t")
        kind = head.split(" ")[1] if head.count(" ") == 2 else ""
        if not name or kind == "tree" or not name.endswith(tuple(suffixes)):
            continue
        out[name] = None
        if kind == "blob":
            blobs.setdefault(head.split(" ")[2], []).append(name)
    if not blobs:
        return out
    batch = _run(exe, cwd, "cat-file", "--batch", data="".join(f"{o}\n" for o in blobs).encode())
    if batch.returncode != 0:
        why = batch.stderr.decode("utf-8", "replace").strip()
        raise GitError(f"Git cannot read the files of {rev}: {why}")
    data, at = batch.stdout, 0
    while at < len(data):
        end = data.index(b"\n", at)
        oid, kind, size = (data[at:end].decode() + "  ").split(" ")[:3]
        at = end + 1
        if kind == "missing" or not size:
            continue
        for name in blobs[oid]:  # two files of the same text are one object
            out[name] = data[at : at + int(size)]
        at += int(size) + 1  # the content, then a line end
    return out


def git_revision(path: Path, also: Sequence[str] = ()) -> str | None:
    """The short commit of the Git repository that holds the file `path` (`HEAD`), with
    "+ changes not committed" when the file differs from that commit or is not in it yet. None
    when Git is missing, the folder is in no repository or the repository has no commit: a
    file without a revision is not an error. `also`: name patterns of other files of the same
    folder (not of its subfolders) that count too (`*.yml`: the harnesses that a highlight of
    the block diagram reads, HF9-05); one of them changed, added or deleted is a change."""
    exe = shutil.which("git")
    if exe is None:
        return None
    path = Path(path)
    cwd = path.parent
    try:
        head = _run(exe, cwd, "rev-parse", "--verify", "--quiet", "--short=10", "HEAD")
        if head.returncode != 0:
            return None
        specs = [path.name, *(f":(glob){pattern}" for pattern in also)]
        changed = _run(exe, cwd, "status", "--porcelain", "--", *specs)
    except GitError:
        return None
    commit = head.stdout.decode("utf-8", "replace").strip()
    if not commit:
        return None
    if changed.returncode == 0 and changed.stdout.strip():
        return f"{commit} + changes not committed"
    return commit


def git_tags(cwd: Path) -> list[str]:
    """The tags of the repository that holds the folder `cwd`, the newest first (by the date of
    the tag or of its commit, then the higher version first). An empty list when Git is missing
    or the folder is in no repository: the tags are only offered, a revision can always be
    typed."""
    exe = shutil.which("git")
    if exe is None or not Path(cwd).is_dir():
        return []
    try:
        done = _run(
            exe,
            Path(cwd),
            "for-each-ref",
            "--sort=-v:refname",  # a tie of dates: the higher version first
            "--sort=-creatordate",
            "--format=%(refname:short)",
            "refs/tags",
        )
    except GitError:
        return []
    if done.returncode != 0:
        return []
    text = done.stdout.decode("utf-8", "replace")
    return [line.strip() for line in text.splitlines() if line.strip()]


def git_work_tree(cwd: Path) -> bool:
    """True when the folder `cwd` is inside the work tree of a Git repository. False when Git is
    missing, the folder does not exist or is in no repository: the window then says so in plain
    words, before it asks for a revision (VIS5-11)."""
    exe = shutil.which("git")
    if exe is None or not Path(cwd).is_dir():
        return False
    try:
        done = _run(exe, Path(cwd), "rev-parse", "--is-inside-work-tree")
    except GitError:
        return False
    return done.returncode == 0 and done.stdout.decode("utf-8", "replace").strip() == "true"


def _run(
    exe: str, cwd: Path, *args: str, data: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    """`git -C cwd ARGS`, local only (see the module), its output caught; `data` is its input."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(  # noqa: S603 - a fixed local command, no shell
            [exe, "-c", "protocol.allow=never", "-C", str(cwd), *args],
            capture_output=True,
            input=data,
            timeout=60,
            check=False,
            env=env,
            creationflags=flags,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitError(f"Git cannot run: {exc}") from exc
