# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end check of an INSTALLED Harness Design Studio release, as a user runs it (no source
tree on sys.path).

Use it after the install of a wheel, the .deb, a portable archive or the Windows installer:

    python tools/release_check.py --version 6.0.0 --work /tmp/check \\
        --hds "harness-design-studio" --wireviz "wireviz" --python python3

`--hds`, `--wireviz` and `--python` are the commands to start (for example the full path of
`bin\\harness-design-studio.cmd` of the Windows installer). The script runs only the installed
commands.

The release packages (.deb, .tar.gz, Windows setup and .zip) hold a frozen program with its own
Python, Qt and Graphviz. Check them with `--frozen`: then no check needs a Python that imports
hds; instead the program must work with an empty PATH (no Python and no Graphviz of the
computer), and the Workbench must start and keep running. It reads
the examples, the tutorial and tests/fixtures of this repository as input files. Standard library
only; no network. Exit code 0 when every check passes, else 1. Each check prints PASS or FAIL.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
import zipfile
from collections.abc import Callable
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
WIREVIZ_VERSION = "0.4.1"
WIREVIZ_KEYS = {
    "metadata",
    "options",
    "tweak",
    "connectors",
    "cables",
    "connections",
    "additional_bom_items",
    "templates",
}
SUBCOMMANDS = ("render", "drc", "plan", "export", "config", "import-parts", "wires", "gui")
EXPORT_SUFFIXES = (".svg", ".png", ".html", ".bom.tsv", ".ods", ".drc.txt", ".drc.json")
RENDER_SUFFIXES = (".svg", ".png", ".html", ".bom.tsv")


