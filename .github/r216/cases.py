"""R216 (ROADMAP-6.46) real project paths probe: the orchestrator. THROWAWAY audit script, findings
only, never merged. Runs the CLI probe (cli_probe.py) and the Workbench probe (gui_probe.py) in
folders with real-world names, with the installed package (frozen CLI) and with pip.

Windows: python cases.py win <install dir> <python of pip install>
Linux:   python cases.py linux <frozen cli or ""> <python of pip install>
Prints R216 lines (grep them in the log)."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1]
WIN = sys.platform == "win32"
plat, app, py = sys.argv[1], sys.argv[2], sys.argv[3]
HOME = Path.home()
DOCS = HOME / "Documents" / "R216"
STEM = "W101 Stecker Ä"


def say(*a):
    print("R216", *a, flush=True)


def env_clean(**extra):
    e = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    e.update(extra)
    return e


def sh(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, **kw)
    out = p.stdout + p.stderr
    try:
        text = out.decode("utf-8")
    except UnicodeDecodeError:
        text = out.decode("cp1252", "replace")
    return p.returncode, text.strip()


def long_folder(base: Path, total: int) -> Path:
    """a OneDrive-like folder whose full path is `total` characters long"""
    parts = ["OneDrive - Firma GmbH", "Projekte Raumfahrt", "Prüfstand Kabelbäume Satellit Flatsat Integration",
             "AIT Kabelbaum Dokumentation Revision B Freigabe", "Arbeitsordner Harness Design Studio Ausgaben",
             "Kabelbäume Bench Teil zwei mit vielen Unterordnern", "Noch ein Ordner mit langem Namen Nummer sieben"]
    p = base
    for part in parts:
        if len(str(p / part)) >= total:
            room = total - len(str(p)) - 1
            if room > 3:
                p = p / part[:room].rstrip(" .")
            break
        p = p / part
    while len(str(p)) < total:  # pad the last part
        p = p.with_name(p.name + "x")
    return p


def cli(label, base, rel, stem, cmd, timeout=1500):
    env = env_clean(HDS_CMD="|".join(cmd), HDS_SRC=str(SRC), PROBE_PY=py, PYTHONIOENCODING="utf-8")
    # the probe's own output is UTF-8 for the log; it strips these variables for each hds call
    t = time.time()
    try:
        p = subprocess.run([py, str(HERE / "cli_probe.py"), str(base), label, rel, stem], env=env,
                           timeout=timeout, capture_output=True)
        out = p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as exc:
        out = f"R216 {label} FAIL probe-timeout after {timeout}s :: {exc}"
    for line in out.splitlines():
        if line.startswith("R216") or "Traceback" in line or "Error" in line:
            print(line[:1500], flush=True)
    say(label, "INFO", f"cli probe took {time.time() - t:.0f}s")


def gui(label, folder, stem, extra_env=None, timeout=900):
    env = env_clean(QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8", **(extra_env or {}))
    try:
        p = subprocess.run([py, str(HERE / "gui_probe.py"), label, str(folder), stem], env=env,
                           timeout=timeout, capture_output=True)
        out = p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")
        if p.returncode:
            out += f"\nR216 {label} FAIL gui-process exit {p.returncode}"
    except subprocess.TimeoutExpired:
        out = f"R216 {label} FAIL gui-timeout {timeout}s"
    for line in out.splitlines():
        if line.startswith("R216") or "Traceback" in line or "Error" in line:
            print(line[:1500], flush=True)


def set_long_paths(on: bool):
    import winreg  # type: ignore[import-not-found]

    k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem", 0,
                       winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE)
    winreg.SetValueEx(k, "LongPathsEnabled", 0, winreg.REG_DWORD, 1 if on else 0)
    say("ALL", "INFO", f"LongPathsEnabled := {int(on)} (read back {winreg.QueryValueEx(k, 'LongPathsEnabled')[0]})")


def window_titles(pid: int) -> list[str]:
    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    titles = []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _l):
        p = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value:
                titles.append(buf.value)
        return True

    user32.EnumWindows(proto(cb), 0)
    return titles


def frozen_gui_open(label, gui_exe, yml: Path, path_env):
    """the installed Workbench, started with the file on its command line (windows platform)"""
    env = env_clean(PATH=path_env)
    env.pop("QT_QPA_PLATFORM", None)
    t = time.time()
    p = subprocess.Popen([gui_exe, str(yml)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    titles = []
    for _ in range(40):
        time.sleep(0.5)
        titles = window_titles(p.pid)
        if any(yml.name in t_ for t_ in titles) or p.poll() is not None:
            break
    time.sleep(2)
    titles = window_titles(p.pid)
    alive = p.poll() is None
    if alive:
        try:
            from PIL import ImageGrab  # a small screen shot for the log (base64)
            import base64, io
            im = ImageGrab.grab()
            im = im.resize((im.width // 2, im.height // 2))
            b = io.BytesIO(); im.save(b, "PNG")
            say(label, "IMG", f"frozen-gui-open {base64.b64encode(b.getvalue()).decode()}")
        except Exception as exc:  # noqa: BLE001
            say(label, "INFO", f"no screen shot: {exc}")
        p.kill()
    o, e = p.communicate()
    out = o + e
    ok = any(yml.name in t_ for t_ in titles)
    say(label, "OK" if ok else "FAIL", f"frozen-gui-open :: {time.time() - t:.1f}s alive={alive} titles={titles!r} out={out[-300:]!r}")


def main_win():
    _, acp = sh(["powershell", "-NoProfile", "-Command",
                 "(Get-ItemProperty HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Nls\\CodePage).ACP; "
                 "(Get-ItemProperty HKLM:\\SYSTEM\\CurrentControlSet\\Control\\FileSystem).LongPathsEnabled; "
                 "[System.Globalization.CultureInfo]::CurrentCulture.Name"])
    say("ALL", "INFO", f"ACP / LongPathsEnabled / culture: {acp!r}")
    appd = Path(app)
    cli_exe = next(appd.rglob("harness-design-studio.exe"))
    gui_exe = next(appd.rglob("harness-design-studio-gui.exe"))
    dot = next(appd.rglob("dot.exe"))
    say("ALL", "INFO", f"frozen cli {cli_exe}, gui {gui_exe}, dot {dot}")
    pip_hds = str(Path(py).parent / "Scripts" / "hds.exe")
    if not Path(pip_hds).is_file():
        pip_hds = shutil.which("hds") or "hds"
    say("ALL", "INFO", f"pip hds {pip_hds}; dot on PATH {shutil.which('dot')}")
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    frozen_path = f"{sysroot}\\System32;{sysroot};{cli_exe.parent};{dot.parent}"
    os.environ["PATH_FROZEN"] = frozen_path

    # the SMB share (UNC and a mapped drive)
    share = Path(r"C:\r216share")
    share.mkdir(exist_ok=True)
    c, o = sh(["powershell", "-NoProfile", "-Command",
               f"New-SmbShare -Name r216 -Path '{share}' -FullAccess Everyone | Out-String; "
               "net use P: \\\\localhost\\r216 /persistent:no; Get-SmbMapping | Out-String"])
    say("ALL", "INFO", f"share: code {c} :: {o[-600:]!r}")
    unc = Path(r"\\localhost\r216")
    mapped = Path("P:\\")
    say("ALL", "INFO", f"UNC exists {unc.exists()} P: exists {mapped.exists()}")

    set_long_paths(False)
    cases = [
        ("umlaut", DOCS, "Prüfstand Kabelbäume", STEM),
        ("noncp", DOCS, "Kabel Č Ω", "W101 Č Ω"),
        ("special", DOCS, "Team's [A] & B #2 50%; x,y", "W101 Jürgen's [Rev B] & Co #1"),
        ("unc", unc, "UNC Prüfstand Kabelbäume", STEM),
        ("mapped", mapped, "P Prüfstand Kabelbäume", STEM),
    ]
    l230 = long_folder(HOME, 230)
    l262 = long_folder(HOME, 262)
    say("ALL", "INFO", f"long folders: {len(str(l230))} {str(l230)!r}; {len(str(l262))}")
    for mode, cmd in (("frozen", [str(cli_exe)]), ("pip", [pip_hds])):
        os.environ["PATH_SAVED"] = os.environ.get("PATH", "")
        if mode == "frozen":
            os.environ["PATH"] = frozen_path + ";" + ";".join(p for p in os.environ["PATH_SAVED"].split(";") if "Git" in p)
        for label, base, rel, stem in cases:
            cli(f"{mode}-{label}", base, rel, stem, cmd)
        cli(f"{mode}-long230-off", l230.parent, l230.name, STEM, cmd)
        cli(f"{mode}-long262-off", l262.parent, l262.name, STEM, cmd)
        os.environ["PATH"] = os.environ["PATH_SAVED"]

    # the Workbench (pip, offscreen) with long paths off
    for label, base, rel, stem in cases:
        gui(f"pip-{label}", base / rel, stem)
    gui("pip-long230-off", l230, STEM)
    # the installed Workbench opened from the command line
    for label, base, rel, stem in cases[:4]:
        frozen_gui_open(f"frozen-{label}", str(gui_exe), base / rel / f"{stem}.yml", frozen_path)
    frozen_gui_open("frozen-long230-off", str(gui_exe), l230 / f"{STEM}.yml", frozen_path)

    # long paths on
    set_long_paths(True)
    for mode, cmd in (("frozen", [str(cli_exe)]), ("pip", [pip_hds])):
        saved = os.environ.get("PATH", "")
        if mode == "frozen":
            os.environ["PATH"] = frozen_path + ";" + ";".join(p for p in saved.split(";") if "Git" in p)
        cli(f"{mode}-long230-on", l230.parent, l230.name, STEM, cmd)
        cli(f"{mode}-long262-on", l262.parent, l262.name, STEM, cmd)
        os.environ["PATH"] = saved
    gui("pip-long262-on", l262, STEM)
    frozen_gui_open("frozen-long262-on", str(gui_exe), l262 / f"{STEM}.yml", frozen_path)
    set_long_paths(False)

    # the program itself in a folder with such a name (the .zip unpacked, or a setup folder)
    for label, where in (("app-in-umlaut", Path(r"C:\Werkzeuge Prüfstand\HDS")), ("app-in-noncp", Path(r"C:\Alati Č Ω\HDS"))):
        try:
            if where.exists():
                shutil.rmtree(where)
            shutil.copytree(appd, where)
        except OSError as exc:
            say(label, "SETUP-FAIL", str(exc)); continue
        c2 = next(where.rglob("harness-design-studio.exe")); d2 = next(where.rglob("dot.exe"))
        os.environ["PATH"], saved = f"{sysroot}\\System32;{sysroot};{c2.parent};{d2.parent}", os.environ["PATH"]
        os.environ["PATH"] += ";" + ";".join(p for p in saved.split(";") if "Git" in p)
        cli(label, DOCS, "Kabel ASCII " + label, "W101", [str(c2)])
        os.environ["PATH"] = saved

    # a user whose profile folder holds a character outside code page 1252
    prof = Path(r"C:\Users\Đorđe Č")
    for sub in ("AppData/Roaming", "AppData/Local/Temp", "Documents"):
        (prof / sub).mkdir(parents=True, exist_ok=True)
    pe = dict(USERPROFILE=str(prof), HOME=str(prof), APPDATA=str(prof / "AppData/Roaming"),
              LOCALAPPDATA=str(prof / "AppData/Local"), TEMP=str(prof / "AppData/Local/Temp"),
              TMP=str(prof / "AppData/Local/Temp"))
    saved_env = dict(os.environ)
    os.environ.update(pe)
    os.environ["PATH"] = frozen_path + ";" + ";".join(p for p in saved_env["PATH"].split(";") if "Git" in p)
    cli("profile-noncp-frozen", prof / "Documents", "Kabel", "W101", [str(cli_exe)])
    os.environ.clear(); os.environ.update(saved_env)
    os.environ.update(pe)
    gui("profile-noncp-pip", prof / "Documents" / "Kabel", "W101")
    os.environ.clear(); os.environ.update(saved_env)


def short(path: Path) -> str:
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, 1024)  # type: ignore[attr-defined]
    return buf.value if n else f"(no short name: error {ctypes.GetLastError()})"


def main_win2():
    """run 2: the cases that run 1 could not reach (probe limits), and fix evidence"""
    appd = Path(app)
    cli_exe = next(appd.rglob("harness-design-studio.exe"))
    gui_exe = next(appd.rglob("harness-design-studio-gui.exe"))
    dot = next(appd.rglob("dot.exe"))
    pip_hds = str(Path(py).parent / "Scripts" / "hds.exe")
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    frozen_path = f"{sysroot}\\System32;{sysroot};{cli_exe.parent};{dot.parent}"
    gitp = ";".join(p for p in os.environ["PATH"].split(";") if "Git" in p)
    share = Path(r"C:\r216share"); share.mkdir(exist_ok=True)
    c, o = sh(["powershell", "-NoProfile", "-Command",
               f"New-SmbShare -Name r216 -Path '{share}' -FullAccess Everyone | Out-Null; net use P: \\\\localhost\\r216 /persistent:no"])
    say("ALL", "INFO", f"share: {c} {o[-200:]!r}")
    unc, mapped = Path(r"\\localhost\r216"), Path("P:\\")
    set_long_paths(False)
    # the pip command line in the folders of run 1
    for label, base, rel, stem in [("umlaut", DOCS, "Prüfstand Kabelbäume", STEM), ("noncp", DOCS, "Kabel Č Ω", "W101 Č Ω"),
                                   ("special", DOCS, "Team's [A] & B #2 50%; x,y", "W101 Jürgen's [Rev B] & Co #1"),
                                   ("unc", unc, "UNC Prüfstand Kabelbäume", STEM), ("mapped", mapped, "P Prüfstand Kabelbäume", STEM)]:
        cli(f"pip-{label}", base, rel, stem, [pip_hds])
    # long paths OFF: folders that a person can make (every file of the project fits in 259)
    for L, skip in ((228, "inputs"), (236, "inputs,library")):
        f = long_folder(HOME, L)
        os.environ["PROBE_EXCLUDE"] = skip
        say(f"long{L}", "INFO", f"folder {len(str(f))}: yml path {len(str(f / (STEM + '.yml')))}, "
            f"overview {len(str(f / (STEM + '.overview.pdf')))}, provenance {len(str(f / (STEM + '.provenance.json')))}, "
            f"meta autosave {len(str(f / (STEM + '.meta.yaml.autosave')))}")
        saved = os.environ["PATH"]
        os.environ["PATH"] = frozen_path + ";" + gitp
        cli(f"frozen-long{L}-off", f.parent, f.name, STEM, [str(cli_exe)])
        os.environ["PATH"] = saved
        cli(f"pip-long{L}-off", f.parent, f.name, STEM, [pip_hds])
        gui(f"pip-long{L}-off", f, STEM)
        frozen_gui_open(f"frozen-long{L}-off", str(gui_exe), f / f"{STEM}.yml", frozen_path)
    os.environ["PROBE_EXCLUDE"] = "inputs"
    # long paths ON, a folder past 248 characters
    set_long_paths(True)
    f = long_folder(HOME, 262)
    saved = os.environ["PATH"]
    os.environ["PATH"] = frozen_path + ";" + gitp
    cli("frozen-long262-on", f.parent, f.name, STEM, [str(cli_exe)])
    os.environ["PATH"] = saved
    cli("pip-long262-on", f.parent, f.name, STEM, [pip_hds])
    gui("pip-long262-on", f, STEM)
    set_long_paths(False)
    # evidence for the fixes: dot of a program folder with Č, run by its short name or with GVBINDIR
    where = Path(r"C:\Alati Č Ω\HDS")
    if not where.exists():
        shutil.copytree(appd, where)
    d2 = next(where.rglob("dot.exe"))
    gv = DOCS / "probe.gv"
    gv.parent.mkdir(parents=True, exist_ok=True)
    gv.write_text("digraph { a -> b }", encoding="utf-8")
    for label, exe, extra in (("long name", str(d2), {}), ("short name", short(d2), {}),
                              ("GVBINDIR short", str(d2), {"GVBINDIR": short(d2.parent)}),
                              ("short name + GVBINDIR", short(d2), {"GVBINDIR": short(d2.parent)})):
        cc, oo = sh([exe, "-Tsvg", str(gv)], env=env_clean(**extra), cwd=str(gv.parent))
        say("dotfix", "OK" if cc == 0 else "FAIL", f"{label}: exe={exe!r} env={extra!r} code={cc} :: {oo[-200:]!r}")
    # the file name: by its short name, or the source on standard input
    named = DOCS / "Kabel ASCII dotname" / "W101 Č Ω.gv"
    named.parent.mkdir(parents=True, exist_ok=True)
    named.write_text("digraph { a -> b }", encoding="utf-8")
    for label, args, inp in (("argv name", [str(dot), "-Tsvg", "-O", named.name], None),
                             ("argv short name", [str(dot), "-Tsvg", "-O", Path(short(named)).name], None),
                             ("stdin", [str(dot), "-Tsvg"], named.read_bytes())):
        pr = subprocess.run(args, cwd=str(named.parent), input=inp, capture_output=True)
        say("dotname", "OK" if pr.returncode == 0 else "FAIL", f"{label}: code={pr.returncode} out={len(pr.stdout)} bytes err={pr.stderr[-150:]!r} files={sorted(p.name for p in named.parent.iterdir())!r}")
    say("dotname", "INFO", f"8.3 names on C: {short(named)!r}; fsutil: {sh(['fsutil', '8dot3name', 'query', 'C:'])[1][-200:]!r}")


def main_linux():
    say("ALL", "INFO", f"LANG={os.environ.get('LANG')} fs={sys.getfilesystemencoding()}")
    mnt = Path("/mnt/r216")
    cases = [
        ("umlaut", DOCS, "Prüfstand Kabelbäume", STEM),
        ("noncp", DOCS, "Kabel Č Ω", "W101 Č Ω"),
        ("special", DOCS, "Team's [A] & B #2 50%; x,y", "W101 Jürgen's [Rev B] & Co #1"),
        ("long300", long_folder(HOME, 300).parent, long_folder(HOME, 300).name, STEM),
    ]
    if mnt.is_dir() and os.access(mnt, os.W_OK):
        cases.append(("cifs", mnt, "CIFS Prüfstand Kabelbäume", STEM))
    else:
        say("ALL", "INFO", "no CIFS mount")
    modes = [("pip", [str(Path(py).parent / "hds")])]
    if app:
        modes.insert(0, ("deb", [app]))
    for mode, cmd in modes:
        for label, base, rel, stem in cases:
            cli(f"{mode}-{label}", base, rel, stem, cmd)
    for label, base, rel, stem in cases:
        gui(f"pip-{label}", base / rel, stem)
    if app:  # the installed Workbench opened from the command line, offscreen, 20 s
        for label, base, rel, stem in cases:
            yml = base / rel / f"{stem}.yml"
            gexe = app.replace("harness-design-studio", "harness-design-studio-gui")
            p = subprocess.Popen([gexe, str(yml)], env=env_clean(QT_QPA_PLATFORM="offscreen"),
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            time.sleep(20)
            alive = p.poll() is None
            p.kill()
            o, e = p.communicate()
            say(f"deb-{label}", "OK" if alive else "FAIL", f"deb-gui-open :: alive={alive} err={e[-300:]!r}")


if __name__ == "__main__":
    {"win": main_win, "win2": main_win2}.get(plat, main_linux)()
