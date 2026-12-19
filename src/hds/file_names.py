# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Names that Windows keeps for a device: CON, PRN, AUX, NUL, COM1 to COM9 and LPT1 to LPT9, in any
case, also with an extension (`con.csv`). On Windows 10 such a file is the device itself; a project
made on Linux with one would not open on Windows. hds refuses them for every new file it writes
(`hds.files.check_new_file`) and at the places where a person types a name that becomes a file
or folder name (a library device, a new harness, a harness kind, a team standard).

Only the standard library; the lowest layer of hds."""

from __future__ import annotations

import re
from pathlib import Path

# Microsoft, "Naming Files, Paths, and Namespaces": CON, PRN, AUX, NUL, COM1 to COM9 and LPT1 to
# LPT9 (the superscript digits count too), in any case, also followed by an extension. On Windows
# 10 a file `con.csv` is the console: writing it writes to the screen (R107, R-BLD-43, R-BLD-44).
_DEVICE = re.compile(
    r"con|prn|aux|nul|com[1-9\u00b9\u00b2\u00b3]|lpt[1-9\u00b9\u00b2\u00b3]", re.IGNORECASE
)
DEVICE_NAMES_TEXT = "CON, PRN, AUX, NUL, COM1 to COM9 and LPT1 to LPT9"


def windows_device(name: str) -> str | None:
    """The device name (upper case) that the file name `name` stands for on Windows ("CON" for
    `con.yml` or `Con .txt`), None for an ordinary name (`console.yml`, `EX_AUX.yml`, `COM10`).
    Windows reads the part before the first dot, without the spaces at its end."""
    stem = Path(name).name.split(".")[0].rstrip(" ")
    return stem.upper() if _DEVICE.fullmatch(stem) else None


def device_name_message(name: str, file: str | None = None) -> str:
    """Why the name `name` cannot be used, in plain words, with a name to use instead. `file`:
    the file that the name becomes (`AUX.yml` for the library device `AUX`), when that is not
    `name` itself."""
    device = windows_device(file or name) or name
    head, dot, rest = name.partition(".")
    instead = f"{head.rstrip(' ')}_1{dot}{rest}"
    becomes = f" It becomes the file {file}, and" if file and file != name else ""
    return (
        f"{name} cannot be used as a name.{becomes} Windows keeps {device} for a device "
        f"(as it keeps {DEVICE_NAMES_TEXT}, also with an extension), so the file would not "
        f"open on Windows. Choose another name, for example {instead}."
    )
