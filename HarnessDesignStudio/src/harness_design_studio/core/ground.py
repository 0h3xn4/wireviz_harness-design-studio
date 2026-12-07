# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Ground equipment: the naming rule of sense pins and the electrical columns of a pin table
(design of 5.5.0, `docs/ait/DESIGN_5.5_GSE.md`, section 7.1, part D).

    SENSE_NAMES                   # (sense prefix, output prefix): SNS1+ senses OUT1+
    sensed_output("SNS1+")        # "OUT1+"; None for a name that is no sense pin
    sense_pairs(connector)        # (sense pin, its output pin or None) of one connector
    electrical_columns(connector) # the columns Role, Direction, Level, Current a table shows

The format stores no field that names the sense pin of an output (a format 6 question, section 11
of the design), so the pair is read from the pin names: a pin named `SNSn+` senses the pin
`OUTn+` of the same connector, `SNSn-` senses `OUTn-` (and `SNS+` senses `OUT+`). A pin is named
by its signal, else by its ID. A renamed pin is not paired; the rule `sense-far-end` then says so in
a note. Pure functions; nothing here changes the model.
"""

import re

from .model import Connector, Pin

# Each row: the prefix of a sense pin and the prefix of the output pin it senses. The number and
# the sign that follow must be the same on both (`SNS1+` and `OUT1+`). Compared without case.
SENSE_NAMES: tuple[tuple[str, str], ...] = (("SNS", "OUT"),)

_TAIL = re.compile(r"^(\d*)([+-])$")


def pin_name(pin: Pin) -> str:
    """The name of a pin as the templates write it: its signal, else its ID."""
    return (pin.signal or pin.id).strip()


def sensed_output(name: str) -> str | None:
    """The name of the output pin that a pin of this name senses (in the case of `SENSE_NAMES`),
    or None when the name is not that of a sense pin."""
    folded = name.strip().upper()
    for sense, out in SENSE_NAMES:
        if folded.startswith(sense.upper()):
            m = _TAIL.match(folded[len(sense) :])
            if m is not None:
                return f"{out}{m.group(1)}{m.group(2)}"
    return None


def is_sense_name(name: str) -> bool:
    return sensed_output(name) is not None


def sense_pairs(connector: Connector) -> list[tuple[Pin, Pin | None]]:
    """Each sense pin of a connector with the output pin it senses on the same connector (None when
    no pin of the connector has that name), in the order of the connector's pins."""
    by_name = {pin_name(p).upper(): p for p in connector.pins}
    out: list[tuple[Pin, Pin | None]] = []
    for p in connector.pins:
        target = sensed_output(pin_name(p))
        if target is not None:
            out.append((p, by_name.get(target.upper())))
    return out


# The electrical columns of a pin table, in the order they are shown (section 7.1): each is shown
# for a connector where at least one pin has a value in it.
ELECTRICAL_COLUMNS: tuple[str, ...] = ("role", "direction", "level", "current_a")


def electrical_columns(connector: Connector) -> tuple[str, ...]:
    """The keys of `ELECTRICAL_COLUMNS` that a pin table shows for the connector: those where a pin
    of it has a value (a role, a direction, a level word, a current), so a supply from a template
    shows its polarity and a plain connector keeps the short table."""

    def has(p: Pin, key: str) -> bool:
        value = getattr(p, key)
        return value is not None and (not isinstance(value, str) or bool(value.strip()))

    return tuple(k for k in ELECTRICAL_COLUMNS if any(has(p, k) for p in connector.pins))


__all__ = [
    "ELECTRICAL_COLUMNS",
    "SENSE_NAMES",
    "electrical_columns",
    "is_sense_name",
    "pin_name",
    "sense_pairs",
    "sensed_output",
]