class Checker:
    def __init__(self, args: argparse.Namespace) -> None:
        self.hds = _split(args.hds)
        self.wireviz = _split(args.wireviz)
        self.python = _split(args.python)
        self.frozen = bool(args.frozen)
        self.version = args.version
        self.work = Path(args.work).resolve()
        self.results: list[tuple[str, bool, str]] = []
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)  # the installed packages only
        if args.pythonpath:  # a portable folder: its lib/ (the launchers add it themselves)
            env["PYTHONPATH"] = args.pythonpath
        env["PYTHONUTF8"] = "1"
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
        self.env = env

    # ---- helpers ------------------------------------------------------------------------------
    def run(
        self, cmd: list[str], *args: str, cwd: Path | None = None, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [*cmd, *args],
            cwd=cwd or self.work,
            env=env or self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
            check=False,
        )

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.results.append((name, ok, detail))
        print(
            f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail and not ok else "")
        )
        sys.stdout.flush()
        return ok

    def step(self, name: str, fn: Callable[[], None]) -> None:
        try:
            fn()
        except Exception as exc:  # a crash of a step is a failed check, the next steps go on
            self.check(name, False, f"{type(exc).__name__}: {exc}")

    def copy_bench(self, folder: str) -> Path:
        d = self.work / folder
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        for name in ("bench.yml", "bench.meta.yaml"):
            shutil.copyfile(ROOT / "tests" / "fixtures" / name, d / name)
        return d / "bench.yml"

    # ---- the checks ---------------------------------------------------------------------------
    def versions(self) -> None:
        r = self.run(self.hds, "--version")
        want = f"harness-design-studio {self.version} (WireViz {WIREVIZ_VERSION})"
        self.check(
            "hds --version",
            r.returncode == 0 and r.stdout.strip() == want,
            f"rc={r.returncode} out={r.stdout.strip()!r} want={want!r} err={r.stderr[-300:]}",
        )
        r = self.run(self.wireviz, "--version")
        self.check(
            "wireviz --version",
            r.returncode == 0 and WIREVIZ_VERSION in r.stdout,
            f"rc={r.returncode} out={r.stdout.strip()!r}",
        )
        if self.frozen:
            self.self_contained()
            return
        code = (
            "import hds, wireviz, importlib.metadata as m; "
            "print(hds.__version__, wireviz.__version__, m.version('harness-design-studio'), "
            "hds.__file__)"
        )
        r = self.run(self.python, "-c", code)
        parts = r.stdout.split()
        self.check(
            "python: hds and wireviz import, distribution metadata",
            r.returncode == 0 and parts[:3] == [self.version, WIREVIZ_VERSION, self.version],
            f"rc={r.returncode} out={r.stdout.strip()!r} err={r.stderr[-300:]}",
        )
        # the licence, the credits and the disclaimer travel with the wheel (LIC-07): a pip
        # user has neither the User Manual PDF nor the LICENSES folder of a package
        code = (
            "import importlib.metadata as m; d = m.distribution('harness-design-studio'); "
            "print(sorted(p.name for p in d.files or () if 'licenses' in p.parts))"
        )
        r = self.run(self.python, "-c", code)
        self.check(
            "the distribution holds LICENSE, CREDITS.md and DISCLAIMER.md",
            r.returncode == 0
            and all(n in r.stdout for n in ("'LICENSE'", "'CREDITS.md'", "'DISCLAIMER.md'")),
            f"rc={r.returncode} out={r.stdout.strip()!r} err={r.stderr[-200:]}",
        )
        if len(parts) > 3:
            where = Path(parts[3]).resolve()
            self.check(
                "hds is imported from the install, not from a source tree",
                not str(where).startswith(str(ROOT / "src")),
                str(where),
            )

    def help_and_usage(self) -> None:
        r = self.run(self.hds, "--help")
        self.check(
            "hds --help",
            r.returncode == 0 and all(c in r.stdout for c in SUBCOMMANDS),
            f"rc={r.returncode}",
        )
        for sub in SUBCOMMANDS:
            r = self.run(self.hds, sub, "--help")
            self.check(
                f"hds {sub} --help",
                r.returncode == 0 and "usage" in r.stdout.lower(),
                f"rc={r.returncode} err={r.stderr[-200:]}",
            )
        self.check("hds without a command gives 2", self.run(self.hds).returncode == 2)
        self.check(
            "hds with an unknown command gives 2",
            self.run(self.hds, "no-such-command").returncode == 2,
        )
        r = self.run(self.wireviz, "--help")
        self.check(
            "wireviz --help", r.returncode == 0 and "Usage" in r.stdout, f"rc={r.returncode}"
        )

    def upstream_examples(self) -> None:
        files = sorted((ROOT / "examples").glob("*.yml")) + sorted(
            (ROOT / "tutorial").glob("*.yml")
        )
        self.check("upstream examples found", len(files) >= 20, f"{len(files)} files")
        for src in files:
            # copy with the files it may refer to (images), so that relative paths work
            d = self.work / "examples" / src.parent.name
            if not d.exists():
                shutil.copytree(src.parent, d)
            yml = d / src.name
            out = self.work / "render" / src.parent.name
            r = self.run(self.hds, "render", str(yml), "-o", str(out))
            made = [out / f"{yml.stem}{s}" for s in RENDER_SUFFIXES]
            missing = [p.name for p in made if not p.is_file() or p.stat().st_size == 0]
            ok = r.returncode == 0 and not missing and _svg_ok(made[0]) and _png_ok(made[1])
            self.check(
                f"hds render {src.parent.name}/{src.name}",
                ok,
                f"rc={r.returncode} missing={missing} err={r.stderr[-300:]}",
            )
            wv_out = self.work / "wireviz" / src.parent.name
            wv_out.mkdir(parents=True, exist_ok=True)
            r = self.run(self.wireviz, "-f", "hpst", "-o", str(wv_out), str(yml))
            made = [wv_out / f"{yml.stem}{s}" for s in RENDER_SUFFIXES]
            missing = [p.name for p in made if not p.is_file() or p.stat().st_size == 0]
            self.check(
                f"wireviz {src.parent.name}/{src.name}",
                r.returncode == 0 and not missing,
                f"rc={r.returncode} missing={missing} err={r.stderr[-300:]}",
            )

    def export_bench(self) -> None:
        yml = self.copy_bench("export")
        before = yml.read_bytes(), yml.with_name("bench.meta.yaml").read_bytes()
        out = yml.parent / "out"
        r = self.run(self.hds, "export", str(yml), "-o", str(out))
        made = [out / f"bench{s}" for s in EXPORT_SUFFIXES]
        missing = [p.name for p in made if not p.is_file() or p.stat().st_size == 0]
        self.check(
            "hds export bench: exit 0 and 7 outputs",
            r.returncode == 0 and not missing,
            f"rc={r.returncode} missing={missing} err={r.stderr[-400:]}",
        )
        self.check(
            "hds export prints 'wrote' for each output",
            r.stdout.count("wrote ") >= len(EXPORT_SUFFIXES),
            r.stdout[-300:],
        )
        self.check(
            "hds export does not change the .yml or the sidecar",
            (yml.read_bytes(), yml.with_name("bench.meta.yaml").read_bytes()) == before,
        )
        self.check("export: SVG is XML with an <svg> root", _svg_ok(made[0]))
        self.check("export: PNG has the PNG signature", _png_ok(made[1]))
        html = made[2].read_text(encoding="utf-8", errors="replace") if made[2].is_file() else ""
        self.check("export: HTML holds the diagram and the BOM", "<svg" in html and "J1" in html)
        tsv = made[3].read_text(encoding="utf-8") if made[3].is_file() else ""
        self.check(
            "export: BOM TSV has a heading row and items",
            "\t" in tsv and len(tsv.splitlines()) >= 3,
            tsv[:200],
        )
        self.check("export: .ods is an OpenDocument spreadsheet", _ods_ok(made[4]))
        report = _json(made[6])
        keys = {
            "harness",
            "ok",
            "counts",
            "findings",
            "waived",
            "ignored_waivers",
            "not_checked",
            "rules",
        }
        self.check(
            "export: DRC JSON has the documented keys",
            isinstance(report, dict) and keys <= set(report),
            str(report)[:200],
        )
        if isinstance(report, dict):
            self.check(
                "export: rules without config values are 'not checked', never silent",
                report["counts"].get("not_checked", 0) > 0,
                str(report.get("counts")),
            )
        txt = made[5].read_text(encoding="utf-8") if made[5].is_file() else ""
        self.check("export: DRC text lists the Not checked part", "Not checked" in txt, txt[:200])
        # the same input gives the same bytes
        out2 = yml.parent / "out2"
        self.run(self.hds, "export", str(yml), "-o", str(out2))
        for suffix in (".ods", ".drc.txt", ".drc.json", ".bom.tsv"):
            a, b = out / f"bench{suffix}", out2 / f"bench{suffix}"
            self.check(
                f"export twice: bench{suffix} has the same bytes",
                a.is_file() and b.is_file() and _sha(a) == _sha(b),
            )
        # the PDFs embed their fonts (VAL2-04): the package holds the fonts and the subset
        # works in the installed program too; the same input gives the same PDF
        pdfs = [yml.parent / "pdf1", yml.parent / "pdf2"]
        for folder in pdfs:
            r = self.run(self.hds, "export", str(yml), "--pdf", "--overview-pdf", "-o", str(folder))
        for name in ("bench.pdf", "bench.overview.pdf"):
            data = (pdfs[0] / name).read_bytes() if (pdfs[0] / name).is_file() else b""
            self.check(
                f"export --pdf: {name} embeds its fonts (no standard font)",
                b"/FontFile2" in data and b"/Subtype /Type1" not in data,
                f"rc={r.returncode} err={r.stderr[-300:]}",
            )
            self.check(
                f"export --pdf twice: {name} has the same bytes",
                bool(data)
                and (pdfs[1] / name).is_file()
                and _sha(pdfs[0] / name) == _sha(pdfs[1] / name),
            )

    def drc_and_plan(self) -> None:
        yml = self.copy_bench("drc")
        r = self.run(self.hds, "drc", str(yml))
        self.check(
            "hds drc bench: exit 0 or 1 with a text report",
            r.returncode in (0, 1) and "Not checked" in r.stdout,
            f"rc={r.returncode} err={r.stderr[-300:]}",
        )
        rj = self.run(self.hds, "drc", "--json", str(yml))
        rep = _loads(rj.stdout)
        self.check(
            "hds drc --json: valid JSON, exit code agrees with 'ok'",
            isinstance(rep, dict) and (rj.returncode == 0) == bool(rep.get("ok")),
            f"rc={rj.returncode} out={rj.stdout[:200]}",
        )
        cfg = yml.parent / "config"
        r = self.run(self.hds, "config", str(cfg))
        files = sorted(p.name for p in cfg.glob("*.json"))
        self.check(
            "hds config: seven placeholder files",
            r.returncode == 0
            and files
            == [
                "colours.json",
                "derating.json",
                "emc.json",
                "naming.json",
                "parts.json",
                "plan.json",
                "segregation.json",
            ],
            f"rc={r.returncode} files={files}",
        )
        self.check(
            "hds config: the files are placeholders, without invented values",
            all(_json(cfg / f) == {"placeholder": True} for f in files),
        )
        r = self.run(self.hds, "config", str(cfg), "--apply-profile", "ecss-q-st-30-11c")
        der = _json(cfg / "derating.json")
        self.check(
            "hds config --apply-profile ecss-q-st-30-11c",
            r.returncode == 0
            and isinstance(der, dict)
            and der.get("placeholder") is True
            and "_sources" in der,
            f"rc={r.returncode} err={r.stderr[-200:]}",
        )
        self.check(
            "hds config: unknown profile gives 2",
            self.run(self.hds, "config", str(cfg), "--apply-profile", "x").returncode == 2,
        )
        self.check(
            "hds config: --reviewed alone gives 2",
            self.run(self.hds, "config", str(cfg), "--reviewed").returncode == 2,
        )
        rj2 = self.run(self.hds, "drc", "--json", "--config", str(cfg), str(yml))
        rep2 = _loads(rj2.stdout)
        if isinstance(rep, dict) and isinstance(rep2, dict):
            self.check(
                "hds drc: profile values are not used before a person reviews them",
                rep2["counts"]["not_checked"] == rep["counts"]["not_checked"],
                f"{rep['counts']} -> {rep2['counts']}",
            )
        r = self.run(
            self.hds, "config", str(cfg), "--apply-profile", "ecss-q-st-30-11c", "--reviewed"
        )
        der = _json(cfg / "derating.json")
        self.check(
            "hds config --apply-profile --reviewed sets placeholder false",
            r.returncode == 0 and isinstance(der, dict) and der.get("placeholder") is False,
            f"rc={r.returncode} err={r.stderr[-200:]}",
        )
        rj2 = self.run(self.hds, "drc", "--json", "--config", str(cfg), str(yml))
        rep2 = _loads(rj2.stdout)
        if isinstance(rep, dict) and isinstance(rep2, dict):
            self.check(
                "hds drc with the reviewed profile checks more rules (fewer 'not checked')",
                rep2["counts"]["not_checked"] < rep["counts"]["not_checked"],
                f"{rep['counts']} -> {rep2['counts']}",
            )
        else:
            self.check("hds drc --config: valid JSON", False, rj2.stdout[:200] + rj2.stderr[-200:])
        ods = yml.parent / "plan" / "bench.ods"
        r = self.run(self.hds, "plan", str(yml), "-o", str(ods))
        self.check(
            "hds plan: exit 0, verified, OpenDocument",
            r.returncode == 0 and _ods_ok(ods),
            f"rc={r.returncode} err={r.stderr[-300:]}",
        )
        first = _sha(ods) if ods.is_file() else ""
        self.run(self.hds, "plan", str(yml), "-o", str(ods))
        self.check("hds plan twice: same bytes", ods.is_file() and _sha(ods) == first)
        content = _ods_text(ods)
        for sheet in (
            "Start here", "Production", "Cut list", "BOM", "Pinout", "Labels", "Test", "Review",
        ):  # fmt: skip
            self.check(f"plan: sheet {sheet}", f'table:name="{sheet}"' in content)
        self.check("plan: missing values show 'to fill in'", "to fill in" in content)
        r = self.run(self.hds, "plan", "--config", str(cfg), str(yml), "-o", str(ods))
        self.check("hds plan with the config folder", r.returncode == 0, r.stderr[-300:])

    def wires_round_trip(self) -> None:
        yml = self.copy_bench("wires")
        tsv = yml.parent / "wires.tsv"
        r = self.run(self.hds, "wires", "--export", str(tsv), str(yml))
        rows = tsv.read_text(encoding="utf-8").splitlines() if tsv.is_file() else []
        self.check(
            "hds wires --export: heading and one row per wire",
            r.returncode == 0 and len(rows) >= 6 and rows[0].lower().startswith("from"),
            f"rc={r.returncode} rows={len(rows)} err={r.stderr[-200:]}",
        )
        csv = yml.parent / "wires.csv"
        r = self.run(self.hds, "wires", "--export", str(csv), str(yml))
        self.check("hds wires --export .csv", r.returncode == 0 and csv.is_file())
        before = yml.read_bytes()
        r = self.run(self.hds, "wires", "--import", str(tsv), str(yml))
        self.check(
            "hds wires --import of its own export: no wire added",
            r.returncode == 0 and "0 wires added" in r.stdout,
            f"rc={r.returncode} out={r.stdout.strip()} err={r.stderr[-200:]}",
        )
        # a new wire
        new = yml.parent / "new.tsv"
        new.write_text(
            "From\tTo\tCable\tSignal\tColour\tGauge\tLength\tPart\tNote\n"
            "J1:1\tJ2:5\tW9\tEXAMPLE_SIG\tBU\t0.5 mm2\t0.8\tEXAMPLE-P1\tEXAMPLE note\n",
            encoding="utf-8",
        )
        r = self.run(self.hds, "wires", "--import", str(new), str(yml))
        self.check(
            "hds wires --import adds a wire",
            r.returncode == 0 and "1 wires added" in r.stdout,
            f"rc={r.returncode} out={r.stdout.strip()} err={r.stderr[-300:]}",
        )
        self.check(
            "the changed .yml has only WireViz keys",
            _top_keys(self, yml) <= WIREVIZ_KEYS,
            str(_top_keys(self, yml)),
        )
        meta = yml.with_name("bench.meta.yaml").read_text(encoding="utf-8")
        self.check(
            "Part and Note go into the sidecar", "EXAMPLE-P1" in meta and "EXAMPLE note" in meta
        )
        out = yml.parent / "wv"
        r = self.run(self.wireviz, "-f", "s", "-o", str(out), str(yml))
        self.check(
            "plain wireviz renders the changed .yml",
            r.returncode == 0 and (out / "bench.svg").is_file(),
            r.stderr[-300:],
        )
        changed = yml.read_bytes()
        bad = yml.parent / "bad.tsv"
        bad.write_text("From\tTo\nJ1:1\tJ7:1\nJ1:2\tJ2:2\n", encoding="utf-8")
        r = self.run(self.hds, "wires", "--import", str(bad), str(yml))
        self.check(
            "hds wires --import with a bad row: exit 1, nothing changed",
            r.returncode == 1
            and yml.read_bytes() == changed
            and "not changed" in r.stdout + r.stderr,
            f"rc={r.returncode} out={r.stdout[-200:]} err={r.stderr[-200:]}",
        )
        self.check(
            "hds wires without --import/--export gives 2",
            self.run(self.hds, "wires", str(yml)).returncode == 2,
        )
        del before

    def parts(self) -> None:
        d = self.work / "parts"
        if d.exists():
            shutil.rmtree(d)
        cfg = d / "config"
        cfg.mkdir(parents=True)
        (d / "parts.csv").write_text(
            "Part ID,Manufacturer,Approval,rated_voltage_v\nEXAMPLE-1,EXAMPLE maker,approved,250\n",
            encoding="utf-8",
        )
        (d / "parts.tsv").write_text(
            "Part ID\tManufacturer\nEXAMPLE-2\tEXAMPLE maker\n", encoding="utf-8"
        )
        (d / "parts.json").write_text(json.dumps([{"Part ID": "EXAMPLE-3"}]), encoding="utf-8")
        (d / "inventree.csv").write_text("IPN,Name\nEXAMPLE-4,EXAMPLE part\n", encoding="utf-8")
        for name, added in (
            ("parts.csv", "1 added"),
            ("parts.tsv", "1 added"),
            ("parts.json", "1 added"),
            ("inventree.csv", "1 added"),
            ("parts.csv", "0 added"),
        ):
            r = self.run(self.hds, "import-parts", "--config", str(cfg), str(d / name))
            self.check(
                f"hds import-parts {name}",
                r.returncode == 0 and added in r.stdout,
                f"rc={r.returncode} out={r.stdout.strip()} err={r.stderr[-200:]}",
            )
        xlsx = d / "parts.xlsx"
        _write_xlsx(xlsx, [["Part ID", "Manufacturer"], ["EXAMPLE-5", "EXAMPLE maker"]])
        r = self.run(self.hds, "import-parts", "--config", str(cfg), str(xlsx))
        self.check(
            "hds import-parts parts.xlsx",
            r.returncode == 0 and "1 added" in r.stdout,
            f"rc={r.returncode} out={r.stdout.strip()} err={r.stderr[-200:]}",
        )
        stored = _json(cfg / "parts.json")
        text = json.dumps(stored)
        self.check(
            "parts.json holds the five parts",
            all(f"EXAMPLE-{i}" in text for i in range(1, 6)),
            text[:300],
        )
        self.check(
            "parts: an approval is copied only where a column states it",
            '"approved"' in text and text.count("approv") >= 1,
            text[:300],
        )
        (d / "noid.csv").write_text("Name\nEXAMPLE\n", encoding="utf-8")
        r = self.run(self.hds, "import-parts", "--config", str(cfg), str(d / "noid.csv"))
        self.check("hds import-parts without an ID column gives 1", r.returncode == 1)
        r = self.run(self.hds, "import-parts", "--config", str(d / "nope"), str(d / "parts.csv"))
        self.check("hds import-parts with a missing config folder gives 1", r.returncode == 1)

    def errors(self) -> None:
        d = self.work / "errors"
        d.mkdir(parents=True, exist_ok=True)
        missing = d / "missing.yml"
        for cmd in ("render", "drc", "plan", "export"):
            r = self.run(self.hds, cmd, str(missing))
            self.check(
                f"hds {cmd} of a missing file gives 1 with a message",
                r.returncode == 1 and r.stderr.strip() != "" and "Traceback" not in r.stderr,
                f"rc={r.returncode} err={r.stderr[-200:]}",
            )
        broken = d / "broken.yml"
        broken.write_text("connectors: [\n", encoding="utf-8")
        for args in (["render"], ["drc"], ["plan"], ["export"], ["wires", "--export", "w.tsv"]):
            r = self.run(self.hds, *args, str(broken), cwd=d)
            self.check(
                f"hds {args[0]} of a YAML syntax error gives 1 with a message, no traceback",
                r.returncode == 1 and "Traceback" not in r.stderr and r.stderr.strip() != "",
                f"rc={r.returncode} err={r.stderr[-200:]}",
            )
        sidecar = self.copy_bench("errors-meta")
        sidecar.with_name("bench.meta.yaml").write_text("connectors: [\n", encoding="utf-8")
        r = self.run(self.hds, "drc", str(sidecar))
        self.check(
            "hds drc with a YAML syntax error in the sidecar gives 1, no traceback",
            r.returncode == 1 and "Traceback" not in r.stderr,
            r.stderr[-200:],
        )
        wrong = d / "wrong.yml"
        wrong.write_text(
            "connectors:\n  J1: {pincount: 2}\nconnections:\n  - - J9: [1]\n"
            "    - W1: [1]\n    - J1: [1]\ncables:\n  W1: {wirecount: 1}\n",
            encoding="utf-8",
        )
        r = self.run(self.hds, "render", str(wrong), "-o", str(d / "o"))
        self.check(
            "hds render of a harness with an unknown connector gives 1, no traceback",
            r.returncode == 1 and "Traceback" not in r.stderr,
            r.stderr[-300:],
        )
        yml = self.copy_bench("errors2")
        r = self.run(self.hds, "render", str(yml), "--format", "pdfx")
        self.check("hds render with an unknown format gives 2", r.returncode == 2)
        r = self.run(self.hds, "drc", "--meta", str(d / "none.meta.yaml"), str(yml))
        self.check("hds drc --meta of a missing file gives 1", r.returncode == 1)
        r = self.run(self.hds, "drc", "--config", str(d / "none"), str(yml))
        self.check("hds drc --config of a missing folder gives 1", r.returncode == 1)
        r = self.run(self.hds, "gui", "a.yml", "b.yml")
        self.check("hds gui with two files gives 2", r.returncode == 2)

    def offline(self) -> None:
        if self.frozen:
            # the audit hook needs a Python that imports hds; the frozen program holds the same
            # packages, which the wheel check covers
            print("      (frozen program: the network audit runs in the wheel check)")
            return
        yml = self.copy_bench("offline")
        code = textwrap.dedent(f"""
            import sys
            # the events that tools/offline_audit.py blocks; socket.gethostname is not one: it
            # reads the local computer name (on Windows, platform.system() of the graphviz
            # package calls it), it sends nothing
            NET = {{
                "socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg",
                "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr",
                "socket.getnameinfo", "urllib.Request", "http.client.connect",
                "http.client.send", "ftplib.connect", "smtplib.connect", "webbrowser.open",
            }}
            def hook(event, args):
                if event in NET:
                    raise SystemExit("network use: " + event)
            sys.addaudithook(hook)
            from hds.cli import main
            rc = main(["export", {str(yml)!r}, "-o", {str(yml.parent / "out")!r}])
            sys.exit(rc)
        """)
        r = self.run(self.python, "-c", code)
        self.check(
            "hds export with a network audit hook: no network use",
            r.returncode == 0 and "network use" not in r.stdout + r.stderr,
            f"rc={r.returncode} err={r.stderr[-300:]}",
        )
        # The baseline: what the standard library loads itself (pathlib loads urllib.parse
        # before Python 3.12; platform.system(), which the graphviz package calls, loads socket
        # on Windows to read the computer name). hds and wireviz load no network module on top.
        code = (
            "import sys, pathlib, platform; platform.system(); base = set(sys.modules); "
            "import hds.cli, hds.drc, hds.ods, hds.adapter, hds.yaml_writer, "
            "hds.wires_io, wireviz.wireviz; bad = sorted(m for m in set(sys.modules) - base "
            "if m.split('.')[0] "
            "in ('socket', 'ssl', 'http', 'urllib', 'requests', 'webbrowser', 'asyncio')); "
            "print(bad); sys.exit(1 if bad else 0)"
        )
        r = self.run(self.python, "-c", code)
        self.check(
            "no network module is loaded by hds and wireviz",
            r.returncode == 0,
            r.stdout.strip() + r.stderr[-200:],
        )

    def gui(self) -> None:
        if self.frozen:
            self.gui_frozen()
            return
        r = self.run(self.python, "-c", "import PySide6, sys; print(PySide6.__version__)")
        if not self.check(
            "PySide6 is installed (the gui extra)", r.returncode == 0, r.stderr[-200:]
        ):
            return
        yml = self.copy_bench("gui")
        shot = self.work / "gui-bench.png"
        empty_shot = self.work / "gui-empty.png"
        r = self.run(
            self.python, "-c", GUI_SCRIPT, str(yml), str(shot), str(empty_shot), self.version
        )
        print(textwrap.indent(r.stdout.strip(), "      "))
        lines = [ln for ln in r.stdout.splitlines() if ln.startswith(("ok ", "bad "))]
        for ln in lines:
            ok, _, what = ln.partition(" ")
            self.check(f"gui: {what}", ok == "ok")
        self.check(
            "gui script ends without error",
            r.returncode == 0 and bool(lines),
            f"rc={r.returncode} err={r.stderr[-600:]}",
        )

    # ---- the frozen program -------------------------------------------------------------------
    def bare_env(self) -> dict[str, str]:
        """The environment of a computer without Python and Graphviz: PATH holds only the system
        folder (Windows) or nothing (Linux), and no Python variable is set."""
        env = {
            k: v
            for k, v in self.env.items()
            if not k.upper().startswith(("PYTHON", "GVBINDIR", "LD_LIBRARY_PATH", "QT_"))
        }
        env["PATH"] = (os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
                       if os.name == "nt" else "/nonexistent")  # fmt: skip
        env["PYTHONUTF8"] = "1"
        env["QT_QPA_PLATFORM"] = self.env.get("QT_QPA_PLATFORM", "offscreen")
        return env

    def self_contained(self) -> None:
        bare = self.bare_env()
        r = self.run(self.hds, "--version", env=bare)
        self.check(
            "frozen: --version with an empty PATH (no Python of the computer)",
            r.returncode == 0 and self.version in r.stdout,
            f"rc={r.returncode} out={r.stdout.strip()!r} err={r.stderr[-300:]}",
        )
        yml = self.copy_bench("bare")
        out = yml.parent / "out"
        r = self.run(self.hds, "export", str(yml), "-o", str(out), env=bare)
        stem = out / yml.stem
        self.check(
            "frozen: export with an empty PATH uses the bundled Graphviz (SVG and PNG)",
            r.returncode in (0, 1)
            and _svg_ok(Path(f"{stem}.svg"))
            and _png_ok(Path(f"{stem}.png"))
            and _ods_ok(Path(f"{stem}.ods")),
            f"rc={r.returncode} err={r.stderr[-400:]}",
        )
        r = self.run(self.wireviz, "--version", env=bare)
        self.check(
            "frozen: wireviz --version with an empty PATH",
            r.returncode == 0 and WIREVIZ_VERSION in r.stdout,
            f"rc={r.returncode} out={r.stdout.strip()!r} err={r.stderr[-300:]}",
        )

    def redirected_output(self) -> None:
        """A command whose output holds a character outside the ANSI code page (the `↔` of a link
        title) ends with exit 0 when its output goes to a pipe, as in a script, a CI job or with
        `> file`, and with no PYTHONUTF8 or PYTHONIOENCODING set (WALKWIN-01). A Windows console
        redirected to a pipe uses code page 1252; the frozen programs run in UTF-8 mode, so their
        output holds the `↔` itself."""
        project = self.work / "redirected"
        if project.exists():
            shutil.rmtree(project)
        shutil.copytree(ROOT / "src" / "hds" / "examples" / "project", project)
        env = self.bare_env() if self.frozen else dict(self.env)
        for key in [k for k in env if k.upper().startswith("PYTHON") and k != "PYTHONPATH"]:
            del env[key]
        ods = project / "IF-1-pins.ods"
        args = ["wires", "--project", str(project), "--link", "IF-1", "--export", str(ods)]
        r = self.run(self.hds, *args, env=env)
        self.check(
            "wires --link into a pipe without PYTHONUTF8 (a character outside code page 1252)",
            r.returncode == 0
            and _ods_ok(ods)
            and "IF-1 (" in r.stdout
            and (not self.frozen or "\u2194" in r.stdout),
            f"rc={r.returncode} out={r.stdout[-300:]!r} err={r.stderr[-300:]}",
        )

    def names_outside_code_page(self) -> None:
        """A harness whose file name has letters outside the ANSI code page of Windows
        (`W101 Č Ω.yml`) is drawn under its own name, and nothing else stays in the folder
        (PATHS-01). The frozen program on Windows also draws from a copy in a folder with such
        letters (PATHS-02: it starts its Graphviz by the short name of the folder)."""
        yml = self.copy_bench("Kabel Č Ω")
        named = yml.with_name("W101 Č Ω.yml")
        yml.rename(named)
        yml.with_name("bench.meta.yaml").rename(yml.with_name("W101 Č Ω.meta.yaml"))
        r = self.run(self.hds, "render", named.name, cwd=named.parent)
        names = sorted(p.name for p in named.parent.iterdir())
        want = sorted(f"W101 Č Ω{s}" for s in (*RENDER_SUFFIXES, ".yml", ".meta.yaml"))
        self.check(
            "render W101 Č Ω.yml: the drawing, BOM and HTML under its own name, nothing else",
            r.returncode == 0 and names == want and _svg_ok(named.with_suffix(".svg")),
            f"rc={r.returncode} files={names} err={r.stderr[-400:]}",
        )
        if not (self.frozen and os.name == "nt"):
            return
        program = next(
            (p for p in Path(self.hds[0]).resolve().parents if (p / "graphviz").is_dir()), None
        )
        if program is None:
            self.check("frozen: the program folder holds graphviz", False, self.hds[0])
            return
        # the temporary folder of the user: on the system disk, which keeps short (8.3) names
        # by default (the work folder of a CI runner is on a disk that keeps none)
        top = Path(tempfile.gettempdir()) / "Alati Č Ω"
        copy = top / program.name
        if top.exists():
            shutil.rmtree(top)
        shutil.copytree(program, copy)
        try:
            hds = [str(copy / Path(self.hds[0]).resolve().relative_to(program)), *self.hds[1:]]
            plain = self.copy_bench("program in Č")
            r = self.run(hds, "export", str(plain), "-o", str(plain.parent), env=self.bare_env())
            if _short_name(copy).isascii():
                self.check(
                    "frozen: the program in a folder with Č Ω draws (Graphviz by its short name)",
                    r.returncode in (0, 1)
                    and _svg_ok(plain.with_suffix(".svg"))
                    and _png_ok(plain.with_suffix(".png")),
                    f"rc={r.returncode} err={r.stderr[-400:]}",
                )
            else:  # a disk without short names: the export says why it cannot draw
                self.check(
                    "frozen: the program in a folder with Č Ω on a disk without short names "
                    "says that the folder name is the cause",
                    r.returncode != 0
                    and "Graphviz cannot read the name of its folder" in r.stdout + r.stderr,
                    f"rc={r.returncode} err={r.stderr[-400:]}",
                )
        finally:
            shutil.rmtree(top, ignore_errors=True)

    def gui_frozen(self) -> None:
        """The Workbench starts with the bench harness and keeps running for 15 s (it shows a
        window and waits); a missing Qt library or plug-in ends it at once."""
        yml = self.copy_bench("gui")
        cmd = [*self.hds, "gui", str(yml)]
        proc = subprocess.Popen(cmd, cwd=self.work, env=self.bare_env(), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, errors="replace")  # fmt: skip
        try:
            out, err = proc.communicate(timeout=15)
            self.check("frozen: the Workbench starts and keeps running", False,
                       f"ended with rc={proc.returncode}: {err[-600:]} {out[-200:]}")  # fmt: skip
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.communicate(timeout=60)
            self.check("frozen: the Workbench starts and keeps running", True)

    # ---- main ---------------------------------------------------------------------------------
    def all(self, gui: bool) -> int:
        self.work.mkdir(parents=True, exist_ok=True)
        steps: list[tuple[str, Callable[[], None]]] = [
            ("versions", self.versions),
            ("help", self.help_and_usage),
            ("examples", self.upstream_examples),
            ("export", self.export_bench),
            ("drc and plan", self.drc_and_plan),
            ("wires", self.wires_round_trip),
            ("redirected output", self.redirected_output),
            ("names outside the code page", self.names_outside_code_page),
            ("parts", self.parts),
            ("errors", self.errors),
            ("offline", self.offline),
        ]
        if gui:
            steps.append(("gui", self.gui))
        for name, fn in steps:
            print(f"---- {name}", flush=True)
            self.step(name, fn)
        failed = [r for r in self.results if not r[1]]
        print(f"\nrelease check: {len(self.results) - len(failed)} passed, {len(failed)} failed")
        for name, _, detail in failed:
            print(f"  FAIL {name}: {detail}")
        return 1 if failed else 0


