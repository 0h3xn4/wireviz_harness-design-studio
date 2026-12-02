# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Commands that bring outside data into a project (config, import-parts, import-lengths,
import-build-data, import-netlist, import-pinout), `imports` (what each import read and whether its
source changed) and one that writes a device's pinout out (export-pinout)."""

import argparse
import sys
from pathlib import Path
from typing import Any

from harness_design_studio.cli import blocked_text
from harness_design_studio.cli.jsonout import Report, add_json_flag
from harness_design_studio.core import (
    configcheck,
    edit,
    records,
    review,
    signal_map,
    standard_profiles,
)
from harness_design_studio.core.build_data_import import plan_build_data_import
from harness_design_studio.core.commands import History, Op, SetConfig
from harness_design_studio.core.errors import HarnessError, TransactionError
from harness_design_studio.core.generate.lengths import LENGTH_UNITS_M, plan_length_import
from harness_design_studio.core.generation_status import generation_status
from harness_design_studio.core.import_record import (
    CHANGED,
    RECORDS_FILE,
    ImportReport,
    check_sources,
    record_ops,
)
from harness_design_studio.core.import_reports import (
    ampacity_report,
    build_data_report,
    lengths_report,
    library_file_report,
    netlist_report,
    parts_report,
    pinout_report,
)
from harness_design_studio.core.imports import ImportError_, read_table, read_table_sheet
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.io.saver import save_project
from harness_design_studio.core.library_import import (
    MASS_UNITS_G,
    describe_library,
    guess_mapping,
    library_ops,
    plan_parts_import,
)
from harness_design_studio.core.model import Project

COMMANDS = (
    "config", "library", "import-parts", "import-lengths", "import-netlist", "import-pinout",
    "export-pinout", "export-devices", "import-devices", "import-build-data", "import-interfaces", "import-connections",
    "export-subsystem", "import-subsystem", "imports",
)  # fmt: skip
UNITS = LENGTH_UNITS_M  # metres in one unit: mm, cm, m, in, ft
PINOUT_FORMATS = (".csv", ".tsv", ".xlsx")


