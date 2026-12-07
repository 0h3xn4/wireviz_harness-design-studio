# Design of 5.4.0: free and simple

Written on 2026-12-07 from the owner's feedback of the same day, from a reading of the code at
`4bb67f7` (5.3.0 published) and from screenshots of the editor at 1440 × 900.

**Status:** proposed (decision D-278). Part 0, the empty start, is built in pull request 417
(D-277).

## 0. The feedback

The owner's words of 2026-12-07:

1. "HarnessDesignStudio must not start with a loaded example project."
2. "The HDS is still way too restrictive and constraining. The main idea of the tool is that the
   user can use it freely and unrestrictive":
   - "The main way the users want to use the tool is not to select preexisting devices but rather
     completely create them by themselves."
   - "The connectors are too restricted to certain protocols, most of the time the users actually
     have to create bespoke pinouts and pin to pin connections, that should actually be the main
     way the tool works."
   - "Often times the users dont want to create harnesses for finished devices but rather have to
     create test harnesses for a lot of prototypes or experimental setups."
3. "HDS is way too bloated and complicated for the users. There is too much happening and going on
   in the screen that confuses the users."
4. "The learning curve is way to steep. Users need to be able to quickly pick up the tool, and
   create what they need asap."
5. On the first drafts of the Workbench: "the blank page already starts with 'add a device', but
   what if the user does not want to start with a device but rather with a harness?"
6. "The tool should have a dedicated harness creation feature, where the user can basically create
   a diagram of the pin to pin connections, dragging each pin from one connector to another and
   defining all its parameters etc."

Point 1 is done in part 0. This page answers points 2 to 6.

## 1. What the tool does today

### 1.1 The main path is the systems engineer's

The tool grew from the systems view: devices from templates, interfaces of a type (RS-422, primary
power …) between them, and harnesses that **Generate** makes from the interfaces. The path the
owner calls the main one, "my own device, my own pinout, a wire from this pin to that pin", exists,
but it is the longest one:

| Step | Today |
|---|---|
| A device of my own | *Add device*: name, ID, subsystem, copies, and a first connector from three lists (family, pins, gender). Quick mode instead gives a 9-pin D-sub with pins 1 to 9. |
| A connector with 12 pins | Only library sizes (1, 8, 9, 15, 19, 21, 25, 31 pins in a new project). Any other number needs *New part* first: eight fields. |
| My own pin names | One cell at a time in an 18-column pin table. A pasted list fills the signals, not the pin names. |
| A wire from pin 3 of A to pin 7 of B | *Connect* makes a link of two connectors and offers pairs by signal name or by number; then *Create harness* turns the link into wires. A wire drawn by hand needs *New harness*, then two cable connectors added on the *Connectors* tab, then the *Edit* tab: three screens. |
| One test connector to two boxes (fan-out) | A link is refused once a harness plugs a connector, so a fan-out needs the hand-drawn way. |

### 1.2 Protocols reach in where none was chosen

A connection without any interface type is still read through the interface types: the direction
of a pin (`links.pin_direction`) and its power or return role (`links.effective_role`) come from
its signal name matched against the signals of the project's interface types. Two pins named
`TX` give `link-direction`, an error that no waiver can clear. On a test bench, where `TX` of the
device under test goes to `TX` of a breakout box by design, this is wrong.

### 1.3 The screen

A new project in the Electrical role, Quick mode off, with one device: 10 rail areas, 14 buttons
and labels in the top bar, 6 in the tool row, 3 side panels with 9 tabs, a project tree with 7
configuration files that show "17 pending", the zone columns PANEL-A and PANEL-B, a legend, a map,
and an inspector with *Chain*, *Zone*, *Subsystem* and *Kind*. There are 93 named menu actions in 6
menus. Quick mode takes away the rail and four buttons of the top bar and leaves the rest.

Three layers decide what is on the screen: the **role** (Systems, Electrical / AIT, D-176),
**Quick mode** (D-197) and **Guided / Expert** (how interfaces are connected). Each was added to
make the tool simpler, and each added controls. This design does not add a fourth layer: it
replaces them with one default.

