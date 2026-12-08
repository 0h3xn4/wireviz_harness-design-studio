# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Size, complexity and test metrics of Harness Design Studio, as JSON.

For each part of the repository (`src/hds`, `tests`, `tools`): the files, the lines, the lines of
code (not blank, not only a comment), the functions, and the cyclomatic complexity of the
functions (McCabe: 1 plus one for each branch point), with the functions above COMPLEX. For the
tests: the test files and the test functions. For the product: the design rules, the checks that
are never done, the commands, the values of the opt-in profile and the requirements of
docs/traceability.csv. With --coverage, the total line coverage of a coverage.py JSON report.

The output is deterministic: the same code gives the same bytes (sorted keys, no time stamp).
This is a build tool, not a part of the product. It runs no test and reads no remote data.

Usage: python tools/metrics.py [-o FILE] [--coverage coverage.json]
"""

from __future__ import annotations

import argparse
import ast
import csv
import io
import json
import sys
import tokenize
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PARTS = ("src/hds", "tests", "tools")
COMPLEX = 10  # a function above this complexity is listed

_BRANCHES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.ExceptHandler, ast.match_case)
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _walk_own(node: ast.AST) -> Iterator[ast.AST]:
    """The nodes of a function body, without the nested functions (they count on their own)."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _FUNCTIONS):
            continue
        yield child
        yield from _walk_own(child)


def complexity(func: ast.AST) -> int:
    n = 1
    for node in _walk_own(func):
        if isinstance(node, _BRANCHES):
            n += 1
        elif isinstance(node, ast.BoolOp):
            n += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            n += 1 + len(node.ifs)
    return n


def code_lines(text: str) -> int:
    """Lines that hold a token of code (not blank, not only a comment)."""
    lines: set[int] = set()
    skip = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT}
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type not in skip and tok.type != tokenize.ENDMARKER:
            lines.update(range(tok.start[0], tok.end[0] + 1))
    return len(lines)


def part_metrics(folder: Path, root: Path = ROOT) -> dict[str, Any]:
    files = sorted(folder.rglob("*.py"))
    lines = code = 0
    funcs: list[tuple[str, int]] = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        lines += len(text.splitlines())
        code += code_lines(text)
        rel = path.relative_to(root).as_posix()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.append((f"{rel}::{node.name}", complexity(node)))
    values = [c for _, c in funcs]
    return {
        "files": len(files),
        "lines": lines,
        "code_lines": code,
        "functions": len(funcs),
        "complexity_max": max(values, default=0),
        "complexity_mean": round(sum(values) / len(values), 2) if values else 0,
        f"functions_above_{COMPLEX}": sorted(f"{n} ({c})" for n, c in funcs if c > COMPLEX),
    }


def test_metrics(folder: Path) -> dict[str, int]:
    files = sorted(folder.rglob("test_*.py"))
    count = 0
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        count += sum(
            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")
            for n in ast.walk(tree)
        )
    return {"test_files": len(files), "test_functions": count}


def product_metrics(root: Path = ROOT) -> dict[str, int]:
    """Counts read from the code of hds itself."""
    src = str(root / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from hds import cli, config
    from hds.drc import ANALYSES, RULES

    parser = cli.build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    with (root / "docs" / "traceability.csv").open(encoding="utf-8", newline="") as fh:
        trace = list(csv.DictReader(fh))
    return {
        "rules": len(RULES),
        "checks_never_done": len(ANALYSES),
        "commands": len(sub.choices),
        "profile_values": sum(len(s) for s in config.PROFILE_SETTINGS.values()),
        "traced_requirements": len(trace),
    }


def coverage_metrics(path: Path) -> dict[str, float]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {"line_coverage_percent": round(float(data["totals"]["percent_covered"]), 2)}


def collect(root: Path = ROOT, coverage: Path | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {part: part_metrics(root / part, root) for part in PARTS}
    out["tests"].update(test_metrics(root / "tests"))
    out["product"] = product_metrics(root)
    if coverage is not None:
        out["coverage"] = coverage_metrics(coverage)
    return out


def to_json(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("-o", "--output", help="write the JSON to this file (default: stdout)")
    ap.add_argument("--coverage", help="a coverage.py JSON report (coverage json)")
    args = ap.parse_args(argv)
    text = to_json(collect(coverage=Path(args.coverage) if args.coverage else None))
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