def _missing_folder(file: Path) -> str:
    """The error text when the folder of a file to write does not exist (none is made), else ''."""
    if file.parent.is_dir():
        return ""
    return f"error: the folder {file.parent} does not exist; make it first or choose another place."


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    c = sub.add_parser(
        "config",
        help="list missing or invalid engineering values; optionally load an ampacity table",
        description="Hand-over checklist for the engineering values (derating, grounding, test limits ...). Exit 1 while something is missing or invalid.",
    )
    c.add_argument("project", type=Path)
    c.add_argument(
        "--ampacity-csv",
        type=Path,
        default=None,
        help="CSV with a gauge column and an amperes column; sets derating.ampacity_a_by_awg",
    )
    c.add_argument(
        "--counterparts",
        default=None,
        metavar="WORDS",
        help="the words that are the two ends of one line, for the link review and the pairing, "
        "for example 'TX=RX, MOSI=MISO' (sets naming.signal_counterparts); 'default' goes back "
        "to the table the tool ships with, 'none' pairs equal names only",
    )
    c.add_argument(
        "--distinct-roles",
        choices=("on", "off"),
        default=None,
        help="on: a release needs an author, a checker and a person who releases that are three "
        "different people, a date that is not earlier than the project's change log and not "
        "more than a day ahead; every name is typed (sets "
        "naming.release_distinct_roles); off: the setting is taken out again (the default)",
    )
    c.add_argument(
        "--review-checklist",
        default=None,
        metavar="FILE",
        help="set the project's review checklist from the list items of a text or Markdown file "
        "(UTF-8, at most 64 KiB; the file design-review-checklist.md of `templates` is one): each "
        "list item is a point, or, in a file without list items, each line that is not empty and "
        "is not a heading; sets naming.review_checklist (at most 100 points of 1 to 300 "
        "characters, each once); 'none' takes the checklist out",
    )
    c.add_argument(
        "--far-device-names",
        choices=("on", "off"),
        default=None,
        help="on: a pin or port name that names a device of the project by its ID (TTC1_TX+, "
        "TTC1_PPS) belongs to the interface or the connection to that device: Generate gives an "
        "interface the port named after the device at its other end, and the pairing of a "
        "connection reads the other device's name off a pin name (sets "
        "naming.far_device_names); off: the setting is taken out again (the default)",
    )
    c.add_argument(
        "--signal-map",
        default=None,
        metavar="FILE",
        help="set the project's signal map from a file of pairs of a team's signal name and the "
        "signal name of an interface type, read as import-netlist --signal-map FILE reads it (a "
        "CSV of two columns with an optional heading row, or a JSON object; the file "
        "signal-map.csv of `templates` is one): import-pinout and import-netlist then write the "
        "type's name, also inside a port (TTC1_TXP becomes TTC1_TX+); sets naming.signal_map (at "
        "most 1000 names of 1 to 200 characters, none mapped to itself, no signal name that is "
        "also a team name); 'none' takes the map out",
    )
    c.add_argument(
        "--apply-profile",
        default=None,
        metavar="NAME",
        help="fill the unset values from a standard profile (ecss-q-st-30-11c, ecss-e-st-20-07c); "
        "values you already set are kept; the files stay placeholders until you review them",
    )
    c.add_argument(
        "--reviewed",
        default=None,
        metavar="FILES",
        help='mark configuration files as reviewed ("placeholder": false), for example '
        "'derating,emc' or 'all' (every file that is a placeholder now): your statement that a "
        "person checked the values; a release then needs no --accept-placeholders for them",
    )
    c.add_argument(
        "--placeholder",
        default=None,
        metavar="FILES",
        help='mark configuration files as placeholders again ("placeholder": true), for example '
        "'derating'",
    )
    add_json_flag(c)
    lib = sub.add_parser(
        "library",
        help="show or set where the parts library comes from (name, version, source, date)",
        description="Without options: print the library's name, version, source and date. With options: record them. The date is the date of the data (YYYY-MM-DD) and is entered by you; the tool never reads the clock into a project.",
    )
    lib.add_argument("project", type=Path)
    _library_options(lib)
    add_json_flag(lib)
    pp = sub.add_parser(
        "import-parts",
        help="import an approved-parts list (CSV, TSV, JSON or XLSX; also an InvenTree export)",
        description="Import parts with their approval status. Say what the approval values in your list mean; unknown values are rejected, never guessed. A column headed with the name of a rating (contact_current_a, rated_voltage_v, dielectric_withstand_v, max_temp_c, mating_cycles, shield_insulated, conductive_finish) is read into the ratings of the part. Masses are read in grams unless --mass-unit says another unit. A column Depth (mm) (or Depth, Connector depth) gives a connector or backshell part its depth in millimetres, which is taken off the wires at a cable connector measured to its face. A row whose category is not a harness category (a resistor, a screw, a circuit board in an InvenTree export) is left out and listed, not counted as an error; a category path such as Connectors/Contacts is read by its deepest step (contact). One row with an error stops the import and nothing is changed, unless --skip-bad-rows imports the good rows and lists the others. The import says which columns it read and which it left out, and records the file (name, SHA-256, rows, columns, conversions) in imports/records.json; see `harness-design-studio imports`.",
    )
    pp.add_argument("project", type=Path)
    pp.add_argument("file", type=Path)
    pp.add_argument(
        "--approved",
        action="append",
        default=[],
        help="a value of the approval column that means approved (repeat)",
    )
    pp.add_argument(
        "--pending", action="append", default=[], help="a value that means not decided yet (repeat)"
    )
    pp.add_argument(
        "--rejected", action="append", default=[], help="a value that means not approved (repeat)"
    )
    pp.add_argument(
        "--category",
        default=None,
        help="category for rows that have none (connector, contact, backshell, wire, sleeving, label)",
    )
    pp.add_argument(
        "--mass-unit",
        choices=list(MASS_UNITS_G),
        default=None,
        help="unit of the mass columns (mass per metre: this unit per metre); default g, "
        "the unit the columns have always been read in",
    )
    pp.add_argument("--dry-run", action="store_true", help="show the preview only")
    pp.add_argument("--skip-bad-rows", action="store_true", help="import the good rows and list the others")  # fmt: skip
    _library_options(pp)
    add_json_flag(pp)
    nn = sub.add_parser(
        "import-netlist",
        help="read device connector pinouts from a KiCad netlist",
        description="Create or update the box connectors of one device from a KiCad netlist (the .net file the schematic editor exports, or kicad-cli sch export netlist; S-expression and XML both work). Pins get fixed signals; generation connects interfaces to the pin of the same name. The import record keeps the design source of the netlist (the name of the schematic file) and the KiCad pin type of every pin, and says which parts of the components it did not import. A name that --signal-map does not hold is read against the project's signal map (config --signal-map; none by default), also inside a port (TTC1_TXP becomes TTC1_TX+); each rename is listed and kept in the import record. The user guide has a chapter on it.",
    )
    nn.add_argument("project", type=Path)
    nn.add_argument("netlist", type=Path)
    nn.add_argument(
        "--device",
        "--unit",
        dest="unit",
        metavar="DEVICE",
        required=True,
        help="the device these connectors belong to, for example OBC1 (--unit is the older name)",
    )
    nn.add_argument(
        "--ref",
        action="append",
        default=[],
        help="reference of a connector in the netlist, for example J1 (repeat; default: every component starting with --prefix)",
    )
    nn.add_argument(
        "--prefix", default="J", help="reference prefix that marks connectors (default J)"
    )
    nn.add_argument(
        "--connector",
        action="append",
        default=[],
        metavar="REF=ID",
        help="connector ID for a reference, for example J1=OBC1-J01 (default: the symbol field HarnessConnector, else <device>-<ref>)",
    )
    nn.add_argument(
        "--part",
        action="append",
        default=[],
        metavar="REF=PART",
        help="library part for a new connector (default: the symbol field HarnessPart, or the existing connector's part)",
    )
    nn.add_argument(
        "--signal-map",
        action="append",
        default=[],
        metavar="NAME=SIGNAL|FILE",
        help="translate a KiCad net name to an interface signal name (repeatable), or a CSV (net name, signal) or JSON object file of such pairs; whole names only, and a name given here wins over the project's signal map",
    )
    nn.add_argument(
        "--pin-function",
        action="store_true",
        help="use the pin names of the symbol instead of the net names as signals",
    )
    nn.add_argument(
        "--pin-direction",
        action="store_true",
        help="also set the direction of a pin that has none from the KiCad pin type "
        "(input, output, bidirectional; other types set nothing)",
    )
    nn.add_argument("--dry-run", action="store_true")
    add_json_flag(nn)
    pn = sub.add_parser(
        "import-pinout",
        help="import a device's pinout from a spreadsheet (CSV or XLSX)",
        description="Create or update the box connectors of one device from a table: one row per pin with the connector, the pin, the signal, whether the device fixes it, a contact size and a termination. Columns are matched by their headings (Connector, Pin, Signal, Mode or Fixed, Contact size, Termination, Function, Direction, Level, Part, Gender, Port, Source, Source version, Source link, Pin row); a Port column writes the port into the signal name (RS422_2 and TX+ give RS422_2_TX+), and the preview lists the ports of each connector; columns the project cannot store, such as remarks or a voltage, are named in a warning and left out. The sheets of the harness plan are read in their own words: a Function column without a Signal column is the signal and Description is the function; the Direction words PWR, PWR-RET, GND, SGND, SHIELD and SPARE set the role of the pin, IN, OUT and IN/OUT its direction, and any other word (TEST) sets neither and is listed in the import record; a Pinout column is read as the pin with --column pin=Pinout. Source (also ICD), Source version and Source link say where the pinout of a connector comes from; its rows give one value. A Pin row column (also Row or Contact row) gives the row of each pin on the face of its connector, a whole number from 1, the pins of a row in the order of the lines (an empty cell: in no row); when the rows differ from the ones the connector has, they become its own rows (pin-rows shows them, and pin-rows --to-part gives them to its part), and a sheet without the column changes no rows. A Current column (also Current (A), Pin current, Max current; Current (mA) in milliamperes) gives the current through the contact of each pin from the ICD: a number, or a number followed by A or mA, above 0 and at most 1000 A; an empty cell states none, and each value read in mA is listed in the import record. The project's signal map (config --signal-map; none by default) renames a team's name in the Signal or Function cell before the port is written into it, also inside a port (TTC1_TXP becomes TTC1_TX+); each rename is listed and kept in the import record. A row with a problem stops the whole import; nothing is changed then. A new connector needs a library part (a Part column, --part J1=PART or --default-part). The user guide has a chapter on it.",
    )
    pn.add_argument("project", type=Path)
    pn.add_argument("file", type=Path)
    pn.add_argument(
        "--device",
        "--unit",
        dest="unit",
        metavar="DEVICE",
        required=True,
        help="the device the connectors belong to, for example GYRO1 (--unit is the older name)",
    )
    pn.add_argument(
        "--new-device",
        default=None,
        metavar="NAME",
        help="create the device with this name when it does not exist",
    )
    pn.add_argument(
        "--subsystem", default=None, help="subsystem of a new device (default: the most used one)"
    )
    pn.add_argument(
        "--part",
        action="append",
        default=[],
        metavar="REF=PART",
        help="library part for a new connector, for example J1=MY-HD-9-F (repeat)",
    )
    pn.add_argument(
        "--default-part", default=None, help="library part for new connectors that have none"
    )
    pn.add_argument(
        "--gender",
        choices=["male", "female"],
        default=None,
        help="gender of new connectors (default: the part's)",
    )
    pn.add_argument(
        "--connector",
        default=None,
        help="connector for rows of a table that has no Connector column (default J01)",
    )
    pn.add_argument(
        "--column",
        action="append",
        default=[],
        metavar="FIELD=HEADING",
        help="use this column for a field when the headings are not recognised, for example pin=Contact or port=Channel (repeat)",
    )
    pn.add_argument(
        "--replace",
        action="store_true",
        help="drop the pins of an existing connector that the table does not name (default: keep them)",
    )
    pn.add_argument("--dry-run", action="store_true", help="show the preview only")
    add_json_flag(pn)
    xp = sub.add_parser(
        "export-pinout",
        help="write one device's pinout as CSV, TSV or XLSX",
        description="Write the rows of system/box_pinouts.csv that belong to one device (connector, pin, signal, interface, wires, spare) to a file, or to the screen as CSV, with the column Pin row while a connector of the device has a row layout, the column Current (A) while a pin of the device has a current, and the columns Level, Source, Source version and Source link while a pin or a connector of the device has a value for them. The format follows the file name (.csv, .tsv or .xlsx; another ending is refused). The rows are the ones export writes, so the file compares with an interface control document, and import-pinout reads the file back.",
    )
    xp.add_argument("project", type=Path)
    xp.add_argument(
        "--device",
        "--unit",
        dest="unit",
        metavar="DEVICE",
        required=True,
        help="the device to write, for example GYRO1 (--unit is the older name)",
    )
    xp.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="the file to write (default: CSV on the screen)",
    )
    add_json_flag(xp)
    xd = sub.add_parser(
        "export-devices",
        help="save devices with their connectors and pinouts to a device library file",
        description="Write one or more devices, their box connectors with every pin (signal, function, contact size, termination), and the parts and interface types they name to a device library file (JSON). A file that exists is added to and the other devices in it stay. A device with the same ID in the file that differs is NOT replaced unless you say --replace; a part never gets a lower approval than the file has. What generation allocated in this project does not travel. The folder of the file must exist.",
    )
    xd.add_argument("project", type=Path)
    xd.add_argument("file", type=Path, help="the device library file to write or add to")
    xd.add_argument(
        "--device",
        "--unit",
        dest="unit",
        metavar="DEVICE",
        action="append",
        required=True,
        help="a device to save, for example GYRO1 (repeat for more; --unit is the older name)",
    )
    xd.add_argument(
        "--replace",
        action="store_true",
        help="replace a device of the same ID in the file that differs (without it that is refused)",
    )
    add_json_flag(xd)
    idv = sub.add_parser(
        "import-devices",
        help="add devices from a device library file to the project",
        description="Add the devices of a device library file with their connectors, pinouts, parts and interface types. A device never replaces one of the project: a taken ID gets the next free one (GYRO1 becomes GYRO1-2). Parts and interface types the project already has are kept as they are. Use --list to see what the file holds.",
    )
    idv.add_argument("project", type=Path)
    idv.add_argument("file", type=Path)
    idv.add_argument(
        "--device",
        "--unit",
        dest="unit",
        metavar="DEVICE",
        action="append",
        default=[],
        help="a device of the file to add (repeat; default: all; --unit is the older name)",
    )
    idv.add_argument("--list", action="store_true", help="list the devices of the file and stop")
    idv.add_argument("--dry-run", action="store_true", help="show the preview only")
    add_json_flag(idv)
    xs = sub.add_parser(
        "export-subsystem",
        help="save devices and the connections between them as a subsystem library file",
        description="Write devices with their connectors and pinouts, and the connections between them, to a subsystem library file (JSON), so the set can be added to another project in one step. A connection with an end on a device that is not chosen is left out. A file that exists is never replaced unless you say --replace. The folder of the file must exist.",
    )
    xs.add_argument("project", type=Path)
    xs.add_argument("file", type=Path, help="the subsystem library file to write")
    xs.add_argument(
        "--device",
        "--unit",
        dest="unit",
        metavar="DEVICE",
        action="append",
        required=True,
        help="a device of the subsystem, for example OBC1 (repeat for more; --unit is the older name)",
    )
    xs.add_argument("--name", required=True, help="the name of the subsystem")
    xs.add_argument("--description", default="", help="what the subsystem is (optional)")
    xs.add_argument("--notes", default="", help="notes for whoever adds it (optional)")
    xs.add_argument("--replace", action="store_true", help="replace the file when it exists")
    add_json_flag(xs)
    isub = sub.add_parser(
        "import-subsystem",
        help="add a subsystem (devices and their connections) from a subsystem library file",
        description="Add the devices of a subsystem library file with their connectors and pinouts, and the connections between them, as one step. The subsystem of every added device becomes the name of the subsystem. Nothing of the project is replaced: a taken device ID gets the next free one (OBC1 becomes OBC1-2) and the connections follow. It is all or nothing: when one device or connection cannot be added, nothing is. Use --show to see what the file holds.",
    )
    isub.add_argument("project", type=Path)
    isub.add_argument("file", type=Path)
    isub.add_argument("--show", action="store_true", help="show what the file holds and stop")
    isub.add_argument("--dry-run", action="store_true", help="show the preview only")
    add_json_flag(isub)
    ll = sub.add_parser(
        "import-lengths",
        help="import routing segment lengths (CSV or XLSX: harness, segment, length, in this order)",
        description="Import segment lengths, for example exported from the mechanical CAD. The columns are read by position (harness, segment, length), not by their headings. Numbers are written with a point (12.5) or, in a quoted cell, a decimal comma (12,5). The unit of the length column is millimetres unless --unit says another. The command echoes what it did: the unit, and for every row `row N: OK HARNESS / SEGMENT: READ UNIT = STORED m` (the value as written, the unit it was read in, the metres that were stored); a row that is dropped says why (`row N: ERROR reason`); a column that is not read is named in a warning. The file (name, SHA-256, rows, the conversions) is recorded in imports/records.json.",
    )
    ll.add_argument("project", type=Path)
    ll.add_argument("file", type=Path)
    ll.add_argument(
        "--unit",
        choices=list(UNITS),
        default=None,
        help="unit of the length column (default mm, the unit it has always been read in; the "
        "echo says whether the unit was given or assumed)",
    )
    ll.add_argument("--dry-run", action="store_true")
    add_json_flag(ll)
    bd = sub.add_parser(
        "import-build-data",
        help="import strip lengths, pin contacts, accessories, crimp tools, cable ends or shield ends (CSV, TSV, JSON or XLSX; read by their headings)",
        description="Import the build data of a technician from a table. The kind is told by the column headings (any case; other columns are ignored): strip lengths (Wire, Strip A (mm), Strip B (mm); Harness is optional while the wire ID is unique), pin contacts (Harness, Connector, Pin, Contact; Tool is optional and sets the crimp tool of that contact part), accessories (Harness, Kind, Part, Target, Position, Length (mm), Quantity, Note; ID is optional, else they are numbered ACC-001 ...) part tools (Part, Tool) cable ends (Connector, Lengths to: face, rear or project, the project's setting model.length_reference; Harness is optional while the connector ID is unique) or shield ends (Shield group, End: A or B, Pin and/or Backshell: the pin of the cable connector at that end a pigtail lands on, the backshell accessory on it; Harness is optional while the group ID is unique). An empty cell leaves the value as it is. A pin of a harness made by Generate takes its contact from the device's pin (Devices tab) and refuses the row. The preview lists every row; a row with a problem stops the whole import and nothing is changed. Templates: strip-lengths.csv, pin-contacts.csv and accessories.csv (harness-design-studio templates FOLDER).",
    )
    bd.add_argument("project", type=Path)
    bd.add_argument("file", type=Path)
    bd.add_argument(
        "--unit",
        choices=list(UNITS),
        default=None,
        help="unit of the strip and accessory lengths (default mm, the unit they have always been "
        "read in; they are stored in millimetres)",
    )
    bd.add_argument("--dry-run", action="store_true", help="show the preview only")
    add_json_flag(bd)
    ii = sub.add_parser(
        "import-interfaces",
        help="import interfaces between devices from a table (CSV, TSV, JSON or XLSX; read by their headings)",
        description="Add interfaces from a table, as the import wizard of the app does. The columns "
        "are found by their headings (any case): Interface ID, Interface type, From device, To "
        "device, and the optional Redundancy (nominal, redundant or none); also the short names "
        "ID, Type, From, To. Optional too: Max current (A) (or Current; Max current (mA) in "
        "milliamperes; a cell may name its unit, 2 A or 500 mA) and Voltage (V) (28 or 28 V), "
        "the values the ICD states for the interface; a value that is not a number above 0 "
        "refuses its row, and a current read in mA is listed as converted. A file without these headings is refused: the command never takes a "
        "column by its position. Every row is checked (a free ID, a known type, two devices that "
        "exist and differ) and echoed. By default a row with a problem stops the import and "
        "nothing is changed; --skip-bad-rows imports the good rows and lists the others. An "
        "interface ID in use is refused: the import adds, it never changes. The import is "
        "recorded (imports/records.json, kind interfaces). Template: interfaces.csv "
        "(harness-design-studio templates FOLDER).",
    )
    ii.add_argument("project", type=Path)
    ii.add_argument("file", type=Path)
    ii.add_argument("--skip-bad-rows", action="store_true", help="import the good rows and list the others")  # fmt: skip
    ii.add_argument("--dry-run", action="store_true", help="show the preview only")
    add_json_flag(ii)
    ic = sub.add_parser(
        "import-connections",
        help="import connections between device connectors from a table, one row per pair (and their harnesses with --create-harness)",
        description="Add connections between the connectors of devices of the project, as the Link "
        "window does. One row is one pair; the columns are found by their headings (any case): "
        "From connector, From pin, To connector, To pin, and the optional Connection (a name). "
        "The rows of one pair of connectors (and one name) are one connection, so a pin may stand "
        "in several rows (a junction or a parallel pair). --create-harness also makes the harness "
        "of each connection, as Create harness does; a connection with a junction needs "
        "--splice-part PART (a part of category splice). All or nothing: a row with a problem "
        "stops the import and nothing is changed. There is no import record. A harness drawn by "
        "hand, its wires, splices, loose ends and joins stay edits of the app.",
    )
    ic.add_argument("project", type=Path)
    ic.add_argument("file", type=Path)
    ic.add_argument("--create-harness", action="store_true", help="also make the harness of each connection")  # fmt: skip
    ic.add_argument("--splice-part", default=None, metavar="PART", help="the splice part of a junction (with --create-harness)")  # fmt: skip
    ic.add_argument("--dry-run", action="store_true", help="show the preview only")
    add_json_flag(ic)
    im = sub.add_parser(
        "imports",
        help="list what each import read, and whether its source file has changed since",
        description="List the import records of a project (imports/records.json): for every import the kind, the source file name, the number of rows read, dropped and converted, the unit, and a short SHA-256. A source that can be reached (its path inside the project folder, or a file you name with --source; the file of a device record is looked for in the project's device libraries, those of its device-libraries.json or of --library) is compared with the recorded SHA-256 and marked `source changed` when it differs; the other sources are marked `not checked (no path)` or `source not found`. The record holds no time and no absolute path. With --json the records and their status are printed as one JSON document. With --check the command ends with 1 when a source has changed, so a build can stop on it.",
    )
    im.add_argument("project", type=Path)
    im.add_argument(
        "--source",
        action="append",
        default=[],
        type=Path,
        metavar="FILE",
        help="a file to compare with the record of the same file name, for a source outside the project folder",
    )
    im.add_argument(
        "--library",
        action="append",
        default=[],
        type=Path,
        metavar="FOLDER",
        help="a device library folder to use instead of the project's device-libraries.json "
        "(repeat for more)",
    )
    add_json_flag(im)
    im.add_argument(
        "--check", action="store_true", help="end with exit code 1 when a source has changed"
    )