### 1.4 What the rules ask of a prototype

A test harness made of starter parts, no interfaces and no lengths fires `part-unapproved` on every
part, `unchecked-config` on every wire, `pin-floating`, `link-unpaired` and
`link-signal-mismatch` as warnings, and the name-based direction errors above. Generate and Export
are not blocked by them, but the problem chips, the "pending" marks and the Problems panel show
them all the time.

## 2. The answer in one sentence

**A new default, the Workbench: one screen with four actions, *Add device*, *New harness*, *Wire*
and *Export*, where a device or a harness is what you type, a pinout is what you type or paste,
and a wire goes from any pin to any pin, drawn by dragging from pin to pin in a harness editor.
You start where you want: with the devices, or with the harness itself. The whole tool of today
stays one click away, behind *Full tool*.**

## 3. Rules of the design

1. **No fixed starting point.** A device first, a harness first, or a list of wires pasted from
   a spreadsheet first: each is a start, and none needs the others before it.
2. **Nothing is chosen for you that you did not ask for.** No template, kind, library part,
   interface type, subsystem, zone or chain is needed to make a device, a connector, a pin or a
   wire.
3. **Pin to pin is the main way to connect.** Interfaces and Generate stay for those who want them
   (Full tool); they are never in the way of a wire.
4. **A screen budget.** The Workbench shows at most 25 controls at the start (counted by a test, as
   section 9 says). A new control on the Workbench must replace one.
5. **One switch, not layers.** *Full tool* on or off, per user. Off is the default for everyone.
6. **No format change.** The Workbench writes the same format 5 project as 5.3.0 (section 8).
7. **Nothing is lost.** Every feature of 5.3.0 is in *Full tool*, and Ctrl+K reaches every feature
   from the Workbench too (REQ-REACH-01 stays; REQ-REACH-02 changes as section 7 says).

## 4. The Workbench

### 4.1 What is on the screen

| Place | Contents |
|---|---|
| Top bar | Project name and saved state · Undo · Redo · **Add device** · **New harness** · **Wire** · **Export** · Search (Ctrl+K) · *Full tool* |
| Left panel | **Devices** and **Harnesses**: each with its connectors and their pin counts. Nothing else. |
| Centre | Three tabs: **Diagram** (the devices), **Harness** (the harness editor, 6.1) and **Wires** (the wire list, 6.3). |
| Right panel | The editor of what is selected: a device (name, connectors), a harness (name, connectors), a connector (name, gender if you want, the pin table), a pin, or one or more wires (every field of a wire). |
| Status bar | One line: saved or not, and the counts. |
| Rail | Three places only: **Home** (recent projects, examples), **Model** and **Settings**. A place opened from Ctrl+K or a link shows on the rail while it is open. |

**Not on the Workbench** (all in *Full tool*, all in Ctrl+K): the other areas of the rail (Next step,
Checks, Drawings, Outputs, As-built, Review, Versions), the role button, Guided / Expert,
Generate, Check, Release, the status chip, the "pending" marks and the Problems panel, the
configuration tree, parts and interface types in the tree, the zone columns, the legend, the map,
and the inspector fields *Chain*, *Zone*, *Subsystem* and *Kind*.

**Menus on the Workbench:** File (New, Open, Recent, Save, Save as, Export, Quit), Edit (Undo,
Redo, Add device, New harness, Wire, Delete, Select all), View (Full tool, Zoom, Theme), Help (Getting started,
Manual, About). The other menu entries appear with *Full tool*.

### 4.2 The pin table

On the Workbench the pin table has three columns: **Pin**, **Signal** and **Note**. The other 15
columns (role, direction, level, current, contact, mode …) are in *Full tool*. A value set in
*Full tool* is kept; the Workbench only does not show it.

### 4.3 The first minute

The empty Workbench shows one card in the middle of the diagram:

> **Start with a device or with a harness.** A device: type its name and its pins. A harness:
> type its name and its connectors. Then **wire** pin to pin, and **export** the diagram, the wire
> list and the harness plan.

