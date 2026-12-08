# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-VCS-01: `hds.git_author` reads the author of the last commit from the files of `.git`, with
no process and no network: loose and packed objects (also deltified ones), branch refs in
`refs/` and in `packed-refs`, a detached HEAD, a worktree (a `.git` file), the reflog when the
commit cannot be read, and no repository at all. It gives the name, never the e-mail address.

The test makes its repositories with the `git` program; the module under test never starts it."""

from __future__ import annotations

import ast
import shutil
import subprocess
from pathlib import Path

import pytest

from hds import git_author
from hds.git_author import git_dirs, last_author

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
MODULE = Path(git_author.__file__)


def git(repo: Path, *args: str, name: str = "EXAMPLE One") -> str:
    out = subprocess.run(
        [
            "git", "-C", str(repo), "-c", f"user.name={name}",
            "-c", "user.email=one@example.invalid", "-c", "commit.gpgsign=false", *args,
        ],
        check=True, capture_output=True, text=True,
    )  # fmt: skip
    return out.stdout.strip()


def repo_with_commits(tmp_path: Path, names: list[str]) -> Path:
    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    for i, name in enumerate(names):
        (repo / "sub" / "h.yml").write_text(f"# EXAMPLE {i}\n" * (i + 20), encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", f"EXAMPLE {i}", name=name)
    return repo


def test_the_module_starts_no_process_and_uses_no_network() -> None:
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert names <= {"__future__", "re", "struct", "zlib", "pathlib"}, names


def test_a_loose_commit(tmp_path: Path) -> None:
    repo = repo_with_commits(tmp_path, ["EXAMPLE One", "EXAMPLE Two"])
    assert last_author(repo / "sub") == "EXAMPLE Two"
    assert "@" not in (last_author(repo) or "")


def test_packed_objects_and_packed_refs(tmp_path: Path) -> None:
    names = [f"EXAMPLE Author {i % 3}" for i in range(12)]
    repo = repo_with_commits(tmp_path, names)
    git(repo, "gc", "-q", "--aggressive")
    git(repo, "pack-refs", "--all")
    assert not (repo / ".git" / "refs" / "heads" / "main").exists()
    assert last_author(repo / "sub") == names[-1]
    common = repo / ".git"
    for sha in git(repo, "rev-list", "HEAD").split():  # deltified commits too
        body = git_author._loose(common, sha) or git_author._packed(common, sha)
        assert body is not None
        want = git(repo, "log", "-1", "--format=%an", sha)
        m = git_author._AUTHOR.search(body)
        assert m is not None and m.group(1).decode() == want


def test_a_detached_head_and_a_worktree(tmp_path: Path) -> None:
    repo = repo_with_commits(tmp_path, ["EXAMPLE One", "EXAMPLE Two"])
    first = git(repo, "rev-list", "--max-parents=0", "HEAD")
    tree = tmp_path / "tree"
    git(repo, "worktree", "add", "-q", "--detach", str(tree), first)
    assert (tree / ".git").is_file()
    dirs = git_dirs(tree / "sub")
    assert dirs is not None and dirs[1] == (repo / ".git").resolve()
    assert last_author(tree / "sub") == "EXAMPLE One"
    assert last_author(repo) == "EXAMPLE Two"


def test_the_reflog_when_the_commit_cannot_be_read(tmp_path: Path) -> None:
    repo = repo_with_commits(tmp_path, ["EXAMPLE One"])
    sha = git(repo, "rev-parse", "HEAD")
    obj = repo / ".git" / "objects" / sha[:2] / sha[2:]
    obj.chmod(0o644)  # Git writes objects read-only; Windows cannot delete a read-only file
    obj.unlink()
    assert last_author(repo) == "EXAMPLE One"  # from logs/HEAD
    (repo / ".git" / "logs" / "HEAD").unlink()
    assert last_author(repo) is None


def test_no_repository(tmp_path: Path) -> None:
    folder = tmp_path / "plain"
    folder.mkdir()
    if git_dirs(folder) is not None:
        pytest.skip("the temporary folder is inside a Git repository")
    assert last_author(folder) is None
    (folder / ".git").write_text("not a git file\n", encoding="utf-8")
    assert last_author(folder) is None
    (folder / ".git").write_text("gitdir: missing\n", encoding="utf-8")
    assert last_author(folder) is None
    (folder / ".git").unlink()
    (folder / ".git").mkdir()  # an empty Git folder: no HEAD
    assert last_author(folder) is None