def _library_options(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--library-name", dest="library_name", default=None, help="name of the parts library"
    )
    p.add_argument(
        "--library-version", dest="library_version", default=None, help="version of the parts data"
    )
    p.add_argument(
        "--library-source",
        dest="library_source",
        default=None,
        help="where the data comes from (default for import-parts: the file name and its SHA-256)",
    )  # noqa: E501
    p.add_argument(
        "--library-date",
        dest="library_date",
        default=None,
        metavar="YYYY-MM-DD",
        help="date of the data",
    )


def run(args: argparse.Namespace) -> int:
    rep = Report(args.json)
    code = _run(args, rep)
    if "import" in rep.doc:  # what the import read comes last, after the command's own keys
        rep.doc["import"] = rep.doc.pop("import")
    return rep.finish(code)


def _run(args: argparse.Namespace, rep: Report) -> int:
    try:
        project = load_project(args.project).project
        if project.read_only and _changes_project(args):
            print(
                "error: this project is read-only (saved by a newer tool version).", file=sys.stderr
            )
            return 2
        if args.command == "config":
            return _config(project, args, rep)
        if args.command == "library":
            return _library(project, args, rep)
        if args.command == "imports":
            return _imports(project, args, rep)
        if args.command == "export-pinout":
            return _export_pinout(project, args, rep)
        if args.command == "export-devices":
            return _export_devices(project, args, rep)
        if args.command == "export-subsystem":
            return _export_subsystem(project, args, rep)
        if project.read_only:
            print(
                "error: this project is read-only (saved by a newer tool version).", file=sys.stderr
            )
            return 2
        if args.command == "import-netlist":
            return _netlist(project, args, rep)
        if args.command == "import-devices":
            return _import_devices(project, args, rep)
        if args.command == "import-subsystem":
            return _import_subsystem(project, args, rep)
        if args.command == "import-pinout":
            from harness_design_studio.core.pinout_import import read_pinout_table

            table, sheet = read_pinout_table(args.file)
        else:
            table, sheet = read_table_sheet(args.file)
        if sheet is not None:
            rep.say(f"Reading sheet '{sheet}' (the first visible sheet of the workbook).")
        if args.command == "import-parts":
            return _parts(project, table, args, rep, sheet)
        if args.command == "import-pinout":
            return _pinout(project, table, args, rep, sheet)
        if args.command == "import-build-data":
            return _build_data(project, table, args, rep, sheet)
        if args.command == "import-interfaces":
            return _interfaces(project, table, args, rep, sheet)
        if args.command == "import-connections":
            return _connections(project, table, args, rep)
        return _lengths(project, table, args, rep, sheet)
    except TransactionError as exc:  # blocked (for example by a release), not misused
        print(blocked_text(exc), file=sys.stderr)
        return 1
    except (HarnessError, ImportError_) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _changes_project(args: argparse.Namespace) -> bool:
    """Whether `config` or `library` was asked to change something (not only to report)."""
    if args.command == "config":
        return (
            args.ampacity_csv is not None
            or args.apply_profile is not None
            or args.counterparts is not None
            or args.distinct_roles is not None
            or args.review_checklist is not None
            or args.far_device_names is not None
            or args.signal_map is not None
            or args.reviewed is not None
            or args.placeholder is not None
        )
    if args.command == "library":
        return any(
            getattr(args, k, None) is not None
            for k in ("library_name", "library_version", "library_source", "library_date")
        )
    return False