GUI_SCRIPT = r"""
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from hds.gui import app as gui_app
from hds.gui.add_connector_dialog import AddConnectorDialog

yml, shot, empty_shot, version = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]


def say(ok, what):
    print(("ok " if ok else "bad ") + what, flush=True)


application = gui_app.application()
window = gui_app.create_window()
window.resize(1440, 900)
window.show()
QApplication.processEvents()
store = window.store
say(store.is_empty, "the window starts with an empty document")
say(window.start_card.isVisible(), "the empty start card shows")
window.grab().save(empty_shot)

# make a harness from the empty window
dialog = window.add_connector()
say(isinstance(dialog, AddConnectorDialog) and dialog.isVisible(), "Add connector opens a dialog")
dialog.pins.setText("1-3")
dialog.type.setText("EXAMPLE plug")
dialog.add_button.click()
dialog.pins.setText("1-3")
dialog.add_button.click()
dialog.close_button.click()
ids = sorted(c for c in store.doc.data.get("connectors", {}))
say(ids == ["J1", "J2"], f"two connectors added: {ids}")
sid = window.add_splice()
say(bool(sid), f"splice added: {sid}")
ok = window.wires.paste_text("From\tTo\tCable\tColour\nJ1:1\tJ2:1\tW1\tRD\nJ1:2\tJ2:2\tW1\tBK\n")
say(ok and len(store.doc.wires()) == 2, "a pasted wire list makes two wires")
n = len(store.doc.wires())
store.undo_stack.undo()
say(len(store.doc.wires()) == 0, "undo removes the pasted wires in one step")
store.undo_stack.redo()
say(len(store.doc.wires()) == n, "redo restores them")
made = yml.with_name("made.yml")
say(window.save_as(made) and made.is_file() and store.is_saved, "Save as writes the file")
import yaml
from wireviz import wireviz as wv
data = yaml.safe_load(made.read_text(encoding="utf-8"))
say(set(data) <= {"metadata", "options", "tweak", "connectors", "cables", "connections",
                  "additional_bom_items", "templates"}, "the saved file has only WireViz keys")
wv.parse(data, return_types="harness")
say(True, "WireViz parses the saved file")

# open the bench harness, check, export
say(window.open_file(yml), "Open the bench harness")
say(sorted(store.doc.data["connectors"]) == ["J1", "J2", "S1"], "bench connectors are J1, J2, S1")
window.select_all()
say(len(store.selection) >= 3, f"Select all selects {len(store.selection)} items")
check = window.show_check()
QApplication.processEvents()
say(check.isVisible() and check.tree.topLevelItemCount() > 0, "Check ECSS rules lists results")
say("not checked" in check.summary.text().lower(), "the check summary counts 'not checked'")
export = window.show_export()
out = yml.parent / "gui-export"
out.mkdir(exist_ok=True)
export.folder.edit.setText(str(out))
export.export_button.click()
getattr(export, "wait", lambda: None)()  # the export runs in a worker thread (AUD-27)
for _ in range(50):
    QApplication.processEvents()
names = sorted(p.name for p in out.iterdir())
say(any(n.endswith(".ods") for n in names) and any(n.endswith(".svg") for n in names),
    f"Export writes the outputs: {names}")
about = window.show_about()
say(version in about.text.text() and "GPL" in about.text.text(), "About shows the version and GPL")
for _ in range(20):
    QApplication.processEvents()
window.grab().save(shot)
say(Path(shot).stat().st_size > 10000, "screenshot of the window")
store.undo_stack.setClean()
for d in list(window.dialogs.values()):
    d.close()
window.close()
QApplication.processEvents()
"""


