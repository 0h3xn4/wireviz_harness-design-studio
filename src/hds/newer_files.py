# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The words for a file that a newer Harness Design Studio may have written (UPG-08).

hds reads its files strictly: an unknown key, an unknown field or a list where this version holds
one text is an error. A later version adds keys and lists, so in a mixed team the same error comes
from a file that is right for the colleague's newer seat. Without a word about that, the message
reads as "the file is wrong", and people delete the new key or undo the colleague's change. Each
such message therefore ends with `NEWER_HDS`, which says what to do instead.

Only the standard library; the lowest layer of hds."""

from __future__ import annotations

#: The sentence at the end of each message about an unknown key or field, or a list where this
#: version reads one text, in a file that hds reads (a sidecar, a library device, a config file,
#: the block diagram, a team standard).
NEWER_HDS = (
    "If a newer Harness Design Studio wrote this file, update HDS on this PC instead of changing "
    "the file."
)


def newer(message: str) -> str:
    """`message` with `NEWER_HDS` after it, once (a message that already ends with it stays)."""
    text = message.rstrip()
    if text.endswith(NEWER_HDS):
        return text
    if text and text[-1] not in ".!?":
        text += "."
    return f"{text} {NEWER_HDS}"


def says_newer(message: str) -> bool:
    """Whether `message` holds `NEWER_HDS`, so a window that shows it leaves out its own words
    that ask to fix the file."""
    return NEWER_HDS in message


def newer_if_unknown(message: str) -> str:
    """`message` with `NEWER_HDS` when it is about an unknown key or field (a check that returns
    its problem as a text, such as the families of `parts.json`), else `message`."""
    if "unknown key" in message or "unknown field" in message:
        return newer(message)
    return message


def newer_if_nested(message: str, value: object) -> str:
    """`message` with `NEWER_HDS` when `value`, where this version reads one text, a number or
    true or false, is a list or a mapping: a newer version may hold several values there (as
    6.41 did with the interface names of a connector), else `message`."""
    if isinstance(value, list | tuple | dict) or hasattr(value, "keys"):
        return newer(message)
    return message
