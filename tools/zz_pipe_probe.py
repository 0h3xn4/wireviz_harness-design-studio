# Temporary probe for R14 (removed before merge): does a program that the offline audit starts
# change the mode of an inherited stdin pipe (PIPE_NOWAIT), as a pytest-xdist worker has it?
import ctypes
import msvcrt
import os
import shutil
import subprocess
import sys
import tempfile
from ctypes import wintypes

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.GetNamedPipeHandleStateW.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)] + [ctypes.c_void_p] * 5


def mode(fd):
    st = wintypes.DWORD()
    ok = k32.GetNamedPipeHandleStateW(msvcrt.get_osfhandle(fd), ctypes.byref(st), None, None, None, None, None)
    return f"state={st.value:#x} nowait={bool(st.value & 1)}" if ok else f"err {ctypes.get_last_error()}"


def probe(name, cmd, **kw):
    r, w = os.pipe()
    os.set_inheritable(r, True)
    before = mode(r)
    try:
        p = subprocess.run(cmd, stdin=r, capture_output=True, text=True, timeout=900, **kw)
        code = p.returncode
        tail = (p.stdout + p.stderr)[-300:].replace("\n", " | ")
    except Exception as exc:
        code, tail = "exc", repr(exc)
    print(f"{name}: exit={code} before[{before}] after[{mode(r)}]  {tail if code not in (0,) else ''}", flush=True)
    os.close(r)
    os.close(w)


print("git:", shutil.which("git"), " dot:", shutil.which("dot"), " MSYSTEM:", os.environ.get("MSYSTEM"))
print("HOME:", os.environ.get("HOME"), " TMP:", os.environ.get("TMP"), " TEMP:", os.environ.get("TEMP"))
git = shutil.which("git")
d = tempfile.mkdtemp()
open(os.path.join(d, "a.txt"), "w").write("x\n")
env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
       "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@x.invalid", "GIT_COMMITTER_NAME": "a",
       "GIT_COMMITTER_EMAIL": "a@x.invalid"}
probe("git --version", [git, "--version"])
probe("git init", [git, "-C", d, "init", "-q"], env=env)
probe("git add", [git, "-C", d, "add", "-A"], env=env)
probe("git commit", [git, "-C", d, "commit", "-q", "-m", "x"], env=env)
probe("git show", [git, "-c", "protocol.allow=never", "-C", d, "show", "HEAD:a.txt"], env=env)
if shutil.which("dot"):
    probe("dot -V", [shutil.which("dot"), "-V"])
probe("python -c pass", [sys.executable, "-c", "pass"])
probe("offline audit", [sys.executable, "tools/offline_audit.py", "--json", "--gui-seconds", "2"])
