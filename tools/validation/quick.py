# SPDX-FileCopyrightText: 2027 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Quick validation checks: Harness Design Studio against established tools and standards.

Each check gives HDS and an independent reference the same inputs and compares the answers case
by case (docs/VALIDATION.md). HDS is run through its command line only; the reference is never
HDS's own code, tests or stored results.

    python tools/validation/quick.py voltage-drop OUT [--cases N]
    python tools/validation/quick.py pigtail OUT
    python tools/validation/quick.py upstream-bom OUT --wireviz EXE
    python tools/validation/quick.py all OUT --wireviz EXE

References: ngspice on the PATH (voltage-drop), the tables of tools/validation/reference/
(pigtail) and upstream WireViz 0.4.1 (upstream-bom).

`--wireviz` is the `wireviz` command of a separate virtual environment with the PyPI WireViz
0.4.1 (never install it into the HDS environment: it replaces src/wireviz). Each check writes
OUT/<check>/results.csv. Exit code: 0 all agree, 1 a case disagrees, 2 a reference is missing.

This is a developer tool of the repository, not part of the program. It runs the local `ngspice`
and `wireviz` commands and opens no network connection."""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from fractions import Fraction
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = Path(__file__).resolve().parent / "reference"
EXAMPLES = ROOT / "src" / "hds" / "examples"

#: NIST SP 811 (2008) appendix B: the exact factors of the length units to metres.
UNIT_M = {
    "m": Fraction(1),
    "cm": Fraction(1, 100),
    "mm": Fraction(1, 1000),
    "km": Fraction(1000),
    "in": Fraction(254, 10000),
    "ft": Fraction(3048, 10000),
}
#: MIL-STD-681 system I: the digit of each colour, as WireViz colour codes.
DIGITS = ("BK", "BN", "RD", "OG", "YE", "GN", "BU", "VT", "GY", "WH")
WORDS = ("Black", "Brown", "Red", "Orange", "Yellow", "Green", "Blue", "Violet", "Gray", "White")
#: The voltage-drop rule has one standing note on every run (the return wire is judged apart);
#: it is not a missing value.
STANDING_NOTE = re.compile(r"^Each wire is judged alone")


class MissingReference(Exception):
    """A reference tool is not installed."""


def hds_command() -> list[str]:
    """The HDS command line: $HDS, or harness-design-studio beside this Python."""
    if os.environ.get("HDS"):
        return [os.environ["HDS"]]
    here = Path(sys.executable).parent / "harness-design-studio"
    for exe in (here, here.with_suffix(".exe")):
        if exe.is_file():
            return [str(exe)]
    found = shutil.which("harness-design-studio")
    if found:
        return [found]
    return [sys.executable, "-c", "import sys; from hds.cli import main; sys.exit(main())"]


def _run(cmd: Sequence[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(cmd), capture_output=True, text=True, encoding="utf-8", cwd=cwd, timeout=600
    )


def drc(yml: Path) -> dict[str, object]:
    """The JSON report of `drc` for a harness with its config folder beside it."""
    cmd = [*hds_command(), "drc", str(yml), "--config", str(yml.parent / "config"), "--json"]
    proc = _run(cmd)
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"drc exit {proc.returncode}: {proc.stderr[-1500:]}") from exc
    assert isinstance(report, dict)
    return report


def rule_status(report: dict[str, object], rule: str) -> str:
    """fail, not_checked or pass of one rule in a drc report (standing notes aside)."""
    found = report.get("findings", [])
    assert isinstance(found, list)
    if any(f.get("rule_id") == rule for f in found):
        return "fail"
    notes = report.get("not_checked", [])
    assert isinstance(notes, list)
    reasons = [n.get("reason", "") for n in notes if n.get("rule_id") == rule]
    if any(not STANDING_NOTE.match(r) for r in reasons):
        return "not_checked"
    return "pass"


def write_case(
    folder: Path,
    yml: dict[str, object],
    meta: dict[str, object] | None,
    config: dict[str, dict[str, object]],
) -> Path:
    """A harness `h.yml`, its sidecar and its config folder in `folder`."""
    (folder / "config").mkdir(parents=True, exist_ok=True)
    for name, data in config.items():
        (folder / "config" / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    path = folder / "h.yml"
    path.write_text(yaml.safe_dump(yml, sort_keys=False), encoding="utf-8")
    if meta is not None:
        text = yaml.safe_dump(meta, sort_keys=False)
        (folder / "h.meta.yaml").write_text(text, encoding="utf-8")
    return path


def _write_rows(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


# ---- voltage drop against ngspice --------------------------------------------------------------


def ngspice_drops(currents: list[float], ohms: list[float]) -> list[float]:
    """The voltage over each resistor fed by its current source, from an ngspice operating point."""
    exe = shutil.which(os.environ.get("NGSPICE", "ngspice"))
    if exe is None:
        raise MissingReference("ngspice is not on the PATH (Ubuntu: apt-get install ngspice)")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "out.txt"
        lines = ["* validation", ".options reltol=1e-12 abstol=1e-18 vntol=1e-15"]
        for i, (amps, ohm) in enumerate(zip(currents, ohms, strict=True)):
            lines += [f"I{i} 0 n{i} DC {amps!r}", f"R{i} n{i} 0 {ohm!r}"]
        lines += [".control", "op", "set numdgt=15"]
        lines += [f"print v(n{i}) >> {out}" for i in range(len(currents))]
        lines += [".endc", ".end"]
        cir = Path(tmp) / "c.cir"
        cir.write_text("\n".join(lines) + "\n", encoding="utf-8")
        proc = _run([exe, "-b", str(cir)])
        text = out.read_text(encoding="utf-8") if out.is_file() else ""
    values = {int(m[1]): float(m[2]) for m in re.finditer(r"^v\(n(\d+)\)\s*=\s*(\S+)", text, re.M)}
    if len(values) != len(currents):
        raise RuntimeError(f"ngspice gave {len(values)} of {len(currents)} values: {proc.stderr}")
    return [values[i] for i in range(len(currents))]


def check_voltage_drop(out: Path, cases: int = 24, seed: int = 20270101) -> tuple[int, int]:
    """`voltage-drop` of one wire: the decision of HDS against the drop that ngspice computes, in
    every length unit, with limits just below, at and above the drop."""
    rnd = random.Random(seed)
    specs = []
    units = list(UNIT_M)
    factors = (Fraction(99, 100), Fraction(1), Fraction(101, 100), Fraction(1, 2), Fraction(2))
    for i in range(cases):
        unit = units[i % len(units)]
        amps_fr = Fraction(rnd.randint(1, 2000), 100)
        ohm_fr = Fraction(rnd.randint(50, 200000), 1000)
        length_fr = Fraction(rnd.randint(1, 5000), 100)
        drop_fr = amps_fr * ohm_fr / 1000 * length_fr * UNIT_M[unit]
        limit_fr = drop_fr * factors[i % len(factors)]
        specs.append((unit, float(amps_fr), float(ohm_fr), float(length_fr), float(limit_fr)))
    ohms = [float(Fraction(r) / 1000 * Fraction(ln) * UNIT_M[u]) for u, _, r, ln, _ in specs]
    spice = ngspice_drops([s[1] for s in specs], ohms)
    rows: list[dict[str, object]] = []
    for i, ((unit, amps, ohm_km, length, limit), v_spice) in enumerate(
        zip(specs, spice, strict=True)
    ):
        yml = {
            "connectors": {
                "J1": {"type": "D-sub", "subtype": "female", "pins": [1, 2]},
                "J2": {"type": "D-sub", "subtype": "male", "pins": [1, 2]},
            },
            "cables": {
                "W1": {
                    "wirecount": 1,
                    "colors": ["RD"],
                    "gauge": "20 AWG",
                    "length": length,
                    "length_unit": unit,
                }
            },
            "connections": [[{"J1": [1]}, {"W1": [1]}, {"J2": [1]}]],
        }
        meta = {
            "pins": {"J1": {"1": {"current_a": amps}}, "J2": {"1": {"current_a": amps}}},
            "wires": {"W1": {"1": {"part_id": "WX"}}},
        }
        config: dict[str, dict[str, object]] = {
            "derating": {"placeholder": False, "max_voltage_drop_v": limit},
            "parts": {
                "placeholder": False,
                "parts": {"WX": {"category": "wire", "ratings": {"resistance_ohm_per_km": ohm_km}}},
            },
        }
        status = rule_status(
            drc(write_case(out / "cases" / f"c{i:03d}", yml, meta, config)), "voltage-drop"
        )
        # the reference decision: the drop over the limit as written into the file fails; a drop
        # at the limit passes (documented), and "at" allows the last bit of a binary number
        exact = Fraction(amps) * Fraction(ohm_km) / 1000 * Fraction(length) * UNIT_M[unit]
        expected = "fail" if exact > Fraction(limit) * (1 + Fraction(1, 10**12)) else "pass"
        spice_ok = abs(v_spice - float(exact)) <= 1e-9 * max(float(exact), 1e-12)
        rows.append(
            {
                "case": f"c{i:03d}",
                "unit": unit,
                "current_a": amps,
                "ohm_per_km": ohm_km,
                "length": length,
                "limit_v": repr(limit),
                "drop_ngspice_v": repr(v_spice),
                "ngspice_equals_exact": spice_ok,
                "expected": expected,
                "hds": status,
                "agrees": spice_ok and status == expected,
            }
        )
    _write_rows(out / "results.csv", rows)
    return len(rows), sum(1 for r in rows if not r["agrees"])


# ---- pigtail colour codes against MIL-STD-681F and MIL-DTL-83513/3K ----------------------------


def _reference_table_1() -> list[str]:
    """Table I of MIL-STD-681F in its order, as WireViz colour codes (each row checked)."""
    codes = []
    with (REFERENCE / "mil-std-681f-table-1.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            words = row["colours"].split()
            digits = "".join(str(WORDS.index(w)) for w in words)
            if digits != row["identification_number"]:
                raise RuntimeError(f"table I row {row['position']} is not self-consistent")
            codes.append("".join(DIGITS[WORDS.index(w)] for w in words))
    return codes


def _reference_note_5() -> list[str]:
    with (REFERENCE / "mil-dtl-83513-3k-note-5.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    colours = [DIGITS[WORDS.index(r["colour"])] for r in rows]
    # the examples that note 5 gives: pin 21 = 0, pin 77 = 6, pin 100 = 9
    for pin, digit in ((21, 0), (77, 6), (100, 9)):
        if colours[pin - 1] != DIGITS[digit]:
            raise RuntimeError(f"note 5 table: pin {pin} is not digit {digit}")
    return colours


def check_pigtail(out: Path) -> tuple[int, int]:
    """The shipped pigtail codes `MIL-STD-681` and `MIL-DTL-83513/3` pin by pin against the
    reference tables, and the rule `pigtail-colour` with the second one through `drc`."""
    from hds.vocabulary.base import SHIPPED_COLOUR_CODES  # the shipped values, read only

    shipped = {c.key: c.colours for c in SHIPPED_COLOUR_CODES}
    references = {"MIL-STD-681": _reference_table_1(), "MIL-DTL-83513/3": _reference_note_5()}
    rows: list[dict[str, object]] = []
    for key, ref in references.items():
        colours = shipped.get(key, ())
        for pin in range(1, max(len(colours), 1) + 1):
            hds = colours[pin - 1] if pin <= len(colours) else "(missing)"
            expect = ref[pin - 1] if pin <= len(ref) else "(beyond the table)"
            rows.append(
                {
                    "check": f"code {key}",
                    "pin": pin,
                    "colour": hds,
                    "expected": expect,
                    "hds": hds,
                    "agrees": hds == expect,
                }
            )
    note5 = references["MIL-DTL-83513/3"]
    wrong = {pin: DIGITS[(DIGITS.index(note5[pin - 1]) + 1) % 10] for pin in (4, 11, 100)}
    cases = [(p, note5[p - 1], "pass") for p in (4, 11, 21, 77, 100)]
    cases += [(p, c, "fail") for p, c in wrong.items()]
    for pin, colour, expected in cases:
        yml = {
            "connectors": {
                "J1": {"type": "Micro-D", "subtype": "EXAMPLE", "pins": [pin]},
                "J2": {"type": "Micro-D", "subtype": "EXAMPLE", "pins": [pin]},
            },
            "cables": {
                "W1": {
                    "wirecount": 1,
                    "colors": [colour],
                    "gauge": "0.25 mm2",
                    "length": 1,
                    "length_unit": "m",
                }
            },
            "connections": [[{"J1": [pin]}, {"W1": [1]}, {"J2": [pin]}]],
        }
        meta: dict[str, object] = {"connectors": {"J1": {"pigtail": "MIL-DTL-83513/3"}}}
        path = write_case(out / "cases" / f"pin{pin}-{colour}", yml, meta, {})
        status = rule_status(drc(path), "pigtail-colour")
        rows.append(
            {
                "check": "rule pigtail-colour",
                "pin": pin,
                "colour": colour,
                "expected": expected,
                "hds": status,
                "agrees": status == expected,
            }
        )
    _write_rows(out / "results.csv", rows)
    return len(rows), sum(1 for r in rows if not r["agrees"])


# ---- bill of materials against upstream WireViz ------------------------------------------------


def shipped_harnesses() -> list[Path]:
    """The harness files that HDS ships as examples."""
    return sorted(p for p in EXAMPLES.rglob("*.yml") if not p.name.endswith(".meta.yml"))


def check_upstream_bom(out: Path, wireviz: str | None) -> tuple[int, int]:
    """The BOM (.tsv) of `render` byte for byte against upstream `wireviz -f t` on the same file."""
    if not wireviz or shutil.which(wireviz) is None:
        raise MissingReference(
            "give --wireviz: the wireviz command of a separate venv with the PyPI WireViz 0.4.1"
        )
    out = out.resolve()
    version = _run([wireviz, "--version"]).stdout.strip()
    rows: list[dict[str, object]] = []
    for src in shipped_harnesses():
        name = src.relative_to(EXAMPLES).with_suffix("").as_posix().replace("/", "-")
        work = out / name
        shutil.rmtree(work, ignore_errors=True)
        (work / "hds").mkdir(parents=True)
        (work / "upstream").mkdir()
        h = _run([*hds_command(), "render", str(src), "-o", str(work / "hds"), "--format", "tsv"])
        u = _run([wireviz, "-f", "t", "-o", str(work / "upstream"), str(src)], cwd=src.parent)
        a, b = work / "hds" / f"{src.stem}.bom.tsv", work / "upstream" / f"{src.stem}.bom.tsv"
        same = a.is_file() and b.is_file() and a.read_bytes() == b.read_bytes()
        rows.append(
            {
                "harness": src.relative_to(ROOT).as_posix(),
                "hds_exit": h.returncode,
                "upstream_exit": u.returncode,
                "upstream": version,
                "bom_byte_equal": same,
                "agrees": same,
            }
        )
    _write_rows(out / "results.csv", rows)
    return len(rows), sum(1 for r in rows if not r["agrees"])


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("check", choices=("voltage-drop", "pigtail", "upstream-bom", "all"))
    ap.add_argument("out", type=Path, help="folder for the cases and results.csv")
    ap.add_argument("--cases", type=int, default=24, help="voltage-drop cases (default 24)")
    ap.add_argument("--wireviz", help="the wireviz command of upstream WireViz 0.4.1")
    args = ap.parse_args(argv)
    checks: dict[str, Callable[[Path], tuple[int, int]]] = {
        "voltage-drop": lambda o: check_voltage_drop(o, args.cases),
        "pigtail": check_pigtail,
        "upstream-bom": lambda o: check_upstream_bom(o, args.wireviz),
    }
    # absolute: upstream WireViz runs in the folder of each harness, where a relative OUT
    # would point somewhere else
    args.out = args.out.resolve()
    names = list(checks) if args.check == "all" else [args.check]
    code = 0
    for name in names:
        try:
            total, bad = checks[name](args.out / name)
        except MissingReference as exc:
            print(f"{name}: reference missing: {exc}")
            code = max(code, 2)
            continue
        print(f"{name}: {total - bad} of {total} cases agree ({args.out / name / 'results.csv'})")
        if bad:
            code = max(code, 1)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
