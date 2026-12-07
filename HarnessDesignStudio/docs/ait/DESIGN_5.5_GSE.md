# Design of 5.5.0: ground support equipment

Written on 2026-12-07 from the owner's request of the same day and from a reading of the code at
`4bb67f7` (5.3.0 published). It builds on the design of 5.4.0 (free and simple, decision D-278,
the Workbench) and on the names of 5.4.0 (harness IDs `H01`, test harness IDs `TH01`, decision
D-279). Neither is on `master` yet; where this page names them, it names their plans.

**Status:** proposed (decision D-280). Nothing is built.

## 0. The request

The owner's words of 2026-12-07:

> "Also, I am missing a lot of options/features to include GSE and EGSE, for example included but
> not limited to: communication interface testers, power interface testers, power supplies,
> e-loads, TVAC chambers (particularly the connector-sluice), etc..."

The feedback of the same day sets the frame: the tool is free and simple; users make their own
devices with their own pinouts and draw wires from pin to pin; much of the work is test harnesses
for prototypes and experimental set-ups.

In this page, **ground equipment** means every device that is not flight hardware: electrical
ground support equipment (EGSE, the instruments and testers), mechanical or facility items with
connectors (a chamber flange, a patch panel), and test plugs. A **test harness** is a harness
that is not flight hardware (ID `TH01`, D-279).

## 1. What exists today

### 1.1 In the code

| Topic | Where | What it does today |
|---|---|---|
| A ground kind of device | `core/device_kinds.py`, `KINDS` | The kind `ground_support`, family `ground` (*Ground support*, a slate accent, a square badge). It is read from the name (`egse`, `gse`, `scoe`, `ground`, `checkout`, `test`), the ID letters (`egse`, `gse`, `scoe`, `gpsu`, `rfsu`) or the subsystem (`egse`, `ground`, `test`), or set by hand. It changes the look of the card and of `system/block_diagram.svg`, nothing else. |
| The stored kind | `core/model/logical.py`, `Unit.kind` | One of 20 values (`DeviceKind`), written only when a person sets it. A new value would be a format change. |
| Flight or ground | `Unit` | No field says it. `Unit.side` is nominal, redundant or none. `Unit.mass_relevant` is stored, carried by the library and hashed for a device check, but no calculation reads it. |
| Connector roles | `core/model/physical.py`, `Role` | `box`, `cable`, `inline`, `feedthrough`, `test`, `loose`, `splice`. `core/manual_harness.py` (`ROLES`) lets a person add a harness connector of role `inline`, `feedthrough` or `test`. Only `loose` and `splice` have behaviour. An `inline`, `feedthrough` or `test` connector is an ordinary harness connector: its pins are ends of nets, and two wires on one pin give `pin-shared`. `core/currents.py` gives no current to `test`. |
| Nets | `core/nets.py` | Per harness only. A splice pin joins wires; every other pin ends a net. Nothing joins a net across a device. |
| A connection inside one device | `core/links.py`, `_two_devices`; `core/integrity.py`, `link_same_device` | Refused: a link joins two different devices. So the pass-through of a flange or a breakout box cannot be stated today. |
| Mating | `Connector.mates_with` | A cable connector plugs into a box connector, pin to the pin of the same ID. |
| Electrical data on pins | `Pin` | `role` (power, return, ground, signal, shield, spare, signal ground), `direction` (in, out, bidir), `level` (a word, for `level-conflict`), `current_a` (only on a device pin). No voltage number on a pin; `InterfaceInstance.voltage_v` is on an interface. |
| Design rules | `core/drc/rules.py`, `docs/RULES.md` | 43 rules. Each runs on every harness. No rule knows flight from ground. A warning can be waived one finding at a time; some errors can be a recorded deviation. |
| Settings | `core/settings.py`, `config/*.json` | Values a result depends on. A new key in `config/` fits a minor release (D-254), but an older 5.x tool reports it as `config_invalid` (design of 4.1.0, section 4.3). |
| Device library | `core/device_file.py` (2.2.0) | One device per `NAME.device.json`; it carries `kind` and `mass_relevant`. |
| Examples | `resources/examples/projects/flatsat` | Three ground devices, `GPSU1` *Ground power supply*, `RFSU1` *RF test equipment* and `SCOE1` *Checkout system (SCOE)*, subsystem and zone `egse`, `mass_relevant` true, kind read from the ID. Their harnesses are generated like any other. |
| Outputs | `core/outputs/` | One set for every harness. `system/mass_length.csv` adds every harness into its totals. |
| Test harness IDs | the names work of 5.4.0 (D-279) | `naming.test_harness` (`TH{n:02d}`); `plan_new_harness(..., test=True)`. Only the ID tells a test harness from another. |