*Add device* and *New harness* are two buttons of the same size, side by side; neither is the
"main" one. The card goes away with the first device and comes back on an empty
project. *Help > Getting started* opens a five-minute manual page that does the same steps.

### 4.4 How the switch works

*Full tool* is a per-user setting (`ui/workbench`, true by default; QSettings, not the project).
Quick mode (`ui/quick`) is merged into the Workbench: a person who had Quick mode on gets the
Workbench, and the Quick mode entries go. With *Full tool* on, the window is exactly the window of
5.3.0, roles and Guided / Expert included. The Workbench does not depend on the role.

## 5. Your own device

### 5.1 Add device

One window, two fields and a list:

| Field | What you type |
|---|---|
| Name | `Breakout box`, `DUT`, `PSU 1` … The ID follows from the name, as today. |
| Connectors | One row each: a name (`J1`, `P2`; the next free one is filled in) and its **pins**: a number (`12` makes pins 1 to 12), a range (`A1-A8`), or a list (`1, 2, 3, GND`). Gender is optional (*not set* by default). *Add connector* adds a row. |

OK makes the device in one undo step. Nothing else is asked.

### 5.2 Connectors of any size

A connector still points to a part (the model needs one, `physical.py`). The Workbench makes it
for you: a project part **"Generic N-pin connector"** (category connector, `unverified`) for
each pin count that is used, made once and used again. When pins are added to a connector of a
generic part beyond its count, the connector moves to the generic part of the new count. A real
part can be chosen later in *Full tool*; nothing on the Workbench needs it.

### 5.3 Your own pin names

- The pin table takes a pasted column or two (`Pin`, `Signal`) from any spreadsheet: names are
  replaced row by row, and rows past the end add pins.
- A pin name follows the pin rule of the model (`ids.py`: up to 16 letters, digits, `_`, `.` and
  `-`). A name the rule does not take, such as `+5V` or `VCC TEST`, goes to the signal, and the pin
  gets the next number; the window says so in one line. No format change is needed for this.
- *Insert pins* takes a number, not one click per pin.

## 5b. A harness first

**New harness** (top bar, and the card of the empty Workbench) opens the same kind of window as
*Add device*: a **name** (`Test lead A`, `Bench harness`) and its **connectors**, one row each, with
a name (`P1`, `P2`; the next free one is filled in) and the pins typed as in 5.1. OK makes the
harness and its connectors in one undo step and opens it in the harness editor (6.1). Nothing is
asked about devices.

- The connectors of a harness made first plug into nothing yet. In the model they are the loose
  ends that exist since 1.17.1 (`manual_harness.plan_add_loose_end`: any pin names, the part
  `TBD-CONNECTOR`); the Workbench calls them simply connectors.
- When devices come later, *Plug into…* on a harness connector plugs it into a device connector
  (`plan_plug_loose_end`; pins paired by signal, else by number). Nothing has to be plugged: a
  test lead with two open connectors is a whole design and exports as one.
- The other start leads here too: the first wire between two devices makes the test harness of
  6.4, and it opens in the same editor.

## 6. Pin-to-pin wires

The owner's words of 2026-12-07: "the tool should have a dedicated harness creation feature, where
the user can basically create a diagram of the pin to pin connections, dragging each pin from one
connector to another and defining all its parameters". That feature is the **harness editor**. It
is the main place where wires are made; the Wire tool on the device diagram (6.2) and the Wires
tab (6.3) are two other ways to the same wires.

### 6.1 The harness editor

A second tab of the Workbench's centre, **Harness**, next to **Diagram**: a drawing of one
harness, pin by pin. Its parts:

- **Connector blocks.** Each connector of the harness is a block: a header (its name, and the
  device connector it plugs into, or "not plugged") and **one row per pin** (the pin name and its
  signal). Each row has a **pin dot** on both sides of the block. Blocks are placed side by side
  by the tool at first and can be dragged anywhere.