def _would_be_blocked(project, label: str, ops: list[Op], rep: Report) -> bool:  # type: ignore[no-untyped-def]
    """Dry runs ask the same question as the real run: would the change be refused (a released
    harness, a release record, an inconsistent result)? It is tried on a copy and then dropped."""
    try:
        History(edit.clone_with(project, [])).execute(label, ops)
    except TransactionError as exc:
        print(blocked_text(exc), file=sys.stderr)
        rep.say("Dry run: this import would be blocked. Nothing was changed.")
        return True
    return False


def _echo(report: ImportReport, rep: Report, document: bool = True, **kwargs: object) -> None:
    """Say what the import read, which columns it left out and which unit it used."""
    for line in report.lines(**kwargs):  # type: ignore[arg-type]
        rep.say(line)
    if rep.as_json and document:  # the same facts as data: the record, and whether it was written
        rep.put(**{"import": {**report.record().model_dump(mode="json"), "record_written": False}})


def _record(project, report: ImportReport, rep: Report) -> list[Op]:  # type: ignore[no-untyped-def]
    """The operation that stores the import record: none when the project holds it already, and
    none (with a note) in the unlikely case that the record cannot be made."""
    try:
        return record_ops(project, report.record())
    except ValueError as exc:  # a pydantic ValidationError: never let the record stop an import
        rep.say(f"note: the import record could not be made ({str(exc).splitlines()[0][:100]}).")
        return []


def _recorded(report: ImportReport, written: list[Op], rep: Report) -> None:
    """Say that the record was written; the document of the command carries the report either way."""
    if written:
        rep.say(f"Import record: {report.record_id} written to {RECORDS_FILE}.")
        if "import" in rep.doc:
            rep.doc["import"]["record_written"] = True


