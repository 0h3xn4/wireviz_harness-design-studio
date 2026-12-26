# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connector library: a folder of pure WireViz files, one entry for each connector in them.

An entry file `<name>.yml` holds `connectors:` with one or more connectors (their WireViz
attributes: type, subtype, pins, pinlabels, ...) and `connections:` with one set `- [J1]` for
each connector, so that upstream WireViz draws each connector of the file. The pin data of the
entry is in the sidecar `<name>.meta.yaml` next to it (the strict schema of `hds.meta`). An entry
file holds no other key: each one parses and renders with standard upstream WireViz.

The entry name is the file name without `.yml`; when a file holds more than one connector, each
connector is the entry `<name>:<connector>`.

What a save takes from the harness: the WireViz attributes of the connector, the sidecar data of
its pins, and the sidecar fields of the part (`PART_FIELDS`). The fields of one place in one
harness (the mating device and connector, the label, the ICD and the record of a check) stay in
the harness. An add gives the connector the next free name with the letters of its name in the
library (`J3` -> `J1`, `J2`, ...); a connector of a device gets `<DEVICE>_<CONNECTOR>` and its
mates, as `add_device` gives them (HF4-05).

Devices: an entry file with the connectors of one device (a board) is a device; the device name
is the file name (`OBC.yml` holds J1, J2, J101, J102, ...). The file stays pure WireViz; the
interface name of each connector (`connectors.<c>.interface`) and the function, direction, level
and description of each pin are in its sidecar. `add_device` adds the connectors of a device to
a harness in one call, each with the name `<DEVICE>_<CONNECTOR>` (`OBC_J101`) and the sidecar
`mates_device` and `mates_connector`; a name that is taken is an error and nothing is renamed.
The connectors that `config/library.json` `exclude` names (the interdeck connectors, for
example) are left out unless they are asked for; there is no built-in list. A device can come
from a table (`read_device_table`: CSV in UTF-8, or the first sheet of an `.ods` file), from the
connector parts of a KiCad netlist (`read_kicad_netlist`, `import_kicad`; a person ticks the
connectors that go off the board) or be made by hand; `save_device` writes it. An entry file with
no connector and no cable (`connectors: {}`) is a device with no ports yet (`Library.empty`): the
last port removed on the System tab leaves it so, and the block keeps its device (HF2-21).
`add_device` refuses it with a plain message; a device goes only in Devices….

    lib = load_library(folder)
    obc = find_device(lib, "OBC", exclude=library_exclude(config_dir))
    add_device(doc, obc)              # OBC_J101, OBC_J102, ... (not the excluded connectors)

Cables: an entry file can also hold `cables:` (pure WireViz: type, gauge, wirecount, colors or
color_code, pn, manufacturer, mpn, shield, ...), alone or next to connectors. Upstream WireViz
draws only the cables that a connection set uses, so the file holds one connection set
`- - W1: [1]` for each wire of the cable: a set with a cable and no connector is a wire with two
open ends, which WireViz accepts and draws. The sidecar of the entry holds the part data of each
wire (`CABLE_WIRE_FIELDS`). When a file holds more than one item (connectors and cables
together), each item is the entry `<name>:<ID>`. `add_cable` adds a cable with the next free
name `W<n>`; `save_cable` writes one. The WireViz attributes of one place in one harness
(`CABLE_PLACE_ATTRS`: the length and the wire labels) stay in the harness.

    w = add_cable(doc, lib.find_cable("EX_4core"))   # W3: a copy of the cable, no wires yet

`search_library` finds connectors, devices and cables by name or part number (WireViz `pn` and
`mpn`, sidecar `part_id`); the command `library list --search` and the Workbench use it.