### 1.2 What a user can do for GSE today

- Make a power supply, a tester or a chamber flange as an ordinary device with typed pins.
- Give it the ground look, by name or by the *Kind* field.
- Draw a test harness from the tester to the device under test, by hand.
- Put a connector of role `feedthrough` or `test` into a hand-drawn harness.

### 1.3 Where it is awkward

1. **No ground equipment to start from.** Every supply, load or tester is typed from nothing.
2. **The look is read from words, and the words mislead.** Read with `looks_of` today:
   *Device under test* is ground support (the word `test`); *Lab power supply* is a flight power
   unit; *Battery simulator* is a battery; *Solar array simulator* is a solar array; *Electronic
   load*, *TVAC flange* and *Breakout box* are plain devices.
3. **No pass-through.** A flange, a breakout box or a patch panel joins its outside connector to its
   inside connector pin for pin. The tool cannot say so, so the signal stops at the flange. Nobody
   can check that what goes in on pin 5 outside comes out on pin 5 inside.
4. **The `feedthrough` and `test` roles mean nothing.** A bulkhead connector with a wire on each
   side gives `pin-shared` and two nets.
5. **The flight rules hit ground items.** A test harness of bench parts fires `part-unapproved`,
   the derating rules and the shield rules like a flight harness. The only way out is a waiver
   per finding.
6. **Outputs mix flight and ground.** The mass totals add test harnesses to flight harnesses. No
   list says which items are ground equipment, or which plugs come off before flight.
7. **No electrical check across a set-up.** Nothing says that a supply output reaches a load input,
   that a sense line reaches the far end of its output, or that two outputs meet.

## 2. The answer in one sentence

**Ground equipment is a device or a harness like any other, marked as ground by the device kind
and by the test harness ID; 5.5.0 adds ready-made, editable ground equipment in one step, the
pass-through of flanges, breakout boxes and patch panels with a check that both sides match pin
for pin, a trace of each signal from end to end, four simple electrical checks on that trace, a
setting that turns the flight rules into warnings (or off) for ground items, and outputs that
keep flight and ground apart. No format change.**

## 3. Rules of the design

1. **No format change.** Everything is stored in fields of format 5, in settings, in a library of
   device files shipped with the tool, or derived. What needs a new field is named in section 11
   and left to a later major release.
2. **Marked, never guessed, where it changes a result.** The look may be read from words (as
   today). A rule, a total or an output treats a device as ground equipment only when its kind is
   *set* to ground support, by a person or by a template.
3. **Templates are data, not behaviour.** A ground equipment template is a device file with typical
   connectors and pin names. The person edits it like any device. All data in it is fictitious
   and marked `EXAMPLE`; no brand, no product, no standard value.
4. **No value is invented.** A voltage, a current limit or a rating that the template cannot know
   stays empty, and the checks say "not checked" (D-11).
5. **Simple first.** On the Workbench, ground equipment is one choice in *Add device*. No new
   button on the screen (the screen budget of 5.4.0 stays).

## 4. Flight and ground

### 4.1 A ground device

A device is **ground equipment** when its kind is set to `ground_support` (`Unit.kind`, a value of
format 5). Ways to set it:

- *Add device* from a ground template (section 5): set for you.
- *Mark as ground equipment* in the right-click menu of a device (Workbench and full tool), and
  the *Kind* field of the inspector (full tool). One undo step each.
- The scripting interface, as for any device field (`edit.ops_update_unit`, field `kind`), and
  a new option `--ground` of the command line where a device is added (5.1).

The look read from the name stays as it is, with one fix: the word `test` no longer makes a
device ground support when the name says *under test*, and the ID letters `dut` give the plain
look. A device that only *looks* like ground support is flight for the rules; its inspector says
"Looks like ground support. *Mark as ground equipment* to treat it as one."

Ground devices get `mass_relevant: false` when marked (the field exists; section 8 gives it its
first use).

