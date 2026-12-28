"""Throwaway (R241, thread "Measure HDS 6.41.1 speed on Windows", 2026-12-28): the share of the YAML
resolver (`yaml.resolver.BaseResolver.resolve`, called from the C parser for every node) in the
reading of the harness files and sidecars, and what a memo on it (a prototype in this probe only,
no product code) would save, with a check that the memo gives the same data.

Usage: python resolver.py OUT.json FOLDER [FOLDER ...]

For each folder: every .yml and .meta.yaml is read with `hds.meta.loading.load_yaml` (what the
Workbench and `adapter.load_harness` use), best of 5, first as it is, then with `resolve` wrapped
in a dict memo keyed on (node kind, value, implicit). Both results must be equal, also in the type
of every scalar. Also: the number of resolve calls and of distinct keys, and the biggest file
alone.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import yaml
from yaml.resolver import BaseResolver

import hds
from hds.meta import loading

out = Path(sys.argv[1])
folders = [Path(p) for p in sys.argv[2:]]
OUT: dict = {"hds": hds.__version__, "python": sys.version.split()[0],
             "libyaml": bool(getattr(yaml, "__with_libyaml__", False)), "folders": {}}

original = BaseResolver.resolve
stats = {"calls": 0}
keys: set = set()


def counting(self, kind, value, implicit):  # type: ignore[no-untyped-def]
    stats["calls"] += 1
    keys.add((kind, value if isinstance(value, str) else None, implicit))
    return original(self, kind, value, implicit)


memo: dict = {}


def memoised(self, kind, value, implicit):  # type: ignore[no-untyped-def]
    if not isinstance(value, str):
        return original(self, kind, value, implicit)
    key = (kind, value, implicit)
    tag = memo.get(key)
    if tag is None:
        tag = memo[key] = original(self, kind, value, implicit)
    return tag


def same(a, b) -> bool:  # noqa: ANN001
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return list(a) == list(b) and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    return a == b


def best(text: str, n: int = 5) -> float:
    t_best = 1e9
    for _ in range(n):
        t = time.perf_counter()
        loading.load_yaml(text)
        t_best = min(t_best, time.perf_counter() - t)
    return t_best


for folder in folders:
    files = sorted([*folder.glob("*.yml"), *folder.glob("*.meta.yaml")])
    texts = {p.name: p.read_text(encoding="utf-8") for p in files}
    BaseResolver.resolve = original
    plain = {n: loading.load_yaml(t) for n, t in texts.items()}
    base = {n: best(t) for n, t in texts.items()}
    BaseResolver.resolve = counting
    stats["calls"] = 0
    keys.clear()
    for t in texts.values():
        loading.load_yaml(t)
    calls, distinct = stats["calls"], len(keys)
    BaseResolver.resolve = memoised
    memo.clear()
    fast = {n: best(t) for n, t in texts.items()}  # the memo fills on the first of the 5
    memo.clear()
    cold = {}
    for n, t in texts.items():  # each file with an empty memo: what one read alone would save
        memo.clear()
        t0 = time.perf_counter()
        loading.load_yaml(t)
        cold[n] = time.perf_counter() - t0
    memo.clear()
    again = {n: loading.load_yaml(t) for n, t in texts.items()}
    BaseResolver.resolve = original
    equal = all(same(plain[n], again[n]) for n in texts)
    big = max(texts, key=lambda n: len(texts[n]))
    OUT["folders"][folder.name] = {
        "files": len(texts), "mb": round(sum(len(t) for t in texts.values()) / 1e6, 2),
        "load_all_s": round(sum(base.values()), 3), "memo_shared_s": round(sum(fast.values()), 3),
        "memo_per_file_s": round(sum(cold.values()), 3),
        "resolve_calls": calls, "distinct_keys": distinct, "same_data": equal,
        "biggest": {"file": big, "kb": round(len(texts[big]) / 1024, 1),
                    "load_s": round(base[big], 4), "memo_shared_s": round(fast[big], 4),
                    "memo_alone_s": round(cold[big], 4)},
    }
    print(folder.name, json.dumps(OUT["folders"][folder.name]), flush=True)
out.write_text(json.dumps(OUT, indent=1))