- **Drag a pin to a pin.** Press on a pin dot, drag, and let go on a pin dot of another connector
  (or of the same one): the wire is made, in one undo step, and drawn between the two rows. While
  dragging, the pins it can go to light up; letting go anywhere else makes nothing. Esc cancels.
  A pin can take several wires (fan-out, 6.4).
- **Every parameter of a wire, at hand.** Clicking a wire selects it, and the right panel shows
  all its fields: signal, colour (with the colour shown), gauge (mm² and AWG), length, wire part,
  twisted pair or shield group, note, and the rest of the wire's editable fields
  (`wires.EDITABLE`). Selecting several wires (Shift or a drag box) sets a field for all of them
  at once. Double-clicking a wire edits its signal in place.
- **Connectors and pins in place.** *Add connector* in the editor's tool row makes a new block (a
  name and its pins, as in 5.1). Double-clicking a pin row renames the pin or its signal; the last
  row of a block adds a pin. A pin's own fields (name, signal, note) are in the right panel when
  the row is selected.
- **Splices.** *Add splice* puts a splice point on the drawing; wires are dragged to it like to a
  pin (the splices of 5.0.0, `core/splices`).
- **Many harnesses.** A list above the drawing picks the harness; *New harness* (5b) adds one.
- **Where the blocks are** is kept in `diagram/marks.json` as an offset mark of a new kind
  (`hpos:<connector id>`, `dx` and `dy`, like the loose-end marks `pos:` of 1.17.1). A mark of a
  kind a tool does not know is skipped by that tool, so this is no format change, and, like every
  mark, it is not in the model hash and never in an output file.

The harness editor is also in the full tool, as a tab of the Harness area, so that the people
who work in the full tool get it too.

### 6.2 The Wire tool on the device diagram

**Wire** (top bar, key W): click a device or a harness connector, pick a pin from the list that
opens at the click (its connectors and pins, with their signals; type to filter), then click
another and pick a pin. The wire is made. The tool stays on for the next wire until Esc. This is
for a person who thinks in devices; the harness editor shows the same wire at once.

### 6.3 The Wires tab

A table with one row per wire: **From**, **To**, Signal, Colour, Gauge, Length, Note. From and To
name a device pin (`DUT.J1.3`) or a pin of a harness connector (`Test lead A.P1.3`), and complete
as you type. A new row at the bottom adds a wire. Rows pasted from a spreadsheet make many wires
in one undo step; a row that names a pin that does not exist is shown in red with the reason, and
the other rows go in. Sorting and filtering by any column. Selecting rows selects the same wires
in the harness editor, and the other way round.

### 6.4 Under the wires

A wire of the model runs between pins of cable connectors in a harness (`Wire`, `physical.py`).
The Workbench keeps that and hides it:

- A project has one harness, **Test harness** (`W001`), until you make another one in *Full
  tool*. The Wires tab has a *Harness* column only when there are two or more.
- When a wire names a device connector that the harness does not plug yet, the Workbench adds the
  cable connector that mates it (the mating half of the same generic part), in the same undo step.
  When the last wire of a cable connector goes, the cable connector goes with it.
- A wire is a hand-drawn wire (`manual=True`); no link and no interface is made. Generate leaves
  it alone, as it leaves every hand-made harness alone today.
- **Fan-out is allowed**: two wires on one pin are allowed today (`pin-shared`, a warning), so
  `DUT.J1.3` can go to `BOB.J2.7` and to `SCOPE.J1.1`.

## 7. Rules, checks and the notices

1. **On the Workbench, checks run when you ask** (*Check* in Ctrl+K and in the Export window), not
   in the background. No chips, no "pending" marks, no Problems panel.
2. **The Export window shows only what makes the output wrong**: a wire to a pin that does not
   exist, a wire with the same pin at both ends, a connector of a device that was deleted. The
   other findings are one line, "12 notes for a production harness", with a button to see them.
3. **Directions read from names are a warning, not an error.** `link-direction`, `wire-direction`
   and `direction-conflict` stay errors when both directions were *set* on the pins. When a
   direction is only read from a signal name (`pin_direction` from the interface-type signals),
   the finding is a warning that a waiver can clear. This changes the rule report of projects with
   such names; the output-hash baseline is made again in that pull request, with the list of
   changed files in its description.