### 4.2 A test harness

A harness is a **test harness** when its ID follows the test harness pattern (`naming.test_harness`,
`TH{n:02d}`, D-279). A new function `core/ground.py`, `is_test_harness(project, harness_id)`, reads
the pattern; the outputs and the rules ask it and nothing else.

- *New harness* offers *Test harness* (D-279). When the person draws the first wire of a new
  harness to a ground device, the Workbench asks once: "Make H03 a test harness (TH01)?"
- *Make test harness* (right-click on a harness) gives an existing draft harness the next free
  test harness ID, with everything that names it, in one undo step. It reuses the rename of
  `core/merge_ids.py` (`_renamed_harness`), which already renames a harness with the IDs inside
  it (connectors, wires, shields, splices, branch points, segments, accessories); the link that
  names the harness and the diagram marks follow in the same step. *Make flight harness* does the
  reverse. A released harness is refused.
- Generate makes flight harness IDs, as today. A generated harness with an end on a ground device
  is shown with a note, "Ends on ground equipment: make it a test harness?". It is never renamed
  silently.

### 4.3 What the diagram shows

| Item | Look, on screen and in the written diagrams (`core/outputs/looks.py`) |
|---|---|
| Ground device | The slate accent of the family `ground` (as today), a **dashed outline**, and the tag **GSE** on the card. |
| Device that only looks like ground | The slate accent, a solid outline, no tag. |
| Test harness | A **dashed line**, the ID `TH..`. |
| Pass-through device | A **bar** with its outside connectors on one side and its inside connectors on the other (section 6.4). |

Colour is never the only cue: the dash, the tag and the words of the tooltip say the same
(`docs/developer/agent/ui-design-rules.md`).

## 5. Ground equipment in one step

### 5.1 How it is added

*Add device* (Workbench, 5.4.0) gets one field at the top: **Start from**, a list with
*Empty device* (the default) and the ground equipment of 5.2, then the person's own library
devices. Choosing one fills the name and the connector rows; the person can change every row
before OK. OK makes the device in one undo step, with its kind set to ground support. Ctrl+K has
*Add ground equipment*, which opens the same window with the list open. The command line has
`harness-design-studio add-device DIR --ground NAME` (the list: `--ground list`).

The templates are a **device library shipped with the tool**: one `NAME.device.json` per template
in `resources/ground_equipment/`, read by the code of 2.2.0 (`core/device_library.py`). Each file
keeps the rules of `core/device_file.py`; its parts are project parts of category connector,
marked `unverified` and `EXAMPLE`, made once per project like the generic parts of 5.4.0. A
device added from it is an unlinked copy (no import record), so a later version of the tool
changes nothing in the project.

### 5.2 The list

All pin names below are typical names for a generic item, chosen for this page. They are not
the pinout of any real product. Every template says so in its notes: "EXAMPLE pinout. Check it
against the manual of your equipment."

