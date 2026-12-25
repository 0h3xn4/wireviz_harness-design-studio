# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Read one file of a Git revision with the local `git show` (for `harness-design-studio diff`),
name the revision a file is at (`git_revision`, the title line of a block diagram PDF), list
the tags of the repository (`git_tags`, the revisions offered by Highlight > Changed since…), and
tell whether a folder is in a Git work tree at all (`git_work_tree`, Design > Change register…
> Suggest from Git…).

This module holds these four functions and nothing else. It is the second hds module that starts a
process (the first is `hds.gui.graphviz_check`, `dot -V`); `tests/test_offline.py` checks both.
The call is local: `git show REV:PATH` reads the object store of the repository on disk. It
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


def git_show(rev: str, path: str, cwd: Path) -> str | None:
    """The text of `path` at revision `rev`, read in the folder `cwd` (a path that starts with
    `./` is relative to `cwd`, any other is relative to the top of the repository, as in Git).

    None when the revision is valid but has no such file. GitError when Git is missing, `cwd`
    is not in a repository, or `rev` is not a revision."""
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
    done = _run(exe, cwd, "show", f"{commit.stdout.decode().strip()}:{path}")
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8")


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


def _run(exe: str, cwd: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    """`git -C cwd ARGS`, local only (see the module), its output caught."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(  # noqa: S603 - a fixed local command, no shell
            [exe, "-c", "protocol.allow=never", "-C", str(cwd), *args],
            capture_output=True,
            timeout=60,
            check=False,
            env=env,
            creationflags=flags,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitError(f"Git cannot run: {exc}") from exc
