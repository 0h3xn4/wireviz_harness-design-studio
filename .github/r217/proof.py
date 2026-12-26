"""R217 proof (THROWAWAY, removed before the merge): the installed setup of this commit on a
Windows runner, with a harness name and program folders that have letters outside code page 1252.
python proof.py <install dir of the setup> <repo>. Prints R217 lines; exit 1 when a case that must
work fails or a case that must explain itself does not."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

APP, SRC, PY = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
FLATSAT = SRC / "src" / "hds" / "examples" / "flatsat"
DOCS = Path.home() / "Documents" / "R217"
bad: list[str] = []


def say(*a: object) -> None:
    print("R217", *a, flush=True)


def short(path: Path) -> str:
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, 1024)
    return buf.value if n else f"(no short name: error {ctypes.GetLastError()})"


def dec(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return "[cp1252] " + b.decode("cp1252", "replace")


def env_only(cli: Path) -> dict[str, str]:
    """A user's environment: no Graphviz of the build, no Python variables."""
    root = os.environ.get("SystemRoot", r"C:\Windows")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON") and k != "GVBINDIR"}
    git = [p for p in os.environ["PATH"].split(";") if "Git" in p]
    env["PATH"] = ";".join([f"{root}\\System32", root, str(cli.parent), *git])
    return env


def run(case: str, step: str, cli: Path, args: list[str], cwd: Path, want: int | None = 0) -> str:
    t = time.time()
    p = subprocess.run([str(cli), *args], cwd=cwd, capture_output=True, env=env_only(cli), timeout=600)
    out = dec(p.stdout + p.stderr)
    ok = want is None or p.returncode == want
    tail = " | ".join(out.strip().splitlines()[-6:])
    say(case, "OK" if ok else "FAIL", f"{step} code={p.returncode} {time.time() - t:.1f}s :: {tail[:1200]}")
    if not ok:
        bad.append(f"{case} {step}")
    return out


def project(case: str, stem: str, folder: str) -> Path:
    proj = DOCS / folder
    if proj.exists():
        shutil.rmtree(proj)
    shutil.copytree(FLATSAT, proj)
    if stem != "W101":
        for ext in (".yml", ".meta.yaml"):
            (proj / f"W101{ext}").rename(proj / f"{stem}{ext}")
    say(case, "INFO", f"project {proj}")
    return proj


def files_ok(case: str, proj: Path, stem: str, ends: tuple[str, ...]) -> None:
    names = sorted(p.name for p in proj.iterdir())
    missing = [stem + e for e in ends if stem + e not in names]
    strays = [n for n in names if n.startswith("hds-dot-") or n.endswith(".tmp") or n.endswith(".tmp.svg")
              or n == stem]
    ok = not missing and not strays
    say(case, "OK" if ok else "FAIL", f"outputs missing={missing} strays={strays}")
    if not ok:
        bad.append(f"{case} outputs")


def cli_of(app: Path) -> Path:
    return next(app.rglob("harness-design-studio.exe"))


def harness_name_case(app: Path, case: str, stem: str, folder: str) -> None:
    """Finding 1: the harness file name (and the folder) with letters outside code page 1252."""
    cli = cli_of(app)
    proj = project(case, stem, folder)
    h = f"{stem}.yml"
    run(case, "export-one", cli, ["export", h, "--pdf", "--overview-pdf", "--labels", "--force"], proj)
    files_ok(case, proj, stem, (".svg", ".png", ".html", ".bom.tsv", ".pdf", ".ods", ".overview.pdf"))
    svg = (proj / f"{stem}.svg").read_text(encoding="utf-8") if (proj / f"{stem}.svg").is_file() else ""
    say(case, "OK" if "<svg" in svg else "FAIL", f"svg {len(svg)} chars")
    run(case, "render", cli, ["render", h], proj)
    out = run(case, "export-project", cli, ["export", "--project", ".", "--all", "--pdf", "--force"], proj)
    if "failed" in out.lower():
        bad.append(f"{case} export-project says failed")
        say(case, "FAIL", "export-project names a failure")
    files_ok(case, proj, stem, (".svg", ".png", ".html", ".bom.tsv", ".pdf"))