| Template (ID letters) | Connectors and pins | Pin data the template sets | Needs |
|---|---|---|---|
| Communication interface tester (`CIT`) | `J1` RS-422 / RS-485, 9 pins: `TX+`, `TX-`, `RX+`, `RX-`, `GND`, rest spare. `J2` CAN, 9 pins: `CANH`, `CANL`, `CAN_GND`. `J3` SpaceWire, 9 pins: `DIN+`, `DIN-`, `SIN+`, `SIN-`, `SHIELD`, `SOUT+`, `SOUT-`, `DOUT+`, `DOUT-`. `J4` MIL-STD-1553 bus A, 2 pins: `A_HI`, `A_LO`. `J5` bus B: `B_HI`, `B_LO`. `J6` UART, 3 pins: `TX`, `RX`, `GND`. | Directions (`TX` out, `RX` in), roles (`GND` ground, `SHIELD` shield). Levels empty. | Template only. |
| Breakout box (`BOB`) | `J1` device side, 37 pins `1`–`37`. `J2` equipment side, the same pins. `TP` test points, 37 pins `1`–`37` (one jack each). | None. | Pass-through (6). |
| Power interface tester (`PIT`) | `J1` device side and `J2` supply side, 15 pins each; `TP` 15 test points; `SHUNT` 4 pins `I1+`, `I1-`, `I2+`, `I2-` for current measurement. | None. | Pass-through (6). |
| Laboratory power supply (`PSU`) | `J1` output 1, 5 pins: `OUT1+`, `OUT1-`, `SNS1+`, `SNS1-`, `PE`. `J2` output 2, the same with `2`. `J3` remote control, 9 pins, spare. | `OUTn+` power, out; `OUTn-` return; `SNSn±` signal, in; `PE` ground. Current (the current limit) and level (the voltage word) **empty: PLACEHOLDER**. | Sense check (7). |
| Electronic load (`ELOAD`) | `J1` input, 5 pins: `IN+`, `IN-`, `SNS+`, `SNS-`, `PE`. `J2` remote control, 9 pins, spare. | `IN+` power, in; `IN-` return; `SNS±` signal, in. Current empty. | Sense check (7). |
| Battery simulator (`BATSIM`) | `J1` output, 5 pins: `OUT+`, `OUT-`, `SNS+`, `SNS-`, `PE`. `J2` temperature sensor simulation, 4 pins: `T1_A`, `T1_B`, `T2_A`, `T2_B`. `J3` remote control. | As the supply. | Sense check (7). |
| Solar array simulator (`SASIM`) | `J1` sections 1 to 4, 8 pins: `SEC1+`, `SEC1-` … `SEC4+`, `SEC4-`. `J2` remote control. | `SECn+` power, out; `SECn-` return. Current empty. | Template only. |
| TVAC chamber flange, the connector sluice (`FL`) | Four pairs: `J1O` outside and `J1I` inside, 37 pins each; `J2O` / `J2I` 37 pins; `J3O` / `J3I` 15 pins; `J4O` / `J4I` 9 pins. | None. | Pass-through (6). |
| Umbilical or skin connector (`UMB`) | `J1O` outside face, 61 pins; `J1I` inside face, the same pins. Its kind is **not** ground: it is flight hardware with a ground side. | None. | Pass-through (6). |
| Connector saver (`SAVER`) | `J1` flight side and `J2` test side, 37 pins each. | None. | Pass-through (6). |
| EGSE rack patch panel (`PP`) | `F1` to `F4` front and `R1` to `R4` rear, 25 pins each. | None. | Pass-through (6). |
| Oscilloscope (`SCOPE`) | `CH1` to `CH4`, 2 pins each: `SIG`, `COM`. | `SIG` in; `COM` ground. | Template only. |
| Multimeter (`DMM`) | `J1`, 3 pins: `HI`, `LO`, `I`. | All in. | Template only. |

Two items are **harness templates**, not devices: a plug is a cable connector with jumpers inside.
*New harness* gets the same **Start from** list with them:

| Template | What it makes | Needs |
|---|---|---|
| Safe plug, red tag | A test harness (`TH..`) with one connector that plugs into the device connector the person picks, and the jumper wires the person ticks (pin to pin on the same connector; the model allows it, only a wire to its own pin is refused). Its name starts with *Safe plug (red tag)*. | Template only; it appears on the *Remove before flight* list (8.1). |
| Arm or enable plug, green tag | The same as a flight harness (`H..`). Its name starts with *Arm plug (green tag)*. | Template only; it stays on the flight lists. |

Test points on a harness (a probe point in the middle of a cable) are a harness connector of
role `test`, which exists (`manual_harness.ROLES`). The harness editor of 5.4.0 gets *Add test
point* next to *Add splice*.

## 6. Pass-through devices

### 6.1 What it is

A **pass-through** joins two connectors of one device pin to pin: pin `5` of the outside
connector is pin `5` of the inside connector. A TVAC flange, a breakout box (with its test
points), a power interface tester, a patch panel, a connector saver and an umbilical are
pass-through devices.

### 6.2 Where it is stored

The model has no place for it (1.1: a link cannot join two connectors of one device). So it is a
**setting**: `config/model.json`, key `pass_through`, kind `pairs` (the kind of
`segregation.level_pairs_to_separate`), a list of pairs of connector IDs of the same device:

    "pass_through": [["FL1-J1O", "FL1-J1I"], ["FL1-J2O", "FL1-J2I"], ["BOB1-J1", "BOB1-J2"], ["BOB1-J1", "BOB1-TP"]]

- A pair joins every pin of one connector to the pin **of the same ID** on the other. Three
  connectors that share their pins (a breakout box with test points) are two pairs.