4. **Release does not change.** The release gate (gauge, length, approved parts, loose ends) is a
   gate for production. A test harness is exported, not released; *Release* is in *Full tool*.
5. **REQ-REACH-02 changes** from "every area is in the Go menu of every role and of Quick mode" to
   "every area is in the Go menu of *Full tool* and in Ctrl+K of the Workbench".

## 8. Format, settings, compatibility

- **No change of the project format.** Generic parts, cable connectors and hand-drawn wires are
  objects of format 5 today. A project made on the Workbench opens in 5.3.0.
- `ui/workbench` and the end of `ui/quick` are per-user settings (QSettings).
- A project made in *Full tool* opens on the Workbench and shows its devices and wires; what the
  Workbench does not show stays as it is.
- The command line does not change, apart from one new command for the wire list (section 10,
  part E), so a script can do what the Wires tab does.

## 9. How we know it is simpler

Tests, so the next feature cannot undo it:

1. **The screen budget**: a test counts the visible, enabled controls of an empty Workbench at
   1440 × 900 (buttons, tabs, menu titles, fields) and fails above 25.
2. **The bench in 15 actions, both ways**: a test plays a person who makes a test harness from nothing: two
   devices (a device under test with a 12-pin connector and a breakout box with two 8-pin
   connectors, typed in *Add device*), 10 wires pasted into the Wires tab and 2 drawn with the Wire
   tool, and the export of the diagram, the wire list and the harness plan. A second test starts
   with the harness instead: *New harness* with two connectors of 12 and 8 pins, 6 wires dragged
   from pin to pin in the harness editor, one gauge set on all of them at once, the export. Each
   fails above 15 actions (a click, a drag, a typed field or a paste counts as one).
3. **Nothing chosen for you**: the same test checks that the project has no interface, no
   interface type in use, no template device and no zone other than the default.
4. **Nothing lost**: the feature registry (`core/features.py`) and its tests still pass with
   *Full tool* on; with the Workbench on, every feature is in Ctrl+K.

## 10. Pull requests

| Part | Pull request | Contents |
|---|---|---|
| 0 | 417 | The empty start (D-277). |
| A | this page | The design, D-278, the backlog. |
| B | Workbench shell | `ui/workbench` (default on), the *Full tool* switch, Quick mode merged in, the screen of 4.1, the three-column pin table, the first-minute card with its two starts, the screen-budget test. The GUI tests of 5.3.0 run with *Full tool* on (a fixture, as for the sample in 417). |
| C | Your own device, your own harness | *Add device* (5.1) and *New harness* (5b), one window for both; generic parts of any size (5.2); the pin rules and pastes of 5.3; *Insert pins* with a number; *Plug into…*. |
| D1 | The harness editor | The Harness tab (6.1): connector blocks with pin rows, drag from pin to pin, every wire field in the right panel, several wires at once, *Add connector*, positions in `diagram/marks.json`. |
| D2 | Wires everywhere | The Wire tool with the pin list (6.2), the Wires tab with paste (6.3), the test harness and its cable connectors made and removed for you (6.4), splices in the editor. |
| E | Checks and export | Checks on request, the Export window of 7.2, directions read from names as warnings (7.3), the command `wires DIR --import FILE` for the wire list. |
| F | Learn it fast | *Help > Getting started* (a manual page in plain words), the screenshots, the bench test of 9.2 and 9.3, the manual pages that name Quick mode. |
| G | Release | Preparation of 5.4.0 (a minor release: no format change). |

Every part is merged only with CI green on Linux and Windows, as always.

## 11. Not in this design

- **Pins on the device cards of the device diagram.** The device diagram stays a diagram of
  devices; pins are drawn in the harness editor (6.1), and the Wire tool (6.2) picks a pin from a
  list.
- **Removing the roles.** They stay inside *Full tool*, unchanged.
- **Changes to the outputs** other than the rule report of 7.3.