def _write_xlsx(path: Path, rows: list[list[str]]) -> None:
    """A minimal .xlsx with one sheet of text cells (standard library only)."""
    from xml.sax.saxutils import escape

    def col(i: int) -> str:
        return chr(ord("A") + i)

    cells = "".join(
        f'<row r="{r + 1}">'
        + "".join(
            f'<c r="{col(c)}{r + 1}" t="inlineStr"><is><t>{escape(v)}</t></is></c>'
            for c, v in enumerate(row)
        )
        + "</row>"
        for r, row in enumerate(rows)
    )
    ns = "http://schemas.openxmlformats.org"
    files = {
        "[Content_Types].xml": (
            f'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="{ns}/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
            'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/'
            'sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.worksheet+xml"/></Types>'
        ),
        "_rels/.rels": (
            f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{ns}/package/2006/'
            f'relationships"><Relationship Id="rId1" Type="{ns}/officeDocument/2006/'
            'relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'
        ),
        "xl/workbook.xml": (
            f'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="{ns}/spreadsheetml/2006/main"'
            f' xmlns:r="{ns}/officeDocument/2006/relationships"><sheets><sheet name="Parts" '
            'sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{ns}/package/2006/'
            f'relationships"><Relationship Id="rId1" Type="{ns}/officeDocument/2006/'
            'relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>'
        ),
        "xl/worksheets/sheet1.xml": (
            f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="{ns}/spreadsheetml/2006/'
            f'main"><sheetData>{cells}</sheetData></worksheet>'
        ),
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, text in files.items():
            zf.writestr(name, text)


def _kill_tree(proc: subprocess.Popen[str]) -> None:
    """Stop the process and its children. On Windows the command is a .cmd file: a kill stops
    cmd.exe only, and the program it started keeps the pipes open."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, check=False)  # fmt: skip
    proc.kill()


def _split(cmd: str) -> list[str]:
    """The command as a list, its program as a full path (the checks with an empty PATH must
    still find it)."""
    if os.name == "nt":
        parts = [cmd] if Path(cmd).exists() else cmd.split()
    else:
        parts = shlex.split(cmd)
    found = shutil.which(parts[0]) if parts else None
    return [found, *parts[1:]] if found else parts


def _short_name(path: Path) -> str:
    """The short (8.3) name that Windows keeps for `path`, or the path itself when it keeps
    none (a disk with short names switched off)."""
    import ctypes

    buf = ctypes.create_unicode_buffer(32768)
    got = ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, 32768)  # type: ignore[attr-defined,unused-ignore]
    return buf.value if 0 < got < 32768 else str(path)


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _svg_ok(p: Path) -> bool:
    try:
        return p.is_file() and ElementTree.parse(p).getroot().tag.endswith("svg")
    except ElementTree.ParseError:
        return False


def _png_ok(p: Path) -> bool:
    return p.is_file() and p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def _ods_ok(p: Path) -> bool:
    try:
        with zipfile.ZipFile(p) as zf:
            first = zf.infolist()[0]
            return (
                first.filename == "mimetype"
                and zf.read("mimetype") == b"application/vnd.oasis.opendocument.spreadsheet"
                and "content.xml" in zf.namelist()
            )
    except (OSError, zipfile.BadZipFile, IndexError):
        return False


def _ods_text(p: Path) -> str:
    try:
        with zipfile.ZipFile(p) as zf:
            return zf.read("content.xml").decode("utf-8")
    except (OSError, zipfile.BadZipFile, KeyError):
        return ""


def _json(p: Path) -> object:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _loads(text: str) -> object:
    try:
        return json.loads(text)
    except ValueError:
        return None


def _top_keys(c: Checker, yml: Path) -> set[str]:
    """The top-level keys of a block-style YAML file (standard library only: the keys at the
    start of a line; comments, list items and indented lines are not keys)."""
    del c
    try:
        text = yml.read_text(encoding="utf-8")
    except OSError:
        return {"<unreadable>"}
    return {m.group(1) for m in re.finditer(r"^([A-Za-z_][\w-]*):", text, re.M)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", required=True, help="the expected hds version, e.g. 6.0.0")
    ap.add_argument("--work", required=True, help="an empty work folder")
    ap.add_argument(
        "--hds", default="harness-design-studio", help="the command line program to start"
    )
    ap.add_argument("--wireviz", default="wireviz", help="the command that starts wireviz")
    ap.add_argument("--python", default=sys.executable, help="a Python that imports hds")
    ap.add_argument("--pythonpath", help="lib/ folder of a portable install, for --python")
    ap.add_argument("--no-gui", action="store_true", help="skip the Workbench checks")
    ap.add_argument(
        "--frozen",
        action="store_true",
        help="the frozen program of a release package (own Python, Qt, Graphviz)",
    )
    args = ap.parse_args(argv)
    return Checker(args).all(gui=not args.no_gui)


if __name__ == "__main__":
    sys.exit(main())