- A template writes its pairs in the same undo step as the device. The person adds or removes a
  pair in the device's right panel: **Passes through to** on a connector, a list of the other
  connectors of the device.
- Renaming or deleting a connector updates the setting in the same undo step
  (`core/ground.py`, `plan_follow_connector`). `merge-fix` renames follow it.
- The setting is in the model hash, like every setting. It is checked by `core/configcheck.py`:
  both IDs exist, are box connectors of one device, and differ; a pair is listed once.
- The rule of D-254: a new key in `config/` is no format change. An older 5.x tool reports
  `config_invalid` for it (as with the label format of 4.1.0), so the release notes say: update
  the whole team at the same time.
- A device saved to a library file (`save-device`) cannot carry its pairs (the device file has no
  key for them). `save-device` says so in one line; *Add device* from a ground template adds them.

### 6.3 The trace from end to end

A new module `core/trace.py` joins the pins of the whole project into **end-to-end nets**:

- a wire joins its two pins (every harness, as `core/nets.py`);
- a pin of a splice, of a `feedthrough` or of a `test` connector joins the wires on it (a
  bulkhead connector with a wire on each side passes the signal through; a test point taps it);
- a cable connector pin joins the pin of the same ID of the box connector it plugs into
  (`mates_with`);
- a pass-through pair joins the pins of the same ID of its two connectors.

An **end** is a pin of a device that is not on a pass-through connector. Functions:
`system_nets(project)` (every end-to-end net, sorted, pure, no I/O), `trace_pin(project,
connector_id, pin_id)` (the net of one pin and the path to each end).

Example, a TVAC set-up:

    SCOE1.J2.3 ─ TH01 ─ FL1.J1O.3 ⇄ FL1.J1I.3 ─ TH02 ─ DUT1.J1.7

Where a person sees it: the right panel of a pin says **Goes to** `DUT1.J1.7` (through `FL1`), and
*Trace* draws the path in the harness editor and on the diagram. The Wires tab gets a *Goes to*
column when the project has a pass-through. The independent verifier (`core/verify.py`) works the
end-to-end nets out with its own code, and a Hypothesis test compares the two on random set-ups,
as `tests/test_nets.py` does for the nets of a harness.

### 6.4 The check that both sides match

A new design rule, **`pass-through-mismatch`** (warning, waivable), for each pair:

- a pin on one side has no pin of the same ID on the other side;
- the pin on each side has a signal and the two signals differ;
- one side is wired (a harness plugs into it) and the other side is not, while the wired pins
  carry a signal: "FL1-J1O pins 1 to 12 are wired, FL1-J1I is not plugged".

The test set-up diagram (8.2) draws the pass-through device as a bar: what plugs into its outside
connectors on one side, what plugs into its inside connectors on the other.

## 7. Electrical data and four checks

### 7.1 What a pin holds

Only fields of format 5 (`Pin`):

| A GSE user needs | Field | Note |
|---|---|---|
| Polarity | `role`: power (+), return (−), ground | Set by the templates. |
| Which way | `direction`: out (a supply output), in (a load input) | Set by the templates. |
| Voltage | `level`, a word such as `28V` or `5V_LOGIC` | A word, not a number. With `segregation.level_pairs_to_separate` (for example `28V` and `5V_LOGIC`), the existing rule `level-conflict` finds a 28 V output wired to a 5 V input. The templates leave it empty. |
| Current limit | `current_a` on the output pin of a supply | For a supply it is the most the output delivers: its current limit as the person sets it. The existing rules `current-over-wire` and `current-over-contact` read it; with no ampacity table (a placeholder, D-11) they say "not checked". The templates leave it empty. |
| Sense | the pin names `SNSn±` next to `OUTn±` | A naming rule of the templates, written in `core/ground.py` (`SENSE_NAMES`); a renamed pin is not paired and the check says so. |

On the Workbench the pin table shows *Pin*, *Signal* and *Note* (5.4.0). It also shows *Role*,
*Direction*, *Level* and *Current* for a connector where a pin has a value in one of them, so a
power supply from a template shows its polarity and its empty current limit.

### 7.2 The checks

Four new design rules on the end-to-end nets of 6.3. They run on flight and ground items alike
(they protect the hardware on the bench), and need no value from the project.

