# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The author of the last Git commit of the folder of a file, read from the files of `.git`.

No process starts (no `git`), and nothing goes on the network: this module reads files only.
The steps:
1. Find `.git` in the folder or a folder above it. A `.git` file (a worktree or a submodule)
   names the real Git folder (`gitdir: ...`); its `commondir` file names the shared folder that
   holds the refs and the objects.
2. Read `HEAD`, and the branch it names from `refs/...` or `packed-refs`: the commit ID.
3. Read the commit: a loose object (`objects/xx/...`, zlib), or an object of a pack
   (`objects/pack/*.idx` version 2 and its `.pack`, with its deltas applied). Its `author` line
   gives the name.
4. When the commit cannot be read so, the last entry of `logs/HEAD` that made this commit
   (`commit...`) gives the name.

Only the name is given, never the e-mail address. Any problem gives None: the folder is not in
a repository, the files are damaged, or the commit cannot be read."""

from __future__ import annotations

import re
import struct
import zlib
from pathlib import Path

_SHA = re.compile(r"[0-9a-f]{40}")
_AUTHOR = re.compile(rb"^author (.*?) <[^>]*> \d+ [+-]\d{4}$", re.MULTILINE)
_LOG = re.compile(r"^[0-9a-f]{40} ([0-9a-f]{40}) (.*?) <[^>]*> \d+ [+-]\d{4}\t(.*)$")
COMMIT, OFS_DELTA, REF_DELTA = 1, 6, 7  # object types in a pack
MAX_OBJECT = 1 << 20  # a commit object is small; read no more than this
MAX_DEPTH = 64  # the longest chain of deltas that is followed


def git_dirs(folder: Path) -> tuple[Path, Path] | None:
    """(the Git folder of the work tree, the common Git folder) of `folder`, or None."""
    here = folder.resolve()
    for d in (here, *here.parents):
        dot = d / ".git"
        if dot.is_dir():
            gitdir = dot
        elif dot.is_file():
            try:
                text = dot.read_text(encoding="utf-8").strip()
            except (OSError, UnicodeDecodeError):
                return None
            if not text.startswith("gitdir:"):
                return None
            gitdir = Path(text.removeprefix("gitdir:").strip())
            if not gitdir.is_absolute():
                gitdir = (d / gitdir).resolve()
            if not gitdir.is_dir():
                return None
        else:
            continue
        common = gitdir
        try:
            if (gitdir / "commondir").is_file():
                rel = (gitdir / "commondir").read_text(encoding="utf-8").strip()
                common = Path(rel) if Path(rel).is_absolute() else (gitdir / rel).resolve()
        except (OSError, UnicodeDecodeError):
            return None
        return gitdir, common
    return None


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None


def _ref(gitdir: Path, common: Path, name: str) -> str | None:
    """The commit ID of the ref `name` (`refs/heads/main`), loose or packed."""
    for base in (gitdir, common):
        text = _read(base / name)
        if text is not None and _SHA.fullmatch(text):
            return text
    packed = _read(common / "packed-refs")
    for line in (packed or "").splitlines():
        sha, _, ref = line.partition(" ")
        if ref.strip() == name and _SHA.fullmatch(sha):
            return sha
    return None


def head_commit(gitdir: Path, common: Path) -> str | None:
    """The commit ID that HEAD names (a branch or a detached commit)."""
    head = _read(gitdir / "HEAD")
    if head is None:
        return None
    if _SHA.fullmatch(head):
        return head
    if head.startswith("ref:"):
        return _ref(gitdir, common, head.removeprefix("ref:").strip())
    return None


def _loose(common: Path, sha: str) -> bytes | None:
    path = common / "objects" / sha[:2] / sha[2:]
    try:
        raw = zlib.decompressobj().decompress(path.read_bytes(), MAX_OBJECT)
    except (OSError, zlib.error):
        return None
    header, _, body = raw.partition(b"\0")
    return body if header.startswith(b"commit ") else None


def _pack_offset(idx: Path, sha: str) -> int | None:
    """The offset of object `sha` in the pack of the index `idx` (version 2), or None."""
    try:
        data = idx.read_bytes()
    except OSError:
        return None
    if data[:8] != b"\xfftOc\x00\x00\x00\x02" or len(data) < 8 + 1024:
        return None
    fanout = struct.unpack(">256I", data[8 : 8 + 1024])
    count = fanout[255]
    want = bytes.fromhex(sha)
    lo = fanout[want[0] - 1] if want[0] else 0
    hi = fanout[want[0]]
    names = 8 + 1024
    while lo < hi:
        mid = (lo + hi) // 2
        here = data[names + 20 * mid : names + 20 * mid + 20]
        if here == want:
            break
        if here < want:
            lo = mid + 1
        else:
            hi = mid
    else:
        return None
    offsets = names + 20 * count + 4 * count
    (off,) = struct.unpack(">I", data[offsets + 4 * mid : offsets + 4 * mid + 4])
    if off & 0x80000000:
        large = offsets + 4 * count + 8 * (off & 0x7FFFFFFF)
        (off,) = struct.unpack(">Q", data[large : large + 8])
    return int(off)


def _apply_delta(base: bytes, delta: bytes) -> bytes | None:
    """The object that the Git delta `delta` makes from `base`; None for a damaged delta."""

    def size(i: int) -> tuple[int, int]:
        value, shift = 0, 0
        while True:
            c = delta[i]
            i += 1
            value |= (c & 0x7F) << shift
            shift += 7
            if not c & 0x80:
                return value, i

    try:
        src, i = size(0)
        dst, i = size(i)
        if src != len(base) or dst > MAX_OBJECT:
            return None
        out = bytearray()
        while i < len(delta):
            op = delta[i]
            i += 1
            if op & 0x80:  # copy a part of the base
                off = n = 0
                for bit in range(4):
                    if op & (1 << bit):
                        off |= delta[i] << (8 * bit)
                        i += 1
                for bit in range(3):
                    if op & (0x10 << bit):
                        n |= delta[i] << (8 * bit)
                        i += 1
                n = n or 0x10000
                if off + n > len(base):
                    return None
                out += base[off : off + n]
            elif op:  # insert the next bytes
                out += delta[i : i + op]
                i += op
            else:
                return None
    except IndexError:
        return None
    return bytes(out) if len(out) == dst else None


def _pack_object(pack: Path, idx: Path, off: int, depth: int = 0) -> tuple[int, bytes] | None:
    """(type, content) of the object at offset `off` of `pack`, with its deltas applied."""
    if depth > MAX_DEPTH:
        return None
    try:
        with pack.open("rb") as fh:
            fh.seek(off)
            chunk = fh.read(MAX_OBJECT + 64)
    except OSError:
        return None
    if not chunk:
        return None
    kind = (chunk[0] >> 4) & 7
    i = 0
    while chunk[i] & 0x80:  # the size goes on in the next bytes
        i += 1
        if i >= len(chunk):
            return None
    i += 1
    base: tuple[int, bytes] | None = None
    if kind == OFS_DELTA:
        c = chunk[i]
        back = c & 0x7F
        while c & 0x80:
            i += 1
            c = chunk[i]
            back = ((back + 1) << 7) | (c & 0x7F)
        i += 1
        base = _pack_object(pack, idx, off - back, depth + 1)
    elif kind == REF_DELTA:
        base_sha = chunk[i : i + 20].hex()
        i += 20
        base_off = _pack_offset(idx, base_sha)
        base = None if base_off is None else _pack_object(pack, idx, base_off, depth + 1)
    try:
        body = zlib.decompressobj().decompress(chunk[i:], MAX_OBJECT)
    except zlib.error:
        return None
    if kind not in (OFS_DELTA, REF_DELTA):
        return kind, body
    if base is None:
        return None
    made = _apply_delta(base[1], body)
    return None if made is None else (base[0], made)


def _packed(common: Path, sha: str) -> bytes | None:
    """A commit object of a pack (with its deltas applied), or None."""
    packs = common / "objects" / "pack"
    try:
        indexes = sorted(packs.glob("*.idx"))
    except OSError:
        return None
    for idx in indexes:
        off = _pack_offset(idx, sha)
        if off is None:
            continue
        obj = _pack_object(idx.with_suffix(".pack"), idx, off)
        return obj[1] if obj is not None and obj[0] == COMMIT else None
    return None


def _from_log(gitdir: Path, sha: str) -> str | None:
    """The name of the last entry of `logs/HEAD` that made commit `sha`."""
    text = _read(gitdir / "logs" / "HEAD")
    for line in reversed((text or "").splitlines()):
        m = _LOG.match(line)
        if m and m.group(1) == sha and m.group(3).startswith("commit"):
            return m.group(2).strip() or None
    return None


def last_author(folder: Path) -> str | None:
    """The author name of the last commit (HEAD) of the repository that holds `folder`, or None.
    See the module text."""
    dirs = git_dirs(folder)
    if dirs is None:
        return None
    gitdir, common = dirs
    sha = head_commit(gitdir, common)
    if sha is None:
        return None
    body = _loose(common, sha) or _packed(common, sha)
    if body is not None:
        m = _AUTHOR.search(body)
        if m:
            name = m.group(1).decode("utf-8", "replace").strip()
            return name or None
    return _from_log(gitdir, sha)