def program_folder_case(app: Path, case: str, where: Path, expect_ok: bool) -> None:
    """Finding 2: the program in a folder with such letters (with or without its short name)."""
    if where.exists():
        shutil.rmtree(where)
    shutil.copytree(app, where)
    dot = next(where.rglob("dot.exe"))
    say(case, "INFO", f"program {where}; dot short name {short(dot)!r}")
    proj = project(case, "W101", f"Kabel ASCII {case}")
    out = run(case, "export-one", cli_of(where), ["export", "W101.yml", "--pdf", "--force"], proj,
              want=0 if expect_ok else None)
    if expect_ok:
        files_ok(case, proj, "W101", (".svg", ".png", ".html", ".bom.tsv", ".pdf"))
    else:
        told = "Graphviz cannot read the name of its folder" in out and "C:\\HDS" in out
        say(case, "OK" if told else "FAIL", f"explains the folder: {told}")
        if not told:
            bad.append(f"{case} message")
        files_ok(case, proj, "W101", ())


def set_long_paths(on: bool) -> None:
    import winreg

    k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem", 0,
                       winreg.KEY_SET_VALUE)
    winreg.SetValueEx(k, "LongPathsEnabled", 0, winreg.REG_DWORD, 1 if on else 0)
    winreg.CloseKey(k)


def long_folder_case(app: Path) -> None:
    """PATHS-04: long paths on, a harness folder of 262 characters (Windows starts no program there)."""
    case = "long262-on"
    set_long_paths(True)
    try:
        base = Path.home() / "OneDrive - Firma GmbH" / "Projekte Raumfahrt Prüfstand Kabelbäume Satellit"
        name = "x" * (262 - len(str(base)) - 1)
        proj = base / name
        if proj.exists():
            shutil.rmtree(proj)
        proj.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(FLATSAT, proj)
        say(case, "INFO", f"folder {len(str(proj))} chars")
        cli = cli_of(app)
        # the probe itself cannot start a program in that folder: full paths from its parent
        run(case, "export-one", cli, ["export", str(proj / "W101.yml"), "-o", str(proj), "--force"], base)
        files_ok(case, proj, "W101", (".svg", ".png", ".html", ".bom.tsv"))
        out = run(case, "export-project", cli, ["export", "--project", str(proj), "--all", "--force"], base,
                  want=None)
        if "failed" in out.lower():
            bad.append(f"{case} export-project says failed")
            say(case, "FAIL", "export-project names a failure")
    finally:
        set_long_paths(False)


def start_check_case(py: str, where: Path, case: str, expect: str) -> None:
    """PATHS-02: the Workbench start check (pip hds) with the dot of `where` first on the PATH."""
    dot = next(where.rglob("dot.exe"))
    env = env_only(dot)
    env["PYTHONIOENCODING"] = "utf-8"
    code = ("from hds.gui import graphviz_check as g; ok = g.dot_available(10.0); "
            "print('available', ok); print('text', '' if ok else g.problem_text())")
    p = subprocess.run([py, "-c", code], env=env, capture_output=True, timeout=120)
    out = dec(p.stdout + p.stderr).strip()
    ok = expect in out
    say(case, "OK" if ok else "FAIL", f"start check :: {out[-500:]}")
    if not ok:
        bad.append(f"{case} start check")


def main() -> int:
    say("INFO", f"install {APP}; dot short {short(next(APP.rglob('dot.exe')))!r}")
    say("INFO", subprocess.run(["fsutil", "8dot3name", "query", "C:"], capture_output=True, text=True).stdout.strip()[-300:])
    harness_name_case(APP, "name-noncp", "W101 Č Ω", "Kabel Č Ω")
    harness_name_case(APP, "name-polish", "W101 Łódź ę", "Wiązki Łódź")
    harness_name_case(APP, "name-umlaut", "W101 Stecker Ä", "Prüfstand Kabelbäume")
    program_folder_case(APP, "app-in-noncp", Path(r"C:\Alati Č Ω\HDS"), True)
    program_folder_case(APP, "app-in-umlaut", Path(r"C:\Werkzeuge Prüfstand\HDS"), True)
    long_folder_case(APP)
    start_check_case(PY, APP, "start-check-installed", "available True")
    # a disk that keeps no short names: new folders get none (fsutil 8dot3name set C: 1)
    for args in (["set", "C:", "1"], ["set", "1"]):
        say("INFO", subprocess.run(["fsutil", "8dot3name", *args], capture_output=True, text=True).stdout.strip()[-200:])
    try:
        program_folder_case(APP, "app-in-noncp-no-8dot3", Path(r"C:\Bez Ł Ω\HDS"), False)
        start_check_case(PY, Path(r"C:\Bez Ł Ω\HDS"), "start-check-no-8dot3",
                         "text Graphviz cannot read the name of its folder")
    finally:
        subprocess.run(["fsutil", "8dot3name", "set", "2"], check=False)
        subprocess.run(["fsutil", "8dot3name", "set", "C:", "0"], check=False)
    say("RESULT", "PASS" if not bad else f"FAIL {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