def _config(project, args: argparse.Namespace, rep: Report) -> int:  # type: ignore[no-untyped-def]
    changes: list[str] = []

    def note(text: str) -> None:
        rep.say(text)
        changes.append(text)

    if args.ampacity_csv is not None:
        raw = read_table_raw(args.ampacity_csv)
        table, problems = configcheck.plan_ampacity_import(raw)
        report = ampacity_report(args.ampacity_csv, args.project, raw)
        _echo(report, rep, document=False)  # the document of `config` has its own keys
        if problems:
            for p in problems:
                print(f"error: {p}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        cfg = configcheck.with_value(project.config["derating"], "ampacity_a_by_awg", table)
        written = _record(project, report, rep)
        History(project).execute("Load ampacity table", [SetConfig(cfg), *written])
        invalid = [
            i for i in configcheck.validate(project) if i.object_id == "derating.ampacity_a_by_awg"
        ]
        if invalid:
            print(f"error: {invalid[0].message}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        save_project(project, args.project)
        note(
            f"Loaded {len(table)} gauges into config/derating.json. Review it, then mark it reviewed when the file is complete: `harness-design-studio config DIR --reviewed derating`."
        )
        _recorded(report, written, rep)
    if args.counterparts is not None:
        words = configcheck.plan_set_counterparts(project, args.counterparts)
        if not words.ok:
            print(f"error: {words.error}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        History(project).execute("Set counterpart words", words.ops)
        save_project(project, args.project)
        n = len(words.value) if isinstance(words.value, list) else 0
        note(
            "Counterpart words: the table the tool ships with is used again."
            if words.value is None
            else f"Counterpart words: {n} pair{'s' if n != 1 else ''} set in config/naming.json."
        )
    if args.distinct_roles is not None:
        roles_plan = configcheck.plan_set_distinct_roles(project, args.distinct_roles)
        if not roles_plan.ok:
            print(f"error: {roles_plan.error}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        History(project).execute("Set different people in a release", roles_plan.ops)
        save_project(project, args.project)
        note(
            "Different people in a release: on (config/naming.json, release_distinct_roles)."
            if roles_plan.value
            else "Different people in a release: off (the setting is taken out of config/naming.json)."
        )
    if args.review_checklist is not None:
        given = _checklist_points(args.review_checklist)
        if isinstance(given, str):
            print(f"error: {given}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        checklist = configcheck.plan_set_checklist(project, given)
        if not checklist.ok:
            print(f"error: {checklist.error}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        if checklist.ops:
            History(project).execute("Set the review checklist", checklist.ops)
            save_project(project, args.project)
        listed = review.points(project)
        note(
            "Review checklist: none (the key is taken out of config/naming.json)."
            if not listed
            else f"Review checklist: {len(listed)} point{'s' if len(listed) != 1 else ''} in "
            f"config/naming.json (list {review.list_hash(listed)})."
        )
    if args.far_device_names is not None:
        far = configcheck.plan_set_far_device_names(project, args.far_device_names)
        if not far.ok:
            print(f"error: {far.error}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        if far.ops:
            was_current = generation_status(project) == "current"
            History(project).execute("Set signal names name the far device", far.ops)
            save_project(project, args.project)
            if was_current and generation_status(project) == "stale":
                note(
                    "Generate reads this setting, so the harness plans are now out of date. Run "
                    "`harness-design-studio generate` again, then export again."
                )
        note(
            "Signal names name the far device: on (config/naming.json, far_device_names)."
            if far.value
            else "Signal names name the far device: off (the setting is taken out of "
            "config/naming.json)."
        )
    if args.signal_map is not None:
        pairs = _signal_map_given(args.signal_map)
        if isinstance(pairs, str):
            print(f"error: {pairs}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        names = configcheck.plan_set_signal_map(project, pairs)
        if not names.ok:
            print(f"error: {names.error}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        if names.ops:
            History(project).execute("Set the signal map", names.ops)
            save_project(project, args.project)
        n = len(signal_map.table(project))
        note(
            f"Signal map: {n} name(s) in config/naming.json."
            if n
            else "Signal map: none (the key is taken out of config/naming.json)."
        )
    if args.apply_profile is not None:
        try:
            plan = standard_profiles.plan_profile(project, args.apply_profile)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        was_current = generation_status(project) == "current"
        if plan.configs:
            History(project).execute(
                f"Apply profile {args.apply_profile}", [SetConfig(c) for c in plan.configs]
            )
            save_project(project, args.project)
        for s in plan.applied:
            note(f"set {s.file}.{s.key} = {s.value!r}  ({s.source}: {s.note})")
        for s, current in plan.kept:
            note(f"kept {s.file}.{s.key} = {current!r}; the profile says {s.value!r} ({s.source})")
        if was_current and generation_status(project) == "stale":
            note(
                "The profile changes values the generator reads, so the harness plans are now "
                "out of date. Run `harness-design-studio generate` again, then export again."
            )
        marked = [f"config/{n}.json" for n in project.placeholder_configs()]
        note(
            f"Profile {args.apply_profile}: {len(plan.applied)} value(s) set, {len(plan.kept)} kept. "
            "These values come from the supplied standard and still need an engineer's review."
        )
        note(
            f'Files marked "placeholder": true now: {", ".join(marked)}. When a person has '
            "reviewed the values of a file, mark it reviewed: "
            "`harness-design-studio config DIR --reviewed FILE`."
            if marked
            else 'No configuration file is marked "placeholder": true.'
        )
    for given, placeholder in ((args.reviewed, False), (args.placeholder, True)):
        if given is None:
            continue
        files = _config_files(project, given, placeholder)
        if isinstance(files, str):
            print(f"error: {files}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        ops = []
        for name in files:
            flag = configcheck.plan_placeholder(project, name, placeholder)
            if not flag.ok:
                print(f"error: {flag.error}", file=sys.stderr)
                print("Nothing was changed.", file=sys.stderr)
                return 1
            ops.extend(flag.ops)
        word = "placeholder" if placeholder else "reviewed"
        if ops:
            History(project).execute(f"Mark configuration files {word}", ops)
            save_project(project, args.project)
        shown = ", ".join(f"config/{n}.json" for n in files) or "no file (none is a placeholder)"
        note(f"Marked {word}: {shown}.")
    text, ok = configcheck.report(project)
    rep.say(text)
    if not ok and args.apply_profile is None and configcheck.missing(project):
        rep.say(
            "Values from a standard you were given fill the empty ones: "
            f"harness-design-studio config DIR --apply-profile {' | '.join(sorted(standard_profiles.PROFILES))}."
        )
    if rep.as_json:
        rep.put(**records.config_report(project).to_dict(), changes=changes)
    if args.apply_profile is not None and not configcheck.validate(project):
        return 0  # the fill worked; what is still missing is listed above (5.3.0)
    return 0 if ok else 1


def _config_files(project: Project, given: str, placeholder: bool) -> list[str] | str:
    """The files `config --reviewed` or `--placeholder` names ('all' with --reviewed: every file
    that is a placeholder now), or why not."""
    words = [w.strip().removeprefix("config/").removesuffix(".json") for w in given.split(",")]
    words = [w for w in words if w]
    if words == ["all"] and not placeholder:
        return list(project.placeholder_configs())
    unknown = [w for w in words if w not in project.config]
    if not words or unknown:
        known = ", ".join(sorted(project.config))
        return f"{', '.join(unknown) or 'no file'} is not a configuration file of this project; the files are: {known}."
    return sorted(set(words))


def _checklist_points(given: str) -> list[str] | None | str:
    """The points of `config --review-checklist`: None for `none` (the checklist is taken out), the
    list items of the file, or the reason the file cannot be read (a text)."""
    if given.strip().casefold() == "none":
        return None
    found = review.read_points(Path(given))
    if isinstance(found, str) and found.endswith("(no list item and no line of text)."):
        return f"{found} To take the checklist out, give --review-checklist none."
    return found


def _signal_map_given(given: str) -> dict[str, str] | None | str:
    """The table of `config --signal-map`: None for `none` (the map is taken out), the pairs of the
    file as `import-netlist --signal-map FILE` reads them, or the reason the file cannot be read
    (a text)."""
    if given.strip().casefold() == "none":
        return None
    path = Path(given)
    if not path.is_file():
        return f"{path} is not a file."
    try:
        found = signal_map.read_file(path)
    except ImportError_ as exc:
        return str(exc)
    if not found:
        return (
            f"{path} has no pair of a team's signal name and a signal name. To take the signal "
            "map out, give --signal-map none."
        )
    return found


def read_table_raw(path: Path) -> list[list[str]]:

    return read_table(path)  # one reader for every file: size limit, regular files only, delimiters


def _parts(
    project: Project,
    table: list[list[str]],
    args: argparse.Namespace,
    rep: Report,
    sheet: str | None = None,
) -> int:
    if not table:
        print("error: the file is empty.", file=sys.stderr)
        return 2
    mapping = guess_mapping(table[0])
    if "id" not in mapping and "part_number" not in mapping:
        print("error: no column looks like a part ID or part number.", file=sys.stderr)
        return 2
    plan = plan_parts_import(
        project,
        table,
        mapping,
        approved=args.approved,
        pending=args.pending,
        rejected=args.rejected,
        default_category=args.category,
        mass_scale=MASS_UNITS_G[args.mass_unit or "g"],
    )
    report = parts_report(
        args.file, args.project, project, table, mapping, plan,
        mass_unit=args.mass_unit or "g", unit_given=args.mass_unit is not None, sheet=sheet,
    )  # fmt: skip
    _echo(report, rep)
    said_once = bool(plan.unknown_approval)  # one line for the approval values (5.3.0)
    for r in plan.rows:
        if r.ok:
            rep.say(f"row {r.row_number}: OK {r.action} {r.part_id}")
        elif not r.left_out and not (said_once and r.message.startswith("Approval status")):
            rep.say(f"row {r.row_number}: ERROR {r.message}")
    bad = plan.problems
    rep.say(f"{plan.ok_count} part(s) ready, {len(bad)} row(s) with problems.")
    heading = table[0][mapping["approval"]] if "approval" in mapping else ""
    for line in (plan.approval_text(heading), plan.no_approval_text(), plan.left_out_text()):
        if line:
            rep.say(line)
    rep.put(
        dry_run=args.dry_run,
        changed=False,
        ready=plan.ok_count,
        problems=len(bad),
        left_out=len(plan.left_out),
        rows=[
            {
                "row": r.row_number,
                "ok": r.ok,
                "action": "left out" if r.left_out else r.action,
                "part": r.part_id,
                "message": r.message,
            }
            for r in plan.rows
        ],
        library=describe_library(project),
    )
    if bad and not args.skip_bad_rows:
        rep.say("Nothing was changed. Fix the rows, or use --skip-bad-rows to import the good rows.")  # fmt: skip
        return 1
    if not plan.ok_count:
        rep.say("Nothing to import.")
        return 1 if bad else 0
    source = args.library_source or _file_source(args.file)
    ops = [
        *plan.ops,
        *library_ops(
            project,
            name=args.library_name,
            version=args.library_version,
            source=source,
            date=args.library_date,
        ),
    ]
    written = [] if args.dry_run else _record(project, report, rep)
    if not ops:  # every row is as the library holds it already
        rep.say("Already up to date.")
        if written:  # the file was not recorded yet
            History(project).execute("Record the parts import", written)
            save_project(project, args.project)
            _recorded(report, written, rep)
        return 0
    if args.dry_run:
        if _would_be_blocked(project, "Import parts", ops, rep):
            return 1
        rep.say("Dry run: nothing was changed.")
        return 0
    History(project).execute("Import parts", [*ops, *written])
    save_project(project, args.project)
    rep.say(f"Imported {plan.ok_count} part(s). {describe_library(project)}.")
    _recorded(report, written, rep)
    rep.put(changed=True, library=describe_library(project))
    return 0


def _file_source(path: Path) -> str:
    """The imported file's name and a short checksum, so the origin can be told later."""
    import hashlib

    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return f"{path.name} (sha256 {digest})"


def _library(project, args: argparse.Namespace, rep: Report) -> int:  # type: ignore[no-untyped-def]
    ops = library_ops(
        project,
        name=args.library_name,
        version=args.library_version,
        source=args.library_source,
        date=args.library_date,
    )
    if ops:
        History(project).execute("Record the parts library source", ops)
        save_project(project, args.project)
    rep.say(describe_library(project) + ".")
    i = project.library_info
    rep.put(name=i.name, version=i.version, source=i.source, date=i.date, changed=bool(ops))
    return 0


def _lengths(
    project: Project,
    table: list[list[str]],
    args: argparse.Namespace,
    rep: Report,
    sheet: str | None = None,
) -> int:
    if len(table) < 2:
        print(
            "error: the file has no rows to import (headings and at least one row).",
            file=sys.stderr,
        )
        return 2
    unit = args.unit or "mm"
    plan = plan_length_import(project, table, scale=UNITS[unit])
    report = lengths_report(
        args.file,
        args.project,
        table,
        plan,
        unit=unit,
        unit_given=args.unit is not None,
        sheet=sheet,
    )
    _echo(report, rep, converted=False)  # the converted values follow on the lines of their rows
    shown = {c.row: c for c in report.converted}
    for r in plan.rows:
        if r.ok and r.row_number in shown:  # the value read, its unit, the metres stored (D8)
            c = shown[r.row_number]
            rep.say(f"row {r.row_number}: OK {c.item}: {c.text()}")
        else:
            rep.say(f"row {r.row_number}: {'OK' if r.ok else 'ERROR ' + r.message}")
    bad = [r for r in plan.rows if not r.ok]
    rep.say(f"{len(plan.rows) - len(bad)} length(s) ready, {len(bad)} row(s) with problems.")
    if plan.hint:
        rep.say(plan.hint)
    rep.put(
        dry_run=args.dry_run,
        changed=False,
        ready=len(plan.rows) - len(bad),
        problems=len(bad),
        hint=plan.hint,
        rows=[{"row": r.row_number, "ok": r.ok, "message": r.message} for r in plan.rows],
    )
    if bad:
        rep.say("Nothing was changed.")
        return 1
    if args.dry_run:
        if _would_be_blocked(project, "Import segment lengths", plan.ops, rep):
            return 1
        rep.say("Dry run: nothing was changed.")
        return 0
    written = _record(project, report, rep)
    History(project).execute("Import segment lengths", [*plan.ops, *written])
    save_project(project, args.project)
    rep.say("Lengths imported. Generate harnesses again to update the wire lengths.")
    _recorded(report, written, rep)
    rep.put(changed=True)
    return 0


def _build_data(
    project: Project,
    table: list[list[str]],
    args: argparse.Namespace,
    rep: Report,
    sheet: str | None = None,
) -> int:
    if len(table) < 2:
        print(
            "error: the file has no rows to import (headings and at least one row).",
            file=sys.stderr,
        )
        return 2
    unit = args.unit or "mm"
    plan = plan_build_data_import(project, table, unit=unit)
    report = build_data_report(
        args.file,
        args.project,
        table,
        plan,
        unit=unit,
        unit_given=args.unit is not None,
        sheet=sheet,
    )
    _echo(report, rep)
    for w in plan.warnings:
        rep.say(f"warning: {w}")
    if "import" in rep.doc:
        rep.doc["import"]["warnings"] = list(plan.warnings)
    rep.say(f"{plan.label}: {len(plan.rows)} row(s) read.")
    for r in plan.rows:
        rep.say(f"row {r.row_number}: {'OK ' + r.message if r.ok else 'ERROR ' + r.message}")
    n = plan.counts()
    rep.say(
        f"{n['added']} added, {n['changed']} changed, {n['unchanged']} unchanged, "
        f"{n['refused']} refused."
    )
    rep.put(
        dry_run=args.dry_run,
        changed=False,
        kind=plan.label,
        counts=n,
        rows=[
            {
                "row": r.row_number,
                "ok": r.ok,
                "target": r.target,
                "action": r.action,
                "message": r.message,
            }
            for r in plan.rows
        ],
    )
    if n["refused"]:
        rep.say("Nothing was changed.")
        return 1
    written = [] if args.dry_run else _record(project, report, rep)
    if not plan.ops and n["unchanged"]:  # every row is as the project holds it already
        rep.say("Already up to date.")
        if written:  # the file was not recorded yet
            History(project).execute("Record the build data import", written)
            save_project(project, args.project)
            _recorded(report, written, rep)
        return 0
    if args.dry_run:
        if _would_be_blocked(project, plan.label, plan.ops, rep):
            return 1
        rep.say("Dry run: nothing was changed.")
        return 0
    History(project).execute(plan.label, [*plan.ops, *written])
    if plan.ops or written:
        save_project(project, args.project)
    rep.say("Build data imported. Generate keeps it; the build sheets show it.")
    _recorded(report, written, rep)
    rep.put(changed=bool(plan.ops))
    return 0


def _interfaces(
    project: Project,
    table: list[list[str]],
    args: argparse.Namespace,
    rep: Report,
    sheet: str | None = None,
) -> int:
    """`import-interfaces` (5.2.0, design section 5.3): the plan of the import wizard, read by
    headings only, all or nothing unless --skip-bad-rows, recorded as the kind `interfaces`."""
    from harness_design_studio.core.import_reports import interfaces_report
    from harness_design_studio.core.imports import heading_mapping, plan_interface_import

    if len(table) < 2:
        print("error: the file has no rows to import (headings and at least one row).", file=sys.stderr)  # fmt: skip
        return 2
    mapping, missing = heading_mapping(table[0])
    if missing:
        print(
            f"error: no column is headed {', '.join(missing)}. The headings are Interface ID, "
            "Interface type, From device, To device and the optional Redundancy (or ID, Type, "
            "From, To); the command does not take a column by its position.",
            file=sys.stderr,
        )
        return 2
    plan = plan_interface_import(project, table, mapping)
    report = interfaces_report(args.file, args.project, table, mapping, plan, sheet=sheet)
    _echo(report, rep)
    good = [r for r in plan.rows if r.ok]
    bad = [r for r in plan.rows if not r.ok]
    rep.say(f"Interfaces: {len(plan.rows)} row(s) read.")
    for r in plan.rows:
        rep.say(f"row {r.row_number}: {'OK ' + r.values[0] if r.ok else 'ERROR ' + r.message}")
    rep.say(f"{len(good)} added, {len(bad)} refused.")
    rep.put(
        dry_run=args.dry_run,
        changed=False,
        counts={"added": len(good), "refused": len(bad)},
        rows=[
            {"row": r.row_number, "ok": r.ok, "interface": r.values[0], "message": r.message}
            for r in plan.rows
        ],
    )
    if bad and not args.skip_bad_rows:
        rep.say("Nothing was changed. Fix the rows, or use --skip-bad-rows to import the good rows.")  # fmt: skip
        return 1
    if not plan.ops:
        rep.say("Nothing to import.")
        return 1 if bad else 0
    label = f"Import {len(good)} interface(s)"
    if args.dry_run:
        if _would_be_blocked(project, label, plan.ops, rep):
            return 1
        rep.say("Dry run: nothing was changed.")
        return 0
    written = _record(project, report, rep)
    History(project).execute(label, [*plan.ops, *written])
    save_project(project, args.project)
    rep.say("Interfaces imported. Generate makes their harnesses.")
    _recorded(report, written, rep)
    rep.put(changed=True)
    return 0


def _connections(
    project: Project, table: list[list[str]], args: argparse.Namespace, rep: Report
) -> int:
    """`import-connections` (5.2.0, design section 10): one row per pair, read by headings only,
    all or nothing, no import record."""
    from harness_design_studio.core.connection_import import heading_mapping, plan_connection_import

    if len(table) < 2:
        print("error: the file has no rows to import (headings and at least one row).", file=sys.stderr)  # fmt: skip
        return 2
    mapping, missing = heading_mapping(table[0])
    if missing:
        print(
            f"error: no column is headed {', '.join(missing)}. The headings are From connector, "
            "From pin, To connector, To pin and the optional Connection; the command does not "
            "take a column by its position.",
            file=sys.stderr,
        )
        return 2
    if args.splice_part and not args.create_harness:
        print("error: --splice-part needs --create-harness.", file=sys.stderr)
        return 2
    plan = plan_connection_import(
        project, table, mapping, create_harness=args.create_harness, splice_part=args.splice_part
    )
    rep.say(f"Connections: {len(plan.rows)} row(s) read.")
    for r in plan.rows:
        rep.say(f"row {r.row_number}: {'OK ' if r.ok else 'ERROR '}{r.message}")
    rep.say(
        f"{len(plan.connections)} connection(s), {len(plan.harnesses)} harness(es), "
        f"{plan.bad_count} row(s) refused."
    )
    rep.put(
        dry_run=args.dry_run,
        changed=False,
        connections=list(plan.connections),
        harnesses=list(plan.harnesses),
        rows=[
            {"row": r.row_number, "ok": r.ok, "connection": r.connection, "message": r.message}
            for r in plan.rows
        ],  # fmt: skip
    )
    if plan.bad_count:
        rep.say("Nothing was changed.")
        return 1
    if not plan.ops:
        rep.say("Nothing to import.")
        return 0
    label = f"Import {len(plan.connections)} connection(s)"
    if args.dry_run:
        if _would_be_blocked(project, label, plan.ops, rep):
            return 1
        rep.say("Dry run: nothing was changed.")
        return 0
    History(project).execute(label, plan.ops)
    save_project(project, args.project)
    rep.say("Connections imported." + (" Their harnesses are made." if plan.harnesses else ""))
    rep.put(changed=True)
    return 0


def _device_rows(rows: list[Any]) -> list[dict[str, Any]]:
    """The rows of a device or subsystem import as data."""
    return [
        {
            "device": r.unit_id,
            "ok": r.ok,
            "new_id": r.new_id,
            "connectors": r.connectors,
            "pins": r.pins,
            "message": r.message,
        }
        for r in rows
    ]


def _pairs(items: list[str], what: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key.strip() or not value.strip():
            raise ImportError_(f"{what} '{item}' must look like REF=VALUE")
        out[key.strip()] = value.strip()
    return out


def _signal_map(items: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items:
        if "=" in item:
            key, _, value = item.partition("=")
            if not key.strip() or not value.strip():
                raise ImportError_(f"Signal map '{item}' must look like NAME=SIGNAL.")
            out[key.strip()] = value.strip()
        else:
            out.update(signal_map.read_file(Path(item)))
    return out


def _netlist(project, args: argparse.Namespace, rep: Report) -> int:  # type: ignore[no-untyped-def]
    from harness_design_studio.core.kicad import plan_netlist_import, read_netlist

    netlist = read_netlist(args.netlist)
    plan = plan_netlist_import(
        project, netlist, args.unit, refs=args.ref or None, prefix=args.prefix,
        connector_ids=_pairs(args.connector, "--connector"), parts=_pairs(args.part, "--part"),
        signal_map=_signal_map(args.signal_map), use_pin_function=args.pin_function,
        use_pin_type_direction=args.pin_direction,
    )  # fmt: skip
    report = netlist_report(
        args.netlist, args.project, netlist, plan, use_pin_type_direction=args.pin_direction
    )
    _echo(report, rep, listed_apart=(signal_map.UNIT,))
    for r in plan.rows:
        rep.say(
            f"{r.ref or '-'}: "
            + (
                f"OK {r.action} {r.connector_id} ({r.pins} signal pin(s))"
                if r.ok
                else f"ERROR {r.message}"
            )
        )
    for line in signal_map.renamed_lines(plan.renamed):  # none without the project's map
        rep.say(line)
    for w in plan.warnings:
        rep.say(f"warning: {w}")
    if plan.unmatched_signals:
        rep.say(
            "Signals that match no interface type (map them with --signal-map, or ignore if they are not interfaces):"
        )
        for name in sorted(plan.unmatched_signals):
            rep.say(f"  {name}: {', '.join(plan.unmatched_signals[name][:4])}")
    rep.put(
        dry_run=args.dry_run,
        changed=False,
        rows=[
            {
                "ref": r.ref,
                "ok": r.ok,
                "action": r.action,
                "connector": r.connector_id,
                "pins": r.pins,
                "message": r.message,
            }
            for r in plan.rows
        ],
        warnings=list(plan.warnings),
        unmatched_signals={
            n: list(plan.unmatched_signals[n]) for n in sorted(plan.unmatched_signals)
        },
        renamed_signals=[r.as_dict() for r in plan.renamed],
    )
    bad = [r for r in plan.rows if not r.ok]
    if (
        args.dry_run
        and not bad
        and plan.ops
        and _would_be_blocked(project, "Import connector pinouts from KiCad", plan.ops, rep)
    ):
        return 1
    written = [] if args.dry_run or bad else _record(project, report, rep)
    if not bad and not plan.ops and any(r.action == "unchanged" for r in plan.rows):
        rep.say("Already up to date.")
        if written:  # the file was not recorded yet
            History(project).execute("Record the KiCad import", written)
            save_project(project, args.project)
            _recorded(report, written, rep)
        return 0
    if args.dry_run or bad or not plan.ops:
        rep.say(
            "Nothing was changed."
            if bad
            else "Dry run: nothing was changed."
            if args.dry_run
            else "Nothing to import."
        )
        return 1 if bad or not plan.ops else 0
    History(project).execute("Import connector pinouts from KiCad", [*plan.ops, *written])
    save_project(project, args.project)
    rep.say(
        f"Imported {plan.ok_count} connector(s). Generate harnesses again to connect interfaces to the fixed pins."
    )
    _recorded(report, written, rep)
    rep.put(changed=True)
    return 0


def _pinout(
    project: Project,
    table: list[list[str]],
    args: argparse.Namespace,
    rep: Report,
    sheet: str | None = None,
) -> int:
    from harness_design_studio.core.pinout_import import (
        FIELDS,
        guess_mapping,
        plan_pinout_import,
        unstored_columns,
    )

    mapping = guess_mapping(table[0]) if table else {}
    labels = {key for key, _ in FIELDS}
    for key, heading in _pairs(args.column, "--column").items():
        if key not in labels:
            raise ImportError_(f"--column: '{key}' is not a field ({', '.join(sorted(labels))}).")
        found = [i for i, h in enumerate(table[0]) if h.strip().casefold() == heading.casefold()]
        if not found:
            raise ImportError_(f"--column: the file has no column headed '{heading}'.")
        mapping[key] = found[0]
    plan = plan_pinout_import(
        project, table, mapping, unit_id=args.unit, new_unit_name=args.new_device,
        subsystem=args.subsystem, parts=_pairs(args.part, "--part"), default_part=args.default_part,
        gender=args.gender, connector=args.connector, replace=args.replace,
    )  # fmt: skip
    report = pinout_report(args.file, args.project, table, mapping, plan, sheet=sheet)
    _echo(
        report,
        rep,
        already_warned=unstored_columns(table[0] if table else [], mapping),
        listed_apart=(signal_map.UNIT,),
    )
    for r in plan.rows:
        if not r.ok:
            rep.say(f"row {r.row_number}: ERROR {r.message}")
    listed: list[dict[str, object]] = []
    for cid in [*plan.connectors, *plan.unchanged]:
        verb = "added" if cid in plan.added else "unchanged" if cid in plan.unchanged else "updated"
        n = sum(1 for r in plan.rows if r.ok and r.connector == cid)
        rep.say(f"{cid}: OK {verb} ({n} pin(s))")
        listed.append({"connector": cid, "action": verb, "pins": n})
    for line in signal_map.renamed_lines(plan.renamed):  # none without the project's map
        rep.say(line)
    for line in plan.port_lines:
        rep.say(line)
    for w in plan.warnings:
        rep.say(f"warning: {w}")
    if plan.unmatched_signals:
        rep.say(
            "Signals that match no interface type (nothing can connect to them until a type has them):"
        )
        for name in sorted(plan.unmatched_signals):
            rep.say(f"  {name}: {', '.join(plan.unmatched_signals[name][:4])}")
    rep.put(
        dry_run=args.dry_run,
        changed=False,
        connectors=listed,
        pins=plan.pins,
        rows=[
            {
                "row": r.row_number,
                "ok": r.ok,
                "connector": r.connector,
                "pin": r.pin,
                "message": r.message,
            }
            for r in plan.rows
        ],
        warnings=list(plan.warnings),
        unmatched_signals={
            n: list(plan.unmatched_signals[n]) for n in sorted(plan.unmatched_signals)
        },
        ports=[r.as_dict() for r in plan.ports],
        row_layouts=list(plan.row_layouts),
        renamed_signals=[r.as_dict() for r in plan.renamed],
    )
    if plan.bad_count:
        rep.say("Nothing was changed.")
        return 1
    written = [] if args.dry_run else _record(project, report, rep)
    if not plan.ops:
        if plan.unchanged:  # the file says what the project already holds
            rep.say("Already up to date.")
            if written:  # the file was not recorded yet
                History(project).execute("Record the pinout import", written)
                save_project(project, args.project)
                _recorded(report, written, rep)
            return 0
        rep.say("Nothing to import.")
        return 1
    if args.dry_run:
        if _would_be_blocked(project, plan.label, plan.ops, rep):
            return 1
        rep.say("Dry run: nothing was changed.")
        return 0
    History(project).execute(plan.label, [*plan.ops, *written])
    save_project(project, args.project)
    hint = " Generate harnesses again to connect interfaces to the pins."
    # the hint is only true when the project has interfaces to connect
    rep.say(f"Imported {len(plan.connectors)} connector(s), {plan.pins} pin(s)." + (hint if project.interfaces else ""))  # fmt: skip
    _recorded(report, written, rep)
    rep.put(changed=True)
    return 0


def _imports(project, args: argparse.Namespace, rep: Report) -> int:  # type: ignore[no-untyped-def]
    """`imports`: the records, and whether each source file is still the one that was read. The
    file of a `devices` record is looked for in the project's device libraries (D-240)."""
    from harness_design_studio.core import library_link

    libs = library_link.project_libraries(args.project, args.library or None)
    located = library_link.located_sources(project, libs)
    checks = check_sources(project, args.project, args.source, located=located)
    changed = sum(c.status == CHANGED for c in checks)
    if args.json:
        rep.put(
            records_file=RECORDS_FILE,
            count=len(checks),
            sources_changed=changed,
            imports=[
                {
                    **c.record.model_dump(mode="json"),
                    "status": c.status,
                    "current_sha256": c.current_sha256,
                }
                for c in checks
            ],
        )
        return 1 if args.check and changed else 0
    if not checks:
        rep.say("No imports are recorded in this project.")
        return 0
    head = ("Kind", "Source", "Read", "Dropped", "Converted", "Unit", "SHA-256", "Status")
    rows = [
        (
            c.record.kind,
            c.record.source_name,
            str(c.record.rows_read),
            str(c.record.dropped_count),
            str(c.record.converted_count),
            c.record.unit or "-",
            c.record.sha256[:12],
            c.word,
        )
        for c in checks
    ]
    widths = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
    rep.say(f"{len(checks)} import record(s) in {RECORDS_FILE}.")
    for r in [head, *rows]:
        rep.say("  ".join(cell.ljust(w) for cell, w in zip(r, widths, strict=True)).rstrip())
    for c in checks:
        if c.status == CHANGED:
            # a device library file is taken with update-device, never imported again (D-240)
            advice = (
                f"`update-device {args.project}` shows what the library changed, and `--apply` "
                "takes it."
                if c.record.kind == "devices" and c.record.id in located
                else "Import it again to take the new content."
            )
            rep.say(
                f"{c.record.id}: the file now has SHA-256 {str(c.current_sha256)[:12]}, "
                f"it was {c.record.sha256[:12]} when it was imported. {advice}"
            )
    if changed:
        rep.say(f"{changed} source(s) changed since they were imported.")
    return 1 if args.check and changed else 0


def _export_devices(project, args: argparse.Namespace, rep: Report) -> int:  # type: ignore[no-untyped-def]
    from harness_design_studio.core import device_library as dl

    if missing := _missing_folder(args.file):
        print(missing, file=sys.stderr)
        return 2
    notes: list[str] = []
    try:
        dl.save_devices_to_file(args.file, project, args.unit, replace=args.replace, notes=notes)
    except dl.LibraryConflict as exc:
        for c in exc.conflicts:
            print(
                f"error: {exc.file} has the device {c.unit_id} already and it differs "
                f"({c.differs_in()}).",
                file=sys.stderr,
            )
        print(
            "Nothing was changed. Say --replace to replace it, or save it to another file.",
            file=sys.stderr,
        )
        return 2
    data = dl.export_devices(project, args.unit)
    n = sum(len(d["connectors"]) for d in data["devices"])
    rep.say(f"Saved {len(args.unit)} device(s) ({n} connector(s)) to {args.file}.")
    for note in notes:
        rep.say(f"Note: {note}")
    rep.put(devices=len(args.unit), connectors=n, notes=notes)
    return 0


def _export_subsystem(project, args: argparse.Namespace, rep: Report) -> int:  # type: ignore[no-untyped-def]
    from harness_design_studio.core import subsystem_library as sl

    if args.file.exists() and not args.replace:
        print(
            f"error: {args.file} exists already. Choose another file or say --replace.",
            file=sys.stderr,
        )
        return 2
    if missing := _missing_folder(args.file):
        print(missing, file=sys.stderr)
        return 2
    data = sl.export_subsystem(project, args.unit, args.name, args.description, args.notes)
    sl.write_subsystem(args.file, data)
    n_dev, n_conn, n_links = sl.subsystem_summary(data)
    rep.say(
        f"Saved subsystem '{data['name']}' ({n_dev} device(s), {n_conn} connector(s), "
        f"{n_links} connection(s)) to {args.file}."
    )
    rep.put(name=data["name"], devices=n_dev, connectors=n_conn, connections=n_links)
    return 0


def _import_subsystem(project, args: argparse.Namespace, rep: Report) -> int:  # type: ignore[no-untyped-def]
    from harness_design_studio.core import subsystem_library as sl

    data = sl.read_subsystem(args.file)
    if args.show:
        n_dev, n_conn, n_links = sl.subsystem_summary(data)
        rep.say(
            f"{data['name']}: {n_dev} device(s), {n_conn} connector(s), {n_links} connection(s)"
        )
        if data.get("description"):
            rep.say(data["description"])
        for rec in data["devices"]:
            unit = rec.get("unit", {})
            rep.say(f"{unit.get('id', '')}: {unit.get('name', '')}")
        rep.put(
            name=data["name"],
            description=data.get("description", ""),
            devices=n_dev,
            connectors=n_conn,
            connections=n_links,
            device_list=[
                {"id": r.get("unit", {}).get("id", ""), "name": r.get("unit", {}).get("name", "")}
                for r in data["devices"]
            ],
        )
        return 0
    plan = sl.plan_subsystem_import(project, data)
    report = library_file_report("subsystem", args.file, args.project, len(plan.rows), plan.notes)
    _echo(report, rep)
    for r in plan.rows:
        rep.say(
            f"{r.unit_id}: "
            + (
                f"OK as {r.new_id} ({r.connectors} connector(s), {r.pins} pin(s))"
                if r.ok
                else f"ERROR {r.message}"
            )  # fmt: skip
        )
    for note in plan.notes:
        rep.say(f"note: {note}")
    rep.put(
        dry_run=args.dry_run,
        changed=False,
        name=plan.name,
        connections=plan.connections,
        rows=_device_rows(plan.rows),
        notes=list(plan.notes),
    )
    if not plan.ok:
        print(f"error: {plan.problem}", file=sys.stderr)
        rep.say("Nothing was changed.")
        return 1
    rep.say(f"{plan.connections} connection(s) between the new devices.")
    if args.dry_run and _would_be_blocked(
        project, "Add a subsystem from a library file", plan.ops, rep
    ):
        return 1
    if args.dry_run:
        rep.say("Dry run: nothing was changed.")
        return 0
    written = _record(project, report, rep)
    History(project).execute("Add a subsystem from a library file", [*plan.ops, *written])
    save_project(project, args.project)
    rep.say(f"Added subsystem '{plan.name}': {plan.device_count} device(s), {plan.connections} connection(s).")  # fmt: skip
    _recorded(report, written, rep)
    rep.put(changed=True)
    return 0


def _import_devices(project, args: argparse.Namespace, rep: Report) -> int:  # type: ignore[no-untyped-def]
    from harness_design_studio.core import device_library as dl

    data = dl.read_library(args.file)
    if args.list:
        names = dl.device_names(data)
        for uid, name in names:
            rep.say(f"{uid}: {name}")
        rep.put(devices=[{"id": uid, "name": name} for uid, name in names])
        return 0
    plan = dl.plan_device_import(project, data, args.unit or None)
    report = library_file_report("devices", args.file, args.project, len(plan.rows), plan.notes)
    _echo(report, rep)
    for r in plan.rows:
        rep.say(
            f"{r.unit_id}: "
            + (
                f"OK as {r.new_id} ({r.connectors} connector(s), {r.pins} pin(s))"
                if r.ok
                else f"ERROR {r.message}"
            )
        )
    for note in plan.notes:
        rep.say(f"note: {note}")
    rep.put(
        dry_run=args.dry_run,
        changed=False,
        rows=_device_rows(plan.rows),
        notes=list(plan.notes),
    )
    bad = [r for r in plan.rows if not r.ok]
    if args.dry_run and not bad and plan.ops and _would_be_blocked(project, "Add devices from a library file", plan.ops, rep):  # fmt: skip
        return 1
    if args.dry_run or bad or not plan.ops:
        rep.say(
            "Nothing was changed."
            if bad
            else "Dry run: nothing was changed."
            if args.dry_run
            else "Nothing to import."
        )
        return 1 if bad or not plan.ops else 0
    written = _record(project, report, rep)
    History(project).execute("Add devices from a library file", [*plan.ops, *written])
    save_project(project, args.project)
    rep.say(f"Added {plan.ok_count} device(s). Generate harnesses again to connect interfaces to them.")  # fmt: skip
    _recorded(report, written, rep)
    rep.put(changed=True)
    return 0


def _export_pinout(project, args: argparse.Namespace, rep: Report) -> int:  # type: ignore[no-untyped-def]
    from harness_design_studio.core import devices
    from harness_design_studio.core.outputs import exports
    from harness_design_studio.core.outputs.stamp import csv_bytes, stamp_of

    table = devices.pinout_sheet(project, args.unit)
    if len(table) < 2:
        print(f"error: device '{args.unit}' has no connectors to write.", file=sys.stderr)
        return 1
    if args.output is not None and args.output.suffix.lower() not in PINOUT_FORMATS:
        print(
            f"error: the format follows the file name, and '{args.output.suffix or args.output.name}' "
            f"is not one of {', '.join(PINOUT_FORMATS)}.",
            file=sys.stderr,
        )
        return 2
    stamp = stamp_of(project)
    if rep.as_json:
        rep.put(
            device=args.unit,
            pin_rows=len(table) - 1,
            columns=list(table[0]),
            rows=[dict(zip(table[0], row, strict=True)) for row in table[1:]],
            written=args.output is not None,
        )
    if args.output is None:
        if not rep.as_json:
            sys.stdout.write(csv_bytes(table, stamp).decode("utf-8"))
        return 0
    if args.output.suffix.lower() == ".xlsx":
        data = exports.xlsx_bytes({"Pinout": table}, stamp)
    elif args.output.suffix.lower() == ".tsv":
        data = csv_bytes(table, stamp, delimiter="\t")
    else:
        data = csv_bytes(table, stamp)
    if missing := _missing_folder(args.output):
        print(missing, file=sys.stderr)
        rep.doc.clear()  # nothing was written, so there is no result to print
        return 2
    try:
        args.output.write_bytes(data)
    except OSError as exc:
        print(f"error: the file could not be written ({exc.strerror}).", file=sys.stderr)
        rep.doc.clear()
        return 2
    rep.say(f"Wrote {args.output} ({len(table) - 1} pin row(s) of {args.unit}).")
    return 0
