"""R216 paths probe (throwaway, findings only): copy the flatsat into a folder with a real-world
name and run the CLI steps there. Prints one line per step: OK/FAIL, exit code, time, the last
lines of output. Usage: python cli_probe.py <base folder> <case name> <folder rel> <harness stem>"""
from __future__ import annotations

import json, os, shutil, subprocess, sys, time
from pathlib import Path

HDS = os.environ.get("HDS_CMD", "hds").split("|")
SRC = Path(os.environ.get("HDS_SRC", ".")) / "src/hds/examples/flatsat"


def dec(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return "[cp1252] " + b.decode("cp1252", "replace")


def run(case, name, args, cwd, ok_codes=(0,), timeout=300):
    t = time.time()
    try:
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        p = subprocess.run([*HDS, *args], cwd=cwd, capture_output=True, timeout=timeout, env=env)
        code, out = p.returncode, dec(p.stdout + p.stderr)
    except Exception as exc:  # noqa: BLE001
        code, out = -99, f"{type(exc).__name__}: {exc}"
    dt = time.time() - t
    tail = " | ".join(l for l in out.strip().splitlines()[-6:])
    state = "OK" if code in ok_codes else "FAIL"
    print(f"R216 {case} {state} {name} code={code} {dt:.1f}s :: {tail[:900]}", flush=True)
    return code, out


def main():
    base, case, rel, stem = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    proj = base / rel
    try:
        if proj.exists():
            def _rw(fn, path, _exc):
                os.chmod(path, 0o700)
                fn(path)
            shutil.rmtree(proj, onerror=_rw)
        proj.parent.mkdir(parents=True, exist_ok=True)
        skip = [s for s in os.environ.get("PROBE_EXCLUDE", "").split(",") if s]
        shutil.copytree(SRC, proj, ignore=shutil.ignore_patterns(*skip) if skip else None)
    except OSError as exc:
        print(f"R216 {case} SETUP-FAIL copy into {str(proj)!r} (len {len(str(proj))}): {exc}", flush=True)
        return
    for ext in (".yml", ".meta.yaml"):
        (proj / f"W101{ext}").rename(proj / f"{stem}{ext}")
    print(f"R216 {case} INFO folder={str(proj)!r} len={len(str(proj / (stem + '.overview.pdf')))}", flush=True)
    h = f"{stem}.yml"
    # git for diff --rev
    def g(*a):
        try:
            return subprocess.run(["git", *a], cwd=proj, capture_output=True)
        except OSError as exc:
            return subprocess.CompletedProcess(a, 99, b"", f"{type(exc).__name__}: {exc}".encode())
    for a in (("init", "-q"), ("add", "-A"), ("-c", "user.name=p", "-c", "user.email=p@x", "commit", "-qm", "base"), ("tag", "base")):
        r = g(*a)
        if r.returncode:
            print(f"R216 {case} GIT-FAIL git {a[0]} code={r.returncode} :: {dec(r.stdout + r.stderr).strip()[:400]}", flush=True)
    run(case, "export-one", ["export", h], proj)
    run(case, "export-one-pdf", ["export", h, "--pdf", "--overview-pdf", "--labels", "--force"], proj)
    run(case, "drc-project", ["drc", "--project", "."], proj, ok_codes=(0, 1))
    run(case, "drc-project-abs", ["drc", "--project", str(proj)], base, ok_codes=(0, 1))
    run(case, "export-project", ["export", "--project", ".", "--all", "--force"], proj, ok_codes=(0, 1))
    run(case, "export-project-pdf", ["export", "--project", ".", "--all", "--pdf", "--force"], proj, ok_codes=(0, 1))
    run(case, "plan", ["plan", h, "-o", f"{stem}-plan.ods", "--force"], proj)
    run(case, "wires-link", ["wires", "--project", ".", "--link", "IF-5", "--export", f"IF-5 Ä pins.ods"], proj, ok_codes=(0, 1))
    run(case, "wires-link-stdout", ["wires", "--project", ".", "--link", "IF-5"], proj, ok_codes=(0, 1))
    run(case, "wires-device", ["wires", "--project", ".", "--device", "OBC"], proj, ok_codes=(0, 1))
    run(case, "to-fill-in", ["drc", "--project", ".", "--to-fill-in", "zu füllen.ods"], proj, ok_codes=(0, 1))
    # change the harness, then diff --project --rev
    y = proj / h
    y.write_text(y.read_text(encoding="utf-8").replace("pn: W101", "pn: W101x", 1), encoding="utf-8")
    run(case, "diff-project-rev", ["diff", "--project", ".", "--rev", "base"], proj, ok_codes=(0, 1))
    run(case, "diff-rev-file", ["diff", h, "--rev", "base"], proj, ok_codes=(0, 1))
    run(case, "diff-project-rev-abs", ["diff", "--project", str(proj), "--rev", "base"], base, ok_codes=(0, 1))
    run(case, "changes-suggest", ["changes", h, "--suggest", "base"], proj, ok_codes=(0, 1, 2))
    run(case, "plan-retest", ["plan", "--retest", "--project", "."], proj, ok_codes=(0, 1))
    run(case, "blocks-export", ["blocks", "export", ".", "--svg", "--pdf", "-o", f"Blöcke {stem}"], proj, ok_codes=(0, 1, 2))
    run(case, "render", ["render", h], proj, ok_codes=(0,))
    # import-tool with such a file name
    tool = Path(os.environ.get("HDS_SRC", ".")) / "tests/fixtures/tool_format/ait"
    if tool.is_dir():
        src = (tool / "EXAMPLE_TH1-VRW_StandAlone.yaml")
        if src:
            dst = proj / f"Werkzeug {stem}.yaml"
            shutil.copy(src, dst)
            run(case, "import-tool", ["import-tool", dst.name, "--without-templates", "-o", f"Import {stem}.yml"], proj, ok_codes=(0, 1, 2, 3))
    # project report via the API (GUI-only feature)
    code = ("import sys;from hds.project_report import read_report, write_report, default_name;"
            "r=read_report(sys.argv[1]);p=write_report(r, sys.argv[1]+'/'+default_name(sys.argv[1]), force=True);print(p)")
    t = time.time()
    try:
        p = subprocess.run([os.environ.get("PROBE_PY", sys.executable), "-c", code, str(proj)], capture_output=True)
    except OSError as exc:
        p = subprocess.CompletedProcess([], 99, b"", str(exc).encode())
    out = dec(p.stdout + p.stderr).strip().splitlines()[-4:]
    print(f"R216 {case} {'OK' if p.returncode == 0 else 'FAIL'} project-report code={p.returncode} {time.time()-t:.1f}s :: {' | '.join(out)[:900]}", flush=True)
    try:
        files = sorted(str(f.relative_to(proj)) for f in proj.rglob("*") if f.is_file() and ".git" not in f.parts)
    except OSError as exc:
        files = [f"rglob failed: {exc}"]
    want = [f"{stem}{e}" for e in (".bom.tsv", ".drc.json", ".drc.txt", ".html", ".ods", ".png", ".svg",
            ".provenance.json", ".pdf", ".overview.pdf", ".labels.csv", "-plan.ods")] + [
            f"Import {stem}.yml", "IF-5 Ä pins.ods", "zu füllen.ods", f"{proj.name}-project-report.ods"]
    missing = [w for w in want if w not in files]
    print(f"R216 {case} {'OK' if not missing else 'FAIL'} outputs-present :: missing={json.dumps(missing, ensure_ascii=False)}", flush=True)
    print(f"R216 {case} FILES {json.dumps(files, ensure_ascii=False)}", flush=True)


if __name__ == "__main__":
    main()