**The modules** (roadmap R82), each built only on the ones before it: `reading` (the entries,
the devices, the search, the drift), `writing` (add, save and update in a harness),
`device_data` (the devices with their pin data and ports) and `device_import` (a device from a
table or a KiCad netlist). This package keeps every public name of them: import from
`hds.library`."""

from __future__ import annotations

from hds.library.device_data import (
    CONNECTOR_COLUMNS,
    DEVICE_ATTRS,
    DEVICE_COLUMNS,
    DEVICE_FIELDS,
    DEVICE_KEPT,
    DEVICE_PIN_FIELDS,
    NEEDED_COLUMNS,
    PLACE_PIN_FIELDS,
    PORT_PINS,
    DeviceConnector,
    DevicePin,
    add_device,
    add_device_port,
    device_connectors,
    device_doc,
    device_file,
    device_from_harness,
    edit_device_port,
    harnesses_using_device,
    is_last_port,
    merged_device,
    read_device,
    remove_device,
    remove_device_port,
    restore,
    restore_checked,
    save_device,
    snapshot,
)
from hds.library.device_import import (
    KICAD_EXPORT_HINT,
    KICAD_VERSIONS,
    MAX_NETLIST_BYTES,
    NO_SIGNAL_COLUMN,
    NOT_CONNECTED,
    TABLE_SUFFIXES,
    DeviceTableError,
    KicadBoard,
    KicadConnector,
    KicadError,
    KicadPin,
    import_device,
    import_kicad,
    kicad_default_selection,
    kicad_device_connectors,
    kicad_unticked_reason,
    net_function,
    net_functions,
    read_device_table,
    read_kicad_netlist,
)
from hds.library.reading import (
    CABLE_PLACE_ATTRS,
    CABLE_PREFIX,
    CABLE_WIRE_FIELDS,
    DEFAULT_PREFIX,
    ENTRY_SUFFIXES,
    KINDS,
    CableEntry,
    ChangedHere,
    Device,
    Library,
    LibraryEntry,
    LibraryError,
    LibraryItem,
    changed,
    check_name,
    check_new_entry,
    device_connector_name,
    devices,
    doc_side,
    drift,
    entry_device,
    entry_files,
    entry_hash,
    entry_sections,
    entry_side,
    find_device,
    is_excluded,
    load_library,
    part_numbers,
    prefix_of,
    read_entries,
    read_file,
    search_library,
)
from hds.library.writing import (
    MAX_ADD,
    add_cable,
    add_entries,
    add_entry,
    cable_doc,
    entry_doc,
    make_library,
    merge_entry,
    mergeable,
    next_entry_name,
    part_meta,
    record_saved_entry,
    save_cable,
    save_entry,
    update_entry,
)

__all__ = [
    "CABLE_PLACE_ATTRS",
    "CABLE_PREFIX",
    "CABLE_WIRE_FIELDS",
    "CONNECTOR_COLUMNS",
    "CableEntry",
    "ChangedHere",
    "DEFAULT_PREFIX",
    "DEVICE_ATTRS",
    "DEVICE_COLUMNS",
    "DEVICE_FIELDS",
    "DEVICE_KEPT",
    "DEVICE_PIN_FIELDS",
    "Device",
    "DeviceConnector",
    "DevicePin",
    "DeviceTableError",
    "ENTRY_SUFFIXES",
    "KICAD_EXPORT_HINT",
    "KICAD_VERSIONS",
    "KINDS",
    "KicadBoard",
    "KicadConnector",
    "KicadError",
    "KicadPin",
    "Library",
    "LibraryEntry",
    "LibraryError",
    "LibraryItem",
    "MAX_ADD",
    "MAX_NETLIST_BYTES",
    "NEEDED_COLUMNS",
    "NO_SIGNAL_COLUMN",
    "NOT_CONNECTED",
    "PLACE_PIN_FIELDS",
    "PORT_PINS",
    "TABLE_SUFFIXES",
    "add_cable",
    "add_device",
    "add_device_port",
    "add_entries",
    "add_entry",
    "cable_doc",
    "changed",
    "check_name",
    "check_new_entry",
    "device_connector_name",
    "device_connectors",
    "device_doc",
    "device_file",
    "device_from_harness",
    "devices",
    "doc_side",
    "drift",
    "edit_device_port",
    "entry_device",
    "entry_doc",
    "entry_files",
    "entry_hash",
    "entry_sections",
    "entry_side",
    "find_device",
    "harnesses_using_device",
    "import_device",
    "import_kicad",
    "is_excluded",
    "is_last_port",
    "kicad_default_selection",
    "kicad_device_connectors",
    "kicad_unticked_reason",
    "load_library",
    "make_library",
    "merge_entry",
    "mergeable",
    "merged_device",
    "net_function",
    "net_functions",
    "next_entry_name",
    "part_meta",
    "part_numbers",
    "prefix_of",
    "read_device",
    "read_device_table",
    "read_entries",
    "read_file",
    "read_kicad_netlist",
    "record_saved_entry",
    "remove_device",
    "remove_device_port",
    "restore",
    "restore_checked",
    "save_cable",
    "save_device",
    "save_entry",
    "search_library",
    "snapshot",
    "update_entry",
]
