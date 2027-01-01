#!/usr/bin/env python3
"""Command-line repros of the E2E findings of HDS 6.43.1 (audit verify-6.45, area E2E).

Usage:
    python cli_repros.py HDS_EXE WORK_DIR [--examples DIR] [--keep]

HDS_EXE   the installed command line program (harness-design-studio, hds, or
          harness-design-studio.exe of the Windows setup).
WORK_DIR  an empty or new folder; every case works on its own copy below it.
--examples the folder of the shipped examples (holds flatsat/ and power_lead.yml). Default:
          found next to the program (`_internal/hds/examples` of a frozen install, or the `hds`
          package of the Python environment of a wheel install).

Prints one line per finding: `PASS <id> <what>` when 6.45.0 behaves as fixed, `FAIL <id> ...`
with the evidence otherwise, `SKIP <id> ...` when the case cannot run here. Exit code: the count
of FAIL lines (0 = all fixed). Standard library only; runs unchanged on Ubuntu and Windows.
Audit tool, not product code.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

RESULTS: list[tuple[str, str, str]] = []
HDS: list[str] = []
WORK = Path()
EX = Path()
TIMEOUT = 900


# ---- helpers ------------------------------------------------------------------------------------
def run(*args: str | Path, cwd: Path | None = None) -> tuple[int, str]:
    """Run the program with `args`; (exit code, stdout + stderr)."""
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    p = subprocess.run(
        [*HDS, *(str(a) for a in args)],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=TIMEOUT,
    )
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def report(fid: str, ok: bool | None, what: str, evidence: str = "") -> None:
    verdict = "SKIP" if ok is None else "PASS" if ok else "FAIL"
    line = f"{verdict} {fid} {what}"
    if evidence and verdict != "PASS":
        line += " | " + " ".join(evidence.split())[:400]
    RESULTS.append((verdict, fid, line))
    print(line, flush=True)


def fresh(name: str, src: Path | None = None) -> Path:
    dst = WORK / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src or EX / "flatsat", dst)
    return dst


def folder(name: str) -> Path:
    dst = WORK / name
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    return dst


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def find_examples(exe: Path) -> Path | None:
    exe = exe.resolve()
    for base in (exe.parent, exe.parent.parent, exe.parent.parent.parent):
        cand = base / "_internal" / "hds" / "examples"
        if (cand / "flatsat").is_dir():
            return cand
    # a wheel install: ask the Python next to the script (bin/python or Scripts/python.exe)
    for py in (exe.parent / "python", exe.parent / "python.exe", exe.parent / "python3"):
        if py.exists():
            r = subprocess.run(
                [str(py), "-c", "import hds, pathlib; print(pathlib.Path(hds.__file__).parent)"],
                capture_output=True,
                text=True,
            )
            if r.returncode == 0:
                cand = Path(r.stdout.strip()) / "examples"
                if (cand / "flatsat").is_dir():
                    return cand
    return None


def case(fid: str):
    """Run a case; an unexpected exception is a FAIL with its text, not a crash of the script."""

    def wrap(fn):
        def inner() -> None:
            try:
                fn()
            except subprocess.TimeoutExpired as exc:
                report(fid, False, "timed out", str(exc))
            except Exception as exc:  # noqa: BLE001 - an audit script reports everything
                report(fid, False, f"the repro itself failed: {type(exc).__name__}", str(exc))

        inner.fid = fid  # type: ignore[attr-defined]
        return inner

    return wrap


SMALL = """connectors:
  X1:
    type: D-sub
    pincount: 2{x1}
  X2:
    type: D-sub
    pincount: 2
cables:
  W1:
    wirecount: 2{w1}
connections:
  - - X1: [1, 2]
    - W1: [1, 2]
    - X2: [1, 2]