| Rule | Severity | Finds |
|---|---|---|
| `pass-through-mismatch` | warning (waivable) | 6.4. |
| `net-power-return` | error (deviation allowed) | A net that joins a pin of role power with a pin of role return or ground: a short of a supply, or a reversed polarity. "PSU1.J1.OUT1+ meets DUT1.J1.4 (return) through FL1." |
| `net-outputs` | error (deviation allowed) | A net with two outputs of role power (two supply outputs tied together), or two `out` pins of any role. `wire-direction` finds this on one wire; this rule finds it across mates and pass-throughs. |
| `sense-far-end` | warning (waivable) | A sense pin whose net does not end on the same device connector as the net of its output: "SNS1+ ends at BOB1.TP.4, OUT1+ ends at DUT1.J1.1". A sense net that ends on the supply itself is local sensing and gives an info line, not a finding. |

"A supply output wired to a load input" is the normal case: a power output that meets a power
input is silent. A power output whose net reaches no pin with direction `in` gets one info line
in the rule report, "OUT1+ of PSU1 reaches no input"; it is a note, not a finding.

The existing rules do not change. `pin-shared` stays a warning on a pin with an output and its
sense wire; the person waives it with the reason "remote sense".

## 8. Rules and outputs for ground equipment

### 8.1 Flight rules on ground items

A new setting, `config/model.json`, key **`ground_rules`**, choice:

- `as_flight` (the default; every project keeps its findings),
- `warnings` (the flight rules below give warnings on ground items, waivable),
- `off` (they do not run on ground items; the rule report says, per rule, "not run on ground
  equipment (setting model.ground_rules)", so silence does not look like a pass).

**The flight rules** (a list in `core/drc/rules.py`, `FLIGHT_ONLY`; `docs/RULES.md` gets a column
*On ground equipment*): `part-unapproved`, `current-over-contact`, `current-over-wire`,
`bundle-current`, `voltage-drop`, `connector-voltage`, `wire-voltage`, `temperature-margin`,
`mating-cycles`, `connector-manufacturer`, `wire-specification`, `shield-wrong-end`,
`shield-bonding`, `shield-parts`, `emc-class-split`, `category-mixed`, `emc-mixed`,
`power-return-adjacent`, `spare-pins-low`, `chains-mixed`. Every other rule, among them
`mate-mismatch`, `connector-lookalike`, `pyro-mixed`, the direction and level rules and the four
of 7.2, runs on ground items as on flight items.

**A ground item** is a test harness and its connectors and wires, a ground device (4.1) and its
connectors, or a part used only by those. A flight connector that a test harness plugs into stays
flight: `mating-cycles` on it still counts.

The Assumptions page and *Settings > All settings* list `ground_rules` (the planner of 5.2.0). A
project made on the Workbench gets `as_flight` like any other; the setting is one line in the
Export window when the project has ground items: "Flight rules on ground equipment: as flight.
Change…".

### 8.2 Outputs

Written only when the project has a ground device or a test harness, so the outputs of every
existing project and the output-hash baseline do not change:

| File | Contents |
|---|---|
| `system/test_equipment.csv` | One row per ground device and per test harness: ID, name, kind, the devices it plugs into, and **Remove before flight** (yes for a test harness that plugs into a flight device, such as a safe plug with a red tag). |
| `system/test_setup.svg` | The test set-up diagram: the test harnesses, every device they reach, pass-through devices as bars (6.4), ground devices in their look (4.3). |
| `system/end_to_end.csv` | Written when the project has a pass-through: one row per end-to-end net, its ends and the path (6.3). |

Changes to existing files, again only for projects with test harnesses:

- `system/mass_length.csv` adds a *Test harnesses* total and leaves them out of the flight total.
- The interface control document (`icd`, 5.3.0) lists ground devices in their own section.
- `export --only flight` and `export --only test` (and the same choice in the Export window)
  write the harness outputs of one group; the system files are written whole.

Each new file is checked by `verify --outputs` from the model with its own code
(`core/outputs/verify_ground.py`), as for every output.

## 9. On the Workbench

Nothing new on the screen. The changes are inside windows and menus:

- *Add device*: the **Start from** list (5.1). *New harness*: the same list with the two plugs.
- Right-click on a device: *Mark as ground equipment*. On a harness: *Make test harness*.
- The right panel of a connector: **Passes through to** (6.2). Of a pin: **Goes to** (6.3).
- Ctrl+K: *Add ground equipment*, *Trace pin*, *Make test harness*.
- *Check* (on request, 5.4.0) runs the four rules of 7.2 with the others.

The screen-budget test of 5.4.0 (at most 25 controls) runs unchanged and must pass.

## 10. Pull requests

| Part | Pull request | Contents and tests |
|---|---|---|
| A | this page | The design, D-280, the backlog item. |
| B | Ground marks | `core/ground.py` (`is_ground_device`, `is_test_harness`, `ground_items`); *Mark as ground equipment*, *Make test harness* and its reverse (`merge_ids._renamed_harness`); the word `test` and the letters `dut` in `core/device_kinds.py`; the dashed outline, the GSE tag and the dashed test harness line on screen and in `core/outputs/looks.py`. Tests: the marks, the rename in one undo step, the looks of section 1.3 point 2, the block diagram of `flatsat` (its baseline entry made again on purpose, listed in the pull request). |
| C | Pass-through and trace | The setting `model.pass_through` with its check; `core/trace.py`; `feedthrough` and `test` pins as nodes; *Passes through to*, *Goes to*, *Trace pin*; renames follow; the rule `pass-through-mismatch`; the verifier's own trace. Tests: unit tests, a Hypothesis comparison with the verifier, a flange set-up end to end. |
| D | Electrical checks | The rules `net-power-return`, `net-outputs`, `sense-far-end` and the note for an output that reaches no input; `SENSE_NAMES`; the extra columns of the pin table. Tests: each rule fires and stays silent on a small project; `docs/RULES.md` made again (`tools.gen_rule_docs`). |
| E | Ground equipment templates | `resources/ground_equipment/*.device.json` (the 13 devices of 5.2) and the two plugs; *Start from* in *Add device* and *New harness*; `add-device --ground`; Ctrl+K. Tests: every file keeps `device_file_problems`, every template is added in one undo step with its kind and its pairs, the pin names are those of 5.2, no brand word (a test with a word list), the feature registry (`core/features.py`). |
| F | Flight rules on ground items | The setting `model.ground_rules`; `FLIGHT_ONLY`; the report line; the column of `docs/RULES.md`; the line of the Export window. Tests: each choice on a project with a flight and a test harness; `as_flight` keeps every finding of every example. |
| G | Outputs | `system/test_equipment.csv`, `system/test_setup.svg`, `system/end_to_end.csv`; the mass totals; the ICD section; `export --only`; `core/outputs/verify_ground.py`. Tests: goldens of a new example; `tools.output_hashes --check` unchanged for every existing example. |
| H | Example and manual | A feature example *TVAC test set-up (EXAMPLE)*: a device under test, a flange, a supply with sense lines, a tester, a breakout box, two test harnesses and a safe plug (`tools/build_examples.py`); the three ground devices of `flatsat` marked; a manual page *Ground equipment*; screenshots. Tests: the example's checks, `tests/test_docs.py`. |
| I | Release | Preparation of 5.5.0, a minor release (no format change). |

Each part is merged only with CI green on Linux and Windows. B to H each add an entry under
`## Unreleased` in `CHANGELOG.md`.

## 11. Not in this design

- **New stored data (format 6, a later major release, only if the owner asks):** a pass-through
  with a pin map (outside pin 5 to inside pin 12); the pass-through inside a device library file;
  a voltage number and a current limit of their own on a pin; a field that names the sense pin of
  an output; kinds of their own for a supply, a load or a chamber (each with its pictogram); a
  flight or ground field on a harness.
- Instrument control, test sequences, test procedures and measurement records beyond the as-built
  records of today.
- RF paths (cable loss, coax adapters) and the thermal or vacuum ratings of cables.
- Several test configurations of one project (which harnesses are used in which test).
- A catalogue of real equipment.

## 12. Questions for the owner

1. **Flange pins.** Is pin for pin enough for your flanges and breakout boxes, or do some map an
   outside pin to a different inside pin? (A map needs format 6, section 11.)
2. **Default of the flight rules.** New projects keep the flight rules on ground items
   (`as_flight`), so nothing is relaxed without a person's choice. Or should a project made on
   the Workbench start with `warnings`?
3. **Generate and test harnesses.** Should Generate give a test harness ID to a new harness that
   ends on ground equipment, instead of the note of 4.2?
