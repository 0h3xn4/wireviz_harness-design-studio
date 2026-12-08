# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The offline audit on Windows 10/11 (64-bit).

The same audit as tools/offline_audit.py: each hds step (`hds export`, `hds drc`, `hds plan`, the
Workbench under QT_QPA_PLATFORM=offscreen) runs in its own Python process with an audit hook
(`sys.addaudithook`) that records and blocks every socket, name look-up, URL, browser start,
`os.startfile` and every program except Graphviz `dot.exe` and the exact version probe
`cmd /c "ver"` of the standard library (tools/offline_audit_allow.json), plus the static scan of
src/hds and src/wireviz. It uses no Linux-only call: there is no network namespace on Windows, so
the audit hook is the only barrier at run time.

Exit code: 0 clean, 1 a network attempt, 2 the audit is incomplete.

Usage: python tools/offline_audit_windows.py [--json] [--gui-seconds S] [--require-gui]
"""

from __future__ import annotations

import sys

from offline_audit import main


def run(argv: list[str] | None = None) -> int:
    if sys.platform != "win32":
        print(
            f"note: this is the Windows audit, running on {sys.platform} (same checks)",
            file=sys.stderr,
        )
    return main(argv, windows=True)


if __name__ == "__main__":
    sys.exit(run())
