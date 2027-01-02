# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Every text that the Workbench shows: window titles, menus, buttons, labels, tooltips, place
holders, status bar messages, undo texts and the texts of the question boxes.

The GUI modules import the texts from here (`from hds.gui import strings as S`); they do not
write a text of their own. `tests/test_gui_strings.py` reads the GUI modules (AST) and fails on
a text in a Qt text call outside this module. A text with values is a template for
`str.format` with named fields (`S.OPENED.format(name=...)`).

English only; there is no translation framework. No Qt import: the tests read this module
without a display. Values that come from the data (names, signals, the choices of the sidecar,
the column names of the wire list of `hds.wires_io`) are not texts of the program and are not
here."""

from __future__ import annotations

from typing import Final

# ---- the program ---------------------------------------------------------------------------------
APP_NAME: Final = "Harness Design Studio"
WINDOW_TITLE: Final = "{title} - Harness Design Studio"
UNTITLED: Final = "Untitled"
READ_ONLY_SUFFIX: Final = " (read-only)"
UNSAVED_SUFFIX: Final = "{name} *"
#: the name of the file and its folder (the last two folders), in the title and the toolbar (AUD-64)
TITLE_WITH_FOLDER: Final = "{title} ({folder})"
NOT_GIVEN: Final = "not given"  # the place holder of an empty field
CLOSE: Final = "Close"
CANCEL: Final = "Cancel"
SHOW: Final = "Show"
FOLDER: Final = "Folder"
CHOOSE: Final = "Choose…"
CHOOSE_A_FOLDER: Final = "Choose a folder."
NO_FOLDER: Final = "There is no folder {folder}."
AND: Final = " and "

# ---- the start card (the home screen) ----------------------------------------------------------
# first start: one instruction and the example (no empty list)
START_FIRST: Final = (
    "Start with New harness… or Block diagram… (choose an empty folder for a new project), or "
    "open the example to see a finished project."
)
START_SAMPLE: Final = "Open the example"
START_SAMPLE_TEXT: Final = "Example flatsat: {about} It opens a copy; the shipped files stay."
START_NEW: Final = "New harness…"
START_OPEN: Final = "Open…"
START_BLOCKS: Final = "Block diagram…"
# a button of the start card with its key
START_WITH_KEY: Final = "{text}   {key}"
START_EXAMPLE: Final = "Open example…"
START_EXAMPLE_TIP: Final = (
    "Copy one of the shipped examples into a folder of yours and open the copy"
)
START_HELP: Final = "User manual"
START_HIDE_LEARN: Final = "Hide"
START_HIDE_LEARN_TIP: Final = (
    "Hide this row. Open example… stays in the File menu, User manual in the Help menu; Help > "
    "Example and manual on the start card shows the row again."
)
START_BLOCKS_TIP: Final = (
    "Choose a project folder: its block diagram (devices, subsystems and their links) shows on "
    "the System tab, and a double-click on a link opens or starts its harness"
)
# what the folder of the selected recent file has (R75): read when the row is selected
START_SETUP_HEAD: Final = "In the folder {folder}:"
START_SETUP_ALL: Final = (
    "The folder {folder} has its config folder, connector library and block diagram."
)
START_SETUP_CONFIG: Final = "Config folder: config/"
START_SETUP_NO_CONFIG: Final = "No config folder: many rules show not checked"
START_SETUP_LIBRARY: Final = "Connector library: {folder}"
START_SETUP_NO_LIBRARY: Final = "No connector library set"
START_SETUP_LIBRARY_GONE: Final = "Connector library: {folder} is not there"
START_SETUP_LIBRARY_BAD: Final = "config/library.json cannot be read"
START_SETUP_LIBRARY_BAD_TIP: Final = "config/library.json cannot be read: {error}"
START_SETUP_DIAGRAM: Final = "Block diagram: system.blocks.yaml"
START_SETUP_NO_DIAGRAM: Final = "No block diagram"
START_SETUP_ABOVE: Final = (
    "The project seems to be the folder above ({above}): its config folder or block diagram is "
    "there, and this harness is in its subfolder {folder}. Open the project folder with "
    "Block diagram…, or move the harness there."
)
START_SETUP_CONFIG_BUTTON: Final = "Config…"
START_SETUP_CONFIG_TIP: Final = (
    "Open the Config window with config/ of this folder; it writes nothing until you set a "
    "value or write a profile"
)
START_SETUP_LIBRARY_BUTTON: Final = "Set library…"
START_SETUP_LIBRARY_TIP: Final = (
    "Open the Config window at library.folder of this folder: give the folder of the connector "
    "library and click Set"
)
START_SETUP_DIAGRAM_BUTTON: Final = "Create diagram"
START_SETUP_DIAGRAM_TIP: Final = (
    "Make an empty block diagram (system.blocks.yaml) in this folder and show it on the System tab"
)
# what can stop the work (checked after the window shows)
START_NO_DOT: Final = (
    "Graphviz is not installed: Preview and Export cannot draw the harness. Install it "
    "(Ubuntu: sudo apt install graphviz; Windows: winget install graphviz), then start again."
)
# Graphviz dot started but did not answer the start check, also on a second try (DOTSTOP-04)
START_DOT_NO_ANSWER: Final = (
    "Graphviz did not answer within {seconds} s, also on a second try. Preview and Export try "
    "again when they draw; if they cannot draw either, see Troubleshooting in the user manual."
)
# the work of an untitled harness that a Workbench kept and did not save (AUD-34, D16)
KEPT_TEXT: Final = (
    "Work that was not saved, from {when}, was kept ({what}). Restore it to go on with it."
)
KEPT_WHAT: Final = "{n} connectors"
KEPT_MORE: Final = "; {n} more copies"
KEPT_ONE_MORE: Final = "; 1 more copy"
RESTORE_KEPT: Final = "Restore"
DELETE_KEPT: Final = "Delete copy"
UNDO_RESTORE_KEPT: Final = "Restore work that was not saved"
RESTORED_KEPT: Final = "Restored the work that was not saved. Save it to give it a file name."
# a kept copy of work on a file (read-only, or its copy waited): named, and offered to Save
# with the config of its folder (V645-E-04)
KEPT_ORIGIN: Final = "; work on {name} in {folder}"
RESTORED_KEPT_FROM: Final = (
    "Restored the work on {name} that was not saved. Save offers {name} in {folder}, and the "
    "rules use the config of that folder; the file there may have changed since."
)
DELETED_KEPT: Final = "Deleted the kept copy of the work that was not saved."
# a question before the only copy of unsaved work goes (UX-FILES-05): no undo
DELETE_KEPT_TITLE: Final = "Delete the kept copy?"
DELETE_KEPT_TEXT: Final = (
    "Delete the work that was not saved, from {when} ({what})? This cannot be undone. "
    "Restore keeps it."
)
KEPT_UNREADABLE: Final = "Cannot read the kept copy {name}: {error}"
# the windows whose typed text a session end could not keep (CHKH-06): on the next start card
SESSION_DROPPED: Final = (
    "When a sign-out, a restart or a setup ended the last Workbench, the text typed in these "
    "windows was not kept: {names}. Type it again there."
)
NO_KEPT_COPY: Final = "No copy of unsaved work is kept."
# an error that the Workbench did not expect (AUD-83)
UNEXPECTED_TITLE: Final = "Unexpected error"
UNEXPECTED_TEXT: Final = (
    "Something went wrong in the Workbench: {error}. Save your work under a new name, then "
    "check it."
)
UNEXPECTED_DETAILS: Final = "The details are written to {log}."
RECENT_FILES: Final = "Recent files"
RECENT_ITEM: Final = "{name}  ({folder})"
RECENT_BLOCKS_ITEM: Final = "Block diagram  ({folder})"
# a row of the recent list of the start card: the name, then the date and notes and the folder
RECENT_ROW: Final = "{name}, {when}, {folder}"
RECENT_BLOCKS_NAME: Final = "Block diagram: {project}"
RECENT_SEP: Final = "  ·  "
CHANGED_TODAY: Final = "changed today {time}"
CHANGED_YESTERDAY: Final = "changed yesterday {time}"
CHANGED_ON: Final = "changed {date}"
RECENT_NOT_FOUND: Final = "not found"
RECENT_AUTOSAVED: Final = "unsaved changes kept"
RECENT_PINNED: Final = "pinned"
RECENT_PIN: Final = "Pin to top"
RECENT_UNPIN: Final = "Unpin"
RECENT_REMOVE: Final = "Remove from list"
PINNED_FILE: Final = "Pinned {name}: it stays at the top of the list."
UNPINNED_FILE: Final = "Unpinned {name}."
REMOVED_FILE: Final = "Took {name} off the list. The file stays on the disk."
CLEAR_LIST: Final = "Clear list"
CLEAR_LIST_KEEP_PINS: Final = "Clear list (pinned files stay)"
RECENT_PINNED_GONE: Final = (
    "{name} is not found (a drive that is not there?). It stays pinned; Unpin takes it off."
)

# ---- the main window ----------------------------------------------------------------------------
TABS: Final = ("Harness", "Wires", "Pin matrix", "Preview")
TOOLBAR: Final = "Main"
# the accessible names and descriptions of the controls without a visible text
MENU_BAR: Final = "Menu bar"
TAB_BAR: Final = "Tabs"
TABS_NAME: Final = "Work area"  # the tab widget itself, a focus stop of its own (A11Y-10)
# the page stacks a screen reader passes on its way into the work area: a word each, not
# "layered pane" (A11Y2-10)
TAB_PAGES: Final = "Tab pages"
HARNESS_PAGE: Final = "Harness tab"
SYS_PAGES: Final = "System tab"
#: the stack at the right of the canvas: the Properties, or Propose harnesses… (HF10-13)
SYS_SIDE: Final = "Side panel"
EMPTY_CHOICE: Final = "None"  # how a screen reader reads the empty choice of a combo box
CANVAS: Final = "Harness canvas"
#: The accessible description of the canvas: what it shows.
CANVAS_CONTENT: Final = "{connectors}, {splices} and {wires}."  # counts by `plural`
CANVAS_EMPTY: Final = "The harness is empty."
CANVAS_FILTERED: Final = " Show: {what}."
# what is selected, in front of the accessible description of the canvas (A11Y-03, R109)
CANVAS_SELECTED: Final = "Selected: {what}. "
CANVAS_SELECTED_MANY: Final = "{what}. "  # "2 connectors, 1 wire selected. "
CANVAS_SELECTED_ONE: Final = {
    "conn": "connector {name}",
    "splice": "splice or joint {name}",
    "wire": "wire {name}",
    "pin": "pin {name}",
    "cable": "cable {name}",
}
# the keyboard of the Harness tab (R109): where each stop of Tab stands
HKEY_SIDES: Final = {"near": "near end", "middle": "splices and joints", "far": "far end"}
HKEY_NOT_WIRED: Final = "no wires"
HKEY_WALKED: Final = (
    "{name} ({at} of {of}, {side}): Enter goes to its fields in the Inspector, the arrow keys "
    "move it."
)
HKEY_LEFT_LAST: Final = (
    "{name} is the last connector: Tab moved on from the canvas. Shift+Tab comes back; Esc, "
    "then Tab starts again at the first."
)
HKEY_LEFT_FIRST: Final = (
    "{name} is the first connector: Shift+Tab moved on from the canvas. Tab comes back; Esc, "
    "then Shift+Tab starts again at the last."
)
HKEY_NUDGED: Final = "Moved {what}: {where} (steps of {step}). One Ctrl+Z takes the whole run back."
HKEY_NUDGE_MANY: Final = "{n} blocks"
HKEY_NOTHING_TO_EDIT: Final = "The Inspector has no field for this selection."
INLINE_PIN: Final = "Pin name of {cid}:{pin}"
INLINE_SIGNAL: Final = "Signal of {cid}:{pin}"
WIRES_TABLE: Final = "Wires"
# the keys of an editing sheet (the Wires tab, the Pin matrix, the Pin table window; A11Y-01)
SHEET_KEYS: Final = "Tab moves between the cells. Ctrl+Tab leaves the table."
WIRES_FILTER: Final = "Filter wires"
WIRES_FILTER_PLACEHOLDER: Final = "Filter wires: type a connector, pin, cable, signal…"
WIRES_FILTER_TIP: Final = (
    "Shows only the wires with this text in a cell. The file does not change. Esc clears it."
)
WIRES_FILTERED: Final = (
    'Filter "{text}": {shown} of {total} wires shown. The others are hidden, not deleted. '
    "Esc in the field shows all."
)
WIRES_SORT_TIP: Final = (
    "Click a heading to sort by it; click again to sort down, a third time for the file order."
)
WIRES_SORTED_UP: Final = "Wires sorted by {column}. The file order does not change."
WIRES_SORTED_DOWN: Final = "Wires sorted by {column}, down. The file order does not change."
WIRES_FILE_ORDER: Final = "Wires in the file order."
WIRE_MENU: Final = "Menu of the wire"
CONNECTOR_MENU: Final = "Menu of the connector"

# (text, tooltip) of each action of the menus and the toolbar
ACTIONS: Final[dict[str, tuple[str, str]]] = {
    "new": ("New…", "Start a new harness and choose its kind"),
    "open": ("Open…", ""),
    "open_example": ("Open example…", "Copy an example into a folder and open the copy"),
    "block_diagram": (
        "Block diagram…",
        "Show the System tab: draw and use the block diagram of the project (devices, "
        "subsystems and their interfaces) right there",
    ),
    "save": ("Save", ""),
    "save_as": ("Save as…", ""),
    "export": ("Export…", "Write the outputs into a folder"),
    "export_project": (
        "Export project…",
        "Export every harness of a folder whose outputs are not current, in one step",
    ),
    "retest": (
        "Retest list…",
        "Which tests to repeat after a change: the harness against the plan that people filled in",
    ),
    "project_diff": (
        "Changes in the project since…",
        "What changed in the project since a Git tag: harnesses, sidecars, the block diagram "
        "and the change register rows added",
    ),
    "compare_file": (
        "Compare with file…",
        "Compare the open harness with another file of it, such as a copy that came back from "
        "the cable maker: what was added, removed or changed; changes nothing",
    ),
    "project_report": (
        "Project report…",
        "Write one .ods file on all harnesses of a folder: status, interfaces, trace, diagram",
    ),
    "close": ("Close", "Close the harness and go back to the start card"),
    "quit": ("Quit", ""),
    "undo": ("Undo", ""),
    "redo": ("Redo", ""),
    "add_connector": ("Add connector", "Add a new connector or one from the connector library"),
    "add_splice": ("Add splice", "Add a splice"),
    "library": ("Connector library…", "Add connectors from a library folder, or save one to it"),
    "devices": (
        "Devices…",
        "Add the connectors of a device of the library, or make a device",
    ),
    "save_device": (
        "Save as device…",
        "Save the selected connectors of the harness to the library as one device",
    ),
    "requirements": (
        "Requirements…",
        "The requirement IDs and titles of the project (config/requirements.csv)",
    ),
    "change_register": (
        "Change register…",
        "The changes of this harness for the cable maker: version, date, by and what changed",
    ),
    "split_wire": ("Split wire at a splice", "Cut the selected wire at a new splice"),
    "wire": ("Wire", "Drag from a pin to a pin to add a wire"),
    "connect_signals": (
        "Connect by signal names…",
        "Add wires between the pins of two selected connectors with matching signal names",
    ),
    "connect_pins": (
        "Connect pins…",
        "Add wires between lists or ranges of pins, for example 1-4 to 24-21",
    ),
    "copy": ("Copy", "Copy the selected connectors and the wires between them"),
    "cut": ("Cut", "Copy the selected connectors, then remove them"),
    "paste": ("Paste", "Add the copied connectors and wires with new names"),
    "add_solder_joint": (
        "Add solder joint…",
        "Add a solder joint with one or more inputs and one or more outputs",
    ),
    "group_cable": ("Group into one cable", "Move the selected wires into one new cable"),
    "group_bundle": (
        "Group into a bundle",
        "Move the selected wires into one new bundle (WireViz category: bundle); one wire that "
        "is a cable of its own becomes a one-wire bundle",
    ),
    "ungroup_cable": ("Ungroup cable", "Give each wire of the selected cable a cable of its own"),
    "find": ("Find…", "Find a connector, pin, cable or wire"),
    "find_command": ("Find command…", "Find any command of the menus by its name and run it"),
    "go_to": (
        "Go to…",
        "Go to a harness, block, link or requirement ID of the project by its name",
    ),
    "rename_signal": (  # R179
        "Rename signal…",
        "Rename a signal in every harness of the project: each pin label and wire label of "
        "that name",
    ),
    "delete": ("Delete", ""),
    "select_all": ("Select all", ""),
    "next_connector": (
        "Next connector",
        "Select the next connector, splice or joint of the Harness tab: the near end first, then "
        "the splices and joints, then the far end, each top to bottom (Enter: to its fields in "
        "the Inspector, Esc there: back to the canvas; the arrow keys move the selection, "
        "Shift+arrow five steps). After the last one, Tab moves on from the canvas",
    ),
    "previous_connector": (
        "Previous connector",
        "Select the connector before, in the same order as Next connector; before the first "
        "one, Shift+Tab moves on from the canvas",
    ),
    "zoom_in": ("Zoom in", "Make the harness larger (also Ctrl+wheel)"),
    "zoom_out": ("Zoom out", "Make the harness smaller (also Ctrl+wheel)"),
    "fit": ("Fit to window", "Show the whole harness"),
    "arrange": (
        "Arrange blocks",
        "Put the near connectors left, the splices and joints in the middle and the far "
        "connectors right, ordered so that fewer wires cross; saved as a move by hand (Undo "
        "puts them back)",
    ),
    "connection_overview": (
        "Connection overview",
        "Show the harness as its connection overview: one box per connector, the wires grouped "
        "by signal (7 x VBUS), the joints as circles; again to show the wire canvas. The file "
        "does not change",
    ),
    "check": ("Check", "Check the ECSS rules"),
    "check_icd": (
        "Check against ICD…",
        "Compare the harness with an ICD wire list or a KiCad netlist; changes nothing",
    ),
    "config": ("Config and parts…", ""),
    "types": ("Types of the project…", ""),
    "standards": ("Team standards…", ""),
    "preferences": (
        "Preferences…",
        "Your colour scheme, text size and name on this computer; projects and exported files "
        "do not change",
    ),
    "project_parts": (
        "Parts of the project…",
        "The part numbers that the harnesses of the project use, the generic ones first; "
        "replace one by the actual part in all of them",
    ),
    "help": (
        "User manual",
        "Open the user manual at the part about the tab or window you are in (F1 in any window)",
    ),
    "about": ("About", ""),
    "learn_row": (
        "Example and manual on the start card",
        "Show the row Open example… and User manual on the start card, or hide it (Hide there)",
    ),
    "import_tool": (
        "Harness from the tool format…",
        "Import a harness file of the tool format (pinlevel, pinfunction, templates) as a new "
        "harness",
    ),
    "import_templates": (
        "Part templates into the library…",
        "Write the part templates of the tool format into a library folder",
    ),
}
CHECK_MENU: Final = "Check ECSS rules"  # the Check action in the Design menu
CHECK_ICON_TEXT: Final = "Check"
EXPORT_ICON_TEXT: Final = "Export"
JOINT_ICON_TEXT: Final = "Solder joint"
BLOCKS_ICON_TEXT: Final = "Block diagram"
# the tooltip of Block diagram (toolbar and File menu): what a click opens now
BLOCKS_TIP_CHOOSE: Final = (
    "Choose a project folder and show its block diagram on the System tab: devices, subsystems "
    "and the interfaces between them (Ctrl+Shift+B)"
)
BLOCKS_TIP_OPEN: Final = (
    "Show the block diagram of this project in {folder} on the System tab (Ctrl+Shift+B)"
)
BLOCKS_TIP_SELECT: Final = (
    "Show the block diagram of this project in {folder} on the System tab with {ids} selected "
    "(Ctrl+Shift+B)"
)
BLOCKS_TIP_START: Final = (
    "Show the System tab of this project in {folder}: Create diagram starts its block diagram "
    "(Ctrl+Shift+B)"
)
CONNECT_PINS_ICON_TEXT: Final = "Connect pins"
OPEN_RECENT: Final = "Open recent"
RECENT_MENU_ITEM: Final = "&{n} {name}  ({folder})"
RECENT_BLOCKS_MENU_ITEM: Final = "&{n} Block diagram  ({folder})"
NO_RECENT: Final = "No recent files"
UNDO_TIP: Final = "Undo {what}"
REDO_TIP: Final = "Redo {what}"
MENU_FILE: Final = "&File"
MENU_EDIT: Final = "&Edit"
MENU_INSERT: Final = "&Insert"
MENU_VIEW: Final = "&View"
#: The tooltip of View > System, Harness, Wires, Pin matrix, Preview (R35); {tab}: its label
TAB_ACTION_TIP: Final = "Show the {tab} tab"
# Help > Find command… (POL-05)
COMMAND_SEARCH_TITLE: Final = "Find command"
COMMAND_SEARCH_PLACEHOLDER: Final = "Type a part of a command name, for example zoom or connector"
COMMAND_SEARCH_LIST: Final = "Commands"
COMMAND_SEARCH_COMMAND: Final = "Command"
COMMAND_SEARCH_KEY: Final = "Key"
COMMAND_SEARCH_HINT: Final = "Enter runs the selected command; Up and Down choose another one."
COMMAND_SEARCH_NONE: Final = "No command has these words."
COMMAND_SEARCH_OFF: Final = "This command is not available now: it is greyed out in its menu too."
# Edit > Go to… (Ctrl+P, roadmap R76): the harnesses, blocks, links, subsystems and requirement
# IDs of the project folder
GO_TO_WINDOW: Final = "Go to"
GO_TO_PLACEHOLDER: Final = (
    "Type a part of a name, for example W101, OBC, IF-3, OBC J4 3, +28V_OBC, a part number or "
    "REQ-PWR"
)
GO_TO_LIST: Final = (
    "Harnesses, links, blocks, subsystems, connectors, device pins, signals, parts and "
    "requirements of the project"
)
GO_TO_ITEM: Final = "Item"
GO_TO_WHERE: Final = "File"  # in the project folder (the line above the list)
GO_TO_FOLDER: Final = "Project folder: {folder}"
GO_TO_NO_PROJECT: Final = (
    "No project is open. Open a harness (File > Open…) or a block diagram (File > Block "
    "diagram…) first: Go to lists what is in its folder."
)
GO_TO_HINT: Final = "Enter goes to the selected item; Up and Down choose another one."
GO_TO_NONE: Final = (
    "No harness, link, block, subsystem, connector, device pin, signal, part or requirement of "
    "this project folder has these words. A wire without a signal name: Edit > Find in the open "
    "harness."
)
GO_TO_MORE: Final = "The first {n} of {total} items are shown. Type more of the name to find yours."
GO_TO_HARNESS: Final = "Harness {name}{title}{more}"
GO_TO_TITLE_PART: Final = " – {title}"
GO_TO_KIND: Final = " ({kind})"
GO_TO_BUILDS: Final = "  builds {ids}"
GO_TO_OPEN_NOW: Final = "  (open now)"
GO_TO_LINK: Final = "Link {title} ({type}){more}"
GO_TO_BUILT: Final = "  built by {harnesses}"
GO_TO_LINK_PINS: Final = "Pins of {title}"  # R202: opens Pins of IF-5…
GO_TO_LINK_PINS_WORD: Final = "pins"  # what the row is found by besides the words of its link
GO_TO_BLOCK: Final = "Block {name} ({type}){more}"
GO_TO_IN: Final = " in {subsystem}"
GO_TO_SUBSYSTEM: Final = "Subsystem {name}"
GO_TO_REQUIREMENT: Final = "Requirement {id}:  {item}{title}"
GO_TO_REQ_BLOCK: Final = "block {name}"
GO_TO_REQ_LINK: Final = "link {title}"
GO_TO_REQ_IN: Final = "{item} of {harness}"
GO_TO_REQ_HARNESS: Final = "harness {harness}"
GO_TO_REQ_CONNECTOR: Final = "connector {cid}"
GO_TO_REQ_WIRE: Final = "wire {wire}"
GO_TO_NOT_TRACED: Final = "not traced, no item names it"
GO_TO_NOT_TRACED_SOME: Final = (
    "not traced in the files that can be read; {files} cannot be read (see its harness row)"
)
GO_TO_SIDECAR_BROKEN: Final = "  (sidecar cannot be read: {error})"
GO_TO_CONNECTOR: Final = "Connector {cid} of {harness}{more}"
GO_TO_MATES: Final = "  mates {mates}"
GO_TO_PIN: Final = "Pin {connector} {pin} of {device}{signal}:  {what}"
GO_TO_PIN_SIGNAL: Final = " ({signal})"
GO_TO_PIN_FREE: Final = "free"
GO_TO_PIN_LIBRARY: Final = "library"  # where a pin that no harness reaches is (its pin list)
# a wire that carries a signal (R169): `+28V_OBC · W101 (FM) W1:1 · PCDU J2 1 → OBC J1 1`
GO_TO_SIGNAL: Final = "Signal {row}"
# said and shown after Enter on a signal row, in place of the Opened line (R175, A11Y-85)
GO_TO_SIGNAL_SAID: Final = "{signal}: wire {wire} of {harness}, {start} to {end}"
GO_TO_PART: Final = "Part {row}"  # an item that holds a part (R182)
# said and shown after Enter on a part row, in place of the Opened line (as a signal row)
GO_TO_PART_SAID: Final = "{part}: {item} in {harness}"
# a part row that names no item of the drawing: nothing is selected (CHKG-13)
GO_TO_PART_SAID_NONE: Final = (
    "{part} in {harness}: a harness part with no item in the drawing (see its BOM row)"
)
GO_TO_GONE: Final = "{where} is not in the project folder any more."
GO_TO_IS_OPEN: Final = "{name} is the open harness."
GO_TO_SWITCHED: Final = "{shown} The System tab now shows {now} (was {was})."
GO_TO_NO_DIAGRAM: Final = "The block diagram of {folder} cannot be shown."
MENU_DESIGN: Final = "&Design"
MENU_DIAGRAM: Final = "Dia&gram"  # Alt+G: Alt+D is Design (A11Y-11, decision D3)
MENU_HELP: Final = "&Help"

SHOW_LABEL: Final = "Show"
SHOW_TIP: Final = (
    "Fade what one pin role, connector or cable does not use. The file does not change."
)
SHOW_ALL: Final = "All"
SHOWING: Final = "Show: {what}."
SHOWING_ALL: Final = "Show: all."

NOT_SAVED_YET: Final = "Not saved yet"
READ_ONLY_TIP: Final = "\nRead-only: the file cannot be written. Save as writes a copy."
LAST_COMMIT: Final = "Last commit: {author}"
LAST_COMMIT_TIP: Final = "The author of the last Git commit of this folder (read from .git)"

FILE_FILTER: Final = "WireViz harness (*.yml *.yaml);;All files (*)"
DEFAULT_FILE_NAME: Final = "harness.yml"
OPEN_TITLE: Final = "Open a harness or a block diagram"
OPEN_FILTER: Final = (
    "Harness or block diagram (*.yml *.yaml);;Block diagram (system.blocks.yaml);;All files (*)"
)
SAVE_TITLE: Final = "Save harness"

# status bar messages of the files
NO_LONGER_ON_DISK_LIST: Final = "{name} is no longer on the disk; it is off the list now."
NEW_HARNESS: Final = "New harness."
NEW_HARNESS_IN_PROJECT: Final = (
    " It belongs to the project {folder} of the System tab: its config and library, and Save "
    "starts there."
)
CLOSED_HARNESS: Final = "Closed {name}."
CANNOT_OPEN: Final = "Cannot open {name}: {error}"
OPENED_READ_ONLY: Final = (
    "Opened {name} read-only: the file cannot be written. Save as writes a copy."
)
OPENED: Final = "Opened {name}."
HAS_BLOCKS: Final = "This project has a block diagram: see the System tab."
OPEN_ELSEWHERE: Final = "{name} is open in another Workbench; not opened here."
AUTOSAVE_UNREADABLE: Final = "The autosave copy {name} cannot be read: {error}"
RESTORED: Final = "Restored the autosave copy of {name}. Save to keep it."
DELETED_AUTOSAVE: Final = "Deleted the autosave copy of {name}."
NO_LONGER_ON_DISK: Final = "{name} is no longer on the disk. Save to write it again."
KEPT_MINE: Final = "Kept your version. A save writes it over {name}."
CANNOT_RELOAD: Final = "Cannot reload {name}: {error}"
RELOADED: Final = "Reloaded {name}."
NOT_SAVED_CHANGED: Final = "Not saved: {name} changed on disk."
CANNOT_SAVE: Final = "Cannot save {name}: {error}"
SAVED: Final = "Saved {name}."
SYSTEM_SAVES_ITSELF: Final = (
    "The block diagram is saved at every change (system.blocks.yaml). Ctrl+S saves the open "
    "harness; there is none."
)
# Save As into another project: the config folder of the new folder (HF3-20)
SAVED_CONFIG_SWITCHED: Final = "The rules now use the config of the new folder. {config}."
SAVED_CONFIG_NONE: Final = (
    "The new folder has no config folder: the rules now use none, as a reopen does."
)
OPENED_EXAMPLE: Final = "Opened {name}. The rules use the config folder {config}."
OPENED_EXAMPLE_PROJECT: Final = (
    "Opened the block diagram of the example project in {folder} on the System tab. "
    "Double-click a link to open its harness; the rules use the config folder {config}."
)
# the config folder of the harness (AUD-08): after Open, and at the top of Check and Export
CONFIG_IN_USE: Final = "Config: {folder} (kind {kind})"
NO_CONFIG_FOLDER: Final = (
    "no config folder in use (the rules read a folder config next to the harness when it opens)"
)
# a config folder next to the harness that the rules do not use (written after the open, WALK-05)
CONFIG_NOT_IN_USE: Final = (
    "none in use; {folder} is next to the harness: Config and parts, Use folder"
)
NO_CONFIG_UNTITLED: Final = "no config folder (save the harness next to a config folder)"
# the config folder `config` next to the harness, in the status line (R216 PATHS-07: the whole
# path made the line too long to listen to)
CONFIG_NEXT_TO: Final = "config next to the harness"
KIND_NOT_SET: Final = "not set"
NOT_SAVED_EDIT: Final = "Not saved: the value you typed was not taken. {error}"
NOT_CLOSED_EDIT: Final = (
    "The harness stays open: the value you typed was not taken. {error} Correct the value first."
)
NOT_CLOSED_SYSTEM_EDIT: Final = (
    "The project stays open: the value you typed on the System tab was not taken. {error} "
    "Correct the value first."
)
SAVED_ROWS_WAIT: Final = (
    "Saved {name}, but {n} pasted wire rows are not in the file: they wait in the Wires tab. "
    "Correct or delete them."
)
ERROR_TITLE: Final = "Harness Design Studio"
PARTS_UNREADABLE: Final = "The parts list cannot be read: {error}"

# the question boxes
UNSAVED_TITLE: Final = "Unsaved changes"
UNSAVED_TEXT: Final = "{name} has changes that are not saved."
#: before the question when Windows, a setup or the end of the desktop session closes the
#: Workbench (UPG-16): a person who comes back to the box knows that an update waits on it
#: (past tense: a setup that runs without its windows gives up after about 5 s, and the box
#: still stood, WIN42-06)
SESSION_END_WINDOWS: Final = "Windows or a setup asked to close Harness Design Studio."
SESSION_END_DESKTOP: Final = (
    "The desktop session is ending and asked to close Harness Design Studio."
)
#: the status line when the Workbench still runs some seconds after that answer (WIN42-06)
SESSION_GONE_WINDOWS: Final = (
    "Harness Design Studio was not closed after all: the sign-out, restart or setup that asked "
    "stopped. A setup that stopped did not update the program: close the Workbench and run the "
    "setup again."
)
SESSION_GONE_DESKTOP: Final = (
    "Harness Design Studio was not closed after all: the desktop session goes on."
)
WAITING_TITLE: Final = "Pasted rows not added"
WAITING_TEXT: Final = (
    "{n} pasted wire rows wait in the Wires tab: they are not in the harness. They are lost "
    "if you go on."
)
DISCARD_ROWS: Final = "Discard the rows"
LOCKED_TITLE: Final = "File is open"
LOCKED_TEXT: Final = (
    "{name} is open in another Workbench ({holder}). If you open it here too, one save can "
    "overwrite the changes of the other."
)
OPEN_ANYWAY: Final = "Open anyway"
CHANGED_TITLE: Final = "File changed on disk"
RELOAD_LOSES: Final = " Your changes that are not saved go."
RELOAD_TEXT: Final = "{name} changed on disk. Reload it?{lose}"
RELOAD: Final = "Reload"
KEEP_MINE: Final = "Keep mine"
OVERWRITE_TEXT: Final = "{name} changed on disk since you opened it. Save your version over it?"
SAVE_OVER: Final = "Save over it"
AUTOSAVE_TITLE: Final = "Autosave copy"
AUTOSAVE_TEXT: Final = (
    "An autosave copy of {name} from {when} holds changes that were not saved. Restore it?"
)
RESTORE: Final = "Restore"
DELETE_COPY: Final = "Delete the copy"
NOT_NOW: Final = "Not now"
# E2E-H-01, -02, -03, -11 (the safety of unsaved harness work)
AUTOSAVE_OLDER_TEXT: Final = (
    "An autosave copy of {name} from {when} holds changes that were not saved. {name} changed "
    "on disk after this copy was made (last written {newer}). Restore puts the copy in place of "
    "those later changes; Save then asks before it writes over them. Restore it?"
)
RESTORED_OLDER: Final = (
    "Restored the autosave copy of {name}. It is older than the file on disk: Save asks before "
    "it writes over the later changes."
)
KEPT_AUTOSAVE: Final = "Kept the autosave copy of {name}. Opening {name} again offers it."
CANNOT_RELOAD_KEPT: Final = (
    "Cannot reload {name}. Your version stays open; Save asks before it writes over the file "
    "on disk. The error: {error}"
)
RELOAD_SIDECAR_GONE_TEXT: Final = (
    "{meta} was removed from the disk: the change register and other details of {name} are no "
    "longer there. The wiring in {name} did not change. Reload {name} without them?{lose}"
)
TYPES_FOLLOWED_OPEN: Final = (
    "{name}: the rename is in your unsaved work too; your edits and Undo stay. Save to keep it."
)
DELETE_PINS_TITLE: Final = "Delete pins"
DELETE_PINS_TEXT: Final = "Pins {names} have {wires}. Delete the pins and their wires?"
DELETE_PINS_AND_WIRES: Final = "Delete pins and wires"

# edits of the main window
UNDO_ADD_SPLICE: Final = "Add splice"
ADDED_SPLICE: Final = "Added splice {cid}. Set its termination in the panel on the right."
SELECT_ONE_WIRE: Final = "Select one wire, then split it at a splice."
UNDO_SPLIT_WIRE: Final = "Split wire {cable}:{wire} at a splice"
SPLIT_WIRE_DONE: Final = (
    "Split {cable}:{wire} at the splice {cid}; the new wire is {new}. Set the termination of "
    "the splice in the panel on the right. Check the length of both parts."
)
SELECT_TO_DELETE: Final = "Select connectors, pins, wires or cables to delete."
# Edit > Undo and Redo: what was undone or done again (UX-CANVAS-07)
UNDONE: Final = "Undone: {what}."
REDONE: Final = "Redone: {what}."
NOTHING_TO_UNDO: Final = "Nothing to undo."
NOTHING_TO_REDO: Final = "Nothing to redo."
NOTHING_DELETED: Final = "Nothing deleted."
N_CONNECTORS: Final = "{n} connectors"
N_PINS: Final = "{n} pins"
N_WIRES: Final = "{n} wires"
# one of a kind: "1 connector", not "1 connectors" (UX-CANVAS-08)
N_CONNECTOR: Final = "1 connector"
N_PIN: Final = "1 pin"
N_WIRE: Final = "1 wire"
N_CABLE: Final = "1 cable"
# the permanent fields of the status bar: mode, selection, zoom (POL-06)
N_BLOCK: Final = "1 block"
N_BLOCKS: Final = "{n} blocks"
N_SUBSYSTEM: Final = "1 subsystem"
N_SUBSYSTEMS: Final = "{n} subsystems"
N_INTERFACE: Final = "1 interface"
N_INTERFACES: Final = "{n} interfaces"
N_ITEM: Final = "1 item"
N_ITEMS: Final = "{n} items"
SELECTED_TEXT: Final = "{what} selected"
ZOOM_TEXT: Final = "{n} %"
MODE_WIRE: Final = "Wire mode (Esc ends it)"
MODE_LINK: Final = "Link mode (Esc ends it)"
UNDO_DELETE: Final = "Delete {what}"
DELETED: Final = "Deleted {what}."
# the overview of a harness only reads it (R102): Delete there deletes nothing (HF6-10)
OVERVIEW_DELETE: Final = (
    "The connection overview changes nothing: hide it (View > Connection overview) to delete "
    "on the wire drawing."
)
# Cut and Paste there change nothing either, and say so (HF7-08)
OVERVIEW_CUT: Final = (
    "The connection overview changes nothing: hide it (View > Connection overview) to cut on "
    "the wire drawing. Copy works here."
)
OVERVIEW_PASTE: Final = (
    "The connection overview changes nothing: hide it (View > Connection overview) to paste on "
    "the wire drawing."
)
WITH_THEIR_WIRES: Final = "{what} with {wires} at them"  # the wires that go with a connector
NOT_IN_HARNESS: Final = "The item is not in the harness."
AND_MORE: Final = " and {n} more"
SELECTED: Final = "Selected {what}{more}."
SELECT_TWO: Final = "Select exactly two connectors, then connect them by signal names."

# copy, cut and paste of the canvas
N_CABLES: Final = "{n} cables"
SELECT_TO_COPY: Final = "Select connectors or a cable, then copy them."
COPIED_ITEMS: Final = "Copied {what}. Paste them with Ctrl+V."
UNDO_CUT: Final = "Cut {what}"
CUT_DONE: Final = "Cut {what}. Paste them with Ctrl+V."
CUT_DONE_WIRES: Final = (
    "Cut {what} and {n} wires to other connectors ({wires}). Ctrl+V brings back only the wires "
    "between pasted connectors; Ctrl+Z brings back all."
)
CLIPBOARD_NOT_HDS: Final = (
    "The clipboard holds no connectors of Harness Design Studio. Copy connectors first."
)
UNDO_PASTE_ITEMS: Final = "Paste connectors and cables"
PASTED_ITEMS: Final = "Pasted {names}."

# group wires, ungroup a cable
SELECT_TWO_WIRES: Final = "Select two or more wires, then group them."
UNDO_GROUP_CABLE: Final = "Group {n} wires into one cable"
UNDO_GROUP_BUNDLE: Final = "Group {n} wires into a bundle"
GROUPED_CABLE: Final = "Moved {n} wires into the new cable {cable}."
GROUPED_BUNDLE: Final = "Moved {n} wires into the new bundle {cable}."
SELECT_ONE_CABLE: Final = "Select one cable or wires of one cable, then ungroup it."
UNDO_UNGROUP: Final = "Ungroup cable {cable}"
UNGROUPED: Final = "Ungrouped {cable}: each wire has a cable of its own ({names})."
UNGROUP_DROPPED: Final = (
    "The single wires have no {fields}: on {cable} they named the whole cable. Give each wire "
    "its part in the Inspector."
)
# the part data that Ctrl+G could not carry to the new cable, named (HF2-14)
GROUP_DROPPED: Final = (
    "{cable} has no {fields}: the wires did not share them. Set them in the Inspector."
)
PART_FIELD_NAMES: Final = {
    "type": "type",
    "pn": "part number",
    "manufacturer": "manufacturer",
    "mpn": "manufacturer part number",
    "supplier": "supplier",
    "spn": "supplier part number",
}
# a harness edit on a tab that does not show the harness selection (HF2-13)
HARNESS_TABS_ONLY: Final = (
    "{what} works on the Harness and Wires tabs, where the selection shows. Nothing changed."
)
GROUP_WHAT: Final = "Group"
UNGROUP_WHAT: Final = "Ungroup"
DELETE_WHAT: Final = "Delete of harness items"
CUT_WHAT: Final = "Cut of harness items"
PASTE_WHAT: Final = "Paste of harness items"
SPLICE_WHAT: Final = "Add splice"
# the filter of the Wires tab hides selected wires: an edit leaves them (HF2-02)
HIDDEN_LEFT: Final = "The filter hides {wires} of the selection: they stay."
SELECT_TO_DELETE_SHOWN: Final = (
    "The selected wires are hidden by the filter. Select shown rows to delete, or clear the filter."
)

# solder joint
JOINT_TITLE: Final = "Add solder joint"
# the header line (VIS10-04); the rest is on How this works (F1)
JOINT_TEXT: Final = "A solder joint joins input wires to output wires at one point."
JOINT_MORE: Final = (
    "Its pins are IN1, IN2, … "
    "and OUT (one output) or OUT1, OUT2, … (several outputs). Give 1 to 64 of each, and at least "
    "3 pins in all. The rules and the harness plan take all its pins as one electrical node."
)
JOINT_INPUTS: Final = "Inputs"
JOINT_OUTPUTS: Final = "Outputs"
JOINT_INPUTS_TIP: Final = "The number of wires that go into the joint"
JOINT_OUTPUTS_TIP: Final = "The number of wires that leave the joint"
UNDO_ADD_JOINT: Final = "Add solder joint ({n} inputs, {m} outputs)"
ADDED_JOINT: Final = "Added solder joint {cid} with {n} inputs and {m} outputs."
# the inputs and outputs of a joint (the menu of a joint on the Harness tab, the Inspector)
JOINT_PIN_ACTIONS: Final[dict[tuple[str, bool], str]] = {
    ("input", True): "Add input",
    ("output", True): "Add output",
    ("input", False): "Remove input",
    ("output", False): "Remove output",
}
JOINT_PIN_TIPS: Final[dict[tuple[str, bool], str]] = {
    ("input", True): "Add one input pin IN… to the solder joint",
    ("output", True): "Add one output pin OUT… to the solder joint (OUT becomes OUT1)",
    ("input", False): "Remove the last input pin of the solder joint (only without wires)",
    ("output", False): "Remove the last output pin of the solder joint (only without wires)",
}
UNDO_JOINT_PIN: Final = "{action}: {cid}"
JOINT_PIN_DONE: Final[dict[bool, str]] = {
    True: "Added pin {pin} to {cid}: {n} inputs and {m} outputs now.",
    False: "Removed pin {pin} of {cid}: {n} inputs and {m} outputs now.",
}
TREAT_AS_JOINT: Final = "Treat as solder joint"
TREAT_AS_JOINT_TIP: Final = (
    "All pins of the connector are one electrical node, for example an imported lap splice"
)
UNDO_SET_JOINT: Final = "Treat {cid} as a solder joint"
UNDO_UNSET_JOINT: Final = "Treat {cid} as a connector"
SET_JOINT_DONE: Final = (
    "{cid} is a solder joint: all its pins are one node. For a crimp splice, set its "
    "termination in the panel on the right."
)
UNSET_JOINT_DONE: Final = (
    "{cid} is not a joint now: its pins are separate. Their terminations stay."
)

# ---- the canvas ----------------------------------------------------------------------------------
ADD_PIN_ROW: Final = "+ pin"
BLOCK_LABEL_TIP: Final = "Label on the plan: {label}"  # the second line of a block title
ADD_PIN_TIP: Final = "Add a pin."
RENAME_PIN_TIP: Final = "Double-click to rename the pin."
SET_SIGNAL_TIP: Final = "Double-click to set the signal."
UNDO_RENAME_PIN: Final = "Rename pin {cid}:{pin}"
UNDO_SET_SIGNAL: Final = "Set signal of {cid}:{pin}"
UNDO_ADD_WIRE_PINS: Final = "Add wire {a} - {b}"
WIRE_TIP: Final = "{wire}  colour {colour}{signal}"  # the tooltip of a wire on the canvas
NO_COLOUR_CODE: Final = "not given"
WIRE_PARALLEL: Final = "Parallel wire: {a} - {b} already has {wires}; {new} is added next to it."
UNDO_ADD_PIN: Final = "Add pin to {cid}"
UNDO_MOVE: Final = "Move {names}"
UNDO_ARRANGE: Final = "Arrange blocks"
ARRANGED: Final = (
    "Blocks arranged: near connectors left, splices and joints in the middle, far connectors "
    "right. Undo puts them back."
)
ARRANGED_ALREADY: Final = "The blocks stand in their columns already."
WIRE_MODE: Final = (
    "Wire mode: click a pin, then a second pin; the mode stays for the next wire. Esc stops."
)
WIRE_STOPPED: Final = "Wire mode stopped."
# after each wire of wire mode: the result and the next step (UX-CANVAS-03)
WIRE_ADDED_NEXT: Final = "Added wire {new} ({a} - {b}). Click the next pin; Esc stops wire mode."
WIRE_ADDED: Final = "Added wire {new} ({a} - {b})."
WIRE_NEXT: Final = "Click the next pin; Esc stops wire mode."

# ---- the Wires tab -------------------------------------------------------------------------------
NEW_WIRE_HINT: Final = "new wire: {pin}"  # {pin}: the first pin of the harness, else J1:1
PASTE_PROBLEM: Final = "Paste: {error}"
PASTE_NO_WIRE: Final = "Paste: the text holds no wire."
RENAMED_BY_MAP: Final = " Renamed by the signal map (row: team -> project): {renames}."
UNDO_PASTE_ONE: Final = "Paste {n} wire"
UNDO_PASTE: Final = "Paste {n} wires"
PASTED: Final = "{added} wires added, {updated} changed.{renamed}"
UNDO_SET_CELL: Final = "Set {column} of {cable}:{wire}"
UNDO_CHANGE_CELL: Final = "Change {column} of {cable}:{wire}"
NEW_WIRE_PROBLEM: Final = "New wire: {problem}"
UNDO_ADD_WIRE: Final = "Add wire"
ADDED_WIRE: Final = "Added wire {wire}: {a} - {b}."  # a wire typed in the new line
# a typed row whose ends have a wire already: it is that wire (as in a paste), not a new one
WIRE_THERE: Final = (
    "{a} - {b} has the wire {wire} already: {what}. For a second wire between these pins, type "
    "a new cable name in Cable."
)
WIRE_UPDATED: Final = "its values were changed"
WIRE_UNCHANGED: Final = "nothing changed"
END_NO_CONNECTOR: Final = "{end}: there is no connector {cid}."
END_NO_PIN: Final = "{end}: {cid} has no pin {pin}."
# E2E-H-17: a connector typed without a pin in From or To, whose pin is not clear
END_NEEDS_PIN: Final = "{end}: write connector:pin, such as {cid}:{pin}."
END_FROM: Final = "From"
END_TO: Final = "To"
WIRE_NEEDS_END: Final = "A wire needs at least one end on a pin."
WIRE_SAME_PIN: Final = "A wire cannot start and end on the same pin."
ROWS_WITH_PROBLEM_ONE: Final = (
    "{n} row with a problem: no wire was added. Correct the red rows or delete them.{renamed}"
)
ROWS_WITH_PROBLEM: Final = (
    "{n} rows with a problem: no wire was added. Correct the red rows or delete them.{renamed}"
)
# the text under the table while rows wait (the reason of a red row, not only its tooltip)
WAITING_ROWS: Final = "{n} pasted rows wait, {bad} with a problem. Row {row}: {problem}"
LENGTH_NEEDS_UNIT: Final = (
    "'{text}': cable {cable} has its length in {unit}. Write the unit, such as {text} {unit} "
    "or {text} m."
)
# a gauge or length is a value of the whole cable (AUD-16)
CABLE_FIELD_LABEL: Final = "{label} (cable {cable})"
CABLES_FIELD_LABEL: Final = "{label} (whole cable)"
UNDO_SET_CABLE_FIELD: Final = "Set {field} of cable {cable}"
CABLE_FIELD_SET: Final = "{field} of all {n} wires of {cable} set to {value}."
CABLE_FIELD_CLEARED: Final = "{field} of all {n} wires of {cable} cleared."

# ---- the Preview tab ----------------------------------------------------------------------------
PREVIEW_EMPTY: Final = "Add a connector to see the diagram."
PREVIEW_FAILED: Final = "WireViz cannot draw this harness: {error}"
# R200: Graphviz dot did not answer and was stopped, also on the second try of its own (R226); the
# next change draws it again
PREVIEW_DOT_STOPPED: Final = (
    "Picture not drawn: Graphviz dot did not finish in {seconds} s and was stopped, also on a "
    "second try. The next change draws it again; if it happens again, see Troubleshooting in the "
    "user manual."
)
PREVIEW_VIEW: Final = "Diagram"
PREVIEW_PANE: Final = "Preview"  # the name of the pane while it shows no diagram (HF7-25)
PREVIEW_DRAWING: Final = "Drawing the diagram…"
PREVIEW_STALE: Final = "The harness changed. The diagram is out of date until it is drawn again."
PREVIEW_WARNINGS: Final = "WireViz warnings: {text}"
PREVIEW_ZOOM_TIP: Final = "Ctrl+wheel zooms, a drag moves the diagram."
GRAPHVIZ_MISSING: Final = (
    "Graphviz is not installed, so there is no preview. Install it "
    "(Ubuntu: sudo apt install graphviz; Windows: winget install graphviz), then start again."
)

# ---- the document store -------------------------------------------------------------------------
EDIT_FAILED: Final = "{what}: {error}"
NO_FILE_YET: Final = "The harness has no file yet."
GIVE_FILE_NAME: Final = "Give a file name."
FILE_READ_ONLY: Final = "{name} is read-only. Save it with Save as under a new name."
NO_AUTOSAVE: Final = "No autosave copy: {error}"
UNDO_RESTORE: Final = "Restore autosave copy"
UNDO_QUOTE_WORDS: Final = "Quote the words that YAML reads as something else"

# ---- words that YAML reads as something else (R167) --------------------------------------------
# a long tooltip as rich text, which Qt wraps at about 80 letters (VIS8-13)
RICH_TIP: Final = "<qt>{text}</qt>"
QUOTE_TITLE: Final = "Words read as something else"
QUOTE_TEXT: Final = (
    "{name} writes {words} without quotes that YAML reads as something else, so the "
    "harness shows another value than the file means:\n\n{lines}\n\n"
    "Quote them writes each word as its line above says (in quotes, or a number without its "
    "leading zeros) and changes nothing else (the files before stay as .bak; Edit > Undo takes "
    "it back). Not now leaves the files as they "
    "are; Check lists the words as yaml-reads-as. A save writes them as the file writes them, "
    "in quotes, where the harness still has the value read."
)
QUOTE_TEXT_READ_ONLY: Final = (
    "{name} writes {words} without quotes that YAML reads as something else, so the "
    "harness shows another value than the file means:\n\n{lines}\n\n"
    "The file is read-only: write these words in quotes in the file, or ask its owner to. "
    "Check lists them as yaml-reads-as."
)
QUOTE_MORE: Final = "… and {n} more (Check lists them all)"
QUOTE_THEM: Final = "&Quote them"
QUOTED: Final = "Quoted {words} in {name}; the files before are kept as .bak."
QUOTE_FAILED: Final = "The words were not quoted: {error}"
QUOTE_DISK_FAILED: Final = "{error} Nothing was quoted."
QUOTE_CONFLICT: Final = "{why}. Nothing was changed."

# ---- the Inspector -------------------------------------------------------------------------------
FIELD_LABELS: Final[dict[str, str]] = {
    "id": "Name",
    "icd_doc": "ICD document",
    "icd_version": "ICD version",
    "icd_link": "ICD link",
    "icd_copied_from": "CON sheet copied from",
    "icd_updated": "CON sheet last update (YYYY-MM-DD)",
    "icd_order": "ICD pin order",
    "icd_note": "CON sheet note",
    "box_type": "Box connector type",
    "box_gender": "Box connector gender",
    "box_name": "Box connector name/part number",
    "depth_mm": "Depth (mm)",
    "part_id": "Part",
    "max_mating_cycles": "Max mating cycles",
    "current_a": "Current (A)",
    "strip_a_mm": "Strip A (mm)",
    "strip_b_mm": "Strip B (mm)",
    "length": "Length",
    "rows": "Pin rows",
    "checked_on": "Checked on (YYYY-MM-DD)",
    "emc_class": "EMC class",
    "checked_sha256": "Check hash (SHA-256)",
    "harness_label": "Harness label",
    "title": "Title",
    "pn": "Part number",
    "company": "Company",
    "description": "Description",
    "notes": "Notes",
    "connector_notes": "Notes",
    "bom_pn": "BOM part number",
    "bom_manufacturer": "BOM manufacturer",
    "bom_mpn": "BOM manufacturer part number",
    "bom_supplier": "BOM supplier",
    "bom_spn": "BOM supplier part number",
    "body_colour": "Colour",
    "cable_id": "Name",
    "cable_type": "Type",
    "cable_notes": "Notes",
    "shield_part_id": "Shield part",
    "template_name": "Template",
    "template_sheetsize": "Sheet size",
    "harness_kind": "Harness kind",
    "harness_implements": "Implements",
    "splice_termination": "Termination",
    "shield_end_a": "Shield end A",
    "shield_end_b": "Shield end B",
    "shield_pin_a": "Shield pin A",
    "shield_pin_b": "Shield pin B",
    "length_to": "Length measured to",
    "reqs": "Requirements",
    "harness_reqs": "Harness requirements",
    "pigtail": "Pigtail code",
    "pigtail_splice": "Pigtail leads spliced",
    "pigtail_length": "Pigtail lead length",
    "plan_side": "Plan side",
}
# the Pins field of a connector in the Inspector (V645-B-01)
PIN_COUNT_TIP: Final = (
    "The count of pins. Type a larger number to add pins at the end, with the next numbers, "
    "as + pin on the block does. To remove a pin, click its dot and press Delete."
)
PIN_COUNT_EMPTY: Final = "Type the count of pins, for example 4."
PIN_COUNT_FEWER: Final = (
    "{cid} has {n} pins. To remove a pin, click its dot on the canvas and press Delete."
)
# the end of the harness of a connector in the plan and the connection overview (TPL-01)
PLAN_SIDE_TIP: Final = (
    "The end of the harness that this connector is on in the harness sheet of the plan and in "
    "the connection overview: near (left) or far (right). Without it the wiring decides: the "
    "connectors on the inputs of a solder joint are near, those on its outputs far. Set it when "
    "the Check says that the ends cannot be told (plan-ends)."
)
# the CON sheet as the ICD gives it (R104 TPL-23)
ICD_ORDER_TIP: Final = (
    "The pins in the order of the pin table of the ICD, separated by commas (8, 9, 11, 12). The "
    "CON sheet and the near block of the harness sheet of the plan list them in this order, the "
    "other pins after them. Leave it empty for the pin order of the harness."
)
ICD_NOTE_TIP: Final = (
    "A note of your team that the CON sheet of the plan shows next to the Connector ID, for "
    "example why a default connector ID is used because the ICD names none."
)
BOX_NAME_TIP: Final = (
    "The Connector Name/Part Number of the CON sheet as the ICD writes it, such as the MPN of the "
    "box connector. Leave it empty and the sheet joins the box connector type, the pin count and "
    "the gender."
)
# the pigtail colour code of a connector (R94, hds.pigtail)
PIGTAIL_TIP: Final = (
    "The colour code of the factory pigtail of this connector (MIL-STD-681 or a code of your "
    "team, Design > Types of the project…). A wire put on pin n gets colour n of the code; the "
    "Check warns (pigtail-colour) about a wire in another colour."
)
# the factory leads spliced to the harness wires (R104 TPL-04, sidecar pigtail_splice)
PIGTAIL_SPLICE_TIP: Final = (
    "Tick it when the bench solders the factory leads of this pigtail to the harness wires at a "
    "splice. The harness wires then keep the colours of your team (the Check compares them with "
    "colours.json, not with the pigtail code), and the harness sheet of the plan prints the "
    "colour of each factory lead next to the wire colour, so the bench finds the lead by its "
    "colour. Apply pigtail colours then changes no wire."
)
# the length the bench cuts the factory leads to (roadmap R111, sidecar pigtail_length)
PIGTAIL_LENGTH_TIP: Final = (
    "The length that the bench cuts the factory leads of this pigtail to, with its unit: 150 mm "
    "or 18 in. The plan prints it next to each lead colour and in the pigtail table of the "
    "Notes sheet. Nothing is worked out from it; with spliced leads and no length the plan "
    "reads to fill in."
)
PIGTAIL_SPLICED: Final = (
    "Apply pigtail colours ({code}) on {cid}: no wire recoloured; its factory leads are spliced "
    "to the harness wires (Pigtail leads spliced), so the wires keep their colours and the plan "
    "prints the lead colours."
)
APPLY_PIGTAIL: Final = "Apply pigtail colours"
APPLY_PIGTAIL_TIP: Final = (
    "Give every wire on this connector the colour of its pin in the pigtail colour code, in one "
    "step (Ctrl+Z takes it back)."
)
UNDO_APPLY_PIGTAIL: Final = "Apply pigtail colours to {cid}"
PIGTAIL_APPLIED: Final = (
    "Apply pigtail colours ({code}) on {cid}: {n} wires recoloured{changes}{skipped}."
)
PIGTAIL_APPLIED_NONE: Final = (
    "Apply pigtail colours ({code}) on {cid}: every wire already has its colour{skipped}."
)
PIGTAIL_SKIPPED: Final = "; no colour in the code for pin {pins}"
PIGTAIL_NO_CODE: Final = (
    "{cid} has no pigtail colour code: choose one in the Inspector (Pigtail code) first."
)
REQS_TIP: Final = (
    "The requirement IDs that this item serves, with a comma between them, as the requirement "
    "tool writes them (sidecar reqs). The harness plan lists them on the sheet Requirements."
)
LOGO: Final = "Logo…"
LOGO_TIP: Final = (
    "A picture of your own (PNG, SVG, ...) in front of the company on the HTML page and the "
    "plan. A save copies it into the folder logo/ next to the harness."
)
NO_LOGO: Final = "No logo"
LOGO_NOW: Final = "Logo: {name}"  # beside Logo… and No logo; the Company field holds no HTML
LOGO_NONE: Final = "No logo picture"
COPY_CHECK_HASH: Final = "Copy check hash"
COPY_CHECK_HASH_TIP: Final = (
    "Copy the check hash of this connector as it is now (its type, pins and pin data, ICD and "
    "part fields) to the clipboard. After you checked the connector against its ICD, paste it "
    "into Check hash and type your name and the day: the rule connector-check-stale then tells "
    "when the connector changes."
)
CHECK_HASH_COPIED: Final = "Copied the check hash of {cid}: {digest}"
LOGO_TITLE: Final = "Choose the logo picture"
LOGO_FILTER: Final = "Pictures (*.png *.jpg *.jpeg *.gif *.svg *.bmp *.webp)"
UNDO_LOGO: Final = "Set the logo"
UNDO_NO_LOGO: Final = "Remove the logo"
LOGO_NOT_PICTURE: Final = "{name} is no picture file ({kinds})."
LOGO_TAKEN: Final = "{src} is another picture already. Rename the file first."
BOM_PART_TIP: Final = (
    "The part data that WireViz prints in the drawing and the BOM (WireViz pn, manufacturer, "
    "mpn, supplier, spn). For a bundle, give one value for each wire with a comma between them. "
    "The Part field is the part of config/parts.json that the rules read."
)
CABLE_TYPE_TIP: Final = "The type of the cable that WireViz prints, such as Shielded twisted pair"
NOT_SET: Final = "not set"  # the empty choice of the harness kind and of a splice termination
#: the label of the WireViz `wirelabels` entry of a wire, as in the wire list (AUD-22)
WIRE_LABEL: Final = "Wire label"
#: The text of a harness kind in its choice box (`hds.meta.KIND_NAMES`).
KIND_ITEM: Final = "{kind}: {name}"
KIND_TIP: Final = (
    "The kind of the harness (sidecar harness.kind). It chooses the config files of the kind. "
    "Not set: no kind. Your own kinds: Design > Types of the project…"
)
IMPLEMENTS_TIP: Final = (
    "The interfaces of the block diagram of the project that this harness implements (sidecar "
    "harness.implements), by id, such as IF-1, IF-3. The rule interface-tie checks that the "
    "harness mates both blocks of each. In the block diagram: Implement in open harness."
)
MATES_HARNESS_TIP: Final = (
    "For an inline, bulkhead or separation connector: the harness of the same folder that it "
    "plugs into, by its file name without .yml (sidecar mates_harness), with its connector in "
    "Mates connector. Give the pair in both harnesses; the project views then follow the pins "
    "into that harness. Leave Mates device empty."
)
IMPLEMENTS_NONE: Final = "The harness implements no interface of the block diagram."
IMPLEMENTS_NO_DIAGRAM: Final = (
    "The folder of this harness has no block diagram (system.blocks.yaml)."
)
IMPLEMENTS_UNREADABLE: Final = "The block diagram cannot be read: {error}"
IMPLEMENTS_LINE: Final = "{id}: {a} ↔ {b}, {name}"
IMPLEMENTS_UNKNOWN: Final = "{id}: not in the block diagram"
SHOW_IN_DIAGRAM: Final = "Show in block diagram"
SHOW_IN_DIAGRAM_TIP: Final = "Open the block diagram with the interfaces of this harness selected"
UNDO_IMPLEMENT: Final = "Implement {ids}"
IMPLEMENTED: Final = "The harness now implements {ids}. Save it to keep the tie."
IMPLEMENT_NOTHING_NEW: Final = "The harness already implements {ids}."
IMPLEMENT_NO_HARNESS: Final = "Open or start a harness in the Workbench first."
NEW_FROM_LINKS: Final = "New harness for {ids}"
NEW_FROM_LINKS_DONE: Final = (
    "New {kind} harness for {ids}: only its end connectors. Add the cable and the wires, then save "
    "it in {folder}."
)
#: The texts of the splice terminations (sidecar `termination` of pin 1 of a splice).
SPLICE_TERMINATIONS: Final[dict[str, str]] = {"crimp": "crimp splice", "solder": "solder joint"}
#: A pin termination of the project whose text differs from its name.
TERMINATION_ITEM: Final = "{key} ({name})"
SPLICE_TERMINATION_TIP: Final = (
    "How the wires are joined in the splice or joint. It goes into the sidecar (termination of "
    "pin 1, or of each pin of a joint)."
)
SHARED_BY_DESIGN: Final = "Shared by design"
SHARED_TIP: Final = (
    "Several wires on this pin by design. The rule pin-shared leaves the pin out. It goes into "
    "the sidecar (shared: true)."
)
NOT_TRUE_FALSE: Final = "{label}: '{text}' is not true or false."
MIXED: Final = "(several values)"
AUTO: Final = "(auto)"
AUTO_VALUE: Final = "{value} (auto)"
YES: Final = "yes"
NO: Final = "no"
A_WHOLE_NUMBER: Final = "a whole number"
A_NUMBER: Final = "a number"
NOT_A_NUMBER: Final = "{label}: '{text}' is not {kind}."
NO_CONNECTOR: Final = "There is no connector {cid}."
PIN_ROWS_NO_PIN: Final = "Pin rows: {cid} has no pin {pin}."
ICD_ORDER_NO_PIN: Final = "ICD pin order: {cid} has no pin {pin}."
NO_PIN: Final = "There is no pin {cid}:{pin}."
NAME_THE_CONNECTOR: Final = "Give the connector a name."
INSPECTOR_NAME: Final = "Inspector"  # the panel and its scroll area, for a screen reader (HF7-25)
INSPECTOR_EMPTY: Final = "Select a connector, a pin or wires to change their values."
INSPECTOR_MIXED: Final = (
    "{n} items of different kinds are selected. Select only connectors, only pins or only "
    "wires to change them together."
)
INSPECTOR_CONNECTOR: Final = "Connector {cid}"
INSPECTOR_PIN: Final = "Pin {cid}:{pin}"
INSPECTOR_CONNECTORS: Final = "{n} connectors"  # several, changed together (UX-CANVAS-04)
INSPECTOR_PINS: Final = "{n} pins"
INSPECTOR_CABLE: Final = "Cable {cable}"
INSPECTOR_WIRE: Final = "Wire {cable}:{wire}"
INSPECTOR_WIRES: Final = "{n} wires"
EDIT_CABLE: Final = "Edit cable {cable}"
EDIT_CABLE_TIP: Final = "Select the cable: its shield and shield ends"
AUTO_DIRECTION_TIP: Final = (
    "Read from the signal name; not written. Choose a direction to state it."
)
# the role that the role_map proposes is not a value: the plan and the values to fill in still
# ask for it, so it does not read as one (HF10-09: `return (auto)` was taken for the role)
AUTO_ROLE_VALUE: Final = "{value}? (proposed, not stated)"
AUTO_ROLE_TIP: Final = (
    "Proposed by the role_map of config/naming.json; not written, and the rules, the plan and "
    "the values to fill in do not read it. Type the role to state it."
)
UNDO_RENAME: Final = "Rename {old} to {new}"
UNDO_MOVE_WIRES: Final = "Move {n} wires into {cable}"
OWN_CABLES: Final = "cables of their own"
UNDO_SET_FIELD: Final = "Set {label}"
PIN_TABLE: Final = "Pin table…"
PIN_TABLE_TIP: Final = "Edit the pin labels and the pin data in a table. Paste from a spreadsheet."

# the WireViz metadata of the harness (in the .yml file), shown when nothing is selected
METADATA_HEADING: Final = "WireViz metadata (in the .yml file)"
METADATA_TIP: Final = (
    "WireViz writes these values into its HTML page. The Workbench fills in none of them: "
    "type them."
)
TEMPLATE_TIP: Final = "The HTML template of WireViz. Empty: simple."
SHEETSIZE_TIP: Final = "The sheet size of the template din-6771."
AUTHORS: Final = "Authors"
REVISIONS: Final = "Revisions"
AUTHOR_COLUMNS: Final = ("Role", "Name", "Date")
REVISION_COLUMNS: Final = ("Revision", "Name", "Date", "Changes")
METADATA_TABLE_HINT: Final = (
    "Type in the empty last row to add a row. Clear the first cell to remove a row."
)
METADATA_NOT_TABLE: Final = "metadata {item} is not a WireViz table. Change it in the .yml file."
METADATA_NOT_A_BLOCK: Final = "metadata is not a WireViz table. Change it in the .yml file."
ENTRY_KEY_FIRST: Final = "{table}: type the {column} first."
ENTRY_KEY_TAKEN: Final = "{table}: {key} is there already."
UNDO_SET_ROW: Final = "Set {table}: {key} {column}"
UNDO_ADD_ROW: Final = "Add {table}: {key}"
UNDO_REMOVE_ROW: Final = "Remove {table}: {key}"

# the accessories of a connector or a cable (WireViz additional_components, roadmap R6)
ACCESSORIES: Final = "Accessories"
ACCESSORIES_TIP: Final = (
    "Backshells, sleeving, heat shrink, labels and other parts that go with this one (WireViz "
    "additional_components, in the .yml file). WireViz lists each one in the BOM."
)
ACCESSORIES_NAME: Final = "Accessories of {name}"
ACCESSORY_COLUMNS: Final = (
    "Type",
    "Subtype",
    "Qty",
    "Unit",
    "Multiplier",
    "Manufacturer",
    "MPN",
    "Supplier",
    "SPN",
    "Part number",
    "Part",
)
#: the Part column as a screen reader names it: not "Part" beside "Part number" (A11Y3-13)
ACCESSORY_PART_SPOKEN: Final = "Part ID for the mass budget"
ACCESSORY_PART_TIP: Final = (
    "The part ID of this accessory in config/parts.json (sidecar part_id, not the WireViz part "
    "number). Its mass counts in the mass budget: mass_g per piece, or mass_g_per_m when the "
    "accessory is a length (unit mm, cm, m, km, in or ft, or the multiplier length). Empty: "
    "the budget "
    "shows the line as to fill in."
)
ACCESSORY_MULTIPLIER_TIP: Final = (
    "The BOM quantity is Qty times this value of the {part}: {words}. Empty: Qty as it is."
)
ACCESSORIES_HINT: Final = (
    "Type a type in the empty last row to add an accessory. Clear its type to remove it. "
    "Paste from a spreadsheet."
)
UNDO_SET_ACCESSORY: Final = "Set accessory {column} of {name}"
UNDO_ADD_ACCESSORY: Final = "Add accessory {type} to {name}"
UNDO_REMOVE_ACCESSORY: Final = "Remove accessory {type} from {name}"
UNDO_PASTE_ACCESSORIES: Final = "Paste accessories of {name}"

# ---- the dialogs ---------------------------------------------------------------------------------
# The text of the old Help > Getting started box. Help > User manual (R75, docs/QUICK_START.md
# first) took its place; hds.gui.dialogs still names it (that module is being split, R77), and
# the layout test of the text window uses it as a long text. Take both away together.
GETTING_STARTED: Final = """\
1. Click "New harness…" (Ctrl+N) and choose its kind. Then click "Add connector" on the \
toolbar. Type a name and the pins, for example 1-8, A1-A8 or 1, 2, GND, or pick a connector \
of the connector library in "From library". Click "Add". The dialog stays open for the next \
connector.
2. Click "Add splice" to add a splice. Right-click a wire to split it.
3. Click "Wire", then drag from one pin to a different pin. You can also drag from a pin \
without "Wire". Drag again from the same pin to add more wires to it.
4. On the Wires tab, you can paste a wire list from a spreadsheet. The columns are From, To, \
Cable, Wire label, Colour, Gauge, Length, Part and Note. From and To are connector:pin, for \
example J1:3. Write the units: 0.25 mm2, 450 mm.
5. Select an item to change its values in the panel on the right. An empty field means \
"not given". The tool does not fill in values for you.
6. Click "Check" to apply the ECSS rules. A rule that needs a missing value shows as \
"not checked".
7. Click "Export" to write the diagram, the BOM, the harness plan (.ods) and the rule report.
8. "Save" writes a pure WireViz .yml file. Extra data goes to a .meta.yaml file next to it.
9. "File > Open example…" copies an example into a folder and opens it; "flatsat/" is a \
complete project with its block diagram and 14 harnesses. "Edit > Find…" (Ctrl+F) finds an \
item by name or signal; "Edit > Go to…" (Ctrl+P) opens a harness, block, link or requirement \
ID of the project by its name; "Help > Find command…" (Ctrl+Shift+P) finds any command by its \
name. \
Ctrl+1 to Ctrl+5 show the tabs System, Harness, Wires, Pin matrix and Preview (View menu). \
"Insert > Devices…" adds a device.
10. "Insert > Connect pins…" adds wires between lists and ranges of pins, for example 1-4 to \
24-21. "Pin table…" in the panel on the right edits the pins of the selected \
connector in a table. With nothing selected, the panel also edits the WireViz metadata: title, \
part number, template, authors and revisions.
11. "Design > Check against ICD…" compares the harness with the ICD it was drawn from: a wire \
list (.csv, .tsv, .xlsx or .ods, with the columns of step 4) or a KiCad netlist (.net). It lists \
the connections that are missing, extra, crossed, miswired or duplicated, and the signal names \
that differ. It changes nothing.
12. A connector added from the connector library keeps the name of its entry. When the entry \
changes, the rule library-drift of "Check" warns and says what differs. Select the connector and \
click "Update from library" in "Insert > Connector library…" to take the library version. Its \
wires, mates and label stay.
13. The "System" tab shows the one block diagram of the project: devices, subsystems and the \
interfaces between devices (for example RS422 data, 28 V power), with no connectors or pins. You \
draw, change and use it right there, with no second window. "Block diagram" on the toolbar \
(also "File > Block diagram…" and Ctrl+Shift+B) shows the diagram of the folder of the open \
harness; with none, choose the project folder ("Open project…" on the System tab does the same). \
A folder without a diagram shows "Create diagram": only this click makes one.
14. Add blocks with "Unit" (or B, or a double-click on the canvas), "EGSE", "GSE" and \
"Facility". Drag from the edge of a block to another block to add a link. A new block is a plain \
named box until you choose its library device. Every change is saved at once; the file as it was \
opened stays in system.blocks.yaml.bak, and Ctrl+Z takes any change back. While the System tab \
shows, Undo, Copy, Paste, Delete and Check act on the diagram, and the "Diagram" menu holds its \
actions: Align, Right-angle lines, Export picture, Types of the project… and more. "Lines" in \
the Properties (nothing selected) draws the links right-angle or straight, on the canvas and in \
the pictures; where two links cross, one jumps over the other.
15. Double-click a link to open its harness, or to start it when it has none. A block with a \
library device shows its connectors as ports on its edge: drag from a port to the other block of \
its link to start the harness with those connectors. "Diagram > Implement in open harness" ties \
the open harness to the selected links. A diagram that another Workbench has open shows \
read-only, with "Edit anyway".
16. "File > Project report…" writes one .ods file on all harnesses of a folder: the status of \
each harness (rules, release blockers, outputs, mass), the interfaces between devices, the box \
pins, the requirement trace and the check against the block diagram. It reads the saved files.
17. The shipped block types, models, interface types, harness kinds and pin terminations are \
only defaults. "Design > Types of the project…" adds your own, and changes, hides, renames or \
removes them; a rename or removal changes every file of the project that uses the name.
18. "Design > Team standards…" saves the config folder as a standard of your team and applies \
a standard to the config folder of a new project.

The Preview tab needs Graphviz (the "dot" program)."""
# Help > User manual (R75, hds.gui.manual_window)
MANUAL_TITLE: Final = "User manual"
MANUAL_PICTURE_TITLE: Final = "Picture of the user manual"
MANUAL_SEARCH: Final = "Search the manual"
MANUAL_CONTENTS: Final = "Contents"
MANUAL_PAGE: Final = "Page of the manual"
MANUAL_BACK: Final = "Back"
MANUAL_FORWARD: Final = "Forward"
MANUAL_OFFLINE: Final = "A click on a web address copies it: the Workbench opens no web page."
MANUAL_LINK_COPIED: Final = (
    "Copied {address} to the clipboard. Paste it into your web browser: the Workbench opens no "
    "web page."
)
MANUAL_LINK_HOVER: Final = "{address}: a click copies this address."
MANUAL_NOT_HERE: Final = (
    "{target} is not a page of this manual. The README is in the PDF documents of the "
    "installer packages (docs folder); the examples open with File > Open example…."
)
MANUAL_HITS: Final = "Sections with all the words “{text}”: {n}, best first. Enter opens the first."
MANUAL_NO_HITS: Final = "No section holds “{text}”. Try fewer or shorter words."
MANUAL_MISSING: Final = (
    "The pages of the manual are not installed ({folder}). The PDF documents of the "
    "installer packages hold the same text."
)
ABOUT_TITLE: Final = "About Harness Design Studio"
# The About window: the version, the credits of every source (the short form of CREDITS.md) and
# the disclaimer (the short form of DISCLAIMER.md). Names only, no address (rule 6).
# tests/test_credits.py checks that each work named here is on CREDITS.md.
ABOUT: Final = (
    "Harness Design Studio {version}\n"
    "WireViz {wireviz}\n\n"
    "Harness Design Studio edits WireViz harness files.\n"
    "WireViz makes the diagram and the BOM.\n"
    "Licence: GNU General Public License version 3 only (GPL-3.0-only).\n"
    "Copyright 2020-2026 Daniel Rojas and the WireViz contributors; 2026 0h3xn4\n\n"
    "Built on the work of others:\n"
    "- WireViz, by Daniel Rojas and the WireViz contributors (GPL-3.0)\n"
    "- Graphviz, by AT&T Corp. and the Graphviz authors (EPL-1.0)\n"
    "- Python (PSF licence); Qt and Qt for Python, PySide6 (LGPL-3.0)\n"
    "- click, PyYAML, Pillow, graphviz, openpyxl, et-xmlfile, defusedxml\n"
    "- The fonts Inter (also embedded in each PDF) and JetBrains Mono (SIL Open Font "
    "License 1.1)\n"
    "- Icons from Lucide and Feather (ISC, MIT)\n\n"
    "The rules and manuals refer to the standards\n"
    "ECSS-Q-ST-30-11C, ECSS-E-ST-20-07C, ESCC 3901, NASA-STD-8739.4A, MIL-STD-681.\n\n"
    "The full list, with the authors and licences: CREDITS.md in the repository and in "
    "the User Manual PDF. The licence texts: the folder LICENSES of a release package.\n\n"
    "Disclaimer:\n"
    "This program comes with no warranty. It is not certified or qualified for any use and "
    "makes no claim of compliance with a standard. Its outputs can be wrong: qualified "
    "engineers must check each design before it is built. None of the authors or publishers "
    "named above made, checked or endorsed this program. Names of products, companies and "
    "standards belong to their owners. The example data is made up. The full text: "
    "DISCLAIMER.md."
)
NO_BLOCKING: Final = "hds dialogs do not block; call present()."

# a part of a reviewed parts.json
PART_NOT_LISTED: Final = "{pid} is not in the parts list (config/parts.json)."
PART_NUMBER: Final = ", part number {number}"
NOT_RECORDED: Final = "not recorded"
NO_DESCRIPTION: Final = "no description"
PART_WHAT: Final = "{pid}: {description}."
PART_MAKER: Final = "Maker: {maker}."
PART_APPROVAL: Final = "Approval: {approval}."
PART_UNVERIFIED: Final = "Unverified example data."
PART_RATINGS: Final = "Ratings: {ratings}."
PART_ITEM: Final = "{pid}: {description}"
# a generic part (R98): a default of the materials list, to replace by the actual part later
PART_GENERIC: Final = (
    "Generic part: a default of the materials list; replace it by the actual part."
)
PART_GENERIC_ITEM: Final = "{item} (generic)"
PART_WRITES: Final = "Writes the WireViz part fields {fields} and the sidecar part {pid}."
PART_NO_RATINGS: Final = "Ratings: not given."
# the words and the unit of each rating key of parts.json (`hds.drc.parts.RATING_KEYS`) in the
# part note: "max_temp_c 200.0" read as a code (VIS7-08); a key of the team's own stays as written
PART_RATING_WORDS: Final = {
    "contact_current_a": ("contact current", "A"),
    "rated_voltage_v": ("rated voltage", "V"),
    "dielectric_withstand_v": ("dielectric withstand", "V"),
    "max_temp_c": ("max temp", "°C"),
    "mating_cycles": ("mating cycles", ""),
    "shield_insulated": ("shield insulated", ""),
    "conductive_finish": ("conductive finish", ""),
    "resistance_ohm_per_km": ("resistance", "Ω/km"),
}
PART_RATING_YES: Final = "yes"
PART_RATING_NO: Final = "no"

# Add connector
ADD_CONNECTOR_TITLE: Final = "Add connector"
PINS_PLACEHOLDER: Final = "8, 1-8, A1-A8 or 1, 2, GND"
NAME: Final = "Name"
PINS: Final = "Pins"
TYPE: Final = "Type"
SUBTYPE: Final = "Subtype"
PART: Final = "Part"
ADD: Final = "Add"
UNDO_ADD_CONNECTOR: Final = "Add connector {cid}"
ADDED: Final = "Added {cid}."
ADDED_CONNECTOR: Final = "Added connector {cid}."
FROM_LIBRARY: Final = "From library"
NEW_CONNECTOR_ITEM: Final = "New connector (type its pins below)"
#: An entry of the connector library in the From library list: name, then what it is.
LIBRARY_ITEM: Final = "{name}: {what}"
LIBRARY_ITEM_PINS: Final = "{n} pins"
LIBRARY_ITEM_PIN: Final = "1 pin"
FROM_LIBRARY_TIP: Final = (
    "Pick a connector of the connector library, or type a part of its name, type or part number."
    " Its pins, pin labels and part data come from the library."
)
BROWSE_LIBRARY: Final = "Library…"
BROWSE_LIBRARY_TIP: Final = (
    "Open Insert > Connector library…: the library folder, the devices and cables, the pins of "
    "each entry"
)
NO_LIBRARY_SET: Final = (
    "No connector library is set. Click Library… to choose its folder, or give it in "
    "config/library.json."
)
LIBRARY_EMPTY: Final = "The library {folder} has no connectors. Click Library… to see it."
LIBRARY_ENTRY_NOTE: Final = "From {file}. Part: {part}. Pin labels: {labels}."
LIBRARY_ENTRY_MATES: Final = (
    " It plugs into {device} {connector} (mates_device and mates_connector)."
)
PICK_FROM_LIST: Final = (
    "{text} is not a connector of the library. Pick one from the list, or pick New connector."
)

# Waive
WAIVE_TITLE: Final = "Waive a warning"
WAIVE_TEXT: Final = "Rule {rule} on {target}. Write why it is acceptable."
REASON_PLACEHOLDER: Final = "Reason (required)"
REASON: Final = "Reason"
WAIVE: Final = "Waive"
WAIVE_TYPED_TITLE: Final = "Waive with the typed reason?"
WAIVE_TYPED_TEXT: Final = (
    "The reason for {rule} on {target} is typed but not waived. Waive it now, or discard "
    "the typed reason?"
)
WAIVE_DISCARD: Final = "Discard the reason"
REASON_MISSING: Final = "Write a reason. A waiver without a reason is not permitted."
WAIVED_BY: Final = "Waived by"
WAIVED_BY_PLACEHOLDER: Final = "Who accepts it (required)"
BY_MISSING: Final = "Write who accepts the warning."
UNDO_WAIVE: Final = "Waive {rule} on {target}"
WAIVED_DONE: Final = (
    "Waived {rule} on {target}. Edit > Undo takes the waiver back. Not saved yet: Ctrl+S saves "
    "the harness with it."
)
WAIVED_REPLACED: Final = (
    "Waived {rule} on {target}; the new waiver replaces the one that no longer applied. "
    "Edit > Undo takes it back. Not saved yet: Ctrl+S saves the harness with it."
)
REMOVE_WAIVER: Final = "Remove waiver"
REMOVE_WAIVER_TIP: Final = (
    "Remove the waiver of the selected item from the sidecar: the finding is open again "
    "(Edit > Undo brings the waiver back)"
)
UNDO_REMOVE_WAIVER: Final = "Remove waiver of {rule} on {target}"
REMOVED_WAIVER: Final = "Removed the waiver of {rule} on {target}. Edit > Undo brings it back."

# Check
CHECK_TITLE: Final = "Check ECSS rules"
CHECK_COLUMNS: Final = ("Rule", "Target", "Text")
FINDINGS: Final = "Findings"
CHECK_AGAIN: Final = "Check again"
SHOW_FINDING_TIP: Final = "Select the target of the finding on the canvas"
WAIVE_MORE: Final = "Waive…"
CHECK_STALE: Final = 'The harness changed. Click "Check again".'
CHECK_STALE_SLOW: Final = (
    "The harness changed. The last check took {seconds:.1f} s, so it does not run by itself: "
    'click "Check again".'
)
CHECK_RUNNING: Final = "The harness changed. Checking again…"
# the rule on the printed text size has Graphviz draw the harness first, in the background (CHKH-03)
CHECK_DRAWING: Final = "Checking… Graphviz draws the harness for the rule on the printed text size."
CHECK_CANNOT_RUN: Final = "The check cannot run: {error}"
CHECK_SUMMARY: Final = (
    "{errors} errors, {warnings} warnings, {waived} waived, {not_checked} rules not checked."
)
RELEASE_NONE: Final = "Release check: no blocker."
RELEASE_NOT_READY: Final = (
    "Release check: not ready ({kinds}). Fix each one, or waive it with a written reason."
)
RELEASE_KIND: Final = "{kind}: {n}"
RELEASE_KINDS: Final = {
    "error": "open errors",
    "part-unapproved": "parts not approved",
    "wire-end-open": "open wire ends",
    "connector-check-stale": "stale connector checks",
    "config-placeholder": "placeholder config files",
    "config-missing": "missing config",
}
RELEASE_TIP: Final = (
    "Open errors, unapproved or example parts, open wire ends, stale connector checks and "
    "placeholder or missing config files block a release until they are fixed or waived with "
    "a reason."
)
GROUP_FINDINGS: Final = "Findings ({n})"
GROUP_WAIVED: Final = "Waived ({n})"
GROUP_NOT_CHECKED: Final = "Not checked ({n})"
# how a rule judged, where the reader must know it (VAL1-04): no finding, nothing missing
GROUP_NOTES: Final = "Notes on the method ({n})"
# a row of the Check window as a screen reader reads it (A11Y-19): "Findings (2). error:
# wire-gauge on W1:1: …" (in a folded group the group row names the rule)
CHECK_ROW_SPOKEN: Final = "{group}. {what}: {text}"
CHECK_ROW_ON: Final = " on {target}"
GROUP_NO_LONGER: Final = "Waivers that no longer apply ({n})"
GROUP_CONFIG_BLOCKERS: Final = "Config files that block a release ({n})"
CONFIG_BLOCKER_TIP: Final = (
    'Review the values of the file and set "placeholder": false, or waive it with a written '
    "reason (Waive…)."
)
FINDING_RULE: Final = "{severity}: {rule}"
RULE_GROUP_TEXT: Final = "{n} findings of {title}: {targets}"
RULE_GROUP_MORE: Final = " and {n} more"
RULE_GROUP_TIP: Final = (
    "Open the row to see each finding and to waive one. Show selects all of them on the canvas."
)
WAIVED_REASON: Final = "Reason: {reason}"
WAIVED_RECORD: Final = "Reason: {reason} (waived by {by} on {on})"
HOW_TO_FIX: Final = "How to fix: {fix}"
SELECT_A_FINDING: Final = (
    "Select a finding to see how to fix it. Double-click it or press Enter to show it on the "
    "canvas."
)
TARGET_NOT_ON_CANVAS: Final = "The target of this finding is not on the canvas."

# Check against ICD (Design menu, `hds.verify_icd`: the logic of `verify --against`)
# File > Compare with file… (REC-19, `hds.diff`: the logic of `diff OLD NEW`)
COMPARE_TITLE: Final = "Compare with file"
COMPARE_CHOOSE: Final = "Choose the harness file to compare with"
# only harness files: a sidecar or system.blocks.yaml is no harness (V645-R-04)
COMPARE_FILTER: Final = "WireViz harness (*.yml)"
COMPARE_COLUMNS: Final = ("Kind", "Name", "Change", "Fields")
COMPARE_DIFFERENCES: Final = "Differences"
COMPARE_FILE: Final = "Compared with: {path}"
COMPARE_NO_FILE: Final = 'Compared with: nothing yet. Click "Choose file…".'
COMPARE_CHOOSE_BUTTON: Final = "Choose file…"
COMPARE_AGAIN: Final = "Compare again"
COMPARE_COPY_TIP: Final = "Copy the report as text, as the command diff prints it"
COMPARE_SHOW_TIP: Final = "Select the connector, pin, cable or wire of the row on the canvas"
COMPARE_STORES_NOTHING: Final = (
    "The open harness, with its unsaved changes, against the other file and its sidecar. "
    "Added: only in the other file; removed: only in the open harness. Nothing is written."
)
COMPARE_EQUAL: Final = "{name} and the other file are the same: no difference."
COMPARE_DIFFERENT: Final = (
    "{name} against the other file: {added} added, {removed} removed, {changed} changed."
)
COMPARE_CHANGE: Final = {"added": "added", "removed": "removed", "changed": "changed"}
COMPARE_CANNOT_RUN: Final = "The comparison cannot run: {error}"
COMPARE_SELECT: Final = 'Select a row and click "Show" to see it on the canvas.'
COMPARE_NOTHING_TO_SHOW: Final = (
    "It is not in the open harness or not on the canvas, so there is nothing to show."
)
ICD_TITLE: Final = "Check against ICD"
ICD_CHOOSE: Final = "Choose the ICD wire list or KiCad netlist"
ICD_FILTER: Final = (
    "ICD wire list or KiCad netlist (*.csv *.tsv *.txt *.xlsx *.xlsm *.ods *.net);;"
    "Wire list (*.csv *.tsv *.txt *.xlsx *.xlsm *.ods);;KiCad netlist (*.net);;All files (*)"
)
ICD_COLUMNS: Final = ("Kind", "ICD", "Harness", "Difference")
ICD_DIFFERENCES: Final = "Differences"
ICD_FILE: Final = "ICD: {path}"
ICD_NO_FILE: Final = 'ICD: none. Click "Choose ICD…".'
ICD_CHOOSE_BUTTON: Final = "Choose ICD…"
ICD_COPY: Final = "Copy"
ICD_COPY_TIP: Final = "Copy the report as text, as the command verify --against prints it"
ICD_COPIED: Final = "Copied the report to the clipboard."
ICD_SHOW_TIP: Final = "Select the wires of the difference on the canvas"
ICD_MATCH: Final = "The harness matches the ICD: {connections}, no difference."
ICD_DIFFERENT: Final = "{n} differences ({counts}) in {connections} of the ICD."
ICD_ONE_DIFFERENT: Final = "1 difference ({counts}) in {connections} of the ICD."
ICD_CONNECTIONS: Final = "{n} connections"
ICD_ONE_CONNECTION: Final = "1 connection"
ICD_RENAMED: Final = "Renamed by naming.json before the check: {lines}"
ICD_CANNOT_RUN: Final = "The ICD check cannot run: {error}"
ICD_NO_WIRES: Final = "It names no wire of the harness, so there is nothing to show."
ICD_SELECT: Final = 'Select a difference and click "Show" to see its wires on the canvas.'
ICD_STORES_NOTHING: Final = (
    "The ICD is read for this check only. Nothing is stored, and the harness is not changed."
)

# File > Project report… (`hds.project_report`)
REPORT_TITLE: Final = "Project report"
# one short sentence: NVDA reads it again on some Tab moves (A11YWIN-08); the rest is said on
# the field and the button it is about (`a11y.field_help`)
REPORT_TEXT: Final = "Writes one .ods file on all harnesses of a folder and changes no harness."
REPORT_FOLDER: Final = "Project folder (the folder of the harnesses)"
REPORT_FOLDER_HELP: Final = (
    "It reads the saved files and the config/ folder of the project folder, as the command line "
    "does."
)
REPORT_WRITE_HELP: Final = (
    "The report holds the status of each harness (rules, release blockers, outputs, mass), the "
    "interfaces between devices, the box pins, the connection list, the requirement trace "
    "matrix and the check against the block diagram (system.blocks.yaml)."
)
REPORT_WRITE: Final = "Write report…"
REPORT_BUSY: Final = "Writing…"
REPORT_RUNNING: Final = "Reading the harnesses of {folder}…"
# what the report reads now, under REPORT_RUNNING, by part of `hds.project_report.STEPS`, and
# its writing; a big project takes most of a minute (PERF-01)
REPORT_STEPS: Final = {
    "status": "Checking harness {k} of {n}…",
    "diagram": "Checking the block diagram and the requirements…",
    "interfaces": "Reading the interfaces, connections and parts…",
    "to fill in": "Counting the values to fill in: harness {k} of {n}…",
    "retest": "Reading the tests to repeat…",
    "write": "Writing the .ods file…",
}
REPORT_SAVE_TITLE: Final = "Save the project report"
REPORT_FILTER: Final = "OpenDocument spreadsheet (*.ods)"
REPORT_NO_FOLDER: Final = "There is no folder {folder}."
REPORT_UNSAVED: Final = (
    "{name} has changes that are not saved. The report reads the saved file: save it first to "
    "include them."
)
REPORT_WROTE: Final = "Wrote {path}."
# the path of a result on the clipboard: no folder or file is opened (rule 6, UX-FILES-04)
COPY_PATH: Final = "Copy path"
COPY_FOLDER_PATH: Final = "Copy folder path"
PATH_COPIED: Final = "Copied {path} to the clipboard."
REPORT_LINE: Final = "{part}: {result}"
# File > Retest list… (`hds.ods.retest`, roadmap R168)
RETEST_TITLE: Final = "Retest list"
RETEST_TEXT: Final = (
    "Which tests to repeat after a change: the harness in the editor against the plan that "
    "people filled in."
)
# the rest of the intro, said on the plan field (A11Y-84: NVDA read the whole intro on Tab)
RETEST_PLAN_HELP: Final = (
    "New and changed tests are to repeat; the unchanged ones keep the results written before "
    "the change, and nothing is carried over: whether the rework disturbed them is for the team "
    "to decide. The plan is only read."
)
RETEST_PLAN: Final = "Filled-in plan"
RETEST_PLAN_HINT: Final = "The plan (.ods) with the results written before the change"
RETEST_FILTER: Final = "OpenDocument spreadsheet (*.ods)"
RETEST_SUMMARY: Final = "Tests to repeat"
RETEST_WRITE: Final = "Write retest list"
RETEST_NO_FILE: Final = "Save the harness first: the plan is found in the folder of its file."
RETEST_NO_PLAN: Final = (
    "Choose the plan that people filled in (export the harness first when it has none)."
)
RETEST_CANNOT: Final = "The retest list cannot be made: {error}"
RETEST_COUNTS: Final = "Against {plan}: {counts}."
RETEST_NONE: Final = "No test to repeat."
RETEST_WROTE: Final = "Wrote {name} in {folder}: {counts}."
REPORT_SUMMARY: Final = "Summary of the report"
REPORT_STOPPED: Final = "No report was written: {error}"
REPORT_CANCELLED: Final = "No report was written."
# a filled-in Mate or Chain test sheet is never replaced without a word (HF4-01)
REPORT_BENCH_TITLE: Final = "Replace a filled-in report?"
REPORT_BENCH_TEXT: Final = (
    "{name} holds {n} filled-in bench row(s) of its Mate or Chain test sheet (measured values, "
    "names, dates). The new report replaces it and keeps the old file with these rows as "
    "{copy}."
)
REPORT_BENCH_GO: Final = "Replace and keep a copy"
REPORT_KEPT: Final = "Kept the old report as {copy}."

# File > Export project… (`hds.project_export`, roadmap R88)
PEXP_TITLE: Final = "Export project"
# the intro keeps one short sentence: NVDA reads it again on some Tab moves (A11YWIN-03); the
# rest is said on the field it is about (`a11y.field_help`)
PEXP_TEXT: Final = (
    "Exports every ticked harness of the folder as File > Export… does, into the folder of its "
    "last export."
)
PEXP_FOLDER: Final = "Project folder (the folder of the harnesses)"
PEXP_FOLDER_HELP: Final = (
    "It reads the saved files and the config/ folder of the project folder, as the command line "
    "does."
)
PEXP_TABLE_HELP: Final = (
    "Each ticked harness gets its diagram, BOM, harness plan, rule report and provenance file. "
    "The harnesses whose outputs are not current are ticked (from their provenance files)."
)
PEXP_COLUMNS: Final = ("Harness", "Outputs", "Output folder", "Why")
PEXP_ROOT: Final = "(project folder)"  # the output folder is the project folder itself
PEXP_GUARDED_TIP: Final = (
    "Export asks first: outputs of this harness were changed after the last export, or its "
    "plan holds written test results."
)
PEXP_EXPORT: Final = "Export {n} harness{es}"
# R200: after Graphviz dot was stopped on a harness: the same button exports it again
PEXP_TRY_AGAIN: Final = "Try again: export {n} harness{es}"
PEXP_EXPORT_NO_LIST: Final = "Export"  # no count while the list is read (VIS5-17)
PEXP_READING: Final = "Reading the harnesses of {folder}…"
PEXP_NO_LIST: Final = "The harnesses cannot be listed: {error}"
PEXP_NEED: Final = "{n} of {total} harness{es} {are} not current and {are} ticked."
# after an export the list is read again: the ones still not current are ticked again (VIS3-05)
PEXP_NEED_AGAIN: Final = "{n} still {need} an export (ticked again)."
PEXP_ALL_CURRENT: Final = "The outputs of all {total} harness{es} are current."
# some are not current but none is ticked: unreadable, or open with unsaved changes (HF5-18)
PEXP_SOME_CURRENT: Final = "The outputs of {n} of {total} harness{es} are current."
PEXP_CANNOT_READ: Final = "Cannot be read, so not exported: {names}."
PEXP_UNSAVED: Final = "{name} has changes that are not saved: save it first to export it."
PEXP_STATE_UNSAVED: Final = "unsaved changes"
PEXP_UNSAVED_LINE: Final = "{name}: not exported, it has changes that are not saved"
PEXP_FILLED: Final = "its plan holds {n} written test result{s}"
# a ticked PDF that the last export of a current harness did not write (R121): that harness is
# ticked too, so that the bench never gets the folder without it
PEXP_NO_PDF: Final = "its last export wrote no PDF for print"
PEXP_NO_OVERVIEW: Final = "its last export wrote no connection overview"
PEXP_LACKS: Final = "{n} current harness{es} {are} ticked too: {why}."
PEXP_NO_LABELS: Final = "its last export wrote no label list"  # R142
# the why of PEXP_LACKS for any mix of the ticked outputs (R142): the names joined with "or"
PEXP_LACKS_WHAT: Final = "the last export wrote no {what}"
PEXP_LACKS_NAMES: Final = ("PDF for print", "connection overview", "label list")
PEXP_RUNNING: Final = "Exporting {name} ({k} of {n})…"
PEXP_SUMMARY: Final = "What the last export did"
PEXP_STOPPED: Final = "The export stopped: {error}"
PEXP_CANCELLED: Final = "Nothing was exported."
# Stop in Export project (V645-S-06)
PEXP_STOP: Final = "Stop"
PEXP_STOP_HELP: Final = (
    "Stop the export: the harnesses that are being exported are finished, no other is started. "
    "Closing the window stops it too."
)
PEXP_STOPPING_BUTTON: Final = "Stopping…"
PEXP_STOPPING: Final = (
    "Stopping: the harnesses that are being exported are finished, no other is started."
)
# outputs changed by hand and filled-in plans are never replaced without a word (HF3-04, HF4-01)
PEXP_REPLACE_TITLE: Final = "Replace changed outputs?"
PEXP_REPLACE_TEXT: Final = (
    "The export replaces these files:\n{files}\n\nA plan with written test results is kept "
    "as <name>.results\u2011<date>.ods next to it. Save a copy of any other changed file first."
)
PEXP_HOLDS: Final = "{name} holds {n} written test result{s}"
PEXP_CHANGED: Final = "{name} was changed after the last export"
PEXP_REPLACE_GO: Final = "Replace and keep copies"
PEXP_REPLACE_OTHERS: Final = "Export the others"

# Export
EXPORT_TITLE: Final = "Export"
EXPORT_TEXT: Final = (  # one short sentence (A11YWIN-03); the rest on the folder field
    "Saves the harness and writes its diagram, BOM, harness plan, rule report, provenance file "
    "and the ticked PDFs and label list into the folder."
)
EXPORT_FOLDER: Final = "Export folder"
EXPORT_FOLDER_HELP: Final = (
    "The diagram as SVG, PNG and HTML, the BOM as TSV, the harness plan as .ods. The harness is "
    "saved first and exported from its file; a harness with no file yet is written into the "
    "folder as harness.yml."
)
# the PDF for the cable maker (roadmap R91): off by default, remembered
EXPORT_PDF: Final = "PDF for print"
EXPORT_PDF_TIP: Final = (
    "Also write <harness>.pdf for the cable maker: the WireViz drawing and the BOM on the chosen "
    "paper (portrait for a drawing taller than wide), with a title frame on every page (title, "
    "part number, revision, the own fields of the kind, the Git revision, page n of m and the "
    "height of the drawing's text). "
    "A drawing that would shrink below its natural size (or below the "
    "team limit pdf_min_text_mm) is split over several sheets with overlap marks. Print it at "
    "100 % (actual size)."
)
EXPORT_PDF_PAPER: Final = "Paper of the PDF"
EXPORT_PDF_DONE: Final = "PDF for print: {name}, {summary}. Print it at 100 % (actual size)."
# the connection overview PDF in the result (VIS5-14): its file, its paper and its pages
EXPORT_OVERVIEW_DONE: Final = "Connection overview: {name}, {paper}, {pages} page{s}."
EXPORT: Final = "Export"
EXPORT_BUSY: Final = "Exporting…"
# R200: after Graphviz dot was stopped: the Export button exports again
EXPORT_TRY_AGAIN: Final = "Try again"
EXPORT_RUNNING: Final = "Exporting: {step}…"
EXPORT_EMPTY: Final = "The harness is empty. Add a connector first."
EXPORT_STOPPED: Final = "Export stopped: {error}"
EXPORT_WROTE: Final = "Exported {n} outputs and the provenance file to {folder}."
EXPORT_WROTE_NO_PROVENANCE: Final = "Exported {n} outputs to {folder}. No provenance file."
EXPORT_SAVED_FIRST: Final = "Saved {name} first."
EXPORT_KEPT_PLAN: Final = "Kept the old plan with its {n} written test result(s) as {name}."
EXPORT_KEPT_CHANGED: Final = "Kept the old plan (changed after the export) as {name}."
EXPORT_PLAN_KEPT: Final = (
    "Plan kept: {name} stays as people filled it in ({n} written test result(s)); the harness "
    "did not change since it was made."
)
# the kept plan was made without the connection overview written beside it (HF8-24, FU-03)
EXPORT_PLAN_NO_OVERVIEW: Final = (
    "The kept plan {name} does not name the connection overview {file}: hand the overview to "
    "the bench with the plan."
)
EXPORT_PLAN_CARRIED: Final = (
    "Plan rewritten for the change register: {name} carries over its {n} written test result(s); "
    "only the change register changed since the last export."
)
EXPORT_REGISTER_ROW: Final = "Change register: {text}; correct it in Design > Change register…"
EXPORT_COPIED: Final = "Wrote the harness file {name} into the folder."
EXPORT_NOT_DONE: Final = "Not done: {step}"
EXPORT_SOME_FAILED: Final = "Export: some steps failed."
EXPORT_NOT_SAVED: Final = "Not exported: the harness is not saved."
EXPORT_CANCELLED: Final = "Not exported."
EXPORT_RULES_OPEN: Final = (
    "Design rules: {n} open error(s). Read the rule report before you hand over."
)
EXPORT_RULES_CLEAN: Final = "Design rules: no open error."
EXPORT_REVISION: Final = "On the drawing: {revision}."
# the latest change of the register beside the revision, as the PDF title frame prints it
# (VIS5-09, decision D2); the part number stays last
EXPORT_SUB_VERSION: Final = "Sub-Version {version}"
EXPORT_NO_REVISION: Final = (
    "No revision: the drawing shows none. Add one under Revisions in the Inspector (select "
    "nothing to see the metadata); the template din-6771 also shows them in a title block."
)
PLAN_CHECK: Final = "plan check: {problem}"
ASK_ERRORS_TITLE: Final = "Export with open errors?"
ASK_ERRORS_TEXT: Final = (
    "The design rules find {n} open error(s) in {name}. The outputs could reach manufacturing "
    "with these errors. Open Check to see them. Export anyway?"
)
ASK_ERRORS_GO: Final = "Export anyway"
ASK_CHANGED_TITLE: Final = "Replace changed outputs?"
ASK_CHANGED_TEXT: Final = (
    "These outputs in the folder were changed after the last export, for example a plan that "
    "people filled in: {files}. The export replaces them. Save a copy first if you need them."
)
# the replace question when the changed plan holds written test results (HF3-04)
ASK_CHANGED_PLAN: Final = (
    "{plan} holds {n} written test result(s). The export replaces it with the plan of the "
    "harness now and keeps the old plan with its results as {copy}."
)
# after ASK_CHANGED_PLAN when the tests of the plan are not those of the harness (R168)
ASK_CHANGED_RETEST: Final = (
    "Its tests changed: {counts}. File > Retest list… says which tests to repeat, before or "
    "after the export."
)
ASK_CHANGED_GO: Final = "Replace them"
ASK_YML_TITLE: Final = "Replace the harness file?"
ASK_YML_TEXT: Final = (
    "The folder holds a different {name}. The export replaces it with the harness of the editor."
)
ASK_YML_GO: Final = "Replace it"
# the Export window on a folder that is not the one of the last export (HF5-04)
EXPORT_LAST_ELSEWHERE: Final = (
    "The last export of {name} is in {folder} (its plan holds {n} written test result(s)). "
    "Export there to keep one set of outputs: the project status and the trace matrix read "
    "that folder."
)
OUTPUTS_UNCHECKED: Final = "The outputs in this folder cannot be checked: {error}"
OUTPUTS_CURRENT: Final = "The {n} outputs in this folder are current."
OUTPUTS_OUT_OF_DATE: Final = "The outputs in this folder are out of date ({first}). Export again."
OUTPUTS_NEWER: Final = (
    "The outputs in this folder were made by a newer version ({first}). Export with HDS "
    "{version}, or update HDS on this PC: an export here replaces them with older ones."
)
# CHK-C08: a plan that the bench filled in is no fault: an export keeps what people wrote
OUTPUTS_PLAN_FILLED: Final = (
    "{file} was filled in after the export. An export keeps what people wrote in it: it carries "
    "the results into the new plan or keeps the old file as a copy."
)

# Config and parts
CONFIG_TITLE: Final = "Config and parts"
CONFIG_TEXT: Final = (  # one short sentence (A11YWIN-03); the rest on the folder field
    "The config folder holds the values that the rules need (derating, EMC, segregation, "
    "parts) and the label format of the harness plan."
)
CONFIG_FOLDER: Final = "Config folder"
CONFIG_FOLDER_HELP: Final = (
    "The tool does not invent values: a rule without them is not checked. The config folder is "
    "the folder config next to the harnesses; to give one harness kind its own values, choose "
    "the kind under For harness kind."
)
# REC-01/02: the kind whose own files a value goes into (config/kinds/<KIND>/), chosen from the
# kinds of the project, not typed as a folder
CONFIG_KIND: Final = "For harness kind"
CONFIG_KIND_ALL: Final = "All harnesses"
CONFIG_KIND_OWN: Final = "{kind} (has its own files)"
CONFIG_KIND_HELP: Final = (
    "All harnesses: the values go into the config folder. A kind: they go into kinds/<KIND> of "
    "the config folder and apply only to the harnesses of that kind, in place of the file of the "
    "same name. A new kind is made in Design > Types of the project… first."
)
CONFIG_KIND_CHOSEN: Final = (
    "{folder} is the folder of the harness kind {kind}: the window shows the config folder and "
    "the kind {kind} instead."
)
CONFIG_KINDS_CHOSEN: Final = (
    "{folder} holds the folders of the harness kinds: the window shows the config folder "
    "{config}, and the values go into the folder of the kind {kind}."
)
CONFIG_KINDS_ALL: Final = (
    "{folder} holds the folders of the harness kinds: the window shows the config folder "
    "{config}, and the values are for all harnesses (choose a kind in For harness kind for "
    "one kind)."
)
CONFIG_UNREAD: Final = (
    "The config folder {folder} cannot be read, so the rules use none of its values: {error}"
)
# a file of a kind folder that holds no value hides its base file (config --set before 6.47.0)
CONFIG_EMPTY_KIND: Final = (
    "Each of {files} in kinds/{kind} holds no value and replaces the base file of its name whole "
    "for harness kind {kind}, so none of the base values counts for those harnesses. If nobody "
    "put it there on purpose (config --set into a kind folder wrote such files before 6.47.0), "
    "remove it: choose {kind} under For harness kind, the key FILE.placeholder of the file, "
    "and Unset."
)
CONFIG_PROJECT_CHANGED: Final = "The open harness is in {project} now: the window shows its config."
CONFIG_NO_PROJECT: Final = "no project folder yet"
TYPES_PROJECT_CHANGED: Final = (
    "The open harness is in {project} now: the window shows the types of that project."
)
TYPES_OTHER_PROJECT: Final = (
    "The open harness is in {project} now, but this window still shows the types of {folder}: "
    "set or clear the typed prefix, then open Types of the project… again."
)
CONFIG_KIND_LIBRARY: Final = (
    "library.json is not a file of a kind: choose All harnesses for the library keys."
)
CONFIG_KIND_REMOVED: Final = "Removes {file}: no value is left in it."
# REC-03: the first config folder of a project
CONFIG_PROPOSED: Final = (
    "No config folder is in use: the window proposes {folder}, the folder config next to the "
    "harnesses. It is made with the first value you set, and the rules use it at once."
)
CONFIG_PLACE_TITLE: Final = "Write the config here?"
CONFIG_PLACE_TEXT: Final = (
    "The Workbench finds a config folder by itself only when it is named config and lies next "
    "to the harnesses. {folder} is the project folder itself, so its values are not read when "
    "a harness opens again."
)
CONFIG_PLACE_HARNESSES: Final = (
    "The Workbench finds a config folder by itself only when it is named config and lies next "
    "to the harnesses. {folder} holds harness files itself, so its values are not read when a "
    "harness opens again, and the config files mix with the harnesses."
)
CONFIG_PLACE_PROPOSE: Final = "Use {folder}"
CONFIG_PLACE_HERE: Final = "Write here anyway"
# REC-08: a structured value edited in a table, not typed as one line of JSON
VALUE_EDIT: Final = "Edit…"
VALUE_EDIT_TIP: Final = (
    "Edit this value in a table (a list, pairs or a mapping) or as JSON on several lines, then Set"
)
VALUE_EDIT_TITLE: Final = "Edit {key}"
VALUE_EDIT_TEXT: Final = "One row for each entry. {what}"
VALUE_EDIT_JSON_TEXT: Final = "The value as JSON, on as many lines as you like. {what}"
VALUE_EDIT_ADD: Final = "Add row"
VALUE_EDIT_REMOVE: Final = "Remove row"
VALUE_EDIT_SET: Final = "Set…"
VALUE_EDIT_TABLE: Final = "Entries of {key}"
VALUE_EDIT_COLUMNS: Final = {
    "list": ("Entry",),
    "pairs": ("First", "Second"),
    "map": ("Name", "Value"),
    "map_list": ("Name", "Values, separated by commas"),
}
VALUE_EDIT_JSON: Final = "Value as JSON"
VALUE_EDIT_JSON_ERROR: Final = "Not JSON yet: {error}, line {line}, column {column}."
VALUE_EDIT_NUMBER: Final = "Row {row}: {text!r} is not a number."
VALUE_EDIT_HALF: Final = "Row {row}: give both cells, or remove the row."
VALUE_EDIT_EMPTY: Final = "Add at least one row, or use Unset to remove the key."
VALUE_EDIT_TWICE: Final = "Row {row}: {name!r} is in the table twice."
USE_FOLDER: Final = "Use folder"
WRITE_PROFILE: Final = "Write profile"
WRITE_PROFILE_TIP: Final = (
    "Writes the values of the chosen standard profile as placeholders. A person must review them."
)
PROFILE: Final = "Profile"
PROFILE_TIP: Final = (
    "ecss-q-st-30-11c: derating and segregation values of ECSS-Q-ST-30-11C. mil-dtl-83513: the "
    "family Micro-D (MIL-DTL-83513) in parts.json, 3 A per contact (a maker's rating: Glenair "
    "catalogue page A-12, Rev. 12.07.20; the specification gives none). nasa-std-8739.4a: the "
    "workmanship references of NASA-STD-8739.4A (with Change 4) in workmanship.json."
)
IMPORT_PARTS: Final = "Import parts…"
# REC-06: one part of parts.json added, changed or removed in the Workbench (Parts list…)
PARTS_LIST: Final = "Parts list…"
PARTS_LIST_TIP: Final = (
    "Add, change or remove one part of parts.json here, without a list made in another program"
)
PARTLIST_TITLE: Final = "Parts list"
PARTLIST_TEXT: Final = "The parts of parts.json: choose a row to change it, or New part."
PARTLIST_HOW: Final = (
    "Save part… writes the part of the form, Remove part… removes it; each asks first and names "
    "the file. An empty field is left out: nothing is filled in. Import parts… of the Config "
    "window still reads a whole list."
)
PARTLIST_FILE: Final = "{file}: {n} part(s)."
PARTLIST_UNREADABLE: Final = "parts.json cannot be read: {error}"
PARTLIST_TABLE: Final = "Parts of parts.json"
PARTLIST_COLUMNS: Final = (
    "Part ID", "Category", "Part number", "Manufacturer", "Description", "Approval",
)  # fmt: skip
PARTLIST_ID: Final = "Part ID"
PARTLIST_ID_PLACEHOLDER: Final = "The team's own number, for example EX-CON-01"
PARTLIST_FIELDS: Final = {
    "category": "Category",
    "manufacturer": "Manufacturer",
    "part_number": "Part number",
    "description": "Description",
    "specification": "Specification",
    "approval": "Approval",
    "mates_with": "Mates with",
    "link": "Link",
    "crimp_tool": "Crimp tool",
    "mass_g": "Mass (g per piece)",
    "mass_g_per_m": "Mass (g per metre)",
    "plan_no": "Plan No. (cable type number of the plan)",
    "unverified": "Unverified (example data, not checked against the data sheet)",
    "generic": "Generic (a default of the materials list, to be replaced)",
}
PARTLIST_APPROVAL_HELP: Final = (
    "The approval status as your approved parts list states it; only approved counts as "
    "approved for the rules. The tool never fills it in."
)
PARTLIST_RATING: Final = "Rating: {rating}"
PARTLIST_RATING_HELP: Final = "The rating {key} of the data sheet, a number; empty: not given."
PARTLIST_NEW: Final = "New part"
PARTLIST_SAVE: Final = "Save part…"
PARTLIST_REMOVE: Final = "Remove part…"
PARTLIST_NO_ID: Final = "Give the part ID first."
PARTLIST_NO_CHANGE: Final = "Part {pid} is already so; nothing written."
PARTLIST_NOT_NUMBER: Final = "{field}: {text!r} is not a number of 0 or more."
PARTLIST_NOT_WHOLE: Final = "{field}: {text!r} is not a whole number of 1 or more."
PARTLIST_CONFIRM_TITLE: Final = "Change the parts list?"
PARTLIST_CONFIRM: Final = (
    "{changes}.\n\nFile: {file}\n\nThe parts list is shared by every harness that uses this "
    "config folder."
)
PARTLIST_REMOVE_NOTE: Final = (
    "Harnesses that use the part keep its part ID; the rules then name it as a part that is "
    "not in the parts list."
)
PARTLIST_DONE: Final = "Parts list: {changes} ({file})."
PARTLIST_PLACEHOLDER: Final = (
    "parts.json is a placeholder: the rules and the part pickers do not use it until a person "
    "reviews it and sets parts.placeholder false (Key parts.placeholder, Value false, Set)."
)
# connectors with a pigtail or a family-like type that no family of parts.json matches (R104
# TPL-28): the person adds their MPNs to a family, or not
FAMILY_GAPS_BUTTON: Final = "Add MPNs to families…"
FAMILY_GAPS_TIP: Final = (
    "Finds the connectors of the project with a pigtail code or a type like a family name "
    "(Micro-D) whose MPN no family of parts.json matches, so their contact current is not "
    "checked, and offers to add their MPNs to the family. Nothing is added unasked."
)
FAMILY_GAPS_NOTE: Final = (
    " {n} connector(s) match no family of parts.json, so their contact current is not checked: "
    "{gaps}. Add MPNs to families… adds their MPNs."
)
FAMILY_GAPS_NONE: Final = (
    "Every connector of the project with a pigtail code or a family-like type matches a family "
    "of parts.json."
)
FAMILY_GAPS_NO_FAMILY: Final = (
    "parts.json of {folder} has no family yet: write the profile mil-dtl-83513 or set "
    "parts.families first."
)
FAMILY_GAPS_NO_MPN: Final = (
    "{gaps}: no WireViz mpn and no part ID, so there is no pattern to add. Give them an MPN in "
    "the Inspector first."
)
FAMILY_GAPS_CONFIRM_TITLE: Final = "Add MPNs to families"
FAMILY_GAPS_ADD: Final = "Add"
FAMILY_GAPS_ADDED: Final = "Added to the families of parts.json: {lines}."
# VIS4-14: one family choice for each MPN, "leave out" until the person chooses
FAMILY_GAPS_PICK_TEXT: Final = (
    "Choose the family of each MPN, or leave it out. The MPN is added to the match list of the "
    "family in {file}, and the contact rating of that family then applies to these connectors. "
    "A wrong family gives the wrong limit: look at the connector type first. An MPN left out "
    "stays not checked."
)
FAMILY_GAPS_COLUMNS: Final = ("Connector", "MPN", "Seen as", "Family")
FAMILY_GAPS_LEAVE_OUT: Final = "(leave out)"
FAMILY_GAPS_FAMILY_OF: Final = "Family of {mpn}"
FAMILY_GAPS_PICK_TABLE: Final = "Connectors that no family matches"
FAMILY_GAPS_NONE_CHOSEN: Final = "No family chosen; nothing written."
# VIS4-15: Paste with columns… shows what the first row becomes
PASTE_PREVIEW: Final = "The first row goes in as: {cells}."
PASTE_PREVIEW_CELL: Final = "{column} {value}"
PASTE_PREVIEW_NONE: Final = "Nothing is pasted yet: pick the column of each pasted column."
CONFIRM_IMPORT_DETAILS: Final = "From: {source}\nInto: {file}"  # VIS4-29: the full paths
OVERVIEW_NO_HARNESS: Final = "Connection overview: open or start a harness to see it"  # VIS4-23
TYPES_HARNESS_BOX: Final = "Harness"  # VIS4-19: the joint prefix, apart from the sections
KEY: Final = "Key"
VALUE: Final = "Value"
VALUE_HINT: Final = "Give {what}."  # under the value field of the Config window
VALUE_PLACEHOLDER: Final = "Value, for example 0.5, true or a text"
SOURCE: Final = "Source"
SOURCE_PLACEHOLDER: Final = "Where the value comes from, for example a standard and its table"
SOURCE_NONE: Final = "This key has no source."
SET: Final = "Set"
SET_TIP: Final = "Writes the value into the file, with the checks of the rules."
UNSET: Final = "Unset"
RULES_USE_FOLDER: Final = "The rules use the config folder {folder}."
FOLDER_NOT_IN_USE: Final = (
    "The rules still use {folder}. Click Use folder to use the folder of this change."
)
FOLDER_NONE_IN_USE: Final = (
    "The rules use no config folder yet (they read one next to the harness when it opens):"
    " click Use folder to use this folder now."
)
CONFIRM_CONFIG_TITLE: Final = "Change the config files?"
CONFIG_TYPED_TITLE: Final = "Set the typed value?"
CONFIG_TYPED_TEXT: Final = (
    "The value {value!r} is typed for {key} but not set yet. Set it, or discard what was typed?"
)
CONFIG_TYPED_DISCARD: Final = "Discard the typed value"
CONFIRM_SET_TEXT: Final = (
    "{changes}\n\nFile: {files}\n\nThe config files are shared by every harness that uses "
    "this folder."
)
MARKS_REVIEWED: Final = (
    "This marks {file} as reviewed by a person: the rules use its values from now on."
)
CONFIRM_PROFILE_TEXT: Final = (
    "Write the values of the profile {profile} into the keys that are missing in the config "
    "files of {folder}? A value a person set is kept. A file that gets values becomes a "
    "placeholder until a person reviews it."
)
CONFIRM_IMPORT_TEXT: Final = "Import the parts of {source} into {file}?"
WRITE: Final = "Write"
CREATE_FOLDER_TITLE: Final = "Create the folder?"
CREATE_FOLDER_TEXT: Final = "There is no folder {folder}. Create it?"
CREATE_FOLDER: Final = "Create folder"
NOTHING_WRITTEN: Final = "Nothing was written."
NOT_CHANGED: Final = "Not changed: {error}"
PROFILE_MISSING: Final = "The profile is not installed."
PROFILE_KEPT: Final = " Kept {n} value(s) that a person set, first {first}."
PROFILE_UNREVIEWED: Final = (
    " {files} was reviewed before and is now a placeholder again: the rules do not use it until "
    "a person reviews it again and sets placeholder to false."
)
CANNOT_WRITE_PROFILE: Final = "Cannot write the profile: {error}"
PROFILE_WRITTEN: Final = (
    "Wrote {n} files with placeholder values to {folder}. Review the values, then set "
    "placeholder to false."
)
IMPORT_PARTS_TITLE: Final = "Import parts"
PARTS_FILTER: Final = "Parts lists (*.csv *.tsv *.json *.xlsx *.ods);;All files (*)"
CANNOT_IMPORT_PARTS: Final = "Cannot import the parts: {error}"
IMPORT_COUNT: Final = "{n} {what}"
IMPORT_SUMMARY: Final = "Parts: {counts}."
IMPORT_LEFT_OUT: Final = " {n} rows were left out. First: {first}"
IMPORT_STILL_PLACEHOLDER: Final = (
    " parts.json is still a placeholder: the rules and the plan do not use it until a person "
    "sets placeholder false."
)
IMPORT_REVIEW_TITLE: Final = "parts.json is a placeholder"
IMPORT_REVIEW_TEXT: Final = (
    "The parts are imported, but {file} is still a placeholder: the rules and the plan do not use "
    "it until a person has reviewed it and set placeholder false.\n\nHave you reviewed the "
    "parts? Mark the file as reviewed now (placeholder false)?"
)
IMPORT_REVIEW_GO: Final = "Mark as reviewed"
IMPORT_REVIEWED: Final = " parts.json is marked as reviewed (placeholder false)."
IMPORT_COLUMNS: Final = " Columns read: {taken}. Columns left out: {left}."
NO_COLUMNS: Final = "none"
LIBRARY_RECORD: Final = "Parts library: {record}."
LIBRARY_NOT_STATED: Final = "not stated (_library)"
LAST_IMPORT: Final = " Last import: {file}, SHA-256 starting {sha}{more}."
N_IMPORTS: Final = " ({n} imports)"

# Find
FIND_TITLE: Final = "Find"
#: the muted note inside an empty list of Find, Go to and Find command (VIS10-07)
LIST_EMPTY: Final = "Nothing listed"
# short enough for the field of the window: the hint below it lists the rest (VIS10-17)
FIND_PLACEHOLDER: Final = "A name, signal or part number, such as J1 or CAN_H"
FIND: Final = "Find"
FOUND_ITEMS: Final = "Found items"
FIND_HINT: Final = (
    "Type a part of a name, a signal, a part number, MPN, manufacturer, interface, colour or gauge."
)
N_FOUND: Final = "{n} found."
#: the row that Up or Down chose in Find, Go to or Find command, read aloud (A11Y3-01)
ROW_OF: Final = "{text} ({row} of {n})"
NOTHING_FOUND: Final = "Nothing found."
FOUND_CONNECTOR: Final = "Connector {cid}{what}"
FOUND_SPLICE: Final = "Splice {cid}{what}"
FOUND_PIN: Final = "Pin {cid}:{pin}  {signal}"
FOUND_CABLE: Final = "Cable {cable} ({wires}{shield})"  # {wires}: "1 wire", "3 wires" (A11Y3-12)
FOUND_SHIELD: Final = ", shield"
FOUND_WIRE: Final = "Wire {cable}:{wire}{signal}  {ends}"
OPEN_END: Final = "(open)"
# Find on the System tab (roadmap R44): the same window searches the block diagram
FIND_DIAGRAM_TITLE: Final = "Find in the block diagram"
FIND_DIAGRAM_PLACEHOLDER: Final = "A block, link, type, requirement or harness, such as OBC"
FIND_DIAGRAM_HINT: Final = (
    "Type a part of a block or subsystem name, a port, a link ID or name, a type, a "
    "requirement ID, a field value, notes or a harness file name."
)
FIND_NO_DIAGRAM: Final = "This project has no block diagram yet: there is nothing to find here."
FOUND_SUBSYSTEM: Final = "Subsystem {name}"
FOUND_BLOCK: Final = "Block {name} ({type}){more}"
FOUND_IN: Final = " in {subsystem}"
FOUND_REQS: Final = "  requirements {reqs}"
FOUND_FIELDS: Final = "  {fields}"  # own fields whose value holds the text (R48)
FOUND_INTERFACE: Final = "Link {id} {a} – {b}: {name}({type}){more}"
FOUND_BUILT: Final = "  built by {harnesses}"
FOUND_NOTES: Final = "  notes: {notes}"
FOUND_PORT: Final = "Port {port} of {block}{interface}{plugged}"
#: what the status bar says Find selected for a port row ("Selected port J2 of OBC.", A11Y3-01)
FOUND_PORT_WHAT: Final = "port {port} of {block}"
FOUND_PLUGGED: Final = ", plugged by {harnesses}"
# the field names of a Find row whose part data matches (HF3-15)
FIND_FIELD_NAMES: Final = {
    "pn": "part number",
    "manufacturer": "manufacturer",
    "mpn": "MPN",
    "part_id": "part ID",
    "interface": "interface",
    "icd_doc": "ICD",
    "notes": "notes",
    "colour": "colour",
    "gauge": "gauge",
    "note": "note",
}
# Find found nothing where it searches, but the other place (harness or diagram) holds matches
NOTHING_FOUND_HARNESS_HAS: Final = (
    "Nothing found in the block diagram; the open harness has {n} (Harness tab)."
)
NOTHING_FOUND_DIAGRAM_HAS: Final = (
    "Nothing found in the harness; the block diagram has {n} (System tab)."
)
NOT_IN_DIAGRAM: Final = "The item is not in the block diagram."

# the Show filter of the canvas: the kinds of an option
FILTER_KINDS: Final[dict[str, str]] = {"role": "Role", "connector": "Connector", "cable": "Cable"}
FILTER_OPTION: Final = "{kind}: {value}"

# Open example
EXAMPLE_TITLE: Final = "Open example"
EXAMPLE_TEXT: Final = (
    "Choose an example and a folder. The example, its sidecar and its config folder are copied "
    "into the folder, then the copy opens. An example project (a name with /) is copied whole, "
    "and its block diagram opens. All data of the examples is fictitious (EXAMPLE)."
)
EXAMPLES: Final = "Examples"
EXAMPLE_ITEM: Final = "{name}: {about}"
COPY_FOLDER: Final = "Folder for the copy"
# the folder that Open example proposes, in the Documents folder (UX-FILES-02)
EXAMPLES_FOLDER: Final = "Harness Design Studio examples"
COPY_INTO: Final = "Copy into"
COPY_AND_OPEN: Final = "Copy and open"
NO_EXAMPLES: Final = "The examples are not installed."
CHOOSE_EXAMPLE: Final = "Choose an example."
CHOOSE_COPY_FOLDER: Final = "Choose a folder for the copy."
COPIED_NOT_OPEN: Final = "Copied to {folder}. The copy is not open."
COPIED: Final = "Copied {name} to {folder} and opened it."

# Connect by signal names
CONNECT_TITLE: Final = "Connect by signal names"
CONNECT_TEXT: Final = (
    "Wires between {a} and {b}, by signal names. Each wire is a cable of its own. Clear the "
    "rows you do not want."
)
CONNECT_PIN: Final = "{cid} pin"
SIGNAL: Final = "Signal"
MATCH: Final = "Match"
PROPOSED_WIRES: Final = "Proposed wires"
ADD_WIRES: Final = "Add wires"
CONNECTOR_GONE: Final = "A connector is no longer in the harness."
MATCH_WORDS: Final[dict[str, str]] = {
    "equal": "same name",
    "counterpart": "two ends of a line",
    "partner": "partner name",  # the same once the far device's name is taken off (PL_TX, TX)
    "partner-counterpart": "partner name, two ends of a line",
}
# a partner name that pairs with one pin as the same line and with another as the far end
# (PL_TX with TX and with RX): not ticked, the person chooses (HF2-05)
MATCH_EITHER_WAY: Final = "{word}? reads both ways: choose"
MATCH_CHOOSE: Final = (
    "{n} rows are not ticked: their partner name says whose line it is, not which way it "
    "goes. Tick the right one from the ICD."
)
N_WIRES_TO_ADD: Final = "{n} wires to add."
ONE_WIRE_TO_ADD: Final = "1 wire to add."
NO_MATCHES: Final = (
    "No pins of the two connectors have matching signal names (or they have wires between "
    "them already)."
)
CHECK_A_ROW: Final = "Check at least one row."
UNDO_CONNECT: Final = "Connect {a} and {b} by signal names"
ADDED_WIRES_BETWEEN: Final = "Added {n} wires between {a} and {b}."
ADDED_WIRES: Final = "Added {n} wires. "
ADDED_WIRE_BETWEEN: Final = "Added 1 wire between {a} and {b}."
ADDED_ONE_WIRE: Final = "Added 1 wire. "
# the wires added from Connect pins that run next to a wire between the same pins (UX-WIRES-06)
PARALLEL_ADDED: Final = " Parallel to a wire that was there: {pairs}."

# Pin table
PIN_TABLE_TITLE: Final = "Pin table of {cid}"
PIN_TABLE_TEXT: Final = (
    "Edit a cell, or select a cell and paste a block from a spreadsheet (Ctrl+V). Each edit and "
    'each paste is one undo step. An empty cell means "not given". A block pasted at Pin goes '
    "to the pins it names, in any order; a first row of headings (Pinout, Function, Direction, "
    "...) puts each column into its own. Direction reads your team's words (PWR-IN, I/O, -) "
    "through direction_words of naming.json."
)
PIN_TABLE_NAME: Final = "Pins of the connector"
PIN: Final = "Pin"
PIN_LABEL: Final = "Pin label"
SHARED_COLUMN: Final = "Shared"
SHARED_COLUMN_TIP: Final = "true: several wires on this pin by design. Type true or false."
PIN_TABLE_GONE: Final = "There is no connector {cid} now."
UNDO_PIN_CELL: Final = "Set {column} of {cid}:{pin}"
UNDO_PIN_PASTE: Final = "Paste {n} cells into {cid}"
PIN_CELL_PROBLEM: Final = "{cid}:{pin}, {column}: {error}"
PIN_NAME_READ_ONLY: Final = "The pin names do not change here. Rename a pin on the canvas."
PASTE_SELECT_CELL: Final = "Select a cell first. The paste starts at that cell."
PASTE_NO_CELLS: Final = "The clipboard holds no cells."
PASTE_TOO_BIG: Final = (
    "The paste has {rows} rows and {columns} columns. From the selected cell, the table has "
    "room for {room_rows} rows and {room_columns} columns."
)
NOT_CHANGED_NOTHING: Final = "Nothing changed: {error}"
PASTED_CELLS: Final = "Pasted {n} cells."
WIRE_CELL_DONE: Final = "{cable}:{wire}: {column} is now {value}."
WIRE_CELL_CLEARED: Final = "{cable}:{wire}: {column} cleared."
# a wire end moved to a pin with no data, off a pin that keeps data and nothing else (no wire,
# shield, mate or loop: CHKK-01) (HF10-04): the signal name and the pin data are offered to move
# with it; nothing moves without a yes
PIN_DATA_MOVE_TITLE: Final = "Move the pin data too?"
PIN_DATA_MOVE_TEXT: Final = (
    "{cable}:{wire} now ends on {new}. {old} keeps {what}, and nothing else is on it now.\n\n"
    "Move them to {new} with the wire? The plan and the rules then read them on {new}."
)
# what else is on the new pin and then shares the data (CHKK-02); {users} joins PIN_USE_WORDS
PIN_USE_WORDS: Final = {
    "wire": "{name}",
    "shield": "the shield of {name}",
    "mate": "the mate with {name}",
    "loop": "the loop to {name}",
}
PIN_DATA_ALSO_ONE: Final = "{users} also ends on {new} and is then {then}."
PIN_DATA_ALSO_MANY: Final = "{users} also end on {new} and are then {then}."
PIN_DATA_THEN_SIGNAL: Final = "read as {signal} too"
PIN_DATA_THEN_DATA: Final = "read with this pin data too"
# the library entry gives the old pin its data: the mating part still has it there, so Keep is
# the default of the question (CHKK-03)
PIN_DATA_LIBRARY: Final = (
    "The library entry {entry} gives {old} this data, and the part that {cid} mates still has "
    "it on that pin: Keep is the default."
)
PIN_DATA_LIBRARY_DEVICE: Final = (
    "The library entry {entry} gives {old} this data, and {device} still has it on that pin: "
    "Keep is the default."
)
PIN_DATA_SIGNAL: Final = "the signal {signal}"
PIN_DATA_FIELDS: Final = "the pin data ({fields})"
PIN_DATA_MOVE_GO: Final = "&Move to {new}"
PIN_DATA_MOVE_KEEP: Final = "&Keep on {old}"
UNDO_MOVE_PIN_DATA: Final = "Move the pin data of {old} to {new}"
PIN_DATA_MOVED: Final = "Moved {what} of {old} to {new}."
PIN_DATA_KEPT: Final = "{old} keeps {what}: move it by hand in the Inspector of {cid} if needed."
PASTE_NO_SUCH_PIN: Final = "Row {row}: {cid} has no pin {pin}."
PASTE_PIN_TWICE: Final = "Row {row}: the pin {pin} is on row {first} of the paste already."
PASTE_UNKNOWN_HEADING: Final = (
    "The heading {heading} is no column of the pin table. Rename it, add it to pin_columns of "
    "naming.json, or paste the rows without it and use Paste with columns…"
)
PASTE_HEADING_TWICE: Final = "The pasted headings give the column {heading} twice."
DIRECTION_WORDS_BECAME: Final = "Direction words: {words}."
IMPORT_TABLE_NOTE: Final = "Note: {note}"  # a table with function and no signal (WALKWIN-02)
PASTE_COLUMNS: Final = "Paste with columns…"
PASTE_COLUMNS_TIP: Final = (
    "Paste a block of a spreadsheet and pick the column of each pasted column. A column Pin "
    "matches the rows by their pin names, in any order."
)
PASTE_COLUMNS_TITLE: Final = "Paste with columns"
PASTE_COLUMNS_TEXT: Final = (
    "Pick the column of the pin table for each pasted column. With a column Pin, each row goes "
    "to the pin it names; without, the rows go in from the selected row."
)
PASTE_COLUMN_LABEL: Final = "Column {n} ({values}):"
PASTE_COLUMN_NAME: Final = "Column {n} of the paste"
PASTE_LEAVE_OUT: Final = "(leave out)"
# two pasted columns picked for one column of the table: the later would win (HF6-08)
PASTE_COLUMNS_TWICE: Final = (
    "Columns {columns} of the paste all go to {column}: pick another column or (leave out) "
    "for all but one."
)
PASTE_GO: Final = "Paste"

# Connect pins
CONNECT_PINS_TITLE: Final = "Connect pins"
CONNECT_PINS_TEXT: Final = (  # one short sentence (A11YWIN-03); the rest on the fields
    "Type pins and wires as a list (1,2,5), a range (1-4, or 24-19 from high to low) or a "
    "mixture (1-3,7)."
)
PINS_COUNT_HELP: Final = "The From and To counts must be the same, or give one pin on a side."
CABLE_HELP: Final = "An empty Cable gives each wire a cable of its own."
WIRES_HELP: Final = "Empty Wires: the first free wires of the cable."
FROM_CONNECTOR: Final = "From connector"
FROM_PINS: Final = "From pins"
CABLE: Final = "Cable"
WIRES: Final = "Wires"
TO_CONNECTOR: Final = "To connector"
TO_PINS: Final = "To pins"
PIN_LIST_PLACEHOLDER: Final = "1-4, 24-19 or 1,2,5"
CABLE_PLACEHOLDER: Final = "empty: a cable for each wire"
WIRES_PLACEHOLDER: Final = "empty: the first free wires"
LINK_COLUMNS: Final = ("From", "Cable", "Wire", "To")
NEW_CABLE: Final = "{cable} (new)"
WIRES_TO_ADD: Final = "Wires to add"
TYPE_THE_PINS: Final = "Type the From pins and the To pins."
UNDO_CONNECT_PINS: Final = "Connect pins of {a} and {b}: {n} wires"

# Connector library
LIBRARY_TITLE: Final = "Connector library"
LIBRARY_TEXT: Final = "The library is a folder of WireViz .yml files."  # short (A11YWIN-03)
LIBRARY_ENTRIES_HELP: Final = (
    "Each connector and each cable of the .yml files is an entry; a file with more connectors "
    "is also a device. The pin and wire data is in the .meta.yaml file next to it."
)
LIBRARY_FOLDER: Final = "Library folder"
LIBRARY_SEARCH: Final = "Search: name or part number (also type, pin or pin label)"
LIBRARY_SEARCH_NAME: Final = "Search the library"
ENTRY_COLUMNS: Final = ("Entry", "Kind", "Type", "Size")
#: The text of each kind of `hds.library.search_library` in the column Kind.
ITEM_KINDS: Final[dict[str, str]] = {"device": "device", "connector": "connector", "cable": "cable"}
N_PINS_SIZE: Final = "pins: {n}"
N_WIRES_SIZE: Final = "wires: {n}"
N_CONNECTORS_SIZE: Final = "connectors: {n}"
PIN_COLUMNS: Final = ("Pin", "Pin label", "Pin data")
WIRE_COLUMNS: Final = ("Wire", "Colour", "Wire data")
DEVICE_PREVIEW_COLUMNS: Final = ("Connector", "Interface", "Type")
SHIELD: Final = "shield"
LIBRARY_ENTRIES: Final = "Library entries"
LIBRARY_PREVIEW: Final = "Pins of the entry"
SAVE_NAME_PLACEHOLDER: Final = "Entry name for Save selection (default: connector or cable)"
SAVE_NAME: Final = "Entry name"
ADD_TO_HARNESS: Final = "Add to harness"
SAVE_SELECTION: Final = "Save selection"
SAVE_SELECTION_TIP: Final = "Save the selected connector or cable of the harness to the library"
CHOOSE_LIBRARY: Final = "Choose the library folder."
# a library folder chosen in Devices or Connector library becomes that of the project (WALK-04)
LIBRARY_FOLDER_MISSING_TITLE: Final = "No such library folder"
LIBRARY_FOLDER_MISSING: Final = (
    "There is no folder {folder}. A relative library.folder is relative to the config folder"
    " {config}, not to the project. Choose… the library folder (written relative to the config"
    " folder), or write the value anyway for a library that you make later."
)
LIBRARY_FOLDER_ANYWAY: Final = "Write anyway"
USE_LIBRARY_TITLE: Final = "Use this library for the project?"
USE_LIBRARY_TEXT: Final = (
    "Use {folder} as the connector library of the project? This writes folder = {value} into"
    " {file}, so the System tab, New harnesses… and every harness of the project find its"
    " devices. Only in this window: the choice lasts until the window closes."
)
USE_LIBRARY_REPLACES: Final = "The project uses {old} now."
USE_LIBRARY_YES: Final = "Use for the project"
USE_LIBRARY_ONLY_HERE: Final = "Only in this window"
USE_LIBRARY_WRITTEN: Final = "The project uses this library now: folder = {value} in {file}."
USE_LIBRARY_NOT_WRITTEN: Final = (
    "Only in this window: the project does not use this library (Config and parts, library.folder"
    " sets it)."
)
CANNOT_READ_LIBRARY: Final = "Cannot read the library: {error}"
N_ENTRIES: Final = "{n} entries."
ONE_ENTRY: Final = "1 entry."
UNREADABLE_FILES: Final = " {n} files cannot be read. First: {name}: {why}"
LIBRARY_WORDS: Final = (
    " {n} word(s) of the entry files are read as something else by YAML (write them in "
    "quotes). First: {first}"
)
SELECT_ENTRY: Final = "Select an entry."
UNDO_ADD_ENTRY: Final = "Add {entry} from the library"
CANNOT_ADD_ENTRY: Final = "Cannot add {entry}; see the status bar."
ADDED_FROM_ENTRY: Final = "Added {cid} from the entry {entry}."
ADDED_FROM_LIBRARY: Final = "Added connector {cid} from the library."
QUANTITY: Final = "Quantity"
QUANTITY_TIP: Final = "How many connectors of the entry Add to harness adds (1 to 50)"
UNDO_ADD_ENTRIES: Final = "Add {n} × {entry} from the library"
ADDED_ENTRIES: Final = "Added {cids} from the entry {entry}."
ADDED_N_FROM_LIBRARY: Final = "Added {n} connectors from the library: {cids}."
SELECT_HARNESS_CONNECTOR: Final = "Select a connector of the harness."
CANNOT_SAVE_ENTRY: Final = "Cannot save {cid}: {error}"
SAVED_ENTRY: Final = "Saved {cid} to the library as {name}."
SAVED_TO_LIBRARY: Final = "Saved connector {cid} to the library."
UPDATE_FROM_LIBRARY: Final = "Update from library"
UPDATE_FROM_LIBRARY_TIP: Final = (
    "Take the library version of each selected connector: the entry that its sidecar library "
    "names (rule library-drift). Their wires, mates, label and own pin labels stay. It asks "
    "first when a connector was changed in this harness."
)
# Where an entry is used and its update in every harness of the project (R68)
USED_IN_ONE: Final = "Used in 1 harness of {folder}{edited}: {names}"
USED_IN_N: Final = "Used in {n} harnesses of {folder}{edited}: {names}"
USED_IN_NONE: Final = "Used in no harness of {folder}."
USED_EDITED: Final = " ({n} changed here)"
USED_NAME: Final = "{harness} {connector} ({state})"
USED_MORE: Final = "; and {n} more (Update harnesses of the project… lists them all)"
USED_UNREADABLE: Final = " {n} file(s) of the folder cannot be read, first {name}: {why}"
USED_NO_PROJECT: Final = (
    "Used in: open or save a harness, and the harnesses of its folder that use the selected "
    "entry are listed here."
)
#: The words of each state of `hds.library_users` (the side of the rule library-drift).
USED_STATES: Final[dict[str, str]] = {
    "same": "same",
    "library changed": "library changed",
    "changed here": "changed here",
    "both": "library changed and changed here",
    "differs": "differs",
    "not in the library": "not in the library",
}
UPDATE_PROJECT: Final = "Update harnesses of the project…"
UPDATE_PROJECT_TIP: Final = (
    "Take the library version of the selected connector entry in each harness of the project "
    "folder that uses it. You see the list of harnesses with ticks first."
)
UPDATE_PROJECT_TITLE: Final = "Update {entry} in the harnesses of the project"
UPDATE_PROJECT_TEXT: Final = (
    "Each ticked harness of {folder} takes the library version of {entry} and is saved once, "
    "with a .bak copy. A harness whose connector was changed here, or differs with no record of "
    "which side changed, is not ticked: tick it only to overwrite what it has."
)
UPDATE_PROJECT_COLUMNS: Final = ("Harness", "Connectors", "State", "Note")
UPDATE_PROJECT_LIST: Final = "Harnesses to update"
UPDATE_PROJECT_CHANGES: Final = "What changes in the selected harness"
UPDATE_TICKED: Final = "Update ticked harnesses"
UPDATE_PROJECT_SAME: Final = "Already the same as the entry: {names}."
UPDATE_PROJECT_NOTHING: Final = (
    "Every harness of {folder} that uses {entry} matches it; nothing to update."
)
UPDATE_PROJECT_NONE: Final = "No harness of {folder} uses {entry}."
UPDATE_PROJECT_UNSAVED: Final = "open here with unsaved edits: save or undo them first"
UPDATE_PROJECT_EDITED: Final = "changed here: tick it to overwrite the edit"
UPDATE_PROJECT_DIFFERS: Final = (
    "differs, and which side changed is not recorded: look at the lines, tick it to overwrite"
)
UPDATE_PROJECT_DONE: Final = "Updated {harnesses} from {entry}: {names}. Each file has a .bak copy."
UPDATE_PROJECT_ONE: Final = "1 harness"  # VIS4-22: no "harness(es)"
UPDATE_PROJECT_MANY: Final = "{n} harnesses"
UPDATE_PROJECT_LEFT: Final = " Left as they were: {items}."
UPDATE_PROJECT_NONE_TICKED: Final = "No harness is ticked; nothing changed."
UPDATE_PROJECT_FAILED: Final = "{entry} cannot be updated: {error}"
UNDO_UPDATE_PROJECT: Final = "Update {entry} from the library (all harnesses of the project)"
NO_LIBRARY_ENTRY: Final = (
    "{cid} names no library entry. Add the connector from the library, or write the entry name "
    "into the sidecar (connectors.{cid}.library)."
)
ENTRY_MATCHES: Final = "{cid} matches the library entry {entry}; nothing to update."
UNDO_UPDATE_ENTRY: Final = "Update {cid} from the library entry {entry}"
CANNOT_UPDATE_ENTRY: Final = "Cannot update {cid}: {error}"
UPDATE_FAILED: Final = "Cannot update {cid}; see the status bar."
AND_N_MORE: Final = "; and {n} more"
UPDATED_FROM_ENTRY: Final = "Updated {cid} from the entry {entry}: {what}"
UPDATED_FROM_LIBRARY: Final = "Updated connector {cid} from the library."
UPDATE_CHANGED_HERE_TITLE: Final = "Connector changed in this harness"
UPDATE_CHANGED_HERE: Final = (
    "{cid} differs from its library entry {entry}: {why}.\n\nTaking the library version overwrites:"
)
UPDATE_TAKE_LIBRARY: Final = "Take library version"
UPDATE_KEEP_EDIT: Final = "Keep my edit"
UPDATE_KEPT: Final = (
    "{cid} keeps its edit. To make it the library version, save it to the library under its "
    "entry name (Save selection); or waive library-drift with a reason."
)
# kept, when the library changed too: the ICD update is not in the connector (HF3-02, HF3-24)
UPDATE_KEPT_BOTH: Final = (
    "{cid} keeps its edit and the old library values: the library entry changed too, and that "
    "change is not in {cid}. Compare with the entry, then take the library version and make "
    "your edit again, or waive library-drift with a reason."
)
UPDATE_MIXED: Final = (
    "\n\nThe library entry and this harness both changed. The list mixes both changes: the "
    "tool cannot tell which line changed on which side. Show the library entry to compare."
)
UPDATE_SHOW_ENTRY: Final = "Show the library entry"
# R147: the sidecar has library_sections, so each line says which side changed it
UPDATE_MARKED: Final = (
    "\n\nEach line says which side changed it. 'Changed on both sides' names the part of the "
    "connector that both changed (the part, the interface fields, the pin list or one pin): "
    "the line itself may have changed on one side only. Take library changes only takes the "
    "lines marked 'library changed' and keeps the others."
)
UPDATE_TAKE_CHANGES: Final = "Take library changes only"
UPDATE_KEPT_OWN: Final = "Kept the lines changed in this harness: {n} in {cids}."
MERGED_NOTHING: Final = (
    "{cid} took no line from the entry {entry}: each library change is in a part of the "
    "connector that was changed here too (the part, the interface fields, the pin list or the "
    "same pin), so the connector keeps those lines. Compare them with the entry."
)
UPDATE_COMPARE: Final = (
    "{cid} is unchanged. The entry {entry} is selected: compare its pins with the connector, "
    "then press Update from library again."
)
# several connectors in one update (HF3-25)
UPDATE_CHANGED_HERE_MANY: Final = (
    "{n} of the selected connectors were changed in this harness since the add.\n\nTaking "
    "the library version overwrites:"
)
UPDATE_ONE_OF_MANY: Final = "{cid} (entry {entry}: {why}):"
UPDATES_KEPT: Final = "Kept the edits of {cids}."
ENTRIES_MATCH: Final = "{cids} match their library entries; nothing to update."
UNDO_UPDATE_ENTRIES: Final = "Update {n} connectors from the library"
UPDATED_MANY: Final = "Updated {n} connectors from the library: {cids}."
UPDATED_MANY_FROM_LIBRARY: Final = "Updated {n} connectors from the library ({cids})."
UNDO_RECORD_ENTRY: Final = "Record {cid} as the library entry {entry}"
UNDO_ADD_CABLE: Final = "Add cable {entry} from the library"
ADDED_CABLE_FROM_ENTRY: Final = (
    "Added the cable {cable} from the entry {entry}. It has no wires yet."
)
ADDED_CABLE_FROM_LIBRARY: Final = "Added cable {cable} from the library."
SAVED_CABLE_TO_LIBRARY: Final = "Saved cable {cid} to the library."
DEVICE_IN_DEVICES: Final = (
    "{name} is a device. Add to harness opens Insert > Devices…, where you tick its connectors."
)

# New harness
NEW_TITLE: Final = "New harness"
# the header line (VIS10-04); the rest is on How this works (F1)
NEW_TEXT: Final = "Choose the kind of the harness."
NEW_MORE: Final = (
    "The kind goes into the sidecar (harness.kind) and chooses "
    "the config files of the kind. You can change it later: click an empty place of the canvas "
    "and use the panel on the right."
)
CREATE: Final = "Create"
NEW_HARNESS_KIND: Final = "New harness ({kind})."

# Devices
DEVICES_TITLE: Final = "Devices"
DEVICES_TEXT: Final = (  # one short sentence (A11YWIN-03); the rest on the connector list
    "A device is a file of the connector library with the connectors of one unit, for example "
    "a board."
)
DEVICE_CONNECTORS_HELP: Final = (
    "Tick the connectors to add. Each one gets the name DEVICE_CONNECTOR and the mating device "
    "and connector in the sidecar. The connectors that config/library.json excludes start "
    "unticked."
)
DEVICE_LIST: Final = "Devices of the library"
DEVICE_COLUMNS: Final = ("Device", "Connectors")
DEVICE_CONNECTORS: Final = "Connectors of the device"
DEVICE_CONNECTOR_COLUMNS: Final = ("Connector", "Interface", "Type", "Box connector", "Note")
DEVICE_PINS: Final = "Pins of the connector"
DEVICE_PIN_COLUMNS: Final = (
    "Pin", "Signal", "Function", "Direction", "Level", "Role", "Current (A)", "Description",
)  # fmt: skip
EXCLUDED_NOTE: Final = "excluded (library.json)"
EXCLUDE_UNREADABLE: Final = "config/library.json cannot be read: {error}"
N_DEVICES: Final = "{n} devices."
ONE_DEVICE: Final = "1 device."
NEW_DEVICE: Final = "New device…"
EDIT_DEVICE: Final = "Edit device…"
EDIT_DEVICE_TIP: Final = "Change the connectors, pins and data of the selected device"
REMOVE_DEVICE: Final = "Remove device…"
REMOVE_DEVICE_TIP: Final = "Remove the selected device from the connector library (asks first)"
REMOVE_DEVICE_TITLE: Final = "Remove the device?"
REMOVE_DEVICE_TEXT: Final = (
    "Remove the device {name} from the connector library, with its connectors, pins and data? "
    "Its files keep a .bak copy. Blocks of the block diagram that use it lose their ports."
)
REMOVE_DEVICE_USED: Final = "Harnesses of this folder that use it: {harnesses}."
REMOVE_DEVICE_GO: Final = "Remove device"
REMOVE_DEVICE_KEPT: Final = "The device {name} is unchanged."
REMOVED_DEVICE: Final = "Removed the device {name} from the library ({file}.bak kept)."
CANNOT_REMOVE_DEVICE: Final = "The device could not be removed: {error}"
SAVE_AS_DEVICE_NONE: Final = (
    "Select the connectors of the device on the canvas first (Ctrl+click adds one), then "
    "choose Save as device… again."
)
SAVE_AS_DEVICE_STATUS: Final = (
    "Check the name and the data of the device, then click Save to library."
)
IMPORT_TABLE: Final = "Import table…"
IMPORT_TABLE_TIP: Final = (
    "Read a device table (.csv or .ods; one row per pin) or a KiCad netlist (.net) and write it "
    "to the library as a device"
)
IMPORT_NAME_PLACEHOLDER: Final = (
    "Device name for Import table (default: the file name, or the board title of a netlist)"
)
IMPORT_NAME: Final = "Device name for Import table"
TABLE_FILTER: Final = (
    "Device table or KiCad netlist (*.csv *.ods *.net);;Device table (*.csv *.ods);;"
    "KiCad netlist (*.net);;All files (*)"
)
SELECT_DEVICE: Final = "Select a device."
TICK_A_CONNECTOR: Final = "Tick at least one connector."
UNDO_ADD_DEVICE: Final = "Add {n} connectors of {device}"
CANNOT_ADD_DEVICE: Final = "Nothing added: {error}"
ADDED_DEVICE: Final = "Added {names}."
ADDED_DEVICE_STATUS: Final = "Added {n} connectors of the device {device}."
CANNOT_IMPORT: Final = "Not imported: {error}"
IMPORTED_DEVICE: Final = "Imported the device {name} ({file})."
REPLACE_TITLE: Final = "Replace device"
REPLACE_TEXT: Final = "The library has a device {name} already. Replace it?"
REPLACE: Final = "Replace"
NOT_REPLACED: Final = "Not saved: the library keeps its device {name}."

# Import from KiCad
KICAD_TITLE: Final = "Import from KiCad"
KICAD_TEXT: Final = (
    "A KiCad netlist has all the parts of the board. Tick the connectors that go off the board: "
    "only they go into the device. config/library.json sets the first ticks. Select a connector "
    "to see its pins. The level is not in a netlist: fill it in later."
)
KICAD_CONNECTORS: Final = "Connectors of the netlist"
KICAD_COLUMNS: Final = ("Connector", "Interface", "Type", "Pins", "Note")
KICAD_PIN_COLUMNS: Final = ("Pin", "Function", "Direction", "Level", "Description")
FOOTPRINT_EXCLUDED_NOTE: Final = "footprint excluded (library.json)"
NO_FIELD_NOTE: Final = "no {field} field"
TO_FILL_IN: Final = "to fill in"
KICAD_READ: Final = "{file}: {n} connectors, {ticked} ticked."
KICAD_NO_CONNECTORS: Final = (
    "{file} has no connector parts (references {patterns}). Nothing to import."
)
IMPORT: Final = "Import"

# New device
NEW_DEVICE_TITLE: Final = "New device"
EDIT_DEVICE_TITLE: Final = "Edit device {name}"
SAVE_AS_DEVICE_TITLE: Final = "Save as device"
# the header line (VIS10-04); the rest is on How this works (F1)
NEW_DEVICE_TEXT: Final = (
    "Give the device a name and its connectors; select a connector to type its pins."
)
NEW_DEVICE_MORE: Final = (
    "Type in the empty last row to add a row; clear the first cell of a row to remove it. "
    "Ctrl+V pastes "
    'a block from a spreadsheet. An empty cell means "not given". The tables scroll to the '
    "right: the box connector, the part and the ICD of each connector, and the signal, role and "
    "current of each pin."
)
EDIT_DEVICE_NOTE: Final = (
    "Save to library writes the device again. Under another name it is saved as a copy, and "
    "the device {name} stays as it is."
)
DEVICE_NAME: Final = "Device name"
DEVICE_NAME_PLACEHOLDER: Final = "for example OBC"
NEW_CONNECTOR_COLUMNS: Final = (
    "Connector", "Interface", "Type", "Subtype", "Box connector type", "Box connector gender",
    "Part number", "Manufacturer", "MPN", "Part ID", "ICD document", "ICD version", "ICD link",
    "Depth (mm)", "Length measured to", "Max mating cycles", "Pin rows", "Pigtail code",
)  # fmt: skip
#: the tooltips of the headers of the connector table (by column)
NEW_CONNECTOR_TIPS: Final[dict[int, str]] = {
    0: "The name of the connector on the device, such as J1",
    1: "The name of the interface of the connector, such as 28 V power",
    2: "The harness side: the WireViz type of the connector that plugs in, such as D-sub 9",
    3: "The harness side: the WireViz subtype, such as female",
    4: "The connector of the device itself (the box side), in your words",
    5: "The gender of the connector of the device, in your words",
    6: "The part number of the harness connector (WireViz pn)",
    7: "The maker of the harness connector (WireViz and the harness plan)",
    8: "The part number of the maker (WireViz mpn)",
    9: "The part of the parts list of the project (config/parts.json)",
    10: "The ICD of the device that gives this connector",
    11: "The issue of the ICD",
    12: "Where the ICD is, as text (a path or a link; it is not opened)",
    13: "The depth of the connector in mm, for the length of a wire",
    14: "The point a length is measured to: front or rear",
    15: "The number of matings the connector is made for",
    16: 'The rows of pins on the face, such as "1:5 / 6:9"',
    # the Pigtail column of a library device (REC-16)
    17: "The pigtail colour code of a connector with flying leads, such as MIL-STD-681 (a code "
    "of the project's types); each harness that adds the device takes it",
}
NEW_PIN_COLUMNS: Final = (
    "Pin", "Signal", "Function", "Direction", "Level", "Role", "Current (A)", "Description",
    "Contact part", "Colour", "Notes",
)  # fmt: skip
NEW_PIN_TIPS: Final[dict[int, str]] = {
    1: "The signal name of the pin (WireViz pin label), such as +28V",
    3: "in, out, bidir or passive (a contact that never drives)",
    5: "What the pin is for, in your words, such as power, return, signal, shield",
    6: "The current of the pin in A, for the derating rule",
    9: "The colour code of the pin, such as RD (WireViz pin colour)",
}
SAVE_DEVICE: Final = "Save to library"
DEVICE_UNSAVED_TITLE: Final = "Device not saved"
DEVICE_UNSAVED_TEXT: Final = (
    "The tables of the device {name} hold changes that are not in the library yet. They are "
    "lost when the window closes. Save them to the library?"
)
DEVICE_DISCARD: Final = "Discard the changes"
SELECT_CONNECTOR_FOR_PINS: Final = "Select a connector to type its pins."
PINS_OF: Final = "Pins of {cid}"
CONNECTOR_FIRST: Final = "Type the connector name first."
PIN_FIRST: Final = "Type the pin first."
PASTE_TOO_WIDE: Final = (
    "The paste has {columns} columns; from the selected cell there is room for {room}."
)
GIVE_DEVICE_NAME: Final = "Give the device a name."
CANNOT_SAVE_DEVICE: Final = "Not saved: {error}"
# the interface names of a connector (decision D4: several names, commas between them; PRW-15)
INTERFACE_FIELD_TIP: Final = (
    "The name of the link that this connector carries, as the block diagram names it. A "
    "connector that carries several links: their names with commas between them (28 V power "
    "OBC, 28 V power TRX). Propose harnesses and Check find the box connector of a link by it."
)
INTERFACE_NAME_TWICE: Final = (
    "Connector {connector}: the interface name {name} is in the list twice."
)
INTERFACE_NAME_SPLIT: Final = (
    "Commas separate interface names, so '{name}' is now {n} names: {names}. Undo (Ctrl+Z) keeps "
    "it one name."
)
#: the first time a connector gets several interface names (UPG-11, UPG-13): what that does to a
#: colleague on an older version
INTERFACE_LIST_OLDER: Final = (
    "With several interface names on a connector, HDS 6.40 and older cannot open this harness."
)
INTERFACE_LIST_OLDER_DEVICE: Final = (
    "With several interface names on a connector, HDS 6.40 and older cannot read this device, "
    "nor a harness that takes them from it."
)
SAVED_DEVICE: Final = "Saved the device {name} to the library ({file})."
# Ctrl+Z in a device window; a cleared connector ID; the harnesses a device change concerns
# (HF2-11)
DEVICE_UNDONE: Final = "Undone the last change of the tables. Nothing is saved before Save."
DEVICE_REDONE: Final = "Redone the change of the tables. Nothing is saved before Save."
DEVICE_CONNECTOR_GONE: Final = "{cid} with {pins}"
CONNECTORS_REMOVED: Final = "Removed {what}. Ctrl+Z puts it back."
DEVICE_USED_BY: Final = (
    "{names} now differ from the library: their Check shows library-drift until each takes the "
    "library version."
)
# the device files changed since Edit device… opened them (HF2-12)
DEVICE_CHANGED_TITLE: Final = "Device changed"
DEVICE_CHANGED_TEXT: Final = (
    "The device {name} was changed in the library since this window opened it (on the System "
    "tab or in another window). Save would overwrite that change.\n\nChanged on disk:\n"
    "{changes}\n\nRead again: show the device as it is now; Ctrl+Z in this window brings back "
    "what you typed here.\nReplace anyway: save this window's device; the other change goes "
    "(the file before is kept as a .bak copy)."
)
DEVICE_RELOAD: Final = "Read again"
DEVICE_REPLACE_ANYWAY: Final = "Replace anyway"
DEVICE_RELOADED: Final = "Read the device {name} again from the library. Nothing was saved."
# what differs on disk since Edit device… opened the device (HF3-13)
DEVICE_RELOAD_UNDO: Final = "Ctrl+Z brings back what you typed."
DEVICE_OTHER_CHANGE_KEPT: Final = "The device as it was on disk before is in {file}."
DEVICE_CHANGES_UNKNOWN: Final = "• (the files differ; the window cannot say which value)"
DEVICE_VALUE_CHANGED: Final = "{where}: {key} {old} → {new}"
DEVICE_VALUE_NONE: Final = "(none)"
DEVICE_PIN_PLACE: Final = "{cid} pin {pin}"
DEVICE_PINS_NEW: Final = "{cid}: new pins {pins}"
DEVICE_PINS_GONE: Final = "{cid}: pins {pins} are gone"
DEVICE_CONNECTOR_NEW_ON_DISK: Final = "{cid}: new connector"
DEVICE_CONNECTOR_GONE_ON_DISK: Final = "{cid}: the connector is gone"
# a save under the name of a device with other connectors (HF2-03)
DEVICE_UPDATE_TEXT: Final = (
    "The library has a device {name} already, with connectors this window does not have: "
    "{dropped}.\n\nUpdate: write {new} into {name}; its other connectors stay.\nReplace the "
    "whole device: {dropped} are removed from the library."
)
DEVICE_UPDATE: Final = "Update {new} in {name}"
DEVICE_REPLACE_ALL: Final = "Replace the whole device"
DEVICE_UPDATED: Final = (
    "Updated {new} in the device {name} ({file}); its other connectors stay as they were."
)

# Design > Parts of the project… (R99)
PPARTS_TITLE: Final = "Parts of the project"
# the header line (VIS10-04); the rest is on How this works (F1)
PPARTS_TEXT: Final = (
    "The part numbers that the saved harnesses of the project folder use, added up from their "
    "WireViz bills of materials."
)
PPARTS_HOW: Final = (
    "The open harness counts as it is now; the generic parts of the materials list come first. "
    "Choose a row, pick or type the actual part, then Replace…: "
    "the list of changes per harness comes first, and nothing is written before you say yes."
)
PPARTS_TABLE: Final = "Part numbers in use"
PPARTS_COLUMNS: Final = ("Part number", "Kind", "Description", "Count", "Where", "Generic")
PPARTS_FOLDER: Final = "Project folder: {folder}. {summary}."
PPARTS_UNREADABLE: Final = "The project cannot be read: {error}"
PPARTS_NO_FOLDER: Final = "Open a harness or choose a project folder first."
PPARTS_NEW: Final = "Actual part:"
PPARTS_NEW_TIP: Final = (
    "A part ID of the parts list of the project (parts.json: its part number, manufacturer and "
    "the sidecar part ID are written) or a manufacturer part number typed in (the WireViz mpn is "
    "written, and an own part number or part ID that named the old part is taken away). Picking "
    "from the list avoids typing errors that order the wrong part."
)
PPARTS_MANUFACTURER: Final = "Manufacturer:"
PPARTS_MANUFACTURER_TIP: Final = (
    "Written as the WireViz manufacturer of each changed item; empty: the one of the parts list, "
    "else left as it is."
)
PPARTS_REPLACE: Final = "Replace…"
# a replacement typed and not done when the window closes (HF6-17)
PPARTS_TYPED_TITLE: Final = "Replace the part?"
PPARTS_TYPED_TEXT: Final = (
    "{new} is typed to replace {old}, but nothing is replaced yet. Replace it (the list of "
    "changes comes first), or discard what was typed?"
)
PPARTS_RELOAD: Final = "Read again"
PPARTS_CHOOSE: Final = "Choose the row of the part number to replace first."
PPARTS_NO_NUMBER: Final = (
    "This row has no part number to replace: give its items a part (Inspector, Part) first."
)
PPARTS_READ_ONLY: Final = "the file cannot be written; use File > Save as"
PPARTS_ASK_TITLE: Final = "Replace a part number"
PPARTS_ASK: Final = "{summary}.\n\n{lines}\n\nWrite these changes?"
PPARTS_GO: Final = "Replace"
PPARTS_HARNESS: Final = "{name}:"
PPARTS_HARNESS_LEFT: Final = "{name}: cannot be written, left as it is"
PPARTS_MORE: Final = "… and {n} more lines"
PPARTS_KEPT: Final = "left as it is: {line}"
PPARTS_UNDO: Final = "Replace {old} by {new}"
PPARTS_DONE: Final = "Replaced {old} by {new} in {names}."
PPARTS_DONE_NONE: Final = "Nothing was replaced."
PPARTS_OPEN_SAVED: Final = (
    "{name} is open: changed there in one step and saved; Ctrl+Z there takes it back."
)
PPARTS_OPEN_UNSAVED: Final = (
    "{name} is open with unsaved changes: changed there in one step, not saved yet; Ctrl+Z there "
    "takes it back."
)
PPARTS_LEFT: Final = "Left as they are: {items}."
PPARTS_NOT_USED: Final = "{summary}: nothing to replace."
PPARTS_DETAILS_NONE: Final = "Choose a row or type a part: its details show here."
PPARTS_NOT_A_PART: Final = (
    "{new} is not a part of the parts list of the project: it is written as the manufacturer "
    "part number, and an own part number or part ID that named the old part is taken away (the "
    "list of changes names them)."
)

# Design > Requirements…
CHG_TITLE: Final = "Change register"
# the header line of the window (VIS10-04): one sentence; the rest is on How this works (F1)
CHG_TEXT: Final = (
    "What changed in this harness, for the cable maker: one row per version, the oldest first."
)
CHG_HEAD: Final = "Change register of {name}"
CHG_MORE: Final = (
    "The plan prints the rows on its sheet Change_Register and the latest version on its Cover; "
    "the PDF of the drawing shows the latest version. Add change gives a row with the next "
    "version and today's date; type in the empty last row or paste rows from a spreadsheet "
    "(Ctrl+V). Clear a version to remove its row; a paste never removes one. Each change is "
    "one step of Undo and is kept with File > Save."
)
CHG_TABLE: Final = "Change register of the harness"
CHG_COLUMNS: Final = ("Version", "Date", "By", "What changed", "Revision", "Sheets")
CHG_COLUMN_TIPS: Final = (
    "The version of the change (plan.json change_version gives the pattern, SV001 by default); "
    "each version once",
    "The day of the change, as 2026-12-31",
    "Who made the change",
    "What changed, in words the cable maker understands",
    "The WireViz revision the change belongs to (Inspector > Revisions); may stay empty",
    "The sheets the change touches; empty: the harness sheet",
)
CHG_HARNESS: Final = "Harness: {name} ({n} changes, the latest {latest})"
CHG_HARNESS_ONE: Final = "Harness: {name} (1 change)"
CHG_HARNESS_NONE: Final = "Harness: {name} (no row in the register yet)"
CHG_REVISIONS: Final = (
    "The sheet Change_Register of the plan also prints the WireViz revisions of the harness "
    "(Inspector > Revisions; not edited here) before these rows: {revisions}."
)
CHG_TO_FILL: Final = "to fill in"
CHG_TO_FILL_TIP: Final = "Not given: the plan shows to fill in here"
CHG_ADD: Final = "Add change"
CHG_ADD_TIP: Final = "A new row with the next version, today's date and the name of the row before"
CHG_SUGGEST: Final = "Suggest from Git…"
CHG_SUGGEST_TIP: Final = (
    "A new row whose text names what changed in the harness since a Git tag or revision, for you "
    "to read and change"
)
CHG_REMOVE: Final = "Remove change"
CHG_REMOVE_TIP: Final = "Take the selected row out of the register (Ctrl+Z puts it back)"
CHG_NOT_CHANGED: Final = "Nothing changed: {error}"
CHG_ADDED: Final = "Added {version}. Type what changed in its row."
CHG_REMOVED: Final = "Removed {version}. Ctrl+Z puts it back."
CHG_SUGGESTED: Final = (
    "Added {version} with what changed since {rev}. Read the text and change it as needed."
)
CHG_NO_DIFFERENCE: Final = "The harness is the same as at {rev}: nothing to suggest."
CHG_NO_SELECTION: Final = "Select a row of the register first."
CHG_NEEDS_SAVED: Final = "Save the harness in a folder that is in Git first."
# after a "Git is not installed": a running program keeps the PATH it started with, so a Git
# installed meanwhile is found only after a restart (WALKWIN-03); also PDIFF_ and BLK_NO_GIT
CHG_NO_GIT: Final = (
    "Git is not installed (or not on the PATH), so there is nothing to compare with. "
    "If you installed Git just now, close the Workbench and start it again: a running program "
    "keeps the PATH that it started with."
)
CHG_GIT_FAILED: Final = "Cannot compare with {rev}: {error}"
CHG_NOT_IN_GIT: Final = (
    "This folder is not in a Git repository, so there is no earlier version to compare with. "
    "Type what changed in the register."
)
# File > Changes in the project since… (`hds.project_diff`, roadmap R181)
PDIFF_TITLE: Final = "Changes in the project since…"
PDIFF_TEXT: Final = (
    "One list of what changed in the project folder since a Git tag, branch or commit."
)
# the rest of the intro, said on List changes (A11Y-91: NVDA read the whole intro on Tab)
PDIFF_LIST_HELP: Final = (
    "Lists the harnesses added, removed, renamed or changed (sidecars included), the block "
    "diagram, the change register rows added, and the harnesses changed without one. It reads "
    "the saved files and Git on this computer, and writes nothing."
)
PDIFF_FOLDER: Final = "Project folder"
PDIFF_REV: Final = "Since"
PDIFF_REV_HELP: Final = (
    "A tag of the repository (the newest first), or any branch or commit typed (CDR, HEAD~3)"
)
PDIFF_LIST: Final = "List changes"
PDIFF_EXPORT: Final = "Export…"
PDIFF_SUMMARY: Final = "Changes in the project"
PDIFF_FILTER: Final = "OpenDocument spreadsheet (*.ods);;CSV table (*.csv);;Text (*.txt)"
PDIFF_NO_GIT: Final = (
    "Git is not installed (or not on the PATH), so there is no revision to compare with. "
    "If you installed Git just now, close the Workbench and start it again: a running program "
    "keeps the PATH that it started with."
)
PDIFF_NOT_IN_GIT: Final = (
    "The folder {folder} is not in a Git repository, so there is no revision to compare with."
)
PDIFF_NO_REV: Final = "Type or choose the tag, branch or commit to compare with."
PDIFF_CANNOT: Final = "The changes cannot be listed: {error}"
# while the list is made in the background (PERF-02): the line, then the part read now, by part of
# `hds.project_diff.STEPS`
PDIFF_BUSY: Final = "Listing the changes since {rev}…"
PDIFF_STEPS: Final = {
    "now": "Reading harness {k} of {n}…",
    "then": "Reading {rev} from Git…",
    "compare": "Comparing…",
}
PDIFF_NONE: Final = "Nothing changed in {folder} since {rev}."
PDIFF_COUNTS: Final = "Since {rev}: {counts}."
PDIFF_NO_ROW: Final = (
    "Without a new change register row: {names}. Check that the change board saw them."
)
PDIFF_RELIST: Final = (
    "The folder or the revision changed since the list: List changes again, then Export."
)
PDIFF_LIST_HEAD: Final = "Since {rev}:"  # the first line of the list names its revision (VIS8-11)
PDIFF_UNSAVED: Final = (
    "{name} has unsaved changes: the list holds the saved file. Save it to list them."
)
PDIFF_WROTE: Final = "Wrote {name} in {folder}."
CHG_ASK_TITLE: Final = "Suggest from Git"
CHG_ASK_LABEL: Final = (
    "Compare the harness with this Git tag or revision (the newest tag first; a branch or a "
    "commit can be typed):"
)
CHG_ASK_LABEL_NO_TAGS: Final = (
    "The repository has no tag. Compare the harness with this Git revision (HEAD: the last "
    "commit; a branch or a commit can be typed):"
)
CHG_UNDO_ADD: Final = "Add change {version}"
CHG_UNDO_REMOVE: Final = "Remove change {version}"
CHG_UNDO_SET: Final = "Change {version}: {column}"
CHG_UNDO_PASTE: Final = "Paste into the change register"
# HF7-15: a paste that worked says what it wrote
CHG_PASTED: Final = "Pasted {n} rows: {versions}. Ctrl+Z takes them back."
CHG_PASTED_ONE: Final = "Pasted 1 row: {versions}. Ctrl+Z takes it back."
# HF7-06: the pattern of a new version when the window is given a bare pattern
CHG_PATTERN: Final = "New versions: {pattern}."
# VIS6-12: the version a new row gets comes first, the pattern and where it comes from after it
CHG_NEXT_VERSION: Final = "A new row gets {version} (then {then}, …)."
REQS_TITLE: Final = "Requirements"
# the header line (VIS10-04); the rest is on How this works (F1)
REQS_TEXT: Final = (
    "The requirement IDs that the project knows, as your requirement tool lists them."
)
REQS_MORE: Final = (
    "The rule req-unknown names an ID in a harness or the block diagram that is not here. "
    "Type in the empty last row to add one; clear the ID to remove it. Ctrl+V pastes the ID "
    "and title columns from a spreadsheet. Each change is saved at once; Ctrl+Z takes it back."
)
REQS_TABLE: Final = "Requirements of the project"
REQS_COLUMNS: Final = ("ID", "Title")
REQS_FILE: Final = "File: {file}"
REQS_NEW_FILE: Final = "File: {file} (made with the first requirement)"
REQS_ID_FIRST: Final = "Type the requirement ID first."
REQS_SAVED: Final = "Saved: {n} requirements in {file}."
REQS_SAVED_ONE: Final = "Saved: 1 requirement in {file}."
REQS_NOT_SAVED: Final = "Nothing changed: {error}"
REQS_CARRY_CANCELLED: Final = "Cancelled: {rid} keeps its ID; nothing was written."
REQS_UNREADABLE: Final = (
    "{error} Correct the file in a text editor or a spreadsheet, then open this window again. "
    "Nothing is written while the file cannot be read."
)
REQS_NO_FOLDER: Final = "Open a harness or choose a project folder first."
# a removed or renamed ID that the project still names; Ctrl+Z in the window (HF2-04, HF2-15)
REQS_STILL_NAMED: Final = "{rid} is still named by {users}."
REQS_MORE_USERS: Final = "{n} more"
REQS_RENAMED_TOO: Final = "{old} is now {new} in {files} too."
REQS_UNDO_HINT: Final = "Ctrl+Z puts it back."
REQS_UNDONE: Final = "Undone: the list is as it was before the last change, saved."
REQS_REDONE: Final = "Redone: the change of the list is saved again."
# an undo or redo that left project files that changed since the rename (HF3-11)
REQS_LEFT_FILE: Final = "{file} changed since and still names {rid}"
REQS_FILES_LEFT: Final = (
    "Left as they are: {files}. Check them: the ID there is not in the list as it is now."
)
# a rename carried into the open harness under its unsaved steps (HF3-12)
REQS_RENAME_PAIR: Final = "{old} → {new}"
REQS_FOLLOWED_OPEN: Final = (
    "The requirement rename {renames} from Design > Requirements… is in {name} too; your unsaved "
    "changes stay, and Ctrl+Z here takes back only your own edits."
)
REQS_UNDO_THERE: Final = "To take the rename back, press Ctrl+Z in the Requirements window."
REQS_CARRY_WHY: Final = (
    "Else these harnesses and blocks name an ID that the list does not have, and Check shows "
    "req-unknown there."
)
# E2E-S-09: the block diagram changed in more than the renamed IDs and was read again
REQS_SYSTEM_UNDO_CLEARED: Final = (
    "The block diagram file changed in more than the IDs, so it was read again: Undo on the "
    "System tab cannot take back the earlier drawing steps any more."
)

# ---- the Pin matrix tab, the pin table in the Inspector, File > Import ---------------------------
PIN_MATRIX_TABLE: Final = "Pin matrix"
PIN_MATRIX_TIP: Final = "Read only. Double-click the row of a wire to select it on the canvas."
PIN_MATRIX_TEXT: Final = (
    "One block per connector or splice: each wire at its A end, and the pin at its far end in "
    "the columns of that far connector. Read only; double-click a wire to show it on the canvas."
)
PIN_MATRIX_EMPTY: Final = "The harness has no wire yet."
PIN_MATRIX_READING: Final = "Reading the harness…"
PIN_MATRIX_READING_OLD: Final = (
    "Reading the harness… The rows below show it as it was before the last change."
)
PIN_MATRIX_PROBLEM: Final = "The Pin matrix shows the last good state. The harness: {error}"
NOTES_COLUMN: Final = "Notes"
CONNECTOR_NOTES: Final = "Notes"
CONNECTOR_NOTES_TIP: Final = "The WireViz notes of the connector, drawn below it."
PINS_HEADING: Final = "Pins"
PIN_PANEL_NAME: Final = "Pins of {cid}"
# the pin face view of a connector in the Inspector (roadmap R101)
FACE_HEADING: Final = "Face"
FACE_SIDES: Final = {
    "pin_face": "Mating face, pin side",
    "socket_face": "Mating face, socket side",
    "wire_side": "Wire side",
}
FACE_INSERTS: Final = {"pin": "pin insert", "socket": "socket insert"}
# the title names the connector and its insert; the side is the View choice above it (VIS4-26)
FACE_TITLE: Final = "{cid} ({insert})"
# the subtype names no insert (TPL-09): no own face and no wire side can be told
FACE_TITLE_UNKNOWN: Final = "{cid} (insert not known: set the subtype)"
# the accessible description of the picture: the side and the title
FACE_DESCRIPTION: Final = "{side} · {title}"
FACE_WIRE_SIDE_UNKNOWN: Final = (
    "The wire side needs the insert: set the subtype of the connector (female, socket, "
    "receptacle or F; male, pin, plug or M)."
)
FACE_VIEW: Final = "View"
FACE_VIEW_TIP: Final = (
    "Which side the picture shows. The pin rows are written as the mating face of the pin "
    "(male) insert. The socket face is that face mirrored left to right; the wire side is the "
    "rear of this connector, the mirror of its own mating face. The insert comes from the "
    "subtype: female is a socket insert, anything else a pin insert. The colour of a pin is the "
    "role class of its net, as in the connection overview, else its signal name."
)
FACE_NAME: Final = "Pin face of {cid}"
FACE_NO_ROWS: Final = "No face rows given"
FACE_SET_ROWS: Final = "Set rows…"
FACE_SET_ROWS_TIP: Final = (
    "Type the rows of the insert in the field Pin rows, row by row from the top of the pin "
    "face, such as 1:5 / 6:9; add (rings) for a circular insert. Nothing guesses them."
)
FACE_NOT_IN_ROWS: Final = "In no row: {pins}"
FACE_LEGEND_NONE: Final = "no role or signal"
# the role classes on the face, in the colours of the connection overview (VIS4-03)
FACE_LEGEND_ROLES: Final = {
    "power": "power (role)",
    "return": "return (role)",
    "signal": "signal (role)",
    "shield": "shield (role)",
}
# the signal names past the end of the face palette: one entry (point at a pin for its signal)
FACE_LEGEND_OTHER: Final = "other signals: {names}"
FACE_LEGEND_HOLLOW: Final = "hollow: no wire"

# ---- the connection overview of the Harness tab (roadmap R102) ---------------------------------
OVERVIEW_NAME: Final = "Connection overview"
OVERVIEW_PROBLEM: Final = "The connection overview cannot be drawn: {error}"
OVERVIEW_EMPTY: Final = "The harness has no connector yet."
OVERVIEW_OPEN: Final = "{n} wire(s) with an open end not drawn: {wires}"
OVERVIEW_LINE_TIP: Final = "{text} (click: select these wires)"
OVERVIEW_NODE_TIP: Final = "{label} (click: select {cid}; the Inspector shows its pin face)"
OVERVIEW_ITEM_TIP: Final = (
    "Item {n}: the row of used Connectors on the harness sheet of the plan, not the BOM Id of "
    "the PDF for print"
)
OVERVIEW_SHOWN: Final = "Connection overview: Enter or a click on a line selects its wires"
OVERVIEW_HIDDEN: Final = "Wire canvas"
EXPORT_OVERVIEW: Final = "Connection overview (PDF)"
EXPORT_OVERVIEW_TIP: Final = (
    "Also write <harness>.overview.pdf: one page on the chosen paper with the wires grouped by "
    "end pair and role class, the joints, the connector labels, item numbers and pin faces; "
    "the plan names it (export --overview-pdf --paper)"
)
# the label list for a label printer (R142): the tick of the Export and Export project windows
EXPORT_LABELS: Final = "Label list (.csv)"
EXPORT_LABELS_TIP: Final = (
    "Also write <harness>.labels.csv for the software of a label printer: one row per label of "
    "the Labels sheet of the plan, with the same text (columns Harness, Item, Kind, End, At, "
    "Label, Count). A label that is not filled in is left out and named (export --labels). "
    "Open it in a spreadsheet only with the Label column as text: a spreadsheet reads 0012 as 12"
)
EXPORT_LABELS_DONE: Final = "Label list: {name}, {n} label{s} to print."
EXPORT_OVERVIEW_PAPER: Final = "Paper of the connection overview"
FACE_TIP_PIN: Final = "Pin {pin}"
FACE_TIP_SIGNAL: Final = "Signal: {signal}"
FACE_TIP_ROLE: Final = "Role: {role}"
FACE_TIP_ROLE_AUTO: Final = "Role: {role} (auto, from naming.json)"
# the colour of a pin of a role class, as in the connection overview (VIS4-03)
# the meaning of the colour is in FACE_VIEW_TIP: said once, not at each pin (A11YWIN-10)
FACE_TIP_CLASS: Final = "Colour: {klass}"
FACE_TIP_END: Final = "Far end: {end} ({wire})"
FACE_TIP_NO_WIRE: Final = "No wire"
FACE_TIP_CLICK: Final = "Click: select the pin on the Harness tab. Ctrl+click: add it."
# the tooltip of a grouped line lists this many wires, then how many more (VIS4-16)
OVERVIEW_TIP_MORE: Final = "… and {n} more"
# the keyboard of the connection overview (A11Y-06): the current line or box, said in the status
# bar and in the accessible description
OVERVIEW_KEYS: Final = "Tab and the arrow keys walk the lines and boxes; Enter selects"
OVERVIEW_FOCUS_LINE: Final = "{klass}, {count} wire{s} {signals}, {a} to {b}"
OVERVIEW_FOCUS_NODE: Final = "{cid}, {label}, {count} line{s}"
OVERVIEW_FOCUS_JOINT: Final = "joint {cid}, {count} line{s}"
OVERVIEW_FOCUS_AT: Final = "{what} ({at} of {of}): Enter selects it, Tab and the arrow keys move on"
# the keyboard of the pin face (A11Y-07) and its class marks (A11Y-04, A11Y-08)
FACE_KEYS: Final = "The arrow keys move between the pins; Enter shows the pin in the Pins table"
FACE_FOCUS_AT: Final = "{tip} ({at} of {of}): Enter shows it in the Pins table"
FACE_LEGEND_MARK: Final = "{mark} {text}"
MENU_IMPORT: Final = "Import"
IMPORT_TOOL_TITLE: Final = "Import a harness of the tool format"
IMPORT_TOOL_FILTER: Final = "Harness of the tool (*.yaml *.yml);;All files (*)"
IMPORT_TEMPLATES_FILES: Final = "Choose the templates file of your WireViz tool"
IMPORT_TEMPLATES_FILTER: Final = "Templates file of the tool (*.yaml *.yml);;All files (*)"
# a harness of the tool whose templates file was not found next to it
TEMPLATES_MISSING_TITLE: Final = "Templates file not found"
TEMPLATES_MISSING_TEXT: Final = (
    "{name} uses {n} parts from the templates file of your WireViz tool. That file is not next "
    "to the harness."
)
TEMPLATES_MISSING_TEXT_ONE: Final = (
    "{name} uses 1 part from the templates file of your WireViz tool. That file is not next to "
    "the harness."
)
TEMPLATES_WRONG_TEXT: Final = "The file you chose does not hold all the parts that {name} uses."
TEMPLATES_MISSING_MORE: Final = (
    "Not found:\n{names}\n\nWithout the templates file, these parts open with only the pins "
    "their wires use, and no type or part number."
)
CHOOSE_TEMPLATES: Final = "Choose file…"
OPEN_WITHOUT_TEMPLATES: Final = "Open without it"
IMPORT_NEEDS_TEMPLATES: Final = "{name} was not opened."
TEMPLATES_FOUND: Final = "The parts come from the templates file {files} of your WireViz tool."
TEMPLATES_FOUND_MANY: Final = (
    "The parts come from the templates files {files} of your WireViz tool."
)
TEMPLATES_USED: Final = "Templates: {files}"
# two templates files that define a part differently (HF2-17): the import does not pick one
TEMPLATES_CONFLICT_TITLE: Final = "Templates files differ"
TEMPLATES_CONFLICT_TEXT: Final = (
    "{name} uses parts that {n} templates files define differently. Choose the file to use: "
    "the import does not pick one."
)
TEMPLATES_CONFLICT_FILES_TEXT: Final = (
    "{files} of the files use parts that {n} templates files define differently. Choose the "
    "file to use: the import does not pick one."
)
TEMPLATES_CONFLICT_MORE: Final = "Files:\n{files}\n\nParts defined differently:\n{names}"
IMPORT_TEMPLATES_SOURCE: Final = "Templates folder of the tool"
IMPORT_LIBRARY_FOLDER: Final = "Library folder to write the parts into"
IMPORT_FAILED_TITLE: Final = "Import failed"
IMPORT_FAILED: Final = "Nothing was imported.\n\n{error}"
# a pinlevel or pinfunction list of another length than the pins (AUD-52, decision D20)
BY_POSITION_TITLE: Final = "Pin list does not fit the pins"
BY_POSITION_TEXT_ONE: Final = (
    "{part} has {pins} pins, but its {key} list has {values} values. Which value belongs to "
    "which pin is not sure, so the list is left out."
)
BY_POSITION_TEXT: Final = (
    "{n} pin lists do not have one value for each pin. Which value belongs to which pin is not "
    "sure, so these lists are left out."
)
BY_POSITION_LINE: Final = "{part}: {key} has {values} values for {pins} pins"
BY_POSITION_MORE: Final = (
    "Use from pin 1: the first value goes to pin 1, the next one to the next pin, and so on. "
    "Then check the pins."
)
READ_BY_POSITION: Final = "Use from pin 1"
LEAVE_OUT: Final = "Leave out"
IMPORT_NOTES_TITLE: Final = "Opened from your WireViz tool"
IMPORT_NOTES_TEXT: Final = (
    "{name} is open as a new harness; the file itself is not changed. Check the notes, then "
    "save to keep it as a .yml file."
)
UNDO_IMPORT_TOOL: Final = "Import {name}"
IMPORTED_TOOL: Final = "Imported {name} as a new harness ({n} notes). Save it to keep it."
# an import over a harness that is there (R67): the change list first, the HDS data kept
REIMPORT_TITLE: Final = "Import a new revision"
REIMPORT_TEXT: Final = (
    "{target} is there already. The import takes the new harness and the pin levels and "
    "functions from {name}, and keeps the other HDS data of the sidecar (links, mates, "
    "requirement IDs, check records, library links).\n\n{summary}"
)
REIMPORT_DROPPED: Final = "This data is dropped (its connector, pin or wire is gone):"
REIMPORT_REPLACED: Final = "This data is replaced from the new file:"
REIMPORT_NOTHING_LOST: Final = "No HDS data is dropped."
REIMPORT_BUTTON: Final = "Import"
REIMPORT_CANCELLED: Final = "{name} was not imported; {target} is not changed."
UNDO_REIMPORT_TOOL: Final = "Import {name} over {target}"
REIMPORTED_TOOL: Final = (
    "Imported {name} over {target}: {kept} HDS values kept, {dropped} dropped ({n} notes). "
    "Save it to keep it."
)
# lengths without a unit in a harness of the tool (R45): the person gives their unit
LENGTH_UNIT_TITLE: Final = "Lengths without a unit"
LENGTH_UNIT_TEXT_ONE: Final = (
    "1 cable of {name} has a length without a unit. WireViz reads it in metres. Which unit "
    "does it have?"
)
LENGTH_UNIT_TEXT: Final = (
    "{n} cables of {name} have a length without a unit. WireViz reads them in metres. Which "
    "unit do they have?"
)
LENGTH_UNIT_TEXT_FILES: Final = (
    "{n} cables in {files} files have a length without a unit. WireViz reads them in metres. "
    "Which unit do they have?"
)
LENGTH_UNIT_LINE: Final = "{cable}: {length}"
LENGTH_UNIT_FILE_LINE: Final = "{file}: {cable}: {length}"
LENGTH_UNIT_MORE: Final = (
    "{lines}\n\nThe unit you choose is written into the .yml file. A wrong unit makes the "
    "bill of materials and the cut list 1000 times too long or too short, so check the "
    "drawing of the tool."
)
LENGTH_IN_MM: Final = "Millimetres (mm)"
LENGTH_IN_M: Final = "Metres (m)"
LENGTH_PER_FILE: Final = "Choose per file…"  # several files: one question for each (HF2-16)
LENGTH_UNIT_FILE_TITLE: Final = "Lengths without a unit: {name}"
IMPORT_LENGTH_CANCELLED: Final = "{name} was not imported: no unit was chosen for its lengths."
# many harness files of the tool at once (R45)
IMPORT_MANY_FOLDER: Final = "Folder to write the imported harnesses into"
TEMPLATES_MISSING_FILES_TEXT: Final = (
    "{files} of the files use {n} parts from the templates file of your WireViz tool. That "
    "file is not next to them."
)
IMPORT_WITHOUT_TEMPLATES: Final = "Import without it"
IMPORT_MANY_CANCELLED: Final = "Nothing was imported."
IMPORT_MANY_REPLACE_TITLE: Final = "Replace harness files?"
IMPORT_MANY_REPLACE: Final = (
    "{n} of the files are in {folder} already. Replace them? The HDS data of their sidecars "
    "(links, mates, requirement IDs, check records) is kept; the old files stay as .bak files."
)
IMPORT_MANY_TITLE: Final = "Harnesses imported from your WireViz tool"
IMPORT_MANY_TEXT: Final = "{done} of {n} files imported into {folder}. Check the notes of each."
IMPORT_MANY_FAILED: Final = (
    "{done} of {n} files imported into {folder}. {failed} files were not imported: see why below."
)
IMPORT_MANY_LINE_OK: Final = "{file} → {output}: {n} notes{templates}"
IMPORT_MANY_LINE_TEMPLATES: Final = " (templates: {files})"
IMPORT_MANY_LINE_KEPT: Final = (
    " (over the harness there: {kept} HDS values kept, {dropped} dropped)"
)
IMPORT_MANY_LINE_FAILED: Final = "{file}: not imported. {problem}"
IMPORT_MANY_DONE: Final = "Imported {done} of {n} files into {folder}."
IMPORT_TEMPLATES_TITLE: Final = "Part templates imported"
IMPORT_TEMPLATES_WROTE: Final = "Wrote {n} files into {folder}."
IMPORT_TEMPLATES_NONE: Final = "No file was written into {folder}."
IMPORT_TEMPLATES_REPLACE_TITLE: Final = "Replace library entries?"
IMPORT_TEMPLATES_REPLACE: Final = (
    "{error}\n\nReplace the entries and pictures that are in the library already?"
)
IMPORTED_TEMPLATES: Final = "Imported the part templates: {n} files written into {folder}."

# ---- the block diagram editor (`hds.gui.block_editor`, R25) -------------------------------------
BLK_FOLDER_TITLE: Final = "Choose the project folder (the folder of its harnesses)"
BLK_UNREADABLE: Final = "Cannot open the block diagram: {error}"
BLK_TOOLBAR: Final = "Block diagram tools"
BLK_MENU_ADD: Final = "&Add"
BLK_MENU_ALIGN: Final = "A&lign"
BLK_MENU_FOLD: Final = "F&old"
# the other submenu titles of the Diagram menu: every submenu has one underlined letter, the
# actions none, as in the File menu (VIS7-04)
BLK_MENU_HL: Final = "&Highlight"
BLK_MENU_SHOW: Final = "&Show"
BLK_MENU_LINK_TYPE: Final = "&Type of a new link"
BLK_ACTIONS: Final[dict[str, tuple[str, str]]] = {
    "save": ("Save", "Save the block diagram (system.blocks.yaml)"),
    "export": (
        "Export picture…",
        "Write the drawing as SVG, PNG or a PDF page for a review; with a highlight on, the "
        "highlighted picture or the whole diagram",
    ),
    "export_subsystem": (
        "Export subsystem picture…",
        "Draw one subsystem with the blocks outside it that it has interfaces with",
    ),
    "export_changes": (
        "Export picture with changes marked…",
        "For a review board: the drawing with the blocks and links added or changed since a Git "
        "revision outlined, and what was removed named under the title (Export picture… marks "
        "them too while Highlight > Changed since… is on)",
    ),
    "export_list": ("Export list…", "Write the blocks and interfaces as .ods, .csv, .txt or .json"),
    "import_list": (
        "Import list…",
        "Read back a list of Export list that was changed in a spreadsheet (.ods or .csv); the "
        "changes show first",
    ),
    "copy_picture": ("Copy as picture", "Copy the drawing to the clipboard, for slides"),
    "undo": ("Undo", ""),
    "redo": ("Redo", ""),
    "cut": ("Cut", ""),
    "copy": ("Copy", ""),
    "paste": ("Paste", ""),
    "delete": ("Delete", "Delete the selected blocks, frames and interfaces"),
    "select_all": ("Select all", ""),
    "next_block": (
        "Next block",
        "Select the next block, top to bottom and left to right, then the links (Enter: to its "
        "Properties, Esc: back to the diagram; the arrow keys move the selection, Shift+arrow "
        "five steps)",
    ),
    "previous_block": (
        "Previous block",
        "Select the block or link before, in the same order as Next block",
    ),
    "keep_selected": (
        "Keep in selection",
        "Keep the block or link that Tab walked to selected, so that the next Tab adds the next "
        "one (two blocks to link, two links to pair, blocks to align); again: take it out",
    ),
    "align_left": ("Align left", "Give the selected blocks the left edge of the leftmost"),
    "align_top": ("Align top", "Give the selected blocks the top edge of the highest"),
    "align_right": ("Align right", "Give the selected blocks the right edge of the rightmost"),
    "align_bottom": ("Align bottom", "Give the selected blocks the bottom edge of the lowest"),
    "align_centre": (
        "Align centres in a column",
        "Put the centres of the selected blocks on one vertical line",
    ),
    "align_middle": (
        "Align centres in a row",
        "Put the centres of the selected blocks on one horizontal line",
    ),
    "spread_across": (
        "Spread evenly across",
        "Give the selected blocks (three or more) the same gap from left to right; the leftmost "
        "and the rightmost stay",
    ),
    "spread_down": (
        "Spread evenly down",
        "Give the selected blocks (three or more) the same gap from top to bottom; the highest "
        "and the lowest stay",
    ),
    "same_size": (
        "Same size",
        "Give the selected blocks the width and height of the first one selected",
    ),
    "highlight_not_built": (
        "Not built yet",
        "Highlight the links that have no harness yet for the model that Show shows; the rest "
        "is drawn faint",
    ),
    "highlight_empty_field": (
        "A field left empty",
        "Highlight the blocks and links with an own field of their type that has no value",
    ),
    "highlight_redundant": (
        "Redundant pairs",
        "Highlight the links that are in a redundant pair and the blocks at their ends",
    ),
    "highlight_requirement": (
        "Requirement ID…",
        "Highlight the blocks and links that name a requirement ID",
    ),
    "highlight_boundary": (
        "Across the boundary of…",
        "Highlight the links with one block inside a subsystem (at any depth) and one outside "
        "it, the interfaces between its team and the others; the rest is drawn faint",
    ),
    "highlight_changed": (
        "Changed since…",
        "Highlight the blocks and links added or changed since a Git revision (a tag, a branch "
        "or a commit); the state line names what was removed",
    ),
    "highlight_off": (
        "Nothing",
        "End the highlight: every item is drawn as it is (Esc on the canvas too)",
    ),
    "right_angle": (
        "Right-angle lines",
        "Draw the links with horizontal and vertical runs around the blocks; untick for "
        "straight lines from block to block. The exported pictures follow.",
    ),
    "add_flight": ("Unit", "Add a flight unit (B)"),
    "add_egse": ("EGSE", "Add an EGSE block"),
    "add_gse": ("GSE", "Add a GSE block"),
    "add_facility": ("Facility", "Add a facility block (a chamber, a feedthrough)"),
    "add_subsystem": ("Subsystem", "Add a frame; round the selected blocks when some are selected"),
    "insert_subsystem": (
        "Insert subsystem…",
        "Copy a subsystem with its blocks and links from any block diagram file, such as a "
        "standard one on a shared drive",
    ),
    "device_pins": (
        "Pins of device…",
        "Every pin of each connector of the device of the selected block: the harness, wire and "
        "far end it goes to over all harnesses of the folder, or free. Read only",
    ),
    "link_pins": (
        "Pins of link…",
        "Every pair of box pins that the harnesses of the selected link join, per model: "
        "connector, pin, signal and line at both blocks, harness and wire, and the lines that "
        "no wire carries. Read only",
    ),
    "copies": (
        "Add copies…",
        "Add redundant copies of the selected block with its links, such as OBC-R and OBC-3",
    ),
    "fold": (
        "Fold",
        "Draw the selected subsystems as one box each, with their links to the outside; the "
        "exported pictures follow",
    ),
    "unfold": ("Unfold", "Draw the selected folded subsystems with all they hold again"),
    "unfold_all": ("Unfold all", "Draw every folded subsystem with all it holds again"),
    "redundant_pair": (
        "Mark as redundant pair",
        "Mark the two selected links as the nominal and the redundant side of one function: "
        "Check warns when both are built in one harness or pass one connector",
    ),
    "unpair": (
        "Take redundant pair apart",
        "The selected links are no longer a redundant pair",
    ),
    "link": ("Link", "Drag from one block to another to add an interface (L)"),
    "link_selected": (
        "Link selected blocks",
        "Add an interface from the first selected block to the second, of the link type of the "
        "toolbar, as a drag does",
    ),
    "zoom_in": ("Zoom in", ""),
    "zoom_out": ("Zoom out", ""),
    "fit": ("Fit to window", "Show the whole diagram with its legend"),
    "check": ("Check", "Check the diagram and compare the harnesses of the folder with it"),
    "new_harness": (
        "New harness…",
        "A new harness for the selected interfaces: only its end connectors (Ctrl+Shift+H; "
        "also a double-click on a link that has no harness yet)",
    ),
    "propose_harnesses": (
        "Propose harnesses…",
        "Propose which links not built yet go together into one harness, for goals you choose "
        "and put in order (fewest harnesses, power and signals apart, at most N plugs …)",
    ),
    "new_harnesses": (
        "New harnesses…",
        "A new harness file for each selected link (no link selected: for each link not built "
        "yet for a model); links already built start unticked",
    ),
    "implement": (
        "Implement in open harness",
        "Add the selected interfaces to harness.implements of the harness open in the Workbench",
    ),
    "refresh": ("Read harnesses again", "Read the harnesses of the folder again for the status"),
    "open_harness": (
        "Open harness",
        "Open the harness of the selected link (also a double-click on the link)",
    ),
    "types": (
        "Types of the project…",
        "Add, change, rename or remove the block types, models, interface types and harness "
        "kinds of the project (config/types.json)",
    ),
    "add_port": (
        "Add port…",
        "Add a connector port to the selected block: a connector of its device in the "
        "connector library, which new harnesses of its links use",
    ),
    "edit_port": ("Edit port…", "Rename the port or change the interface it serves"),
    "remove_port": ("Remove port", "Remove the connector from the device of the block"),
    "add_bend": ("Add bend point", "Add a bend point to the link where you clicked"),
    "remove_bend": ("Remove bend point", "Take this bend point away"),
    "straighten": ("Straighten link", "Take all bend points of the selected link away"),
}
BLK_ADD_TYPE: Final = "{type}"  # in Diagram > Add, beside Unit and EGSE (VIS10-15)
BLK_FIT_ICON_TEXT: Final = "Fit"
BLK_EXPORT_ICON_TEXT: Final = "Export"
BLK_LINK_TYPE: Final = "Type of a new link"
BLK_PANEL: Final = "Properties"
BLK_NAME: Final = "Name"
# the id of a link in its Properties (REC-09)
BLK_LINK_ID: Final = "ID"
BLK_LINK_ID_TIP: Final = (
    "The id of the link, as the lists, the ICD and the harness sidecars (harness.implements)"
    " name it. A new link gets the next free IF-n; type another id to keep the ids of an ICD"
    " after a redraw or to correct one. The harnesses that name the old id change with it when"
    " you say so."
)
BLK_LINK_ID_DONE: Final = "{old} is now {new}."
# the new id is one that harnesses name although the diagram had no such link (HF5-11)
BLK_LINK_ID_TIED: Final = (
    "{harnesses} name {new} in harness.implements: they build this link now (Check shows"
    " whether they join its blocks)."
)
BLK_LINK_ID_CANCELLED: Final = "Cancelled: the link keeps the id {old}; nothing was written."
BLK_TYPE: Final = "Type"
BLK_TYPE_TIP: Final = (
    "The shipped types and those of the project (config/types.json). Add, rename or remove a "
    "type with Diagram > Types of the project…"
)
BLK_TYPE_UNKNOWN: Final = "{type} (not in config/types.json)"
BLK_MODELS: Final = "Models"
BLK_SUBSYSTEM: Final = "Subsystem"
BLK_PARENT: Final = "Inside"
BLK_TOP: Final = "(top of the diagram)"
BLK_LIBRARY: Final = "Library device"
BLK_LIBRARY_TIP: Final = (
    "The device entry of the connector library: it gives the AIT engineer the box connectors"
)
BLK_LIBRARY_CHOOSE: Final = "Choose a device of the library"
BLK_LIBRARY_NONE: Final = "No library yet: Insert > Devices…, Choose… the folder"
BLK_LIBRARY_UNKNOWN: Final = (
    "{name} is not in the connector library of the project: its ports stay empty until the"
    " library has a device of that name."
)
BLK_LIBRARY_NO_LIBRARY: Final = (
    "The project has no connector library yet, so {name} gives no ports: Insert > Devices…,"
    " Choose… the library folder and use it for the project."
)
BLK_NOTES: Final = "Notes"
BLK_REQS: Final = "Requirements"
BLK_REQS_TIP: Final = (
    "The requirement IDs allocated to this block or interface, with a comma between them, as "
    "the requirement tool writes them. The trace matrix lists them."
)
BLK_DIAGRAM_TITLE: Final = "Title"
BLK_LINES: Final = "Lines"
BLK_LINES_CHOICES: Final[dict[str, str]] = {"straight": "Straight", "right-angle": "Right-angle"}
BLK_LINES_TIP: Final = (
    "How the links are drawn, on the canvas and in the exported pictures: right-angle "
    "(horizontal and vertical runs around the blocks) or straight (from block to block)"
)
BLK_FROM_TO: Final = "Between"
BLK_FROM_TO_TEXT: Final = "{a} and {b}"
BLK_SWAP: Final = "Swap ends"
BLK_HARNESSES: Final = "Harnesses needed"
BLK_INTERFACES: Final = "Interfaces"
BLK_NO_INTERFACE: Final = "No interface yet: drag from this block to another one."
# Several blocks or links selected (roadmap R69): the values they share, one change for all
MULTI_KINDS: Final[dict[str, tuple[str, str]]] = {  # one, several
    "block": ("block", "blocks"),
    "interface": ("link", "links"),
    "subsystem": ("subsystem", "subsystems"),
}
MULTI_COUNTS: Final = "{n} items are selected: {kinds}."
MULTI_HINT: Final = (
    "A change here is made on each selected item, in one undo step. A field that shows "
    "\u201cseveral values\u201d stays as it is on each item until you type or choose a value."
)
MULTI_ONLY_SHARED: Final = "Blocks and links together: only what both have is shown."
MULTI_SEVERAL: Final = "several values"
MULTI_LEFT_EMPTY: Final = (
    "Nothing changed: {name} was left empty, so each item keeps its own value. To take it away "
    "from all of them, right-click the field > Clear on all selected."
)
MULTI_CLEAR_ALL: Final = "Clear on all selected"
FOLDED_CHOICE: Final = "{name} (folded)"
MOVED_UNFOLDED: Final = " {names} {verb} folded: unfolded, so that what moved in stays in view."
MULTI_SEVERAL_CHOICE: Final = "(several values)"
MULTI_MODEL_TIP: Final = (
    "Ticked: every selected block that can have models has the model; a square: only some "
    "have it. Click to add it "
    "to each block (a block whose type has no models is left out), click again to take it away."
)
MULTI_REQS_ALL: Final = "All: {ids}"
MULTI_REQS_SOME: Final = "Some: {ids}"
MULTI_REQS_NONE: Final = "None of them has a requirement ID."
MULTI_REQ_ID: Final = "Requirement ID"
MULTI_REQ_PLACEHOLDER: Final = "such as REQ-PWR-010"
MULTI_REQ_ADD: Final = "Add to all"
MULTI_REQ_REMOVE: Final = "Take from all"
MULTI_REQ_TIP: Final = (
    "Type one ID (or several with a comma between them), then Add to all or Take from all. "
    "The other IDs of each item stay."
)
MULTI_REQ_EMPTY: Final = "Type a requirement ID first."
MULTI_REQ_ENTER: Final = (
    "Not added yet: Add to all puts {ids} on the {n} selected items, Take from all takes it"
    " away (Tab to the button, then Space)."
)
MULTI_UNDO: Final = "Change {n} items"
MULTI_DONE: Final = "{what} on {n} {items}: {names}."
MULTI_SKIPPED: Final = " Left as they are ({why}): {names}."
MULTI_NOTHING: Final = "Nothing to change: each selected item has it already."
MULTI_NOTHING_FITS: Final = "Not changed: it does not fit any selected item ({why}): {names}."
MULTI_MORE: Final = ", and {n} more"
MULTI_WHAT: Final[dict[str, str]] = {
    "type": "Type set to {value}",
    "model_on": "Model {value} added",
    "model_off": "Model {value} taken away",
    "subsystem": "Moved into {value}",
    "req_on": "Requirement ID {value} added",
    "req_off": "Requirement ID {value} taken away",
    "field": "{value} set",
    "field_off": "{value} taken away",
    "notes": "Notes set",
    "notes_off": "Notes taken away",
}
MULTI_WHY: Final[dict[str, str]] = {
    "model_on": "their type has no models",
    "subsystem": "only blocks go into a subsystem",
    "req_on": "a subsystem has no requirement IDs",
    "req_off": "a subsystem has no requirement IDs",
}
BLK_EMPTY_HINT: Final = (
    "Double-click the canvas or use Unit, EGSE, GSE, Facility or a type of the project (Add "
    "menu; Diagram > Types of the project… for your own) to add a block. Drag from the "
    "edge of a block (or use Link) to another block to add an interface. Put blocks into a "
    "Subsystem frame. The diagram holds no connectors and no pins: the AIT engineer builds the "
    "harness of each interface."
)
BLK_COUNTS: Final = "{blocks} blocks, {subsystems} subsystems, {interfaces} interfaces"
# the problems of the diagram in the head: "{errors}" and "{warnings}" are BLK_ERRORS_COUNT and
# BLK_WARNINGS_COUNT, one or more (DOCS-65: "1 warnings")
BLK_PROBLEMS: Final = "{errors} · {warnings}"  # short pairs, the number first (VIS10-19)
BLK_PROBLEMS_DIAGRAM: Final = "{errors}, {warnings} in the diagram"
BLK_ERRORS_COUNT: Final = ("{n} error", "{n} errors")
BLK_WARNINGS_COUNT: Final = ("{n} warning", "{n} warnings")
# the findings of the harnesses against the diagram, in the head too (HF5-13)
BLK_HARNESS_FINDINGS: Final = "{what} (Check)"
# the values still to fill in of the harnesses of the folder (R157): a plain count, with where the
# list is (File > Project report…, sheet To fill in; drc --project --to-fill-in)
# short (VIS8-01): the tooltip says where the list is (SYS_TO_FILL_TIP)
BLK_TO_FILL: Final = ("{n} value to fill in", "{n} values to fill in")
BLK_TO_FILL_FAILED: Final = "({names} not counted)"  # a plan that cannot be built (CHK-07)
BLK_TO_FILL_UNREAD: Final = "values to fill in: not counted ({name} cannot be read)"  # CHK-05
BLK_TO_FILL_A_HARNESS: Final = "a harness"
# the cells that only the printed plan can take (the Location of a splice), counted apart: a
# project with nothing left to give in the Workbench reads 0 (HF10-03)
BLK_TO_FILL_PAPER: Final = "({n} on the printed plan)"
# while the harnesses are counted in idle time: not an empty place, which reads as 0 (PERF-04)
BLK_TO_FILL_COUNTING: Final = "values to fill in: counting ({k} of {n})"
#: the count as a screen reader hears it while it runs (LAG3-07: no "k of n" at each step)
BLK_TO_FILL_COUNTING_SPOKEN: Final = "values to fill in: counting"
SYS_TO_FILL_TIP: Final = (
    "Values to fill in: the cells of the plans that read 'to fill in' (File > Project report…, "
    "sheet To fill in; drc --project DIR --to-fill-in). Counted apart, as on the printed plan: "
    "the Location of a splice or joint on the sheet Workmanship, which you write on the plan by "
    "hand. Not counted: the Expected values of the sheet Mate, which you write on the bench "
    "sheet from your procedure."
)
BLK_HARNESS_ERRORS: Final = ("{n} harness error", "{n} harness errors")
BLK_HARNESS_WARNINGS: Final = ("{n} harness warning", "{n} harness warnings")
BLK_SAVE_FAILED: Final = "Cannot save the block diagram: {error}"
BLK_DRAW_FAILED: Final = (
    "The change is kept and written, but the drawing cannot show it ({error}). Undo (Ctrl+Z) "
    "takes it back."
)
SYS_RELOADED_NOT_CARRIED: Final = (
    "Your change that was not written is gone, and {files} stayed as they were."
)
BLK_WROTE: Final = "Wrote {path}."
BLK_EXPORT_TITLE: Final = "Export the drawing"
# Export picture… with a highlight on (roadmap R140): the highlighted picture first
BLK_EXPORT_WHICH_TITLE: Final = "Export picture"
BLK_EXPORT_WHICH: Final = (
    "A highlight is on ({what}). Export the highlighted picture ({what}), with the rest drawn "
    "faint and the highlight named under the title, or the whole diagram?"
)
#: the same question when the highlight holds nothing (A11Y3-16): the whole diagram is the default
BLK_EXPORT_WHICH_EMPTY: Final = (
    "A highlight is on ({what}), but it holds nothing: the highlighted picture would draw the "
    "whole diagram faint. Export the whole diagram, or the highlighted picture anyway?"
)
BLK_EXPORT_HIGHLIGHTED: Final = "Highlighted picture"
BLK_EXPORT_WHOLE: Final = "Whole diagram"
BLK_EXPORT_HIGHLIGHT_TITLE: Final = "Export the highlighted picture ({what})"
BLK_EXPORT_PDF_A3: Final = "PDF for a review, A3 landscape (*.pdf)"
BLK_EXPORT_PDF_A4: Final = "PDF for a review, A4 landscape (*.pdf)"
BLK_EXPORT_SVG: Final = "SVG drawing (*.svg)"
BLK_EXPORT_PNG: Final = "PNG picture (*.png)"
BLK_EXPORT_FILTER: Final = (
    f"{BLK_EXPORT_SVG};;{BLK_EXPORT_PNG};;{BLK_EXPORT_PDF_A3};;{BLK_EXPORT_PDF_A4}"
)
BLK_WROTE_PDF: Final = "Wrote {path} ({paper} landscape, smallest text {mm:.1f} mm)."
BLK_EXPORT_LIST_TITLE: Final = "Export the list of blocks and interfaces"
BLK_IMPORT_LIST_TITLE: Final = "Import a changed list of blocks and interfaces"
BLK_IMPORT_LIST_FILTER: Final = "List of Export list (*.ods *.csv)"
BLK_IMPORT_LIST_FAILED: Final = "The list was not read: {error}"
BLK_IMPORT_LIST_NOTHING: Final = "{file}: nothing in the diagram changes."
BLK_IMPORT_LIST_DONE: Final = "Imported {file}: {counts}. Undo takes it all back."
BLK_UNDO_IMPORT_LIST: Final = "Import {file}"
IMPORT_LIST_TITLE: Final = "Import list"
IMPORT_LIST_HEAD: Final = (
    "{file} changes the block diagram: {counts}. Nothing changes before you choose Apply "
    "changes; one Undo takes it all back."
)
IMPORT_LIST_CHANGES: Final = "Changes"
IMPORT_LIST_REMOVE: Final = "Remove what the file does not list"
IMPORT_LIST_REMOVE_TIP: Final = (
    "Off: blocks and interfaces that the file does not list stay (an old copy of the list "
    "takes nothing away). On: they are removed; each removal shows in the list first."
)
# a block renamed in the list that harness sidecars name (mates_device): offered as the rename
# of the Properties, with its sidecars (HF6-11)
IMPORT_LIST_CARRY: Final = "Rename and change the sidecars too"
IMPORT_LIST_CARRY_TIP: Final = (
    "On: a block renamed in the list is renamed, and the harness sidecars that name it "
    "(mates_device) get the new name in the same step (Undo writes them back), as a rename in "
    "the Properties does. Off: the old block stays and the new name is not added."
)
IMPORT_LIST_APPLY: Final = "Apply changes"
BLK_EXPORT_LIST_FILTER: Final = (
    "Spreadsheet (*.ods);;CSV table (*.csv);;Text (*.txt);;JSON (*.json)"
)
BLK_EXPORT_ERRORS: Final = "The drawing is not written: the diagram has {n} errors (Check)."
BLK_EXPORT_SUBSYSTEM_TITLE: Final = "Export the picture of {name} and its partners"
BLK_PICK_SUBSYSTEM_TITLE: Final = "Export subsystem picture"
BLK_PICK_SUBSYSTEM: Final = "Subsystem"
BLK_NO_SUBSYSTEM: Final = "The diagram has no subsystem: add a Subsystem frame first."
BLK_COPIED_PICTURE: Final = "Copied the drawing to the clipboard."
BLK_COPIED: Final = "Copied {n} items."
BLK_PASTED: Final = "Pasted {n} item{s}."
BLK_NOTHING_TO_PASTE: Final = "The clipboard holds no blocks."
BLK_REFUSED: Final = "Not changed: {error}"
BLK_LINK_HINT: Final = (
    "Drag from a block to another block to add an interface, or to empty ground to add a new"
    " block with it. Esc stops."
)
BLK_LINKED: Final = "Added {id} between {a} and {b}: give it a name and a type."
BLK_UNDO_ADD: Final = "Add {name}"
# a new empty frame landed inside the frame under the middle of the view (REC-13)
BLK_FRAME_INSIDE: Final = (
    "Added {name} inside {parent} (the frame in the middle of the view). For a frame at the top"
    " of the diagram, choose " + BLK_TOP + " under " + BLK_PARENT + " in the Properties."
)
BLK_UNDO_ADD_LINKED: Final = "Add {name} linked to {block}"
BLK_ADDED_LINKED: Final = "Added {name} and its link {id} to {block} (Ctrl+Z to undo): name it."
BLK_UNDO_LINK: Final = "Add interface {id}"
BLK_UNDO_MOVE: Final = "Move"
# the keyboard of the System tab (R86)
BLK_NUDGED: Final = "Moved {what}: {where} (grid steps). One Ctrl+Z takes the whole run back."
BLK_NUDGE_MANY: Final = "{n} items"
BLK_N_BLOCKS: Final = ("{n} block", "{n} blocks")
BLK_N_ITEMS: Final = ("{n} item", "{n} items")
# what is selected when Link selected blocks refuses: "1 block", "2 blocks of 3 items"
BLK_SELECTED_OF: Final = "{blocks} of {items}"
BLK_SELECTED_NONE: Final = "nothing is"
BLK_NUDGE_RIGHT: Final = "{n} right"
BLK_NUDGE_LEFT: Final = "{n} left"
BLK_NUDGE_UP: Final = "{n} up"
BLK_NUDGE_DOWN: Final = "{n} down"
BLK_NUDGE_BACK: Final = "back where it was"
BLK_WALKED: Final = (
    "{name} ({at} of {of}): Enter edits it, the arrow keys move it, Ctrl+Space keeps it selected "
    "for the next one."
)
BLK_WALKED_LINK: Final = (
    "Link {name} ({at} of {of}): Enter edits it, Ctrl+Space keeps it selected for the next one."
)
# Tab after Ctrl+Space (HF7-11): the walked item joins the kept ones
BLK_WALKED_WITH: Final = (
    "{name} ({at} of {of}), {n} selected: Ctrl+Space keeps it too, Tab goes on without it."
)
BLK_KEPT: Final = (
    "{name} stays selected ({n} selected): Tab to the next block or link and it is added."
)
BLK_UNKEPT: Final = "{name} is no longer selected ({n} selected)."
BLK_KEEP_NONE: Final = (
    "Nothing to keep: Tab to a block or a link first, then Ctrl+Space keeps it selected."
)
BLK_LINK_SELECTED_WHY: Final = (
    "Select exactly two blocks to link them, the first one first (Ctrl+click adds the second; by"
    " keyboard: Tab to the first, Ctrl+Space, Tab to the second); now {selected} selected."
)
BLK_TYPED_NOT_LINKED: Final = (
    "Not linked, so what you typed was not taken as commands: select two blocks first"
    " (Ctrl+Space on each), then Ctrl+Shift+L, then type the name."
)
BLK_UNDO_RESIZE: Final = "Resize {name}"
BLK_UNDO_DELETE: Final = "Delete {n} items"
BLK_UNDO_PASTE: Final = "Paste {n} items"
BLK_UNDO_CUT: Final = "Cut {n} items"
BLK_UNDO_ALIGN: Final = "Align"
BLK_UNDO_SPREAD: Final = "Spread evenly"
BLK_UNDO_SAME_SIZE: Final = "Same size"
# Align, spread, same size with too few blocks selected: say what it needs (R58)
BLK_ALIGN_FEW: Final = "Select two or more blocks or frames to align them."
BLK_SPREAD_FEW: Final = "Select three or more blocks or frames to spread them."
BLK_TIDY_ALREADY: Final = "Nothing to change: the selected blocks are like that already."
BLK_SAME_SIZE_FEW: Final = (
    "Select two or more blocks or frames: they get the size of the first one selected."
)
BLK_UNDO_EDIT: Final = "Change {name}"
BLK_UNDO_TITLE: Final = "Change the title"
BLK_UNDO_LINES: Final[dict[str, str]] = {
    "straight": "Draw straight lines",
    "right-angle": "Draw right-angle lines",
}
BLK_CHECK_TITLE: Final = "Check of the block diagram"
REPORT_VIEW_NAME: Final = "{title}: report"
BLK_CHECK_CLEAN: Final = "The block diagram has no problem."
# the first line of the Check of the System tab (VIS3-08)
BLK_CHECK_NOTHING: Final = "Nothing found: no error and no warning."
BLK_CHECK_HEAD: Final = "Found {counts}: {names}. Read them below."
BLK_CHECK_ERRORS: Final = "{n} error{s}"
BLK_CHECK_WARNINGS: Final = "{n} warning{s}"
BLK_CHECK_HEAD_MORE: Final = " and {n} more"
BLK_CHECK_HEAD_UNREAD: Final = "harnesses not compared"
BLK_CHECK_HEAD_PORT: Final = "harness on a connector the device does not have"
BLK_CHECK_HEAD_SHARED: Final = "{a} and {b} share a line"
BLK_CHECK_HEAD_HIDDEN: Final = "{link} passes behind {block}"
BLK_CHECK_HIDDEN: Final = (
    "{link} passes behind {block} at {at}: it reads as a link to {block}. No way around was "
    "found; move a block (blocks that touch leave none) or a bend point."
)
BLK_CHECK_DIAGRAM_CLEAN: Final = (
    "No problem in the diagram itself; the findings are in the harnesses below."
)
BLK_CHECK_DIAGRAM: Final = "The block diagram:"
BLK_CHECK_HARNESSES: Final = "The harnesses of the folder against the diagram:"
BLK_CHECK_NO_HARNESS: Final = "The folder has no harness yet: nothing to compare."
BLK_CHECK_NOT_VERIFIED: Final = "The harnesses are not compared until the errors are fixed."
BLK_CHECK_UNREADABLE: Final = "The harnesses are not compared: {error}"
BLK_TIE: Final = "Tie by id…"
BLK_TIE_TIP: Final = (
    "Write harness.implements into the sidecars of the harnesses that are tied to their links by "
    "interface name only, so that a renamed link or a typo no longer unties them (the list "
    "comes first)"
)
BLK_TIE_OFFER: Final = (
    "Tied by interface name only ({n}): {harnesses}. A renamed link or a typo unties them "
    "without a word. Tie by id… writes the link ids into their sidecars (harness.implements)."
)
BLK_TIE_LEFT_HEAD: Final = "Tied by name, not offered for Tie by id:"
BLK_TIE_TITLE: Final = "Tie the harnesses by id?"
BLK_TIE_TEXT: Final = (
    "These sidecars get the ids of the links they build:\n{lines}\n\nEach keeps a .bak copy, "
    "and Undo takes the step back."
)
BLK_TIE_GO: Final = "Tie by id"
BLK_TIE_NOTHING: Final = "No harness is tied by interface name only: nothing to tie."
BLK_TIE_KEPT: Final = "Nothing was tied: the harnesses stay tied by name."
BLK_TIE_DONE: Final = "Tied {n} harness sidecars by id: {files} (each has a .bak copy)."
BLK_TIE_UNDONE: Final = "Undo: {files} tied by name again."
BLK_TIE_FILES_LEFT: Final = (
    "{files} changed since the Tie by id and were left as they are. Check their harness.implements."
)
BLK_UNDO_TIE: Final = "Tie by id"
BLK_SHOW: Final = "Show"
BLK_SHOW_TIP: Final = (
    "What the lines show: the plan, or for each interface the harness that implements it (all "
    "models, or one model): solid with the harness name and the box connectors at its ends, grey "
    "and dashed when it is not built yet, magenta for a problem"
)
BLK_SHOW_PLAN: Final = "Plan"
BLK_SHOW_ALL: Final = "All models"
# Highlight on the System tab (roadmap R57): a view, never saved; Export picture… can draw it (R140)
BLK_HL: Final = "Highlight"
BLK_HL_TIP: Final = (
    "Highlight interface types, links not built yet, the links of a harness kind, items with a "
    "field left empty or a requirement ID; the rest is drawn faint (a view only: not saved; "
    "with a highlight on, Export picture… can draw it)"
)
BLK_HL_ON_TIP: Final = (
    "Highlight is on ({what}): the faint items are still there. Choose Nothing, or press Esc "
    "on the canvas, to draw every item as it is"
)
BLK_HL_TYPES: Final = "Interface types"
BLK_HL_NOT_BUILT_SHORT: Final = "not built yet for {model}"  # HF9-10: the model shown
BLK_HL_EMPTY_FIELD_SHORT: Final = "field left empty"
BLK_HL_REDUNDANT_SHORT: Final = "redundant pairs"
BLK_HL_STATE_LINKS: Final = "Highlight: {what}, {n} of {total} links"
BLK_HL_STATE_ITEMS: Final = (
    "Highlight: {what}, {blocks} of {all_blocks} blocks, {links} of {all_links} links"
)
BLK_HL_STATE_UNKNOWN: Final = (
    "Highlight: {what}, not known while the diagram has errors or the harnesses cannot be read"
)
BLK_HL_ENDED: Final = "Highlight off: every item is drawn as it is"
BLK_HL_REQ_TITLE: Final = "Highlight a requirement ID"
BLK_HL_REQ_LABEL: Final = "Light up the blocks and links that name this requirement ID:"
BLK_HL_NO_TYPES: Final = "No interface types in the project"
# Highlight > Harness kind (roadmap R156): the links that the harnesses of one kind build
BLK_HL_KINDS: Final = "Harness kind"
BLK_HL_KIND_ITEM: Final = "{kind} ({name})"
BLK_HL_KIND_TIP: Final = (
    "Keep the links that the harnesses of kind {kind} build (tied by id or by name, as Check "
    "ties them) and their blocks; the rest is drawn faint"
)
BLK_HL_NO_KINDS: Final = "No harness kinds in the project"
# Highlight > Across the boundary of… (roadmap R170): the links that cross a subsystem's edge
BLK_HL_BOUNDARY_TITLE: Final = "Highlight across the boundary of a subsystem"
BLK_HL_BOUNDARY_LABEL: Final = (
    "Light up the links with one block inside this subsystem and one outside it:"
)
BLK_HL_NO_SUBSYSTEM: Final = (
    "The diagram has no subsystem: add one with Add > Subsystem, then highlight its boundary."
)
# Highlight > Changed since… and Export picture with changes marked… (roadmap R73)
BLK_HL_CHANGED_SHORT: Final = "changed since {rev}"
BLK_HL_STATE_CHANGED: Final = "Highlight: {what}, {blocks} block{bs} and {links} link{ls} outlined"
BLK_HL_STATE_UNCHANGED: Final = "Highlight: {what}: nothing was added, changed or removed"
BLK_HL_REMOVED: Final = ", removed: {names}"
BLK_HL_REMOVED_MORE: Final = " and {n} more"
BLK_HL_CHANGED_TITLE: Final = "Highlight the changes since a revision"
BLK_HL_CHANGED_LABEL: Final = (
    "Git revision (the latest tag first; a branch, a commit or HEAD~1 can be typed):"
)
BLK_HL_CHANGED_LABEL_NO_TAGS: Final = (
    "Git revision (this repository has no tags; type a branch, a commit or HEAD~1):"
)
BLK_HL_CHANGED_NO_FILE: Final = (
    "{rev} has no system.blocks.yaml in this folder: every item counts as added."
)
BLK_NO_GIT: Final = (
    "Changed since… needs Git: Git is not installed (or not on the PATH), so a revision cannot "
    "be read. If you installed Git just now, close the Workbench and start it again: a running "
    "program keeps the PATH that it started with."
)
BLK_CHANGES_FAILED: Final = "Cannot compare with {rev}: {error}"
BLK_EXPORT_CHANGES_REV_TITLE: Final = "Mark the changes since a revision"
BLK_EXPORT_CHANGES_TITLE: Final = "Export the picture with the changes since {rev} marked"
BLK_STATUS: Final = "Status"
# the lines of the interface type against the harnesses that build the link (R71)
BLK_CARRIES: Final = "Lines"
BLK_CARRIES_TIP: Final = (
    "The lines that a link of this type must carry (Diagram > Types of the project…), and which "
    "of them the harness that builds it has a wire for. A signal name counts when it is the line "
    "or starts or ends with it (TC_TX+ for TX+). A wire counts for one line only: +28V_RTN is the "
    "return line, not also +28V."
)
# the shield that the type of a link asks for (R145), in the side panel of the link
BLK_SHIELD: Final = "Shield"
BLK_SHIELD_TIP: Final = (
    "The shield that a link of this type must have (Diagram > Types of the project…). The Check "
    "of each harness that builds the link warns (interface-shield-missing) when a cable of its "
    "wires has none."
)
BLK_SHIELD_TEXT: Final = {
    "overall": "Overall shield on the cables of its wires (checked in each harness)",
    "pairs": "Each twisted pair in a shielded cable (checked in each harness)",
}
BLK_CARRIES_WAITING: Final = "{lines} (checked when a harness builds the link)"
BLK_CARRIES_ALL: Final = "{harness}: all {n} found ({lines})"
BLK_CARRIES_SOME: Final = "{harness}: {found} found; missing {missing}"
BLK_CARRIES_NONE: Final = "{harness}: missing {missing}"
BLK_CARRIES_SHARED: Final = "  {line} counted for {signal}, a name that holds another line too"
BLK_STATUS_LINE: Final = "{model}: {what}"
BLK_STATUS_ENDS: Final = "{what} ({ends})"  # the harnesses, then the box connectors (R30)
BLK_STATUS_OPEN: Final = "not built yet"
BLK_STATUS_STARTED: Final = "{names} (no wire yet)"
BLK_STATUS_LINES_MISSING: Final = "{names} (lines missing: {lines})"  # HF6-06
BLK_STATUS_PROBLEM: Final = "problem"
BLK_STATUS_ANY: Final = "any kind"
BLK_STATUS_NOT_NEEDED: Final = "not needed for this model"
BLK_STATUS_OFF: Final = "Choose All models or a model under Show to see the harnesses."
BLK_STATUS_ERRORS: Final = "The status is shown when the diagram has no error (Check)."
BLK_STATUS_NONE: Final = "The folder has no harness yet."
BLK_STATUS_UNREADABLE: Final = "The harnesses of the folder cannot be read: {error}"
# the harnesses of a big project are read beside the window when it opens (R225): the status
# of the lines follows
BLK_STATUS_READING: Final = "Status: reading the harnesses"
# a big diagram is drawn in a worker: the lines and colours on the canvas are of before (CHKI-06)
BLK_DRAWING_FOLLOWS: Final = "Drawing: the lines and colours follow"
#: said once when the status of the links of a big project comes in after its opening (LAG3-08)
SYS_STATUS_IN: Final = "Status of the links: {status}."
#: the end of the description of the System tab drawing while its drawing follows (LAG3-08)
SYS_CANVAS_DRAWING_FOLLOWS: Final = "Drawing: the lines and colours follow."
BLK_STATUS_COUNTS: Final = "{done} done, {open} open, {problems} with a problem"
# harnesses that name a link but have no wire between its blocks yet are not done (HF5-02)
BLK_STATUS_COUNTS_STARTED: Final = (
    "{done} done, {started} started (no wire yet), {open} open, {problems} with a problem"
)
BLK_LINK_STATE: Final = "{id} {other}: {name} ({type}) · {state}"
BLK_OPEN_HARNESS: Final = "Open harness: {name}"
# the status of the links in the head of the System tab: short pairs with the number last
# (VIS10-19); the whole sentence (BLK_STATUS_COUNTS) is in the tooltip (SYS_STATUS_TIP)
BLK_HEAD_BUILT: Final = "links built {done} of {total}"
BLK_HEAD_STARTED: Final = "{n} started (no wire yet)"
BLK_HEAD_PROBLEMS: Final = "{n} with a problem"
SYS_STATUS_TIP: Final = "Links: {status}"
BLK_SELECT_LINKS: Final = "Select one or more interfaces first."
BLK_NEW_TITLE: Final = "New harness from the block diagram"
# the header line (VIS10-04); the rest is on How this works (F1)
BLK_NEW_INTRO: Final = "A new harness for {ids}: only its end connectors."
BLK_NEW_MORE: Final = "Wires, cable and pins stay for you to build, as for any harness."
BLK_NEW_KIND: Final = "Harness kind (model)"
BLK_NEW_END: Final = "End at {block}"
BLK_NEW_DEVICE: Final = "Connectors of the library device {device}:"
BLK_NEW_NO_DEVICE: Final = (
    "{block} has no library device: the harness gets one connector {block} to fill in, with "
    "the pins below (one for each line of the link type, with the name of the line as its "
    "signal). Type other pins if you need them."
)
#: the pins of a connector to fill in of New harness… (V645-B-01)
BLK_NEW_PINS: Final = "Pins of {block}"
BLK_NEW_CHOOSE_ONE: Final = (
    "{n} connectors of {device} have this interface, so none is ticked: tick the one this "
    "harness plugs into."
)
BLK_NEW_NONE_CHOSEN: Final = (
    "If no connector is ticked: one connector {block} to fill in (one pin)."
)
BLK_NEW_CONNECTOR: Final = "{connector} ({interface})"
BLK_NEW_NO_INTERFACE: Final = "no interface"
BLK_NEW_CREATE: Final = "Create"
BLK_NEW_FAILED: Final = "No new harness: {error}"
# New harnesses… for several links at once (R70)
BLK_MANY_TITLE: Final = "New harnesses from the block diagram"
# the header line (VIS10-04); the rest is on How this works (F1)
BLK_MANY_INTRO: Final = "Each ticked link gets its own new harness file in {folder}."
BLK_MANY_MORE: Final = (
    "It has its end connectors from the library devices and no wires, as New harness… makes "
    "one. A link that a harness of the "
    "kind builds already starts unticked. No file is overwritten."
)
BLK_MANY_MODEL: Final = "For model"
BLK_MANY_FIRST: Final = "First name"
BLK_MANY_FIRST_HINT: Final = "such as W101: the others follow it"
BLK_MANY_FIRST_TIP: Final = (
    "The folder has no numbered harness yet: the first new harness gets this name and the others"
    " the next numbers (W101, W102 …). Each name stays editable in its row."
)
BLK_MANY_FIRST_NO_NUMBER: Final = (
    "{name} has no number at its end: give the first name with one, such as W101."
)
BLK_MANY_EACH: Final = "Each link: a model not built yet"
BLK_MANY_COLUMNS: Final = ("Link", "Harness name", "Kind", "Built already")
BLK_MANY_CREATE: Final = "Create {n}"
BLK_MANY_NONE: Final = "No link to show: the diagram has no interface for this model."
BLK_MANY_DONE: Final = (
    "Wrote {n} new harnesses in {folder}: {names}. Double-click a link to open its harness."
)
BLK_MANY_DONE_ONE: Final = (
    "Wrote the new harness {names} in {folder}. Double-click the link to open it."
)
BLK_MANY_NOTHING: Final = "No harness made: no link was ticked."
BLK_MANY_ERRORS: Final = "No new harnesses: the diagram has errors. Fix them first (Check)."
# E2E-S-08: a harness of the folder cannot be read (the diagram itself has no error)
BLK_MANY_UNREADABLE: Final = (
    "No new harnesses: a harness of the folder cannot be read ({error}). Fix or move that file "
    "first."
)
# Propose harnesses… (R222): which links go together into one harness, for ranked goals
PROP_TITLE: Final = "Propose harnesses"
PROP_HEADING: Final = "Propose harnesses for {folder}"  # the head of the panel (HF10-13)
# one sentence below 25 words: a screen reader reads the static text of a dialog again on
# some moves inside it, and the window must leave a laptop screen room for its rows (A11Y4-01,
# VIS9-01); the rest is the help of the table (PROP_TABLE_HELP) and of Create (PROP_CREATE_TIP)
PROP_INTRO: Final = (
    "HDS proposes which links not built yet share a harness, for the goals you tick; Create "
    "writes the ticked harnesses in {folder}."
)
PROP_MODEL: Final = "For model"
PROP_EACH: Final = "Every model not built yet"
PROP_GOALS: Final = "Goals, the first counts most"
PROP_GOALS_TIP: Final = (
    "Tick the goals that matter, in the order they matter: a goal you tick goes below the "
    "goals ticked before it. Up and Down (or Ctrl+Up and Ctrl+Down) change the order. An "
    "earlier goal wins over all later ones; the score below says what a later goal lost."
)
PROP_GOAL_NOT_CHECKED: Final = "{goal} (not checked)"
PROP_UP: Final = "Up"
PROP_DOWN: Final = "Down"
PROP_UP_NAME: Final = "Move the goal up"
PROP_DOWN_NAME: Final = "Move the goal down"
PROP_MAX_PLUGS: Final = "Most plugs per harness"
PROP_MAX_PLUGS_NONE: Final = "not set"
PROP_MAX_PLUGS_TIP: Final = (
    "For the goal At most N plugs per harness: the most box connectors one harness may plug "
    "into. There is no default: while it is not set, that goal is not used."
)
PROP_SAME: Final = "Same harnesses for every model"
PROP_SAME_TIP: Final = (
    "Group the links of every model of the project the same way, so that the harnesses of "
    "the models match"
)
PROP_ASKS: Final = "Box connectors to choose"
# one line on the window; the rest is the help of the table (PROP_ASKS_HELP, VIS9-01)
PROP_ASKS_NOTE: Final = (
    "No connector of the library device has the name of the link, or several have it."
)
PROP_ASKS_HELP: Final = (
    "HDS cannot tell these box connectors. Each choice shows what the library says the "
    "connector is for. Until you choose, the end is a connector to fill in and counts as one "
    "more plug."
)
PROP_ASK_COLUMNS: Final = ("Link", "Block", "Box connector")
PROP_ASK_CHOOSE: Final = "(choose)"
PROP_ASK_FILL_IN: Final = "a connector to fill in"
PROP_COLUMNS: Final = ("Harness", "Kind", "Links", "Plugs", "Why and notes")
PROP_KIND_CHOOSE: Final = "(choose)"
PROP_KIND_NAME: Final = "Kind of {name}"
PROP_TABLE: Final = "Proposed harnesses"
PROP_TABLE_HELP: Final = (
    "Tick the harnesses to create and type their names. Change… (or the menu of a row) moves a "
    "link to another harness, keeps it alone or merges two harnesses."
)
#: said when a row of the proposal is ticked or left out (A11Y4-03)
PROP_ROW_TICKED: Final = "{name} ticked, Create {n}"
PROP_ROW_LEFT_OUT: Final = "{name} left out, Create {n}"
PROP_CHANGE: Final = "Change…"
PROP_CHANGE_TIP: Final = (
    "Move a link of the current harness to another one, keep it alone, or merge two harnesses "
    "(also the menu of a row)"
)
#: the name of the Change… menu of a row: without one NVDA read "Harness Design Studio, window"
#: (WIN42-07)
PROP_CHANGE_MENU: Final = "Change {name}"
PROP_MOVE: Final = "Move {link} to"
PROP_MOVE_NEW: Final = "a harness of its own"
PROP_ALONE: Final = "Keep {link} alone"
PROP_MERGE: Final = "Merge with"
PROP_FORGET: Final = "Forget my changes"
PROP_NO_ROW: Final = "Choose a harness in the table first."
PROP_COMPARE: Final = "Compare…"
# the goals of the team (decision D7): config/proposal.json
PROP_SAVE_TEAM: Final = "Save for &team"
PROP_SAVE_TEAM_NAME: Final = "Save the goals for the team"
PROP_SAVE_TEAM_TIP: Final = (
    "Save the ticked goals in their order and the most plugs in config/proposal.json: this "
    "window and blocks propose start from them, for everyone who uses this config folder or a "
    "team standard made from it"
)
#: where the goals of the team come from, written with Save for team (REC-22)
PROP_TEAM_SOURCE: Final = "Source of the team goals"
PROP_TEAM_SOURCE_HOLDER: Final = "optional, such as team meeting 2026-11"
PROP_TEAM_SOURCE_TIP: Final = (
    "Where the goals of the team come from (a team meeting, a requirement). Save for team "
    "writes it in config/proposal.json as the source of the goals and the most plugs; empty, "
    "the sources in the file stay as they are"
)
PROP_TEAM_FROM: Final = "These are the goals of the team (config/proposal.json)."
PROP_TEAM_DIFFERS: Final = (
    "Not the goals of the team (config/proposal.json: {goals}); Save for team replaces them."
)
PROP_TEAM_REPLACE: Final = (
    "Replace the goals of the team in config/proposal.json ({old}) with these: {new}?\n\n"
    "Everyone who uses this config folder, or a team standard made from it, starts from them. "
    "The old file stays as proposal.json.bak."
)
PROP_SAVE_TEAM_OFF: Final = (
    "config/proposal.json cannot be read (see the line under the goals): correct or delete the "
    "file first, so that Save for team does not write over the goals of the team"
)
#: after the first Save for team of a project (UPG-11)
PROP_TEAM_OLDER: Final = "HDS 6.40 and older do not read the team goals."
PROP_TEAM_SAVED: Final = "Saved for the team in {path}: {goals}."
PROP_TEAM_NONE: Final = "no goal"
PROP_TEAM_PROBLEM: Final = "The goals of the team are not used: {problem}"
PROP_TEAM_FAILED: Final = "The goals were not saved: {problem}"
PROP_COMPARE_TIP: Final = (
    "The proposal with the first goals swapped, beside this one, to choose an order"
)
PROP_COMPARE_TITLE: Final = "Compare goal orders"
PROP_COMPARE_USE: Final = "Use order {n}"
PROP_COMPARE_YOURS: Final = "Your order"
PROP_COMPARE_ROWS: Final = ("Goals", "Harnesses")
#: a cell of the row Harnesses: the number with its word, as Orca reads a row without its row
#: header (A11Y4-05)
PROP_COMPARE_COUNT: Final = "{n} harnesses"
PROP_COMPARE_COUNT_ONE: Final = "1 harness"
PROP_COMPARE_ONE: Final = "Tick two goals or more to compare their orders."
PROP_CONFIRM_TITLE: Final = "Create harnesses"
PROP_CONFIRM_OPEN: Final = (
    "{n} box connectors are still to choose: those ends are written as connectors to fill in, "
    "one per link. Create {count} harness files in {folder} anyway?"
)
PROP_CONFIRM_OPEN_ONE: Final = (
    "1 box connector is still to choose: that end is written as a connector to fill in. "
    "Create {count} harness files in {folder} anyway?"
)
# Alt+C: the panel is part of the main window, whose menus take F, E, I, V, D, G and H (HF10-14)
PROP_CREATE: Final = "&Create {n}"
PROP_CREATE_WAIT: Final = "&Create"  # until the first proposal has come, and after Create
PROP_CREATE_TIP: Final = (
    "Write the ticked harnesses: end connectors from the library devices and no wires, as New "
    "harnesses… makes them. No file is overwritten, and no built harness is changed."
)
# Alt+O: Tab after Export… took 23 steps to Close (PROP6-08)
PROP_CLOSE: Final = "Cl&ose"
PROP_CLOSE_TIP: Final = (
    "Take the proposal away and show the Properties again; nothing is written, and the goals "
    "stay for the next time. Esc goes back to the diagram and keeps the proposal."
)
#: Enter on the canvas or a double-click on a block while the panel shows (PROP6-03)
PROP_BEHIND: Final = (
    "Propose harnesses stays open behind the Properties, with its goals: Diagram > Propose "
    "harnesses… brings it back."
)
#: after Create: the proposal stays shown (HF10-20)
PROP_KEPT: Final = (
    "Created {names} from this proposal. It stays here until you change it; Export… keeps it "
    "for the review."
)
#: after Create, once the diagram changed (PROP6-05)
PROP_KEPT_OUTDATED: Final = (
    "Created {names} from this proposal. The diagram changed since: Export… keeps this "
    "proposal for the review, Diagram > Propose harnesses… proposes again."
)
# Export… of the proposal: a record for the review (HF10-20, decision D4)
PROP_EXPORT: Final = "E&xport…"
PROP_EXPORT_TIP: Final = (
    "Write this proposal to a text file (or JSON) for the review: the goals in order, each "
    "harness with why its links are together, the score and the harnesses created from it"
)
PROP_EXPORT_TITLE: Final = "Export the proposal"
PROP_EXPORT_FILTER: Final = "Text (*.txt);;JSON (*.json)"
PROP_EXPORT_FILE: Final = "harness-proposal.txt"
PROP_EXPORTED: Final = "Wrote the proposal to {path}."
PROP_EXPORT_FAILED: Final = "The proposal was not written to {path}: {error}"
PROP_WORKING: Final = "Working out the proposal…"
PROP_NONE: Final = "No link to propose: every link is built for this model, or none needs it."
PROP_BUILT: Final = "Built already, left as it is: {links}"
PROP_SKIPPED: Final = "Left out: {links}"
PROP_FAILED: Final = "No proposal: {error}"
PROP_DONE: Final = (
    "Wrote {n} new harnesses in {folder}: {names}. Double-click a link to open its harness."
)
PROP_DONE_ONE: Final = "Wrote the new harness {names} in {folder}. Double-click a link to open it."
PROP_NOTHING: Final = "No harness made: no harness was ticked."
PROP_ERRORS: Final = "No proposal: the diagram has errors. Fix them first (Check)."
PROP_UNREADABLE: Final = (
    "No proposal: a harness of the folder cannot be read ({error}). Fix or move that file first."
)
PROP_CHANGED: Final = (
    "The diagram or the library changed since the proposal: it is worked out again. Check it, "
    "then Create."
)
PROP_CLOSED: Final = (
    "Propose harnesses closed. Diagram > Propose harnesses… opens it again, with the same goals."
)
# Add copies… of a block (R38, 5.3 REQ-EDIT-03)
BLK_COPIES_TITLE: Final = "Add copies of {block}"
BLK_COPIES_INTRO: Final = (
    "Redundant units of {block}: each copy is a block of the same type, models, subsystem and "
    "library device, next to {block}. Rename or change a copy later as any block."
)
BLK_COPIES_COUNT: Final = "Number of copies"
BLK_COPIES_FIRST: Final = "Name of the first copy"
BLK_COPIES_NEXT: Final = "Names of the next copies"
BLK_COPIES_PATTERN_TIP: Final = (
    "{name} is the name of the block, {n} the number of the unit (the block is 1, its first "
    "copy 2). Write any name pattern, such as {name}-R, {name} B or {name}-{n}."
)
BLK_COPIES_NAMES: Final = "Adds: {names}"
BLK_COPIES_LINKS: Final = "Links to give each copy"
BLK_COPIES_LINK_TO: Final = "{id} {name}({type}) to {other}"
BLK_COPIES_LINK_FROM: Final = "{id} {name}({type}) from {other}"
BLK_COPIES_NO_LINKS: Final = "{block} has no links yet."
BLK_COPIES_NOT_COPIED: Final = (
    "Untick a link that the copies do not share (a cross-strapped link). The notes, the "
    "requirement IDs and the bend points of the lines stay with the block."
)
BLK_COPIES_ADD: Final = "Add"
BLK_COPIES_REDUNDANT: Final = "Mark the copied links as redundant with the original"
BLK_COPIES_REDUNDANT_TIP: Final = (
    "Each new link names the link of the block it copies as its redundant partner: Check then "
    "warns when both are built in one harness or pass one connector."
)
# Redundant pairs of links (R72)
BLK_REDUNDANT: Final = "Redundant with"
BLK_REDUNDANT_TIP: Final = (
    "The other link of a redundant pair (the nominal and the redundant side of one function). "
    "Check warns when both are built in one harness or pass one connector."
)
BLK_REDUNDANT_NONE: Final = "none"
BLK_REDUNDANT_ALSO: Final = "Also redundant with: {ids}"
BLK_REDUNDANT_SELECT: Final = (
    "Select two links to mark them as a redundant pair (Ctrl+click adds the second; by keyboard:"
    " Tab to the first link, Ctrl+Space, Tab to the second)."
)
BLK_UNPAIR_SELECT: Final = "Select links of a redundant pair to take it apart."
BLK_UNDO_REDUNDANT: Final = "Mark {a} and {b} as a redundant pair"
BLK_UNDO_UNPAIR: Final = "Take the redundant pairs of {ids} apart"
BLK_REDUNDANT_DONE: Final = (
    "{a} and {b} are a redundant pair: Check warns when both are built in one harness or pass "
    "one connector (Ctrl+Z to undo)."
)
BLK_REDUNDANT_ALREADY: Final = "{a} and {b} are already a redundant pair."
BLK_UNPAIR_DONE: Final = "{ids}: no longer a redundant pair (Ctrl+Z to undo)."
BLK_COPIES_SELECT: Final = "Select one block to add copies of it."
BLK_UNDO_COPIES: Final = "Add copies of {block}: {names}"
BLK_COPIES_ADDED: Final = "Added {names} as copies of {block}; links added: {n} (Ctrl+Z to undo)."
# Insert subsystem… (R39, 5.3 REQ-LIB-05)
BLK_INSERT_FILE_TITLE: Final = "Insert a subsystem of a block diagram"
BLK_INSERT_FILTER: Final = "Block diagram (*.blocks.yaml);;All files (*)"
BLK_INSERT_UNREADABLE: Final = "Nothing inserted: {error}"
BLK_INSERT_NO_SUBSYSTEM: Final = (
    "Nothing inserted: {path} has no subsystem. Draw a frame round its blocks there first."
)
BLK_INSERT_TITLE: Final = "Insert subsystem"
BLK_INSERT_FROM: Final = (
    "From {path} (only read). The subsystem comes with its frames, its blocks and the links "
    "between them; names that this diagram has already are renamed, never merged."
)
BLK_INSERT_SUBSYSTEM: Final = "Subsystem"
BLK_INSERT_TABLE: Final = "What is inserted, with the name here"
BLK_INSERT_COLUMNS: Final = ("In the file", "Kind", "Name here", "Note")
BLK_INSERT_KIND_SUBSYSTEM: Final = "subsystem"
BLK_INSERT_KIND_BLOCK: Final = "block"
BLK_INSERT_RENAMED: Final = "renamed: the name is taken here"
BLK_INSERT_LINK: Final = "{id} {name}({a} – {b})"
BLK_INSERT_NONE: Final = "none"
BLK_INSERT_LINKS: Final = "Links added, with new ids: {links}"
BLK_INSERT_LEFT_OUT: Final = "Left out, to blocks outside {subsystem}: {links}"
BLK_INSERT_REQS: Final = (
    "Requirement IDs are not copied (items of the file with some: {n}): they belong to the "
    "project of the file. Allocate the requirements of this project in Requirements."
)
BLK_INSERT_AFTER: Final = "After the insert, the check says:\n{lines}"
BLK_INSERT_GO: Final = "Insert"
BLK_UNDO_INSERT: Final = "Insert subsystem {subsystem}"
# ---- fold a subsystem (R59)
BLK_UNDO_FOLD: Final = "Fold {names}"
BLK_UNDO_UNFOLD: Final = "Unfold {names}"
BLK_SELECT_FRAMES: Final = "Select one or more subsystem frames first."
BLK_NOTHING_FOLDED: Final = "No subsystem is folded."
BLK_UNFOLDED_TO_SHOW: Final = "Unfolded {names} to show the item."
BLK_CHECK_FOLDED: Final = (
    "Folded (their blocks and inner links are not drawn; Diagram > Unfold all): {names}"
)
BLK_FOLDED_PROPERTY: Final = "Folded"
BLK_FOLDED_PROPERTY_TIP: Final = (
    "Drawn as one box with its links to the outside; double-click the box to unfold it"
)
BLK_INSERTED: Final = (
    "Inserted {subsystem} from {path}; blocks: {blocks}, links: {links} (Ctrl+Z to undo)."
)


# ---- Types of the project (hds.gui.types_dialog) ---------------------------------------------
TYPES_TITLE: Final = "Types of the project"
# the header line (VIS10-04); the rest is on How this works (F1)
TYPES_NOTE: Final = (
    "The shipped names are defaults: add your own, change their text and colour, hide the ones "
    "you do not use."
)
TYPES_MORE: Final = (
    "Rename and Remove change every file of the project that uses the name (the "
    "block diagram, the harness sidecars with their kinds, pin terminations and pigtail codes, "
    "the kind folders). The names are kept in "
    "{config}/types.json."
)
TYPES_SECTION: Final = "Section"
TYPES_SECTIONS: Final[dict[str, str]] = {
    "block_types": "Block types",
    "models": "Models",
    "interface_types": "Interface types",
    "harness_kinds": "Harness kinds",
    "terminations": "Pin terminations",
    "colour_codes": "Pigtail colour codes",
}
TYPES_TABLE: Final = "Types"
TYPES_ADD: Final = "Add…"
TYPES_EDIT: Final = "Edit…"
TYPES_RENAME: Final = "Rename…"
TYPES_REMOVE: Final = "Remove…"
TYPES_ADD_TITLE: Final = "New type"
#: the title with the name in the files (A11Y3-11: the window did not say which entry it edits)
TYPES_EDIT_TITLE: Final = "Edit type {key}"
TYPES_KEY: Final = "Name in the files"
TYPES_TEXT: Final = "Text"
TYPES_TEXT_PLACEHOLDER: Final = "what a person reads (default: the name)"
TYPES_HAS_MODELS: Final = "Its blocks have models (one harness per common model)"
TYPES_CRIMPED: Final = "Crimped (the harness plan shows the crimp tool of the contact)"
TYPES_CRIMPED_COLUMN: Final = "Crimped"
# whether the harnesses of a kind take a box connector alone (roadmap R141, HF5-28)
TYPES_ALONE: Final = "Takes a box connector alone"
TYPES_ALONE_TIP: Final = (
    "Ticked: two harnesses of this kind planned onto one box connector give the warning "
    "box-connector-shared, as for flight model harnesses. Tick it for a bench set-up whose "
    "cables are all mated at once; untick it for a kind whose harnesses are mated one at a "
    "time. Default: ticked for a model, not for another kind."
)
# the column head says what the tick of the entry says (VIS7-09: "Alone on box" and "Takes a
# box connector alone" for one setting)
TYPES_ALONE_COLUMN: Final = "Box connector alone"
TYPES_COLOUR: Final = "Colour"
TYPES_COLOUR_PLACEHOLDER: Final = "#rrggbb (empty: a colour of its own)"
TYPES_BORDER: Final = "Border colour"
TYPES_BORDER_PLACEHOLDER: Final = "#rrggbb (empty: the border it has)"
TYPES_WIDTH: Final = "Line width"
TYPES_WIDTH_PLACEHOLDER: Final = "a number above 0, at most 12 (empty: the width it has)"
TYPES_DASHES: Final = "Dashes"
TYPES_DASHES_PLACEHOLDER: Final = "such as 6 3, or solid; empty: automatic"
TYPES_DASHES_SOLID: Final = "solid"  # the word of the Dashes field for a solid line (REC-18)
TYPES_PREVIEW: Final = "Line"  # the line of an interface type as the diagram draws it (A11Y-18)
TYPES_LOOK_ALIKE: Final = (
    "For a red-green colour blind reader this line looks like {types}: same dashes and nearly "
    "the same colour. Give it other dashes or a colour further apart."
)
TYPES_BAD_WIDTH: Final = "Line width: give a number above 0 and at most 12."
# the lines that a link of an interface type must carry (R71)
TYPES_LINES: Final = "Lines it must carry"
# short enough for the field to show it whole (VIS2-17); the tip says more
TYPES_LINES_PLACEHOLDER: Final = "such as TX+, TX-, RX+, RX-, GND (empty: not checked)"
TYPES_LINES_TIP: Final = (
    "The lines that every link of this type must carry, named as your team names them. The "
    "Check warns when the harness that builds a link has no wire with such a signal name "
    "between the two blocks (TC_TX+ and TX_P count for TX+). Nothing is drawn into a harness."
)
# the column of an interface type shows its lines, the shield it must have (R145) and the
# category of its links (D5)
TYPES_LINES_COLUMN: Final = "Category, lines, shield"
# the category of the links of an interface type (decision D5 of the harness proposer)
TYPES_CATEGORY: Final = "Category"
TYPES_CATEGORY_PLACEHOLDER: Final = "such as power or signal; empty: not said"
TYPES_CATEGORY_CELL: Final = "category {name}"
TYPES_CATEGORY_LIST: Final = "Categories"  # the list offered while a Category is typed
# the placeholder of the Category field when config/segregation.json keeps categories apart
TYPES_CATEGORY_KEPT: Final = "{names}; empty: not said"
TYPES_CATEGORY_TIP: Final = (
    "The category of the links of this type, as config/segregation.json names it (power, "
    "signal). Propose harnesses keeps the categories that the file keeps apart in separate "
    "harnesses, already before any library device exists. Empty: the pin roles of the box "
    "connectors decide."
)
# the shield that every link of an interface type must have (roadmap R145)
TYPES_SHIELD: Final = "Shield it must have"
TYPES_SHIELD_NONE: Final = "Not checked"
# the words of each `shield` value, in the form and in the Lines and shield column
TYPES_SHIELD_WORDS: Final = {
    "overall": "Overall shield on its cables",
    "pairs": "Each twisted pair in a shielded cable",
}
TYPES_SHIELD_CELL: Final = {"overall": "overall shield", "pairs": "shielded pairs"}
TYPES_SHIELD_TIP: Final = (
    "The shield that every link of this type must have, as your team decides. The Check of a "
    "harness that builds such a link warns (interface-shield-missing) when a cable of its wires "
    "has no shield (overall), or when its twisted pairs do not run in a shielded cable (pairs). "
    "Not checked: no warning. Nothing is drawn into a harness."
)
TYPES_BAD_DASHES: Final = (
    "Dashes: give lengths above 0 and at most 50 with spaces between them, such as 6 3."
)
TYPES_HIDDEN: Final = "Hidden (not offered; files that use it still work)"
# a pigtail colour code (R94)
TYPES_CODE_COLOURS: Final = "Colours by pin"
TYPES_CODE_COLOURS_PLACEHOLDER: Final = "pin 1 first, such as BK BN RD OG WHBK"
TYPES_CODE_COLOURS_TIP: Final = (
    "The WireViz colour code of the lead of each pin, pin 1 first, with spaces or commas between "
    "them: BK black, BN brown, RD red, OG orange, YE yellow, GN green, BU blue, VT violet, GY "
    "grey, WH white; WHBKBN is white with black and brown stripes."
)
TYPES_CODE_SOURCE: Final = "Source"
TYPES_CODE_SOURCE_PLACEHOLDER: Final = "where the code comes from (a standard, a data sheet)"
TYPES_CODE_COLUMN: Final = "Pins"
TYPES_CODE_PINS: Final = "{n} pins: {first}"
TYPES_RENAME_TITLE: Final = "Rename"
TYPES_RENAME_TEXT: Final = (
    "New name for {key}. Every file of the project that uses it changes too; onto a name that "
    "is already there, the two become one."
)
TYPES_REMOVE_TITLE: Final = "Remove"
TYPES_REPLACE_WITH: Final = "{key} is still used:\n{uses}\n\nWhich name takes its place?"
TYPES_CONFIRM_TITLE: Final = "Change the project"
TYPES_CONFIRM_TEXT: Final = "These files of the project will change:"
TYPES_CONFIRM: Final = "&Change"
TYPES_DONE: Final = "Done: {lines}"
TYPES_REFUSED: Final = "Not changed: {error}"
TYPES_NOTHING: Final = "Nothing to change."
TYPES_CANCELLED: Final = "Nothing changed."
TYPES_CHOOSE: Final = "Choose a row first."
TYPES_THERE: Final = "{key} is already there; use Edit or Rename."
TYPES_UNREADABLE: Final = "config/types.json cannot be read: {error}"
#: the status line of the Harness tab while config/types.json cannot be read, and the refusal of
#: each edit that takes a name or a choice from it (UPG-09)
TYPES_UNREADABLE_EDITS: Final = (
    "config/types.json cannot be read: {error} Until it can, new splices and joints, kinds, "
    "terminations and pigtail codes wait; the other edits and Save work. {todo}"
)
TYPES_TODO_UPDATE: Final = "Try the refused action again after the update."
TYPES_TODO_FIX: Final = (
    "Fix the file (or undo its last change in Git), then try the refused action again."
)
TYPES_SAVE_FIRST: Final = (
    "The block diagram could not be saved, so its types cannot change now (a rename changes "
    "its file too)."
)
TYPES_READ_ONLY: Final = "The block diagram is open read-only here, so its types cannot change."
TYPES_SAVE_HARNESS: Final = "Save the harness first: a rename can change its sidecar too."
TYPES_COLUMNS: Final = ("Name", "Text", "Has models", "Colour", "Shipped", "Hidden", "Fields")
TYPES_FIELDS: Final = "Fields…"
TYPES_FIELDS_TIP: Final = (
    "The own fields of the blocks or links of the chosen type: part number, supplier, power, "
    "data rate, whatever your team keeps. Their values are typed in the side panel of the "
    "System tab."
)
TYPES_FIELDS_ONLY: Final = "Only block types, interface types and harness kinds have fields."
# the joint name prefix (joint_prefix of config/types.json, R104 TPL-21)
TYPES_JOINT_PREFIX: Final = "New solder joints start with"
TYPES_JOINT_PREFIX_TIP: Final = (
    "The first letters of the name of a new solder joint (Insert > Add solder joint): SJ names "
    "the next joints SJ1, SJ2, …; S is the shipped one. The joints of the harnesses keep their "
    "names. One joint is one net: two nets need two joints (SJ3 and SJ3B)."
)
TYPES_JOINT_PREFIX_SET: Final = "Set prefix"
# a prefix typed and not set yet when the window closes (HF6-17)
TYPES_TYPED_TITLE: Final = "Set the typed prefix?"
TYPES_TYPED_TEXT: Final = (
    "Typed but not set yet: {items}. Set it (the change is shown first), or discard what was typed?"
)
# the splice name prefix (splice_prefix of config/types.json, roadmap R111)
TYPES_SPLICE_PREFIX: Final = "New splices start with"
TYPES_SPLICE_PREFIX_TIP: Final = (
    "The first letters of the name of a new splice (Insert > Add splice, Split wire at a "
    "splice): SP names the next splices SP1, SP2, …; S is the shipped one. The splices of the "
    "harnesses keep their names."
)
TYPES_HARNESS_FIELDS_TIP: Final = (
    "The own fields of the harnesses: serial number, cable maker, test house, whatever your "
    "team keeps per harness, for every kind or for some kinds. Their values are typed in the "
    "side panel when nothing is selected."
)
# your own fields of the harnesses (R74, hds.gui.harness_fields)
HFIELDS_TITLE: Final = "Fields of the harnesses"
HFIELDS_NOTE: Final = (
    "The own fields of the harnesses, in the side panel when nothing is selected (sidecar "
    "harness.fields), in the status table, the project report and the cover of the plan. No "
    "field is built in and no value is checked; a field with no value reads to fill in."
)
HFIELDS_TABLE: Final = "Fields of the harnesses"
HFIELDS_COLUMNS: Final = ("Name", "Unit", "Kind", "Harness kinds")
HFIELD_ALL_KINDS: Final = "every kind"
HFIELD_KINDS: Final = "Harness kinds"
HFIELD_KINDS_TIP: Final = "Tick the kinds whose harnesses have the field; none ticked: every kind."
HFIELD_KINDS_NOTE: Final = "None ticked: every harness has the field."
HFIELD_RENAME_TEXT: Final = (
    "New name for the field {name}. The values in the sidecars of the harnesses of this "
    "folder take the new name too."
)
HFIELD_DROP_TEXT: Final = (
    "The field {name} holds values in {n} harnesses of this folder. Remove the field and these "
    "values?"
)
HFIELD_TIP: Final = (
    "Your own field of the harnesses (Design > Types of the project…, Harness kinds, "
    "Fields…). Empty: no value."
)
# the heading over the own fields of the harness in the side panel (VIS2-22)
HFIELD_HEADING: Final = "Own fields (in the .meta.yaml file)"
HFIELD_HEADING_TIP: Final = (
    "Your own fields of the harnesses, kept in the sidecar file next to the .yml file, not in "
    "the WireViz file. They show in the status table, the project report and the plan."
)
HFIELD_UNKNOWN: Final = "{name} (not a field of its kind)"
HFIELD_UNKNOWN_TIP: Final = (
    "A value of a field that the harnesses of this kind do not have. Clear it to take it out, "
    "or add the field in Design > Types of the project…, Harness kinds, Fields…."
)
# your own fields of blocks and links (R48, hds.gui.block_fields)
FIELDS_TITLE: Final = "Fields of {type}"
FIELDS_OF_BLOCKS: Final = "each block of this type"
FIELDS_OF_LINKS: Final = "each link of this type"
FIELDS_NOTE: Final = (
    "The own fields of {what}, in the side panel of the System tab and in the block list, its "
    "sheets and the project report. No field is built in and no value is checked. A number "
    "field that is added up shows its sum: per subsystem for a block type, over the links of "
    "each block for an interface type (at least …, while a value is missing)."
)
FIELDS_TABLE: Final = "Fields"
FIELDS_COLUMNS: Final = ("Name", "Unit", "Kind", "Added up")
FIELD_KIND_TEXT: Final = "text"
FIELD_KIND_NUMBER: Final = "number"
FIELD_ADD_TITLE: Final = "New field"
FIELD_EDIT_TITLE: Final = "Edit field"
FIELD_NAME: Final = "Name"
FIELD_NAME_PLACEHOLDER: Final = "such as Part number, Supplier, Power"
FIELD_UNIT: Final = "Unit"
FIELD_UNIT_PLACEHOLDER: Final = "such as W, kg, Mbit/s (empty: none)"
FIELD_IS_NUMBER: Final = "Holds a number"
FIELD_IS_SUM: Final = "Add it up per subsystem"
FIELD_SUM_TIP: Final = (
    "The block list, its sheets, the project report and the side panel of a subsystem show the "
    "sum of its blocks; while a block has no value, the sum reads at least …"
)
FIELD_IS_LINK_SUM: Final = "Add it up over the links of each block"
FIELD_LINK_SUM_TIP: Final = (
    "The side panel of a block, the block list (sheet Link sums) and the project report show the "
    "sum over all links of the block that have this field, in both directions; while a link has "
    "no value, the sum reads at least …"
)
FIELD_BAD_UNIT: Final = "Unit: give a text with no line break."
FIELD_RENAME_TITLE: Final = "Rename field"
FIELD_RENAME_TEXT: Final = (
    "New name for the field {name}. The values of the block diagram take the new name too."
)
FIELD_REMOVE_TITLE: Final = "Remove field"
FIELD_DROP_TEXT: Final = (
    "The field {name} holds values in {n} items of the block diagram. Remove the field and "
    "these values?"
)
FIELD_DROP: Final = "Remove field and values"
BLK_CHECK_SHARED: Final = (
    "{a} and {b} share a line at {at}: they read as one link. Move a block or a bend point."
)
BLK_CHECK_PORT_MISSING: Final = (
    "{harnesses} plugs into {block} {port}, a connector that the device {device} does not have "
    "(the harness check reports it as box-connector-unknown, and as library drift when the "
    "connector came from the library; blocks verify as port-not-on-device). Change the "
    "harness, or give the device that port again."
)
BLK_UNDO_CLEARED_TYPES: Final = (
    "The types changed the block diagram file, so Undo cannot take back the earlier edits any "
    "more (the file before the change is system.blocks.yaml.bak)."
)
FIELD_SCOPE_TITLE: Final = "Change field"
FIELD_SCOPE_TEXT: Final = (
    "{n} other types have a field {name} too. Change {name} of {type} only, or of every type "
    "that has it? No value is converted."
)
FIELD_SCOPE_ONE: Final = "This type only"
FIELD_SCOPE_ALL: Final = "All types with {name}"
FIELD_TIP: Final = (
    "Your own field of this type (Diagram > Types of the project…, Fields…). Empty: no value."
)
FIELD_UNKNOWN: Final = "{name} (not a field of its type)"
FIELD_UNKNOWN_TIP: Final = (
    "A value of a field that the type does not list (blocks check: unknown-field). Clear it to "
    "take it out, or add the field to the type in Diagram > Types of the project…, Fields…."
)
FIELD_NUMBER_PLACEHOLDER: Final = "a number"
FIELD_BAD_NUMBER: Final = "give a number, such as 12.5"
FIELD_BAD_NUMBER_UNIT: Final = "give a number in {unit}, such as 12.5 or 12.5 {unit}"
FIELD_BAD_TEXT: Final = "give a text with no line break"
FIELD_REFUSED: Final = "Not changed: {name}: {error}."
FIELD_REFUSED_SIGN: Final = "Not taken: the reason is in the tooltip of the field."
FIELD_AMBIGUOUS: Final = "{text}: is it {a} or {b}? Type {a} or {b}"
FIELD_AMBIGUOUS_ANY: Final = (
    "{text}: the comma may be a decimal mark or a thousands separator; type the number with a "
    "point and no grouping, such as 1200.5"
)
BLK_SUMS: Final = "Sums"
BLK_LINK_SUMS: Final = "Link sums"
BLK_BUNDLE_TIP: Final = (
    "One line for {n} links to a folded subsystem: {ids}. A click selects them all."
)
BLK_LINK_SUMS_TIP: Final = (
    "The number fields of the interface types that are added up over the links of this block "
    "that have the field: those drawn from it and those drawn to it, apart (the direction of "
    "the arrow in the diagram; no limit is checked). At least … while a link has no value."
)
# Pins of a device (R155): every pin of each connector of a block's device and where it goes
BLK_DEVICE_PINS_BUTTON: Final = "Pins of {device}…"
DEVPINS_WINDOW: Final = "Pins of {device}"
DEVPINS_FILTER: Final = "Filter the pins of {device}"
DEVPINS_PLACEHOLDER: Final = "Type a connector, pin, signal or harness, for example J4, CAN or W101"
DEVPINS_TABLE: Final = "Pins of {device}, one row per pin and harness"
DEVPINS_COLUMNS: Final = ("Connector", "Pin", "Signal", "Harness", "Wire", "Far end", "Notes")
DEVPINS_HINT: Final = (
    "Enter or a double click opens the harness of the selected pin with its wire selected. "
    "Up and Down in the filter choose another pin. The window only reads the files."
)
DEVPINS_OPEN: Final = "Open harness"
DEVPINS_NONE: Final = "No pin holds all of the words. Clear the filter to see every pin."
# R175 CHKF-14: a filter that is a connector name of the device lists that connector only
DEVPINS_SCOPED: Final = (
    "Only the pins of {connector} ({n} rows). {m} more rows name {connector} elsewhere, for "
    "example at the far end: type \u201cany {connector}\u201d to list them too."
)
DEVPINS_ANY: Final = "any"  # the first word of a filter that looks in every column
DEVPINS_NO_HARNESS: Final = (
    "{place} of {device}: no harness reaches it, so there is nothing to open."
)
DEVPINS_OPENING: Final = "Opening {harness} at {place} of {device}."
DEVPINS_UNREADABLE: Final = (
    "The pins cannot be traced: a harness of the folder cannot be read ({error}). A list "
    "without it could call a pin free that it uses."
)
DEVPINS_SELECT_BLOCK: Final = "Select one block to see the pins of its device."
# Export… of the window (R171): the rows shown, as .ods, .csv or .tsv
DEVPINS_EXPORT: Final = "Export…"
DEVPINS_EXPORT_TIP: Final = (
    "Write the rows shown to a .ods, .csv or .tsv file. With a filter only the rows shown are "
    "written, and the title line of the file says so."
)
DEVPINS_EXPORT_TITLE: Final = "Export the pins of {device}"
DEVPINS_EXPORT_FILTER: Final = "Spreadsheet (*.ods);;Comma-separated (*.csv);;Tab-separated (*.tsv)"
DEVPINS_EXPORTED: Final = "Wrote {name}: {title}."
DEVPINS_EXPORT_FAILED: Final = "{name} was not written: {error}"
DEVPINS_EXPORT_EXISTS: Final = "{name} is there already and was not replaced. Choose another name."
DEVPINS_EXPORT_CANCELLED: Final = "Nothing was exported."
# Pins of IF-5… (R202): the as-built pin table of one link, per model, with Export…
LINKPINS_BUTTON: Final = "Pins of {iid}…"
LINKPINS_WINDOW: Final = "Pins of {iid}"
LINKPINS_FILTER: Final = "Filter the pins of {iid}"
LINKPINS_PLACEHOLDER: Final = "Type a connector, pin, signal, line or harness, for example GND"
LINKPINS_TABLE: Final = "Pins of {iid}, one row per pair of pins, by model"
#: the columns of the window; {a} and {b} are the blocks at the from and to ends of the link
LINKPINS_COLUMNS: Final = (
    "{a} connector",
    "{a} pin",
    "Signal ({a} / {b})",  # the name at each end when they differ (CHKH-08)
    "Line",
    "{b} connector",
    "{b} pin",
    "Harness",
    "Wire",
    "Notes",
)
LINKPINS_HINT: Final = (
    "Enter or a double click opens the harness of the selected row with its wire selected. "
    "Up and Down in the filter choose another row. The window only reads the files."
)
LINKPINS_NONE: Final = "No row holds all of the words. Clear the filter to see every row."
LINKPINS_NO_HARNESS: Final = (
    "No harness builds {iid} for {model} yet, so there is nothing to open. New harness… on the "
    "link makes one."
)
LINKPINS_OPENING: Final = "Opening {harness} for {iid} ({model})."
# the wire to be selected is named in the line said first: "Selected W1:2." came 22 ms after
# the window's own line and NVDA dropped it (A11Y-108)
LINKPINS_OPENING_WIRE: Final = "Opening {harness} at {wires} for {iid} ({model})."
LINKPINS_NOT_CHECKED: Final = (
    "The pins of {iid} cannot be listed while the block diagram has errors: Check lists them."
)
LINKPINS_SELECT_LINK: Final = "Select one link to see its pins."
LINKPINS_READING: Final = "A harness changed: reading the pins again. The rows above may be old."
#: said when a reading that was said ends (LAG3-09)
LINKPINS_READ_DONE: Final = "The pins are read again: {rows}."
LINKPINS_EXPORT_WAIT: Final = (
    "Not exported: the pins are being read again after a change. Export once the rows are new."
)
LINKPINS_EXPORT_TITLE: Final = "Export the pins of {iid}"
# the free pins of each box connector of the block's library device (R154)
BLK_FREE_PINS: Final = "Free pins"
BLK_FREE_PINS_LINE: Final = "{connector} · {count}"
BLK_FREE_PINS_RUNS: Final = ": {runs}"
BLK_FREE_PINS_SPARE: Final = " (spare {runs})"
BLK_FREE_PINS_NONE_YET: Final = " (no harness reaches it yet)"
BLK_FREE_PINS_NOT_COUNTED: Final = " · not counted: {who} (no Mates connector)"
BLK_FREE_PINS_SPARE_WIRES: Final = " ({wires})"  # the spare wires and their far ends (CHK-03)
BLK_FREE_PINS_NEAR: Final = " · not counted: {who}"  # a name that differs only in case (CHK-04)
#: the Free pins row while a harness of the folder cannot be read (CHK-05)
BLK_FREE_PINS_UNREADABLE: Final = "not counted: {error}"
BLK_FREE_PINS_TIP: Final = (
    "The pins of each connector of the library device of this block that no wire of any harness "
    "of the folder reaches, of any kind (FM, Flatsat, Bench...). An unwired pin with the library "
    "role spare counts as free; a pin wired as a spare is not free and is named as a spare wire "
    "with its far end. Pins not known: the library does not give the pins of the connector, so "
    "nothing is counted. File > Project report… lists them on the sheet Free pins, with the "
    "harnesses on each connector."
)
BLK_SUMS_TIP: Final = (
    "The number fields that are added up, over the blocks inside (at any depth); at least … "
    "while a block has no value."
)
TYPES_BAD_COLOUR: Final = "Colour: give a colour as #rrggbb (six hex digits)."
# the picture of a block type (R36)
TYPES_PICTURE: Final = "Picture"
TYPES_PICTURE_NONE: Final = "No picture"
TYPES_PICTURE_TEAM: Final = "{name} (config/icons)"
TYPES_PICTURE_BROKEN: Final = "{name} (cannot be used)"
TYPES_PICTURE_ADD: Final = "Add an SVG file…"
TYPES_PICTURE_TIP: Final = (
    "The picture in front of the name of each block of this type, in the outline colour of the "
    "block. The name stays the main label: a block too narrow for both shows only its name. "
    "An SVG file of the team is copied into config/icons/ when the change is written, so a team "
    "standard takes it along; it is drawn as lines, and a file that refers to anything outside "
    "itself is refused."
)
TYPES_PICTURE_FILE_TITLE: Final = "Picture of the block type"
TYPES_PICTURE_FILTER: Final = "SVG pictures (*.svg)"
TYPES_PICTURE_REFUSED: Final = "{name} cannot be used: {error}."
TYPES_PICTURE_THERE: Final = (
    "config/icons/ has another picture named {name}; rename the file, or choose that picture."
)

# ---- Team standards (Design > Team standards…, hds.gui.standards_dialog) ----
STD_TITLE: Final = "Team standards"
# the header line (VIS10-04); the rest is on How this works (F1)
STD_NOTE: Final = (
    "A team standard is the config folder of a project saved under a name, so that the whole "
    "team works alike."
)
STD_MORE: Final = (
    "It holds the config files, the types of the project, the kind folders and the library "
    "settings. Start each project from it. Keep the standards folder on a shared drive or in a "
    "Git working copy of the team."
)
STD_FOLDER: Final = "Standards folder: {folder}"
STD_FOLDER_TITLE: Final = "Choose the standards folder of the team"
STD_CONFIG_TITLE: Final = "Choose the config folder of the project"
STD_COLUMNS: Final = ("Name", "Version", "Saved on", "Description")
STD_TABLE: Final = "Team standards"
STD_CHANGE_FOLDER: Final = "Change folder…"
STD_SAVE: Final = "Save this config as standard…"
STD_APPLY: Final = "Apply to this config…"
STD_SAVE_TITLE: Final = "Save as team standard"
STD_APPLY_TITLE: Final = "Apply a team standard"
STD_NAME: Final = "Name"
STD_VERSION: Final = "Version"
STD_VERSION_PLACEHOLDER: Final = "such as 2 or 2026-12 (optional)"
STD_DESCRIPTION: Final = "Description"
STD_CONFIRM_TEXT: Final = "These files will be written:"
STD_CONFIRM: Final = "&Write"
STD_REPLACE_TOO: Final = "Replace the files that differ too"
STD_REPLACE_Q: Final = "There is a standard {name} already. Replace it?"
STD_SAVED: Final = "Saved the standard {name} in {folder}: {files}."
STD_APPLIED: Final = "Applied {name}: {lines}"
STD_NOTHING: Final = "The config folder has the files of {name} already."
STD_KEPT: Final = "Nothing written: these files differ from the standard and stay: {files}."
STD_EMPTY: Final = "No team standard yet"  # inside the empty table (VIS10-07)
STD_NONE: Final = "No standard in this folder yet: save the config of a project as one."
STD_NO_CONFIG: Final = "Choose the config folder of the project first (Design > Config and parts…)."
STD_CHOOSE: Final = "Choose a standard first."
STD_CANCELLED: Final = "Nothing written."
STD_REFUSED: Final = "Not written: {error}"

# ---- the System tab of the Workbench (`hds.gui.system_tab`) -------------------------------------
SYS_TAB: Final = "System"
SYS_TAB_TIP: Final = (
    "The block diagram of the project: draw and change it here (every change is saved at "
    "once); a double-click on a link opens or starts its harness"
)
SYS_CANVAS: Final = "Block diagram of the project"
# the accessible description of the System canvas (A11Y-03, A11Y-05): what is selected, what
# the diagram holds and the keys
SYS_CANVAS_SELECTED_ONE: Final = {
    "block": "block {name}",
    "subsystem": "subsystem {name}",
    "interface": "link {name}",
}
SYS_CANVAS_LINK: Final = "{name} ({a} to {b})"
# a link with an end inside a folded subsystem: its line goes to the box of the fold (VIS6-05)
SYS_CANVAS_LINK_FOLDED: Final = "{name} ({a} to {b}; {end} is inside the folded {fold})"
SYS_CANVAS_SELECTED_MANY: Final = "{n} items selected. "
SYS_CANVAS_CONTENT: Final = "{blocks}, {subsystems} and {links}."  # counts by `plural`
SYS_CANVAS_EMPTY: Final = "The block diagram is empty."
SYS_CANVAS_KEYS: Final = (
    " Tab walks the blocks, then the links, and moves on after the last one; Ctrl+Space keeps "
    "the walked item selected for the next one; Enter edits, the arrow keys move."
)
SYS_LEFT_LAST: Final = (
    "{name} is the last block or link: Tab moved on from the canvas. Shift+Tab comes back; Esc, "
    "then Tab starts again at the first."
)
SYS_LEFT_FIRST: Final = (
    "{name} is the first block: Shift+Tab moved on from the canvas. Tab comes back; Esc, then "
    "Shift+Tab starts again at the end."
)
SYS_CHOOSE: Final = "Open project…"
SYS_CREATE: Final = "Create diagram"
SYS_CREATE_MENU_TIP: Final = (
    "Start the block diagram of the project folder (system.blocks.yaml): blocks, subsystems "
    "and their links"
)
SYS_CREATE_IN: Final = "Create diagram…"
SYS_CREATE_IN_TIP: Final = "Choose the project folder, then start its block diagram there"
SYS_READ_AGAIN: Final = "Read again"
SYS_TITLE: Final = "{title}  ({folder})"
SYS_NO_PROJECT: Final = (
    "No project is open. Open a harness of a project, open a project folder, or create the "
    "block diagram of a new project: it shows here, you draw and change it here, and a "
    "double-click on a link opens or starts its harness."
)
SYS_NO_DIAGRAM: Final = (
    "The project folder {folder} has no block diagram (system.blocks.yaml) yet. Create it: you "
    "draw its devices and links right here."
)
SYS_CREATED: Final = (
    "Created {path}. Add a block with Unit (or B, or a double-click on the canvas); every "
    "change is saved at once."
)
SYS_UNREADABLE: Final = (
    "The block diagram cannot be read: {error}\nFix the file (or undo its last change in Git), "
    "then read it again."
)
#: the same when the error says that a newer HDS may have written the file (UPG-08): the first
#: thing to do is to update, not to edit the file
SYS_UNREADABLE_NEWER: Final = (
    "The block diagram cannot be read: {error}\nRead it again after the update. If no newer HDS "
    "wrote it, fix the file (or undo its last change in Git)."
)
SYS_ERRORS: Final = (
    "The block diagram has {n} errors: the status of the links shows after they are fixed "
    "(Check lists them)."
)
SYS_NO_LINK: Final = (
    "No planned link between {a} and {b}. Drag from the edge of a block (or use Link, L) to "
    "add one."
)
SYS_SEVERAL_LINKS: Final = "{a} and {b} have several links ({ids}): double-click the one to build."
SYS_OPENED: Final = "The System tab shows the block diagram of {folder}."
#: the status line when the block diagram of the project cannot be read (UPG-08): not "shows"
SYS_OPENED_UNREADABLE: Final = (
    "The block diagram of {folder} cannot be read: the System tab says why."
)
SYS_STATE_SAVED: Final = "Saved"
SYS_STATE_NOT_SAVED: Final = "NOT SAVED"
SYS_STATE_READ_ONLY: Final = "Read-only"
# the file on disk cannot be read (a Git conflict, a typo): "Saved" would not be true (E2E-S-13)
SYS_STATE_UNREADABLE: Final = "FILE ON DISK CANNOT BE READ"
SYS_UNREADABLE_TIP: Final = (
    "The file on disk cannot be read: {error}. Fix it in a text editor and come back to the "
    "window, or go on here: the next change keeps that file as a copy beside it and writes the "
    "diagram shown here."
)
# while the plans of a big project are read beside the window (LAG-04): not an empty place; the
# head keeps one text (each new text of the head repaints the whole tab page, LAG-11), the
# tooltip says how far it is
SYS_TESTS_READING: Final = "Test results: reading the plans ({k} of {n})"
SYS_TESTS_READING_HEAD: Final = "Tests: reading the plans"
SYS_TESTS_TIP: Final = (
    "Test results: a filled-in Result is counted, not judged, unless your team gives its words "
    "for passed and failed (Design > Config and parts…, plan.json result_words); then a Result "
    "counts by its first word. Open the plans to see what they say (drc --project lists each "
    "Result text)."
)
SYS_STATE_TIP: Final = (
    "Every change is written to {path} at once. The file as it was opened stays in "
    "system.blocks.yaml.bak; Undo (Ctrl+Z on this tab) takes any change back."
)
SYS_UNDO_TIP: Final = "Undo takes back: {what}"
SYS_LOCKED: Final = (
    "This block diagram is open in another Workbench ({holder}): it shows read-only here, so "
    "that two people do not overwrite each other. Edit anyway if the other one is gone."
)
SYS_EDIT_ANYWAY: Final = "Edit anyway"
SYS_EDIT_ANYWAY_TIP: Final = (
    "Edit here although another Workbench has it open: each change made here is put on the "
    "file as it is on the disk then, so the changes saved there stay; a change of the same "
    "block or link there and here is not written here"
)
SYS_EDITING_ANYWAY: Final = "Editing the block diagram although another Workbench has it open."
SYS_READ_ONLY: Final = (
    "The block diagram is read-only here: another Workbench has it open ({holder}). Click "
    "Edit anyway to change it."
)
# CHK-B01: a write-protected system.blocks.yaml opens read-only, and the row asks
SYS_PROTECTED: Final = (
    "{name} is write-protected (perhaps a released baseline): the System tab shows it read-only. "
    "Make it writable if it may change."
)
SYS_FOLDER_READ_ONLY: Final = (
    "The folder {folder} takes no new files: the System tab shows the block diagram read-only. "
    "Copy the project to a folder you can write to, to change it."
)
SYS_MAKE_WRITABLE: Final = "Make writable"
SYS_MAKE_WRITABLE_TIP: Final = (
    "Take the write protection off {name} and edit the block diagram here (the file as it is "
    "now stays in its .bak at the first change)"
)
SYS_MADE_WRITABLE: Final = "{name} is writable now: every change is written to it at once."
SYS_CANNOT_MAKE_WRITABLE: Final = (
    "The block diagram stays read-only: {error} Ask the owner of the file, or copy the project."
)
SYS_RELOADED: Final = "The block diagram changed on disk and was read again."
SYS_RELOAD_UNREADABLE: Final = (
    "Cannot read the block diagram again: {error}. The diagram shown here stays; the next "
    "change keeps the file on disk as a copy beside it."
)
# R175 CHKF-11: a save onto a file that another program changed since it was read
SYS_MERGED: Final = (
    "The block diagram was changed by another program: your change was put on it and saved. "
    "Undo starts again from here."
)
SYS_NEWER_ON_DISK: Final = (
    "the block diagram was changed by another program, also at {item}; your change was not "
    "written over it. Come back to the window to read the file again"
)
# E2E-S-01: the next change is written over a file that cannot be read, never without a copy
SYS_UNREADABLE_KEPT: Final = (
    "{name} on disk could not be read ({error}). It was kept as {copy}, and the diagram shown "
    "here was written in its place: take what you need from that copy."
)
SYS_UNREADABLE_NOT_KEPT: Final = (
    "{name} on disk cannot be read ({error}), and no copy of it could be made ({why}); your "
    "change was not written over it. Fix the file, or move it away"
)
# E2E-S-10: the merge with a change of another program would save a diagram with an error
SYS_MERGE_BROKEN: Final = (
    "the block diagram was changed by another program, and your change does not fit it: "
    "{problem}. Your change was not written. Come back to the window to read the file again, "
    "then make the change again"
)
SYS_DELETED: Final = "Deleted {n} items. Ctrl+Z (Undo) brings them back."
SYS_DELETE_KEPT: Final = "Nothing deleted."
SYS_DELETE_BUILT_TITLE: Final = "Delete links that harnesses build?"
SYS_DELETE_BUILT_TEXT: Final = (
    "These links of the plan are built by harnesses:\n{lines}\n\nThe harnesses stay, but "
    "they no longer match the plan (blocks verify and the release check report it). Undo "
    "brings the links back."
)
SYS_DELETE_BUILT_LINE: Final = "{id}: {harnesses}"
SYS_DELETE_BUILT_GO: Final = "Delete"
# Cut takes the links of a cut block away as Delete does; the Paste of the cut items brings back
# the links to the blocks that are still there, with their IDs (R87)
SYS_CUT_BUILT_TITLE: Final = "Cut links that harnesses build?"
SYS_CUT_BUILT_TEXT: Final = (
    "Cut removes the links of the cut blocks. These links of the plan are built by harnesses:"
    "\n{lines}\n\nPaste brings them back with the same IDs, as long as the blocks at their "
    "other end are still there; Undo brings back all. Until then, the harnesses no longer "
    "match the plan."
)
SYS_CUT_BUILT_GO: Final = "Cut"
SYS_CUT_KEPT: Final = "Nothing cut."
SYS_CUT_DONE: Final = "Cut {what}. Ctrl+Z (Undo) brings it back."
SYS_CUT_LINKS: Final = (
    "Cut {what} and {n} link{s} ({ids}). Paste brings them back with the same IDs while the "
    "blocks at their other end are there; Ctrl+Z (Undo) brings back all."
)
SYS_CUT_INSIDE: Final = " (and the {n} items in it)"
# every applied change of the requirement IDs says what was saved, so that a refusal of an
# earlier value does not stay under its correction (HF6-18)
BLK_REQS_SAVED: Final = "Saved: requirement IDs of {name}: {ids}."
BLK_REQS_CLEARED: Final = "Saved: {name} has no requirement IDs now."
# a type changed in the Properties says so (HF6-09: arrow keys in the Type box changed it)
BLK_TYPE_CHANGED: Final = "{name}: type {old} → {new}. Ctrl+Z (Undo) takes it back."
BLK_REQS_UNKNOWN: Final = (
    "Saved, but {ids} {verb} not in config/requirements.csv: check the ID{s} "
    "(Design > Requirements… lists the known ones)."
)
SYS_STEP_DONE: Final = "Done: {what}."
SYS_DELETE_IN_FIELD: Final = (
    "Nothing deleted: the cursor is in a field. To delete the selected blocks or links, "
    "click the diagram first, then press Delete."
)
SYS_CUT_WAITING: Final = (
    "Not pasted here: the {n} link{s} cut with {what} ({ids}), which belong to {project}. "
    "Open that project again and paste there to bring them back."
)
SYS_CUT_PENDING: Final = (
    "The {n} link{s} cut with {what} ({ids}) come back only with a Paste in {project}."
)
SYS_PASTE_SAME: Final = "Links back with their IDs: {ids}."
SYS_PASTE_AS: Final = "{old} as {new}"
SYS_PASTE_NEW_ID: Final = (
    "Back with a new ID, because the old one is taken: {ids}. Harnesses that name the old ID "
    "no longer match."
)
SYS_PASTE_GONE_ONE: Final = "{id} ({block} is gone)"
SYS_PASTE_GONE: Final = "Not back, a block at the other end is no longer in the diagram: {ids}."
SYS_PASTE_PAIR: Final = "{a} and {b} are marked as redundant again."
SYS_PAIR_LOST: Final = "{id} is no longer marked as redundant (its pair {pair} goes)."
SYS_OPEN_FOR: Final = "Open {name} ({model})"
SYS_NEW_FOR: Final = "New harness ({model})…"

# ---- the ports of the blocks (`hds.gui.block_canvas`, `hds.block_ports`) ------------------------
PORT_TIP_NAME: Final = "Port {connector}"
PORT_TIP_INTERFACE: Final = "{what} ({interface})"
PORT_TIP_BUILT: Final = "\nBuilt: {ids} by {harnesses}"
PORT_TIP_PLANNED: Final = "\nPlanned: {ids}, not built yet"
PORT_TIP_FREE: Final = "\nFree: drag from it to another block to link it"
PORT_TIP_NOT_IN_LIBRARY: Final = "\nNot a connector of the library device of the block"
BLK_PORT_ADD_TITLE: Final = "Add port to {block}"
BLK_PORT_EDIT_TITLE: Final = "Port {port} of {block}"
BLK_PORT_INTRO: Final = (
    "A port is a connector of the device {device} of {block} in the connector library. New "
    "harnesses of a link take the ports whose interface is the name of the link."
)
BLK_PORT_SHARED: Final = "It is on {blocks} too: they have the same device."
BLK_PORT_NAME: Final = "Name"
BLK_PORT_NAME_TIP: Final = "The connector name on the box, such as J1 or P3"
BLK_PORT_INTERFACE: Final = "Interface"
BLK_PORT_INTERFACE_TIP: Final = (
    "The name of the link the port serves: choose a link of the block or type any name. "
    "Leave it empty for a spare connector."
)
BLK_PORT_PINS: Final = (
    "The port gets one pin to fill in. Give it its type, part and pins in Insert > Devices…"
)
BLK_PORT_ADD: Final = "Add port"
BLK_PORT_SAVE: Final = "Save"
BLK_PORT_REMOVE: Final = "Remove port"
BLK_PORT_NO_NAME: Final = "Give the port a name."
BLK_PORT_TAKEN: Final = "The device has a port {port} already."
BLK_PORT_SELECT_BLOCK: Final = "Select one block to add a port to."
BLK_PORT_ADDED: Final = "Added port {port} to {block} (device {device} in the library)."
BLK_PORT_NEW_DEVICE: Final = "The library has a new device {device}."
BLK_PORT_CHANGED: Final = "Port {port} of {block} saved in the device {device}."
BLK_PORT_REMOVED: Final = "Removed port {port} from {block} (device {device}). Undo brings it back."
BLK_PORT_REMOVED_LAST: Final = (
    "Removed port {port} from {block}. The device {device} has no port now; it stays in the "
    "connector library, so {block} keeps it (remove a device in Insert > Devices…). Undo brings "
    "the port back."
)
BLK_PORT_FILES_LEFT: Final = (
    "{files} changed since this step and were left as they are. Undo and Redo do not "
    "overwrite a device that was edited since."
)
BLK_PORT_FILES_FAILED: Final = "The device files could not be written: {error}"
FILES_LEFT_TITLE: Final = "Some files were left as they are"
BLK_PORT_UNKNOWN: Final = "{block} has no port {port}."
BLK_PORT_FROM_HARNESS: Final = (
    "{port} of {block} comes from the harness {harnesses}, not from the device of the block. "
    "Change it in that harness, or add a port of that name to the device."
)
BLK_PORT_KEPT: Final = "The port is unchanged."
BLK_PORT_BUILT_TITLE: Final = "Change a port that harnesses use?"
BLK_PORT_BUILT_TEXT: Final = (
    "The harness {harnesses} plugs into {block} {port}. {what} The harness keeps the old "
    "connector name and then names a connector that the device does not have: the harness "
    "check reports it as library drift and the System tab Check lists it. Change the harness "
    "too. Undo brings the port back."
)
BLK_PORT_RENAMING: Final = "You are renaming the port."
BLK_PORT_REMOVING: Final = "You are removing the port."
BLK_PORT_BUILT_GO: Final = "Change it"
BLK_PORT_LIBRARY_TITLE: Final = "Make a connector library?"
BLK_PORT_LIBRARY_TEXT: Final = (
    "Ports are the connectors of the devices in the connector library, and this project has "
    "no library yet. Make one in {folder}? config/library.json will point to it."
)
BLK_PORT_LIBRARY_GO: Final = "Make library"
BLK_PORT_NO_LIBRARY: Final = "No port added: the project has no connector library."
BLK_UNDO_PORT_ADD: Final = "Add port {port} to {block}"
BLK_UNDO_PORT_EDIT: Final = "Change port {port} of {block}"
BLK_UNDO_PORT_REMOVE: Final = "Remove port {port} of {block}"
BLK_BEND_TIP: Final = (
    "A bend point of the link: drag it to move it, double-click it to take it away"
)
BLK_BEND_HINT: Final = "Drag the square to move the bend point; double-click it to take it away."
BLK_UNDO_BEND_ADD: Final = "Add bend point to {id}"
BLK_UNDO_BEND_MOVE: Final = "Move bend point of {id}"
BLK_UNDO_BEND_REMOVE: Final = "Remove bend point of {id}"
BLK_UNDO_STRAIGHTEN: Final = "Straighten {id}"
BLK_PORT_ENDS: Final = "{a} {pa} to {b} {pb}"
BLK_NO_PORT: Final = "(no port)"
BLK_PORT_LINKED: Final = "Added {id}, {ends}: {name}. Both ports with this interface name fit it."
# CHK-B12: one end has no port, so "both ports" was not true
BLK_PORT_LINKED_ONE: Final = (
    "Added {id}, {ends}: {name}. {block} has no port for it yet (Diagram > Port > Add port…)."
)
BLK_PORT_LINKED_UNNAMED: Final = (
    "Added {id}, {ends}: the port has no interface name in the library, so give the link a name."
)

# ---- a rename carried through the project (`hds.gui.carry_dialog`, `hds.project_rename`) -------
CARRY_TITLE: Final = "Change the other files too?"
CARRY_TEXT: Final = (
    "Other files of the project name {old}:\n{lines}\n\nChange them to {new} too? {why}"
)
CARRY_WHY_BLOCK: Final = (
    "If they keep the old name, the System tab shows their links as not built (their harnesses "
    "name a device that is not in the diagram)."
)
CARRY_WHY_CONNECTOR: Final = (
    "They change when you save {name}. If they keep the old name, the inline pair no longer "
    "matches (the project check reports it)."
)
CARRY_WHY_HARNESS: Final = (
    "If they keep the old name, they still name {old}.yml, the file under the old name."
)
CARRY_WHY_PORT: Final = (
    "If they keep the old name, their harnesses plug into a connector that the device no "
    "longer has (the harness check reports it as library drift). If they change, the "
    "connector check records (checked_by) of those connectors go stale: check them again."
)
CARRY_WHY_INTERFACE: Final = (
    "If they keep the old name, the System tab shows the link as not built (its harnesses give "
    "another interface name). The connector library is not changed."
)
CARRY_WHY_LINK_ID: Final = (
    "If they keep the old id, they name a link that the diagram no longer has: the System tab"
    " shows the link as not built and Check reports those harnesses (interface-tie)."
)
CARRY_IF_SHARED: Final = (
    "{files} still give {old}: each is tied to another link of that name too. Change its "
    "connectors by hand if the rename is meant for it."
)
CARRY_WHY_NAMING: Final = (
    "naming.json gives the device its own endings and prefixes: with the old name they count "
    "for no pin, and Check shows wire-signal-mismatch on wires that did not change."
)
CARRY_MORE: Final = "… and {n} more"
CARRY_GO: Final = "Change them too"
CARRY_ONLY: Final = "Only here"
CARRY_DONE: Final = "{files} changed too (each has a .bak copy)."
CARRY_KEPT: Final = "Only here: {files} still name {old}."
CARRY_CANCELLED: Final = "Cancelled: {old} keeps its name; nothing was written."
CARRY_ON_SAVE: Final = "{files} change too when you save {name}."
CARRY_UNDONE: Final = "Undo: {old} again in {files}."
CARRY_LEFT: Final = (
    "Left as they are (changed since): {files}. Check them: they may still give the other name."
)
CARRY_FAILED: Final = "The other files could not be changed: {error}"
CARRY_FOLLOWED: Final = "{name} was changed on disk to follow a rename and was read again."
CARRY_FOLLOWED_OPEN: Final = (
    "{name} was changed on disk to follow a rename; your unsaved work has the change too."
)
# a rename on the System tab carried into unsaved work: it goes under the person's own steps
CARRY_UNDO_ON_SYSTEM_TAB: Final = (
    "Ctrl+Z here takes back only your own edits; to undo the rename, press Ctrl+Z on the "
    "System tab."
)

# the name of the editor of a table cell (HF8-32): its column and the row it is in
CELL_EDITOR_NAME: Final = "{column} of {row}"
CELL_EDITOR_ROW: Final = "{column}, row {row}"

# ---- HF8-01: Save as over another harness (R-HFF-40) ---------------------------------------------
REPLACE_HARNESS_TITLE: Final = "Replace a harness?"
REPLACE_HARNESS_TEXT: Final = (
    "{name} already exists. Replace it with a copy of this harness? Its own wiring and its "
    "sidecar {meta} (change register, waivers, pin details) are replaced too."
)
REPLACE_SIDECAR_TEXT: Final = (
    "{meta} already exists: the change register, waivers and pin details of a harness {name} "
    "that is not in the folder any more. Replace it with those of this harness?"
)
REPLACE_HARNESS: Final = "Replace"
NOT_REPLACED_HARNESS: Final = "Not saved: {name} stays as it is."
SAVED_REPLACED_BAK: Final = " The file it replaced is kept as {bak} until a change is saved."
NOTHING_TO_SAVE_BAK: Final = (
    "Nothing to save: {name} is as you saved it. {bak} still holds the file it replaced."
)
# ---- UPG-02: a Save with no change writes nothing (R-UPG-04) ------------------------------------
NOTHING_TO_SAVE: Final = (
    "Nothing to save: {name} has no change since it was opened or saved, so the file is not "
    "written again."
)
ROWS_STILL_WAIT: Final = (
    "{n} pasted wire rows are not in the file: they wait in the Wires tab. Correct or delete them."
)

# ---- HF8-07: the sidecar changed on disk (R-HFF-41) --------------------------------------------
CHANGED_BOTH: Final = "{name} and {meta}"
RELOAD_SIDECAR_TEXT: Final = (
    "{meta} changed on disk: another program changed the change register or other details of "
    "{name}. The wiring in {name} did not change. Reload both files?{lose}"
)
RELOAD_BOTH_TEXT: Final = "{name} and {meta} changed on disk. Reload them?{lose}"
OVERWRITE_SIDECAR_TEXT: Final = (
    "{meta} changed on disk since you opened {name}: another program changed the change "
    "register or other details. Save your version over it? What the other program wrote goes."
)
# the sidecar was removed, not changed, since the harness was opened (E2E-H-11)
OVERWRITE_SIDECAR_GONE_TEXT: Final = (
    "{meta} was removed from the disk since you opened {name}; {name} did not change. Save your "
    "version? The save writes {meta} again, with the change register and other details of your "
    "version."
)
OVERWRITE_SIDECAR_GONE_EMPTY: Final = (
    "{meta} was removed from the disk since you opened {name}; {name} did not change. Save your "
    "version? Your version has no details for {meta}, so it stays removed."
)
OVERWRITE_BOTH_TEXT: Final = (
    "{name} and {meta} changed on disk since you opened them. Save your version over them?"
)
TOOK_NEW_CHANGES: Final = (
    "{meta} changed on disk: another program added to the change register ({rows}). Taken in; "
    "your edits stay."
)

# ---- HF8 N9: System tab menus by keyboard, Export picture asks, renames in Changed since… -------
# HF8-21: the state line of Highlight > Changed since… names a rename, as `blocks diff` does
BLK_HL_RENAMED: Final = ", renamed: {names}"
# HF8-14 (D10): the ports of the selected block in the Diagram menu, and the chooser of a port
BLK_MENU_PORT: Final = "&Port"
BLK_MENU_LINK: Final = "Lin&k"
BLK_PORT_CHOOSE_TITLE: Final = "Choose a port"
BLK_PORT_CHOOSE_LABEL: Final = "Port of {block}:"
BLK_PORT_SELECT_ONE: Final = (
    "Select one block first: Edit port… and Remove port act on a port of the selected block."
)
BLK_PORT_NONE: Final = (
    "{block} has no port of its library device. Add one with Diagram > Port > Add port…"
)
# HF8-19 (D1): Export picture… with a name typed without a suffix asks before it replaces a file
BLK_PICTURE_REPLACE_TITLE: Final = "Replace a picture?"
BLK_PICTURE_REPLACE_TEXT: Final = (
    "{name} already exists in {folder}. Replace it with the picture of the diagram as it is now?"
)
BLK_PICTURE_NOT_REPLACED: Final = "Nothing written: {name} stays as it was."

# ---- HF8-05: menu type-ahead with no match (R-HFF-50) --------------------------------------------
MENU_SEARCH_NONE: Final = 'No entry starts with "{typed}". Enter runs nothing.'
MENU_SEARCH_GREYED: Final = (
    'No entry to run for "{typed}": {entry} is greyed now. Enter runs nothing.'
)

# ---- HF8-11, HF8-27: the change register window (R-HFF-51) ---------------------------------------
# HF8-11: a paste of more than one cell that would replace filled cells of register rows asks;
# the default adds the pasted rows at the end and changes no row there
CHG_PASTE_OVER_TITLE: Final = "Paste over register rows?"
CHG_PASTE_OVER_TEXT: Final = (
    "The paste would replace the {columns} text of {versions}. These rows tell the cable maker "
    "what changed in each version that went out. Add the pasted rows at the end instead?"
)
CHG_PASTE_AT_END: Final = "Add at the end"
CHG_PASTE_REPLACE: Final = "Replace"
CHG_PASTE_CANCELLED: Final = "Nothing pasted: the register is as it was."
CHG_PASTED_AT_END: Final = (
    "Added the pasted rows at the end: {versions}. The rows above are as they were. Ctrl+Z "
    "takes the paste back."
)
CHG_PASTED_OVER: Final = "Pasted over {versions}: {columns} replaced."
CHG_PASTED_ALSO_ADDED: Final = "Added {versions}."
CHG_PASTED_NONE_ADDED: Final = "No row added."
CHG_PASTED_FILLED: Final = "Filled in {versions}."
CHG_PASTED_UNDO: Final = "Ctrl+Z takes the paste back."
CHG_AND: Final = "and"
# HF8-27: Suggest from Git… whose text names the same changes as the latest row
CHG_SUGGEST_SAME_TITLE: Final = "Suggest from Git"
CHG_SUGGEST_SAME_TEXT: Final = (
    "{version} names these changes already: nothing else changed in the harness. Add another "
    "row for the same changes?"
)
CHG_SUGGEST_KEEP: Final = "Keep {version}"
CHG_SUGGEST_ADD_ANYWAY: Final = "Add a row"
CHG_SUGGEST_KEPT: Final = (
    "{version} names these changes already: nothing added. Change its text in place if needed."
)

# ---- HF8-09: Add, Connect, Split and Group on the connection overview (R-HFF-55) -----------------
# they change nothing there, as Cut, Paste and Delete (HF7-08): the overview only reads the harness
OVERVIEW_REFUSED: Final = (
    "The connection overview changes nothing: hide it (View > Connection overview) to {what} on "
    "the wire drawing."
)
OVERVIEW_REFUSED_WHAT: Final[dict[str, str]] = {
    "add_connector": "add a connector",
    "add_splice": "add a splice",
    "add_solder_joint": "add a solder joint",
    "connect_signals": "connect by signal names",
    "connect_pins": "connect pins",
    "split_wire": "split a wire",
    "group_cable": "group wires as a cable",
    "group_bundle": "group wires as a bundle",
    "ungroup_cable": "ungroup a cable",
}

# ---- HF8-08: a register-only export carries the bench cells of the plan (R-HFF-53) --------------
EXPORT_PLAN_CARRIED_CELLS: Final = (
    "Plan rewritten for the change register: {name} carries over {n} cell(s) that people typed "
    "in besides the test results ({sheets})."
)
EXPORT_NOT_CARRIED: Final = (
    "Not carried into the new plan: {n} typed cell(s) ({cells}). They are in the kept copy {copy}."
)

# ---- V645-U-01: the results of a plan that another version of HDS wrote are carried over -------
EXPORT_PLAN_CARRIED_VERSION: Final = (
    "Plan rewritten by {now}: {name} carries over its {n} written test result(s); {old} wrote "
    "it, and the harness and its tests are the same."
)
EXPORT_PLAN_CARRIED_CELLS_VERSION: Final = (
    "Plan rewritten by {now}: {name} carries over {n} cell(s) that people typed in besides the "
    "test results ({sheets})."
)
EXPORT_NOT_CARRIED_VERSION: Final = (
    "Not carried into the new plan: {n} cell(s) ({cells}), typed in or written by {old} other "
    "than this version writes them. They are in the kept copy {copy}."
)
# after ASK_CHANGED_PLAN: why the export does not carry the results over
ASK_CHANGED_WHY: Final = "Its results are not carried over: {reason}."

# ---- HF8-16: Find lists a wire under the signal of the pins at its ends (R-HFF-61) --------------
# the signals of the two end pins of a wire without a label of its own: `SENSE_A / SENSE_B`
FOUND_END_SIGNALS_SEP: Final = " / "
# a wire with a label of its own, found by the signal of an end pin: `  pin signal RTN_SA`
FIND_PIN_SIGNAL: Final = "pin signal"

# ---- HF8-30: an Inspector refusal keeps the typed text in its field (R-HFF-60) ------------------
INSPECTOR_REFUSED_TIP: Final = "Not taken: {reason} The file keeps its value; correct the text."

# Export project: the Why of a harness whose filled plan an export keeps as it is while the
# overview is ticked: the plan will not name the overview PDF (HF8-24)
PEXP_KEPT_NO_OVERVIEW: Final = "its filled plan is kept as it is and will not name the overview"

# ---- HF9 P4: the keys of the Workbench (R-HFF-84 to R-HFF-89) ------------------------------------
#: Ctrl+Space on a focused button of the System tab presses nothing (HF9-11, D6); {button}: its text
KEEP_ONLY_ON_CANVAS: Final = (
    "Ctrl+Space did not press {button}: it keeps a walked block or link selected on the canvas "
    "only. Space presses the button; Esc in the Properties goes back to the canvas."
)
#: Swap ends of a link said nothing (HF9-11); {a} and {b}: its ends now
BLK_SWAPPED: Final = "{name}: ends swapped, now {a} to {b}. Ctrl+Z takes it back."
#: the keys of Find, after "{n} found." (HF9-12)
FIND_KEYS: Final = (
    " Enter shows the selected item, Enter again the next one; Up and Down choose another one."
)
#: a field of the Inspector that holds a text that was not taken (HF9-13): at each Save and close
REFUSED_KEPT: Final = "{label} keeps {kept}: {typed!r} was not taken."
REFUSED_KEPT_MIXED: Final = "its values"  # {kept} of a field of several items with other values
REFUSED_KEPT_TITLE: Final = "Discard the typed value?"
REFUSED_KEPT_TEXT: Final = (
    "{lines}\n\nCancel keeps the typed text in its field, so that you can correct it. Discard "
    "goes on, and the file keeps its value."
)

# Highlight > Not built yet with Show set to a model that no block is planned for (HF9-09): no
# count, which would read "every link of that model is built"
BLK_HL_STATE_NO_MODEL: Final = (
    "Highlight: {what}: no block is planned for {model}, so no link needs it (choose a model "
    "of the diagram under Show)"
)
# Highlight > Not built yet with Show set to Plan or All models (HF9-10)
BLK_HL_EVERY_MODEL: Final = "every model"

# ---- HF9-04: Replace… by a typed part number that is in no record of the parts list (R-HFF-71) --
PPARTS_UNLISTED: Final = (
    "{new} is in no record of the parts list of {harnesses}: the rule Approved part numbers "
    "(part-number-unapproved) will warn until the part is added to the parts list with its "
    "approval and picked here by its part ID."
)

# ---- R179: Edit > Rename signal… (R-SIGREN-01 to -08) -------------------------------------------
SIGREN_TITLE: Final = "Rename signal"
# one sentence: NVDA reads the intro again on some Tab moves; the rest is on the fields (A11Y-90)
SIGREN_TEXT: Final = (
    "Renames a signal in every harness of the project folder, with the list of places first."
)
SIGREN_FOLDER: Final = "Project folder: {folder}"
SIGREN_OLD: Final = "Old name"
SIGREN_NEW: Final = "New name"
SIGREN_OLD_HELP: Final = (
    "The signal as the pin labels and wire labels write it, the whole name with its case: each "
    "label that is this name changes, and List places shows them first. A selected pin or wire "
    "fills it in."
)
SIGREN_NEW_HELP: Final = (
    "The new name. It must be free in each harness that holds the old one. Where it is already "
    "a signal of another harness, the list names it: the two become one signal. Enter lists the "
    "places."
)
SIGREN_LIST: Final = "List places"
SIGREN_GO: Final = "Rename"
SIGREN_PLACES: Final = "Places"
SIGREN_NO_FOLDER: Final = "Rename signal needs a project folder: open a harness or a project."
SIGREN_TYPE: Final = "Type the old and the new name, then List places (or Enter)."
SIGREN_RELIST: Final = "The names changed since the list: List places again, then Rename."
# the list and the rename run in the background (R-PERF-31): the outcome line says so once, the
# progress line under it follows the harnesses and is not said aloud (as the project diff)
SIGREN_LISTING: Final = "Listing the places of {old}…"
SIGREN_RENAMING: Final = "Renaming {old} to {new}…"
SIGREN_STEPS: Final = {
    "read": "Reading harness {k} of {n}…",
    "plans": "Reading the test plans…",
    "write": "Reading harness {k} of {n} again before writing…",
}
# the folder is named in the outcome, said after List places (A11Y-92)
SIGREN_READY: Final = (
    "{summary}. Rename writes these harnesses of {folder} as one step, each with its .bak."
)
SIGREN_BLOCKED: Final = "{summary}. Nothing can be renamed: {why}."
SIGREN_CHANGED: Final = (
    "The project changed since the list. The list is new now: check it, then Rename again."
)
SIGREN_HARNESS: Final = "{name}:"
SIGREN_HARNESS_LEFT: Final = "{name} (the file cannot be written):"
SIGREN_HARNESS_LAYOUT: Final = (
    "{name} (written again in the HDS layout: the words cannot be changed in place):"
)
SIGREN_JOINED: Final = (
    "Already a signal of other harnesses (they become one signal with these places):"
)
SIGREN_TWINS_BESIDE: Final = (
    "Other case beside the old name, not changed (it stays a signal of its own; to join them, "
    "change that label in the Inspector):"
)
SIGREN_TWINS: Final = (
    "Other case in other harnesses, not changed (rename each one by itself if it is the same "
    "signal):"
)
# the renamed harnesses whose plan holds results (CHKG-03): their retest says renamed, not changed
SIGREN_PLANS: Final = (
    "With a filled-in plan: {names}. Their tests of this signal become renamed (same pins), not "
    "tests to repeat."
)
SIGREN_ALSO: Final = "Named elsewhere, not changed:"
SIGREN_UNREAD: Final = "Cannot be read, so not renamed (check it by hand):"
SIGREN_UNDO: Final = "Rename signal {old} to {new}"
# the undo step of the open harness when other harnesses were written too (CHKG-02): Undo says it
SIGREN_UNDO_ONLY: Final = (
    "Rename signal {old} to {new} in {name} only ({others} still {have} {new})"
)
# the close question of an open harness with such a step not saved (CHKG-02)
SIGREN_UNSAVED_NOTE: Final = (
    "Not saved: {step}. Discard leaves the old name in this harness while the others have the "
    "new one."
)
SIGREN_DONE: Final = "Renamed {old} to {new} in {names}."
SIGREN_OPEN_SAVED: Final = "{name} is open: changed and saved (Ctrl+Z takes it back)."
SIGREN_OPEN_UNSAVED: Final = "{name} is open: changed, not saved yet (Ctrl+Z takes it back)."
SIGREN_OPEN_SAVED_ONLY: Final = (
    "{name} is open: changed and saved. Ctrl+Z takes back {name} only: the other harnesses are "
    "written, each with its .bak. To take the rename back, rename {new} to {old}."
)
SIGREN_OPEN_UNSAVED_ONLY: Final = (
    "{name} is open: changed, not saved yet. Ctrl+Z takes back {name} only: the other harnesses "
    "are written, each with its .bak. To take the rename back, rename {new} to {old}."
)
# the harness open when Rename started, closed (or another one opened) while it ran (CHKH-01)
SIGREN_CLOSED_RENAMED: Final = (
    "{name} was closed while the rename ran: its file was renamed too, with its .bak."
)
SIGREN_CLOSED_LEFT: Final = (
    "{name} was closed while the rename ran and keeps {old}: {why} Open it, then List places "
    "and Rename again, so that the chain has one name."
)
SIGREN_CLOSED_AUTOSAVE: Final = (
    "it has unsaved changes in an autosave copy, which come back when it opens."
)
SIGREN_FAILED: Final = "Nothing was renamed: {why}"

# ---- VIS10-04, VIS10-14 (decision D2): the one header of a window (R-VIS10-20 to -29) ----------
HEAD_HELP: Final = "How this works (F1)"
# the tooltip and description of How this works when the window gives no text of its own
HEAD_HELP_TIP: Final = "Opens the part of the user manual about this window."
ABOUT_HEAD: Final = "Version {version}  ·  WireViz {wireviz}  ·  GPL-3.0-only"

# ---- REC-10/11/12/15/17: cable and part fields made from a blank project (R-REC-10..17) ----------
CABLE_ID_TIP: Final = (
    "The name of the cable, as the drawing, the wire labels and the cable maker know it (W1). "
    "A new name is carried into the sidecar and the waivers."
)
NAME_THE_CABLE: Final = "Give the cable a name."
SHIELD_PART_TIP: Final = (
    "The part of the shield itself (the braid or foil) in config/parts.json: the mass budget "
    "counts it on the shield line of the cable. The part of each wire is the wire field Part."
)
BODY_COLOUR_TIP: Final = (
    "The colour that WireViz draws beside the name, such as BK or GNYE (WireViz color): the "
    "colour of the connector body or of the cable jacket."
)
CABLE_NOTES_TIP: Final = "The WireViz notes of the cable, drawn below it."
# the parts list lines of the harness (WireViz additional_bom_items)
BOM_ITEMS: Final = "Parts list lines"
BOM_ITEMS_TIP: Final = (
    "Parts of the whole harness that belong to no connector or cable, such as labels, lacing "
    "cord or heat shrink (WireViz additional_bom_items). WireViz adds each line to the BOM as "
    "it is written."
)
BOM_ITEMS_NAME: Final = "Parts list lines of the harness"
BOM_ITEM_COLUMNS: Final = (
    "Description",
    "Qty",
    "Unit",
    "Designators",
    "BOM part number",
    "Manufacturer",
    "Manufacturer part number",
    "Supplier",
    "Supplier part number",
)
BOM_ITEMS_HINT: Final = (
    "Type a description in the empty last row to add a line; clear its description to remove "
    "it. The part numbers, manufacturer and supplier are further right: scroll sideways. "
    "Designators: the parts it goes with, such as J1, J2."
)
BOM_ITEMS_DESIGNATORS_TIP: Final = (
    "The names of the connectors or cables that the line goes with, with a comma between them "
    "(J1, J2); the BOM lists them in its Designators column."
)
UNDO_ADD_BOM_ITEM: Final = "Add the parts list line {description}"
UNDO_REMOVE_BOM_ITEM: Final = "Remove the parts list line {description}"
UNDO_SET_BOM_ITEM: Final = "Set the {column} of a parts list line"
UNDO_PASTE_BOM_ITEMS: Final = "Paste parts list lines"
# a parts list text that the HTML page of the WireViz BOM reads as markup: kept, with a warning
# (V645-E-03; the rule bom-text-markup lists it)
BOM_ITEM_MARKUP: Final = (
    "Kept. Note: {problem}. Check lists it as bom-text-markup until you change it."
)
# a cable that moved wires left with none (REC-11)
EMPTY_CABLES_TITLE: Final = "Cable without wires"
EMPTY_CABLE_TEXT: Final = (
    "{cable} has no wires left. An empty cable stays in the file, the BOM and the plan. "
    "Remove {cable}? Edit > Undo brings it back."
)
EMPTY_CABLES_TEXT: Final = (
    "{cables} have no wires left. An empty cable stays in the file, the BOM and the plan. "
    "Remove them? Edit > Undo brings them back."
)
EMPTY_CABLES_REMOVE: Final = "Remove"
EMPTY_CABLES_KEEP: Final = "Keep"
UNDO_REMOVE_EMPTY_CABLES: Final = "Remove the empty cable {cables}"
EMPTY_CABLES_REMOVED: Final = "Removed the empty cable {cables}."
EMPTY_CABLES_KEPT: Final = "Kept {cables} without wires. Select a cable and Delete removes it."
# Group into a bundle takes one wire (REC-15)
SELECT_WIRES_BUNDLE: Final = "Select one or more wires, then group them into a bundle."
UNDO_BUNDLE_ONE: Final = "Make wire {wire} a bundle"
BUNDLED_ONE: Final = "{cable} is a one-wire bundle now."
BUNDLE_ALREADY: Final = "{cable} is a one-wire bundle already."
# Add… at the end of Termination and Harness kind: to the Types window (REC-17)
ADD_TYPE_ITEM: Final = "Add… (Types of the project)"
ADD_TYPE_TIP: Final = (
    "Open Design > Types of the project… at this list, to add a value of your own. The list "
    "here shows it afterwards."
)
ADD_TYPE_OPENED: Final = (
    "Types of the project: add the {what} there with Add…; the list in the Inspector shows it "
    "afterwards."
)
ADD_TYPE_WHAT: Final = {"terminations": "termination", "harness_kinds": "harness kind"}
# VAL3-15: a settings file of the Workbench that cannot be read, said once at the start
SETTINGS_DAMAGED: Final = (
    "The settings file {file} is damaged: the settings that cannot be read use their defaults "
    "(the recent files, the export choices). Each setting made again is saved."
)
# Edit > Preferences… (the preferences of the person on this computer, hds.gui.preferences)
PREF_TITLE: Final = "Preferences"
PREF_NOTE: Final = (
    "How the Workbench looks and what it fills in for you, on this computer. Each change is "
    "saved and shown at once."
)
PREF_MORE: Final = (
    "Preferences never change a project, a check or an exported file: a colleague with other "
    "preferences makes the same files from the same project. The settings of a project and "
    "of the team are in Design > Config… and Design > Types of the project…."
)
PREF_LOOK: Final = "Appearance"
PREF_SCHEME: Final = "Colour scheme"
PREF_SCHEME_SYSTEM: Final = "Follow the system"
PREF_SCHEME_SYSTEM_NOW: Final = "Follow the system (now {name})"
PREF_SCHEME_LIGHT: Final = "Light"
PREF_SCHEME_DARK: Final = "Dark"
PREF_SCHEME_NAMES: Final = {"light": "light", "dark": "dark"}
PREF_TEXT_SIZE: Final = "Text size"
PREF_TEXT_SIZE_ITEM: Final = "{percent} %"
PREF_TEXT_SIZE_DEFAULT: Final = "{percent} % (default)"
PREF_TEXT_SIZE_NOTE: Final = (
    "The text of every window, in addition to the display scaling of the system. The text "
    "size of Windows (Accessibility > Text size) does not reach the Workbench; this does."
)
PREF_YOU: Final = "You"
PREF_NAME: Final = "Your name"
PREF_NAME_PLACEHOLDER: Final = "such as A. Person"
PREF_NAME_NOTE: Final = (
    "The first value of By in a new row of Design > Change register… and of Waived by when "
    "you waive a finding; you can still change it there. Empty: {login}."
)
PREF_NAME_NOTE_LOGIN: Final = (
    "your login name “{login}” for a waiver, the name of the row before for a change"
)
PREF_NAME_NOTE_NO_LOGIN: Final = "the name of the row before for a change, none for a waiver"
PREF_FOLDERS: Final = "Folders"
PREF_STANDARDS: Final = "Team standards"
PREF_STANDARDS_CHANGE: Final = "Change…"
PREF_STANDARDS_DEFAULT: Final = "Use default"
PREF_STANDARDS_CHANGE_NAME: Final = "Change the team standards folder"
PREF_STANDARDS_DEFAULT_NAME: Final = "Use the default team standards folder"
PREF_STANDARDS_TITLE: Final = "Folder of the team standards"
PREF_STANDARDS_NOTE: Final = (
    "Where Design > Team standards… lists the standards of your team, for example a shared "
    "drive. The same as Change folder… there."
)
PREF_SETTINGS: Final = "Settings folder"
PREF_COPY_PATH: Final = "Copy path"
PREF_COPY_PATH_NAME: Final = "Copy the path of the settings folder"
PREF_SETTINGS_NOTE: Final = (
    "Holds these preferences, the recent files, the error log workbench-errors.log and the "
    "copies of unsaved work (unsaved/). Give the error log when you report a problem."
)
PREF_START: Final = "Start card"
PREF_LEARN: Final = "Show the row Open example… and User manual"
PREF_REMEMBERED: Final = "Remembered choices"
PREF_REMEMBERED_NOTE: Final = (
    "Export remembers the PDF tick, the paper and the label list, the pin face its side and "
    "Import tool files its templates. Forget them, and these windows start with their first "
    "choices the next time they open."
)
PREF_FORGET: Final = "Forget remembered choices"
PREF_RESTORE: Final = "Restore defaults"
PREF_RESTORE_TIP: Final = (
    "Follow the system, 100 %, no name, the default standards folder and the row on the start "
    "card shown. The remembered choices stay."
)
PREF_OUT_SCHEME: Final = "Colour scheme: {scheme}."
PREF_OUT_TEXT_SIZE: Final = "Text size: {percent} %."
PREF_OUT_NAME: Final = "Your name: {name}. New changes and waivers offer it."
PREF_OUT_NAME_NONE: Final = (
    "No name kept: a new change offers the name of the row before, a waiver “{login}”."
)
PREF_NO_LOGIN: Final = "no name"
PREF_OUT_STANDARDS: Final = "Team standards folder: {folder}."
PREF_OUT_COPIED: Final = "Copied {path} to the clipboard."
PREF_OUT_LEARN_SHOWN: Final = "The start card shows the row Open example… and User manual."
PREF_OUT_LEARN_HIDDEN: Final = "The start card hides the row Open example… and User manual."
PREF_OUT_FORGOT: Final = "Forgot {n} remembered choices."
PREF_OUT_FORGOT_ONE: Final = "Forgot 1 remembered choice."
PREF_OUT_FORGOT_NONE: Final = "No window had a remembered choice."
PREF_OUT_RESTORED: Final = (
    "Restored the defaults: follow the system, 100 %, no name, the default standards folder, "
    "the row on the start card shown."
)
PREF_OUT_RESTORED_NAME: Final = " Your name was {name}; type it again to keep it."