"""


# ---- the cases ----------------------------------------------------------------------------------
@case("E2E-S-02")
def s02() -> None:
    d = fresh("s02")
    run("blocks", "rename", "CAMERA", "CAM-1", d)
    (d / "W103.yml").unlink()
    (d / "W103.meta.yaml").unlink()
    before = {p.name for p in d.glob("*.yml")}
    rc, out = run("blocks", "new-harness", "IF-5", d)
    new = sorted({p.name for p in d.glob("*.yml")} - before)
    if rc != 0 or not new:
        report("E2E-S-02", False, "blocks new-harness IF-5 wrote no harness", f"rc={rc} {out}")
        return
    meta = d / (Path(new[0]).stem + ".meta.yaml")
    text = meta.read_text(encoding="utf-8")
    rc2, ver = run("blocks", "verify", d)
    bad = [line for line in ver.splitlines() if "ERROR" in line and "IF-5" in line]
    ok = "mates_device: CAM-1" in text and not bad
    report(
        "E2E-S-02",
        ok,
        "a harness made from a link of a renamed block mates the block (CAM-1), verify clean",
        f"{new[0]}: {[ln.strip() for ln in text.splitlines() if 'mates_device' in ln]} {bad}",
    )


@case("E2E-S-02b")
def s02b() -> None:
    d = fresh("s02b")
    for p in d.glob("W10*"):
        p.unlink()
    run("blocks", "rename", "CAMERA", "CAM-1", d)
    rc, out = run(
        "blocks", "propose", d, "--port", "IF-6:PCDU=J5", "--port", "IF-7:PCDU=J6", "--create"
    )
    _, ver = run("blocks", "verify", d)
    bad = [line for line in ver.splitlines() if line.startswith("ERROR")]
    report(
        "E2E-S-02b",
        rc == 0 and not bad,
        "blocks propose --create after a block rename: verify has no error",
        f"rc={rc} {bad[:3]} {out[-300:]}",
    )


@case("E2E-S-05")
def s05() -> None:
    d = fresh("s05")
    rc, out = run("blocks", "rename", "OBC", "OBC-A", d)
    ok = rc == 0 and "connector-check-stale" in out and "checked_by" in out
    report(
        "E2E-S-05",
        ok,
        "blocks rename names the ICD check records that go stale (warning only, as decided)",
        out[-400:],
    )


@case("E2E-S-06")
def s06() -> None:
    d = folder("s06")
    write(
        d / "system.blocks.yaml",
        "format: 1\nblocks:\n  Bordrechner \u00c4: {type: flight, models: [FM]}\n"
        '  "PCDU #2": {type: flight, models: [FM]}\n  OBC: {type: flight, models: [FM]}\n'
        "  \u65e5\u672c\u8a9e\u30d6\u30ed\u30c3\u30af: {type: flight, models: [FM]}\n"
        'interfaces:\n- {id: IF-1, from: "PCDU #2", to: OBC, name: power, type: power}\n'
        "- {id: IF-2, from: Bordrechner \u00c4, to: OBC, name: data, type: data}\n"
        "- {id: IF-3, from: \u65e5\u672c\u8a9e\u30d6\u30ed\u30c3\u30af, to: OBC, name: d2, "
        "type: data}\n",
    )
    rcs, texts = [], []
    for iid in ("IF-1", "IF-2", "IF-3"):
        rc, out = run("blocks", "new-harness", iid, d)
        rcs.append(rc)
        texts.append(out)
    metas = " ".join(p.read_text(encoding="utf-8") for p in d.glob("*.meta.yaml"))
    ok = rcs == [0, 0, 0] and "PCDU #2" in metas and "Bordrechner \u00c4" in metas
    report(
        "E2E-S-06",
        ok,
        "New harness of blocks named 'PCDU #2', 'Bordrechner \u00c4' and CJK works",
        f"rcs={rcs} {' / '.join(t.strip()[-160:] for t in texts)}",
    )


@case("E2E-S-07")
def s07() -> None:
    d = fresh("s07")
    rc, out = run("rename-signal", "--project", d, "--dry-run", "CAN_H", "CANH_X")
    ok = rc == 0 and re.search(r"types\.json interface type can lines name CAN_H", out) is not None
    report("E2E-S-07", ok, "rename-signal lists the interface type lines of types.json", out[-400:])


@case("E2E-S-11")
def s11() -> None:
    d = folder("s11")
    write(
        d / "system.blocks.yaml",
        "format: 1\nblocks:\n  A: {type: flight, models: [FM]}\n  B: {type: flight, models: [FM]}\n"
        "  C: {type: flight, models: [FM]}\ninterfaces:\n"
        "- {id: IF-1, from: A, to: B, name: p, type: power}\n"
        "- {id: IF-2, from: B, to: C, name: d, type: data}\n",
    )
    rc, out = run("blocks", "verify", d)
    ok = rc == 0 and "0 harnesses" in out
    report("E2E-S-11", ok, "blocks verify of a diagram without harnesses exits 0", f"rc={rc} {out}")


@case("E2E-S-12")
def s12() -> None:
    d = folder("s12")
    for name in ("config", "library"):
        shutil.copytree(EX / "flatsat" / name, d / name)
    for name in ("W101.yml", "W101.meta.yaml"):
        shutil.copy2(EX / "flatsat" / name, d / name)
    yml = d / "W101.yml"
    text = yml.read_text(encoding="utf-8")
    if "- TRX_J1: [1, 3]" not in text:
        report("E2E-S-12", None, "the example W101 is not the one of the audit (no TRX_J1 [1, 3])")
        return
    write(yml, text.replace("- TRX_J1: [1, 3]", "- TRX_J1: [1, 4]"))
    rc, out = run("export", "W101.yml", cwd=d)
    ok = rc == 0 and "plan check" not in out
    report(
        "E2E-S-12",
        ok,
        "export after a wire moved off a crimped pin: exit 0, no plan check failure",
        f"rc={rc} {[ln for ln in out.splitlines() if 'plan check' in ln][:2]}",
    )


@case("E2E-S-12p")
def s12p() -> None:
    d = fresh("s12p")
    yml = d / "W101.yml"
    write(yml, yml.read_text(encoding="utf-8").replace("- TRX_J1: [1, 3]", "- TRX_J1: [1, 4]"))
    rc, out = run("export", "--project", d)
    _, status = run("drc", "--project", d)
    w101 = [ln for ln in status.splitlines() if ln.startswith("W101")]
    ok = rc == 0 and "failed" not in out.splitlines()[-1] and not any("check failed" in ln for ln in w101)
    report(
        "E2E-S-12p",
        ok,
        "export --project with the reworked W101: no failed harness, status not 'check failed'",
        f"rc={rc} {out.splitlines()[-1] if out else ''} {w101}",
    )


@case("E2E-H-04")
def h04() -> None:
    d = folder("h04")
    write(d / "amp.yml", SMALL.format(x1="\n    supplier: Smith & Sons", w1="\n    notes: keep > 5 mm"))
    rc, out = run("drc", "amp.yml", cwd=d)
    found = [ln.strip() for ln in out.splitlines() if "text-not-drawable" in ln and "ERROR" in ln]
    ok = rc != 0 and len(found) >= 2
    report("E2E-H-04", ok, "Check names undrawable texts (rule text-not-drawable, error)", f"rc={rc} {found}")


@case("E2E-H-04r")
def h04r() -> None:
    d = folder("h04r")
    write(d / "amp.yml", SMALL.format(x1="\n    supplier: Smith & Sons", w1=""))
    rc, out = run("render", "amp.yml", "-o", d / "out", cwd=d)
    ok = "Smith & Sons" in out and "\u201c&\u201d" in out and "returned non-zero exit status" not in out
    report("E2E-H-04r", ok, "render names the text that Graphviz cannot draw, not the raw dot error", out[-400:])


@case("E2E-H-04ok")
def h04ok() -> None:
    d = folder("h04ok")
    write(
        d / "ok.yml",
        SMALL.format(
            x1="\n    manufacturer: Smith &amp; Sons\n    notes: <b>bold</b><br/>line",
            w1='\n    manufacturer: <a href="x">Molex</a>',
        ),
    )
    rc, out = run("drc", "ok.yml", cwd=d)
    rc2, out2 = run("render", "ok.yml", "-o", d / "out", cwd=d)
    ok = "text-not-drawable" not in out.split("How to fix")[0] and rc2 == 0
    report("E2E-H-04ok", ok, "texts that do draw (&amp;, <b>, <br/>, links) give no finding", f"{out[:300]} {out2[-200:]}")


@case("E2E-H-15")
def h15() -> None:
    d = folder("h15")
    cases = {
        "null.yml": ("connectors:\n  J1:\n  J2:\n    pincount: 1\n", "nothing under its name"),
        "pins.yml": (SMALL.format(x1="", w1="").replace("pincount: 2", "pins: 3", 1), "pincount"),
        "key.yml": (SMALL.format(x1="\n    colour_bogus: 7", w1=""), "does not know"),
        "wires.yml": (SMALL.format(x1="", w1="").replace("wirecount: 2", "wirecount: 1"), "wire 2"),
    }
    bad = []
    for name, (text, want) in cases.items():
        write(d / name, text)
        rc, out = run("drc", name, cwd=d)
        raw = re.search(r"NoneType|has no len\(\)|unexpected keyword|list index|IndexError", out)
        if raw or want not in out or rc == 0:
            bad.append(f"{name}: rc={rc} {out.strip()[-200:]}")
    report("E2E-H-15", not bad, "hand-edit errors of a .yml get plain messages (and wire > wirecount is refused)", " / ".join(bad))


@case("E2E-H-16")
def h16() -> None:
    d = folder("h16")
    write(
        d / "k.yml",
        'connectors:\n  K1:\n    pins: ["NC", "NO", "C"]\n  X2:\n    pincount: 3\ncables:\n'
        '  W1:\n    wirecount: 3\nconnections:\n  - - K1: ["NC", "NO", "C"]\n    - W1: [1, 2, 3]\n'
        "    - X2: [1, 2, 3]\n",
    )
    write(d / "k.meta.yaml", "pins:\n  K1:\n    NO: {role: signal}\n")
    rc, out = run("drc", "k.yml", cwd=d)
    ok = "in quotes" in out and "Remove the key" not in out
    report("E2E-H-16", ok, "a sidecar key NO read as false: keep it and quote it, not 'remove the key'", out[-300:])


@case("E2E-H-08")
def h08() -> None:
    d = fresh("h08")
    wm = d / "config" / "workmanship.json"
    if '"crimp"' not in wm.read_text(encoding="utf-8"):
        report("E2E-H-08", None, "the example has no workmanship reference of crimp")
        return
    rc, out = run("types", "rename", "terminations", "crimp", "crimp_tool", d)
    text = wm.read_text(encoding="utf-8")
    ok = rc == 0 and '"crimp_tool"' in text and "workmanship.json" in out
    report("E2E-H-08", ok, "a termination rename carries config/workmanship.json", f"rc={rc} {out[-300:]}")


@case("E2E-H-09")
def h09() -> None:
    a = fresh("h09/A")
    b = fresh("h09/B")
    std = WORK / "h09" / "standards"
    rc, out = run("standard", "save", "TEAM", "--config", a / "config", "--standards", std)
    if rc != 0:
        report("E2E-H-09", False, "standard save failed", out)
        return
    run("types", "rename", "terminations", "crimp", "crimp_tool", b)
    rc, out = run("standard", "apply", "TEAM", "--config", b / "config", "--replace", "--standards", std)
    ok = rc == 0 and "crimp_tool" in out and "still used" in out
    report("E2E-H-09", ok, "standard apply --replace names the termination still in use", out[-400:])


@case("E2E-H-14")
def h14() -> None:
    d = fresh("h14")
    lib = d / "library" / "OBC.yml"
    t = lib.read_text(encoding="utf-8")
    t2 = t.replace("  J2:\n    type: Micro-D 9\n", "  J2:\n    type: Micro-D 9 NEW\n", 1)
    h = d / "W104.yml"
    u = h.read_text(encoding="utf-8")
    u2 = u.replace("  OBC_J2:\n    type: Micro-D 9\n    subtype: female\n", "  OBC_J2:\n    type: Micro-D 9\n    subtype: female EDIT\n", 1)
    if t2 == t or u2 == u:
        report("E2E-H-14", None, "the example library/W104 is not the one of the audit")
        return
    write(lib, t2)
    write(h, u2)
    rc, out = run("drc", "W104.yml", cwd=d)
    line = next((ln for ln in out.splitlines() if "library-drift OBC_J2" in ln), "")
    ok = "(the part changed on both sides)" in line
    report("E2E-H-14", ok, "library drift on both sides names the section (per-section wording, as decided)", line)


# ---- main ---------------------------------------------------------------------------------------
CASES = [s02, s02b, s05, s06, s07, s11, s12, s12p, h04, h04r, h04ok, h15, h16, h08, h09, h14]


def main() -> int:
    global HDS, WORK, EX
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("exe")
    ap.add_argument("work")
    ap.add_argument("--examples")
    ap.add_argument("--only", help="comma-separated finding ids")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not hold every character
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    exe = Path(shutil.which(a.exe) or a.exe)
    HDS = [str(exe)]
    WORK = Path(a.work).resolve()
    WORK.mkdir(parents=True, exist_ok=True)
    ex = Path(a.examples) if a.examples else find_examples(exe)
    if ex is None or not (ex / "flatsat").is_dir():
        print("SKIP all: the examples folder was not found; give --examples DIR", flush=True)
        return 0
    EX = ex
    rc, version = run("--version")
    print(f"# program: {exe} -> {version.strip()} (rc {rc}); examples: {EX}; work: {WORK}", flush=True)
    only = set(a.only.split(",")) if a.only else None
    for c in CASES:
        if only is None or c.fid in only:  # type: ignore[attr-defined]
            c()
    fails = sum(1 for v, _, _ in RESULTS if v == "FAIL")
    passes = sum(1 for v, _, _ in RESULTS if v == "PASS")
    skips = sum(1 for v, _, _ in RESULTS if v == "SKIP")
    print(f"# {passes} PASS, {fails} FAIL, {skips} SKIP", flush=True)
    return fails


if __name__ == "__main__":
    sys.exit(main())
