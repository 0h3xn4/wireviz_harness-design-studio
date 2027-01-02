# Examples

This page lists the examples of Harness Design Studio. It also maps each feature to its command, to its entry in the Workbench and to the example that shows it.

All the data of the examples is fictitious (EXAMPLE). The examples are not real designs.

## Contents

- [The examples](#the-examples)
- [The example project](#the-example-project)
- [The flatsat project](#the-flatsat-project)
- [Use an example](#use-an-example)
- [Every command and its Workbench entry](#every-command-and-its-workbench-entry)
- [Every Workbench entry and its command](#every-workbench-entry-and-its-command)

## The examples

The examples are in the folder [`src/hds/examples`](../src/hds/examples). The packages install them with the program. Each example is a pure WireViz `.yml` file and its sidecar `<harness>.meta.yaml`. Upstream WireViz can read each `.yml` file. The four examples share the config folder [`src/hds/examples/config`](../src/hds/examples/config).

| Example | What it shows | Result of the rules |
| --- | --- | --- |
| `power_lead.yml` | A 28 V power lead with a spare contact between power and return. The sidecar gives currents, levels, roles, part IDs and the row of contacts on the face of each connector (`rows`). The parts are in `config/parts.json`. The derating rules use the values of the opt-in profile. | No error. Two warnings `part-unapproved`: the example parts are marked `unverified` and record no approval status. Two warnings `level-missing`: the return pins have no level. |
| `signal_pair.yml` | A bus lead with a twisted, shielded pair. The sidecar gives the twisted group and the shield ends. `config/emc.json` gives the grounding concept. | No error. The review rules warn: `part-number-missing` for J1, J2 and C1, and `level-missing` for J1 and J2. |
| `splice_ground.yml` | A ground lead with a splice that joins three wires. The sidecar gives the function of each pin. | No error. The review rules warn: `part-number-missing` for J1, J2, W1 and W2, and `level-missing` for J1 and J2. |
| `waived_lead.yml` | A test lead whose pair is not twisted. The sidecar has a waiver with a reason for the warning `pair-untwisted`. | No error. One waived warning. The review rules warn: `part-number-missing` for J1, J2 and W1, and `level-missing` for J1 and J2. |

The config folder holds these files:

| File | Contents |
| --- | --- |
| `derating.json`, `segregation.json` | The values of the profile `ecss-q-st-30-11c`, as `harness-design-studio config --apply-profile ecss-q-st-30-11c` writes them, then marked as reviewed. |
| `emc.json` | The grounding concept of a fictitious project: shields bonded at both ends through the backshell, and the signals `CAN_H` and `CAN_L` shielded. |
| `parts.json` | Two fictitious parts. Their ratings are not real ratings. Each part is marked `unverified`. |
| `colours.json` | A placeholder: the folder gives no colour code of signals, so the rule `wire-colour` is *not checked*. See [colours.json](META_FORMAT.md#coloursjson). |
| `naming.json` | A fictitious signal map: the team names `EXAMPLE_CANH` and `EXAMPLE_CANL` become `CAN_H` and `CAN_L` when you import a wire list. See [naming.json](META_FORMAT.md#namingjson). |
| `plan.json` | The label format `harness_device_connector` for the harness plan, so that a connector label reads HARNESS:DEVICE:DEVICE CONNECTOR, for example `power_lead:Power unit (EXAMPLE):to fill in` (the sidecar has no `mates_connector`). See [plan.json](META_FORMAT.md#planjson). |

Some values are not in the folder, for example the ampacity tables and the highest ambient temperature. The tool does not invent them. The rules that need them are *not checked*, and the report says why.

The folder also holds a block diagram, `system.blocks.yaml`: a small satellite (OBC, transceiver, antenna, PCDU, battery, solar array, payload), its TVAC setup (a bench power supply, an RS422 tester and a chamber feedthrough) and a battery charger (GSE), with 11 blocks and 16 interfaces. It is not tied to the example harnesses. To check, list and draw it, type `harness-design-studio blocks check`, `blocks list` and `blocks export` in the example folder, or show it on the System tab with **File > Block diagram…**. See [Block diagram format](BLOCKS_FORMAT.md). To see a block diagram with harnesses built, use [the example project](#the-example-project).

## The example project

The subfolder [`src/hds/examples/project`](../src/hds/examples/project) is a small project where some links of the block diagram are built. It shows what *done*, *open* and a *problem* look like, without building a harness first. It holds:

| File | Contents |
| --- | --- |
| `system.blocks.yaml` | The block diagram: the OBC, the payload and the PCDU in the subsystem *Spacecraft*, and a bench power supply (EGSE) in the subsystem *EM test setup*. Five interfaces: IF-1 *RS422 data nominal* and IF-2 *RS422 data redundant* (OBC to payload), IF-3 *28 V power* (PCDU to payload), IF-4 *28 V power* (PCDU to OBC) and IF-5 *Bench power* (bench power supply to PCDU). The OBC and the payload have the models FM and EM, the PCDU FM, EM and QM. The links are drawn with right-angle lines (`lines: right-angle`). |
| `W001.yml` | The FM data lead from the OBC (box connector `J3`) to the payload (`J1`). Its sidecar names the interface it implements: `harness.implements: [IF-1]`. |
| `W002.yml` | The EM bench power lead from the bench power supply (`OUT`) to the PCDU (`J9`). Its sidecar has no `implements`: the `interface` of its connectors (*Bench power*) ties it to IF-5. |
| `W003.yml` | A QM power lead from the PCDU (`J4`) to the OBC (`J1`) that implements IF-4. The problem on purpose: the OBC has no QM. |
| `config/` | The config files of the examples (the same files as `src/hds/examples/config`) and `requirements.csv`, the three EXAMPLE requirements `REQ-EX-001` to `REQ-EX-003` that the harnesses name in `reqs`. |

What the project shows:

| Command | Result |
| --- | --- |
| `blocks check project` | No error, no warning. |
| `blocks verify project` | IF-1: FM done by `W001.yml (OBC J3 - Payload J1)`, EM open. IF-2 and IF-3: FM and EM open. IF-4: the error `kind-not-model` (`W003.yml is a QM harness, but the models that PCDU and OBC both have are: FM, EM.`), so the code is `1`. IF-5: done by `W002.yml (Bench power supply OUT - PCDU J9)`. |
| `drc --project project` | No error for `W001.yml` and `W002.yml`; one error `interface-tie` for `W003.yml`, which blocks its release. Each harness has the warnings `part-number-missing` for its two connectors and its cable, and the release blocker `config-placeholder` of `config/colours.json`. The mass is *to fill in*: the example parts give none. |
| `wires --project project --trace trace.csv` | The three requirements, each traced to the interfaces of `system.blocks.yaml` that the systems engineer allocated it to (IF-1 and IF-2, IF-3 and IF-4, IF-5) and to the harness that names it. |
| **File > Block diagram…** | With **Show** *All models*: IF-5 solid, IF-1, IF-2 and IF-3 grey and dashed, IF-4 magenta (a problem). With `FM`: IF-1 solid, with `J3` and `J1` at its ends. |

To correct the problem, make `W003` an EM harness (the **Harness kind** in the Inspector, or `harness.kind: EM` in its sidecar), or give the OBC the model QM in the block diagram. To build an open link, select it in the block diagram and click **New harness…**, as in [Build the harnesses from the diagram](GETTING_STARTED.md#build-the-harnesses-from-the-diagram-ait).

The example project holds no engineering values: no currents, masses or limits. The rules that need them are *not checked*.

## The flatsat project

The subfolder [`src/hds/examples/flatsat`](../src/hds/examples/flatsat) is a complete, finished project: a flatsat (the engineering models of the spacecraft units on one table) with its EGSE bench. The example project above shows work in progress; this one shows the end state. Every planned link is built as a harness, and the whole project checks clean: no error, no open warning and no release blocker in any harness, every interface done, every requirement traced and the mass complete. It shows every feature of the tool: each key that a sidecar, a config file, `config/types.json` and the block diagram can hold is in it, and each command and menu entry has a file of it to work on. All data is EXAMPLE: the units, parts, ratings, masses, ICDs and requirements are fictitious. Use it to see what each output looks like when a project is done, and as a pattern for your own project.

Each element of it can be made in the Workbench. [`docs/example_coverage.csv`](example_coverage.csv) lists every element of the tool (a key of a file, a command, a menu entry), the file of the flatsat that shows it, the way to make it in the Workbench and the command that makes or uses it. A test fails when the tool gets an element that the flatsat does not show, or when an example holds an element that the list does not name with a way to make it.

The names in it (OBC, CAN bus, SpaceWire, `Bench`, `ferrule`) are only examples. Each block type, interface type, harness kind and pin termination that the flatsat adds is an entry of its own `config/types.json`; your project adds its own in the same way (see [Your own types](BLOCKS_FORMAT.md#your-own-types)).

| File | Contents |
| --- | --- |
| `system.blocks.yaml` | The block diagram: the subsystem *Flatsat table* with the subsystems *Power* (PCDU), *AOCS* (ADCS, RW1), *Avionics* (TRX, OBC) and *Payload* (CAMERA), each unit a block type of its kind (`obc`, `pcdu`, `adcs`, `wheel`, `radio`, `camera`: with models, in the flight colours, each with its picture) with the model `Flatsat`; the subsystem *EGSE bench* with a solar array simulator (SAS) and a battery simulator (BATSIM) of the own type `simulator`, a breakout box (BOB, type `breakout`), the check-out EGSE (SCOE) and an RF test set (RF-TESTER, type `egse`) and a JTAG probe (JTAG-PROBE, type `lab`). 16 interfaces, IF-1 to IF-16, each with its requirements, of the types `power`, `data`, `rf` and the own types `can`, `spacewire`, `umbilical` and `debug`. Every block and interface has its place and route on the canvas, and the lines are right-angle (`lines: right-angle`). Each block names its device of the library (`library`). The units carry their own fields (part number, supplier, `Power [W]`) and the links their data rates and power. *AOCS* is folded (`folded: true`): the System tab draws it as one box with its links to the outside. The battery line to the PCDU (IF-14) is a redundant pair with the solar array input (IF-12, `redundant_with`). |
| `W101.yml` to `W107.yml` | The flatsat harnesses (kind `Flatsat`): W101 power out A (PCDU `J2` to OBC `J1` and TRX `J1`, IF-1 and IF-2), W102 power out B (PCDU `J3` to ADCS `J1` and RW1 `J1`, IF-3 and IF-4), W103 power to the camera (IF-5), W104 the CAN bus daisy-chained from the OBC through the PCDU (`J5` in, `J6` out) to the ADCS (IF-6 and IF-7; the OBC `J2` is a micro-D with a factory pigtail, `pigtail: MIL-STD-681` in its device entry, so its wires have the colours of their pins: blue, brown, red; the ADCS `J2` has the same pigtail, but W104 splices its leads to the harness wires, `pigtail_splice: true`, so `C2` keeps the colours of the team and the harness sheet prints the lead colours in the columns *Pigtail lead*), W105 RS422 TM/TC from the OBC to the transceiver (IF-8), W106 RS422 wheel data (IF-9) and W107 SpaceWire from the OBC to the camera (IF-10). |
| `W201.yml` to `W207.yml` | The bench cables (the own kind `Bench`, each connector with its label `EGSE ...` in the sidecar): W201 solar array simulator to PCDU `J7` (IF-12) with remote sense: the sense line `SENSE_SA` joins `+SA` in the solder joint `S1` near the PCDU, and two outputs of `S1` (`OUT1`, `OUT2`) feed the two `+SA` contacts 1 and 5 of `J7` (0.75 mm² wires, a 4-way screw terminal, the place of each connector on the canvas); W202 battery simulator to breakout box (IF-13); W203 breakout box to PCDU `J8` (IF-14); W204 and W205 the umbilical from the check-out EGSE to OBC `J5`, split at the bracket on the table edge by the inline pair W204 `P2` to W205 `J1` (both implement IF-15; the one GND pin of the SCOE feeds both GND pins of the bracket, `shared: true`; the shields land on a pin at the far ends); W206 JTAG probe to OBC `DBG` (IF-16): a 9-way ribbon with the own termination `IDC`, the three grounds of the probe joined in the crimp splice `SP1`, and two waivers of `part-unapproved` (the ribbon is `lab use only`, the IDC socket is `unverified`), each with the finding it accepted; and W207 the coax from TRX `J3` to the RF test set (IF-11) with a marker sleeve as an accessory. |
| `library/` | The connector library: one device for each block (`OBC.yml`, `PCDU.yml`, ...) with its box connectors, their interface names, ICD fields and pin data. Each harness connector at a box came from it (sidecar `library`), so the rule `library-drift` compares them. Each box connector records its check against the ICD (`checked_by`, `checked_on`, `checked_sha256`). |
| `logo/example-logo.png` | An invented placeholder logo (the face of a round connector and the words *EXAMPLE* and *PLACEHOLDER LOGO*), never a real logo: each harness shows it in front of the company (**Logo…** in the inspector), on its HTML page and in the title frame of its PDF for print (`export --pdf`). Every harness also has its authors, its revision and the template `din-6771`. |
| `inputs/` | What a team gets from elsewhere: `parts-list.csv` (the parts list; `config/parts.json` is its import), `materials-list.ods` (the team's materials list: four generic parts `FS-GEN-*` without a part number, marked in its column `Default`; its column `Remark` is one that the import names as left out), `W104-icd.csv` (the CAN wire list with the team names `CANH` and `CANL`, for **Check against ICD…**), `BOB-pinout.csv` (the pin table of the breakout box, for **Import table…** of the devices), `OBC-board.net` (a KiCad netlist of the OBC board, its test points left out by `library.json`) and `tool-format/` (a bench lead of the AIT team's own WireViz tool with its templates file, for **File > Open…**). |
| `config/` | The config of the project. `derating.json` and `segregation.json` hold the values of the profile `ecss-q-st-30-11c` of the other examples, plus values that the flatsat adds and marks as fictitious in `_sources` (an ampacity table, the temperature derating, the highest ambient temperature, the largest voltage drop) and the pairs of roles and levels that it keeps apart. `emc.json` names the shielded signals and the EMC classes `PWR`, `DATA` and `RF` that stay apart. `parts.json` holds 38 parts with ratings and masses, imported from `inputs/parts-list.csv` (two of them not approved for flight: the ribbon and the IDC socket of the bench), and the four generic parts of `inputs/materials-list.ods` (with `generic_without_part_number: true`), `colours.json` the colour code, `naming.json` a signal map, a role map and how the devices write their names (`line_ends`: `UMB_TM_OUT` pairs with `UMB_TM_IN`; `same_endings` and `prefixes`: the wheel maker's `RS422_TXA` is `TX+`), `plan.json` the label format `mpn_harness_device_connector` (`EX-DS15S-BS [W101:PCDU:J2]`; the default gives the same, because no flatsat connector has a typed label) and the smallest text that the team reads on a printed drawing (`pdf_min_text_mm: 2.0`, rule `pdf-text-size`; each flatsat drawing on A3 has larger text), `library.json` the library folder, the connector the device list leaves out (`DBG`) and the KiCad settings, and `requirements.csv` the requirements `REQ-FS-001` to `REQ-FS-090`. Each value the flatsat adds names its source in `_sources`. |
| `config/types.json` | The own types of the project: the block types of the units (`obc` … `camera`) and `simulator`, `lab` and `breakout` (with their colours and pictures; the shipped `egse` gets the picture `test_rack`), the interface types `can`, `spacewire`, `umbilical` and `debug` (with their line styles), the harness kind `Bench` (a bench cable, not a model) and the pin terminations `IDC` (not crimped) and `ferrule` (crimped: the plan shows the crimp tool of the ferrule). The model `Flatsat` gets a text of its own; the shipped `facility`, `QM`, `analog` and `TVAC` and the own termination `weld` are hidden. The unit types have the fields part number, supplier and `Power [W]` (added up per subsystem); `power` has `Power [W]` added up over the links of each block, and `can`, `spacewire` and `data` their rates. `can`, `data` and `power` list the lines that each link must carry (`lines`). The harnesses have the own fields `Serial number`, `Cable maker` (kind `Flatsat`) and `Mass measured` (kind `Bench`) (`harness_fields`); their sidecars hold the values (`harness.fields`). |
| `config/icons/breakout.svg` | A picture of the team: the breakout box, an SVG line drawing that the block type `breakout` names (`"icon": "breakout.svg"`). See [Pictures of block types](BLOCKS_FORMAT.md#pictures-of-block-types). |
| `config/kinds/Bench/plan.json` | The kind folder of `Bench`: a bench cable takes the label written in its sidecar, its MPN and the signals it leaves open on purpose (`label_format: "{label} ({mpn}) {no}"`, `label_not_connected: ["SHIELD"]`: `EGSE W204/SCOE/J1 (EX-DS25P-BS) no SHIELD`, where the shield lands on the far end only) over the base `plan.json`, the short name of an open signal ground (`label_not_connected_roles: {"signal_ground": "SGND"}`, the default written out) and the same `pdf_min_text_mm`, and its plans have their own cover. The keys it leaves out (the release blockers, the notes, the `change_version`) come from the base `plan.json` (since 6.48.0). |

What the project shows:

| Command | Result |
| --- | --- |
| `blocks check flatsat` | No error, no warning; library links checked; requirement IDs checked. |
| `blocks verify flatsat` | 16 planned interfaces, 14 harnesses; 16 done and 0 open; 0 findings. The code is `0`. IF-15 is done by `W204.yml, W205.yml (SCOE J1 - OBC J5)`, the two halves of the umbilical. |
| `drc --project flatsat --release` | Each of the 14 harnesses: 0 errors, 0 open warnings, 0 release blockers; W206 waives its two lab-only parts. The mass of the project is 787.15 g, complete. The code is `0`. |
| `wires --project flatsat --trace trace.csv` | The 14 requirements, each traced to blocks and interfaces of `system.blocks.yaml` and to the harnesses, connectors and wires that name it; none unknown, none untraced. |
| `export W104.yml --config config -o out --release` | The diagram, the BOM, the harness plan (with the sheets *Budget* and *Requirements*), the rule report and the provenance file. The plan verifies. |
| `export W101.yml --config config -o out --pdf` | Also `out/W101.pdf` for the cable maker: an A3 landscape sheet with the WireViz drawing and its 4 BOM rows under it (on a second page when the Graphviz of your system draws the picture too large to leave room for them), each page with the title frame (title, part number `W101`, revision `A, 2026-12-15`, label, kind `Flatsat (flatsat harness)`, the fields *Serial number* and *Cable maker*, the Git revision, the logo and *EXAMPLE Flatsat Team*, page *1 of 1*, and the height of the drawing's text as it prints, `drawing text 4.6 mm`). Its text is in the embedded Inter fonts, so it prints the same on every computer. `--paper A4` makes the same on A4, the BOM on a second page. |
| `export --project flatsat -o out` | The 14 harnesses exported into `out/`, one line each. Run again, each line says `current, skipped`. |
| `export W201.yml --config config -o out --overview-pdf` | The outputs of `export` and `W201.overview.pdf`: one A3 page with `SAS_OUT` on the left (on the inputs of the solder joint `S1`), `S1` in the middle and `PCDU_J7` on the right; `2 x power` (`+SA, SENSE_SA`) into `S1` and `2 x power` (`+SA`) out of it in red, `1 x return` (`RTN_SA`) straight through in black; the item numbers of *used Connectors* and the pin faces (`PCDU_J7`: `Mating face, pin side`; the screw terminal `SAS_OUT` reads *Insert not known*). The plan names the PDF in H7 of its harness sheet. In the Workbench: **View > Connection overview**, or tick **Connection overview (PDF)** in **File > Export…**. |
| `export W201.yml --config config -o out --labels` | The outputs of `export` and `W201.labels.csv` for a label printer: 13 rows with the columns `Harness, Item, Kind, End, At, Label, Count`, the harness label `W201 (EXAMPLE)`, the two connector labels in the pattern of the Bench kind (`EGSE W201/PCDU/J7 (EX-DS09P-BS)`) and both ends of each wire (`W201-W1-1` at `SAS_OUT.1` and at `S1.IN1`), the text of the *Labels* sheet of the plan. In the Workbench: tick **Label list (.csv)** in **File > Export…**. |
| **File > Project report…** | One `.ods` file with every sheet; the status shows 14 harnesses without a blocker. |
| `verify W104.yml --against inputs/W104-icd.csv --config config` | The four team names are renamed (`CANH -> CAN_H`); the harness matches the ICD. |
| `library import-kicad inputs/OBC-board.net --config config --list` | Six connectors ticked; the test points `J9` start unticked (`exclude_footprints`). |
| `python tools/flatsat_example.py --check` | The files of the example are made again and are the same, byte for byte. The script keeps the many files consistent when the example changes; each element is still one that the Workbench makes. |
| **File > Block diagram…** | Every line solid with **Show** *All models* or `Flatsat`; the ends show the box connectors. |

Some rules stay *not checked* in a clean harness, and the rule report says why. They need data that no single harness holds, or a value that a connector does not have:

- `mate-mismatch` and `connector-manufacturer`: the mating connector is on the box, outside the harness.
- `emc-class-split`, `bundle-separation`, `multipactor` and `thermal-analysis`: they compare all harnesses between two units, or need routing, RF or thermal analyses outside the tool.
- `power-return-adjacent` (W107, W207), `connector-voltage` and `wire-voltage` (W207): the SpaceWire and RF connectors have no power, return or ground pin, and an RF level is no voltage.
- `power-return-short` (W104 to W107, W204 to W207): no wired pin of these harnesses has the role `power`, so no net is checked for a short of power to return.

`voltage-drop` and `bundle-current` pass, and the report lists two *notes on the method* beside them: each wire is judged alone (the return wire is not added), and the factor L of a partially loaded bundle is not applied (the conservative check).

W201 waives one warning on purpose: `wire-signal-mismatch` on the joint `S1`, where the remote sense line `SENSE_SA` joins `+SA` (the names of a net through a joint are compared, and these two differ by design).

Every pin states its current (the signal currents are fictitious too), every wire end its strip length and every part its mass, so no value is left to fill in for manufacture in the Workbench. The sheet *Cover* takes the document number, release, company and contact from `config/plan.json` (the Bench harnesses from `config/kinds/Bench/plan.json`, with their own document numbers `FS-EGSE-<harness>-<revision>`), and each sheet `CON_` takes the type and gender of the box connector from the library device (`box_type`, `box_gender`). Only the *Location* on the sheet *Workmanship* of three harnesses reads *to fill in* (W104 the pigtail splices at `ADCS_J2`, W201 the joint `S1`, W206 the splice `SP1`): WireViz holds no place along the harness, so it is written by hand on the printed plan (`drc --project flatsat --to-fill-in` ends with `0 values to fill in; 3 values only on the printed plan`).

To try a change, copy the project (**File > Open example…**, `flatsat/`) and change the copy: for example raise a current in `W203.meta.yaml` above the derating of its contact, rename a type with `types rename`, or delete `W106.yml` and see IF-9 open in the block diagram.

## Use an example

In the Workbench:

1. Click **File > Open example…**.
2. Select an example. Click **Choose…** and select an empty folder.
3. Click **Copy and open**. The Workbench copies the `.yml` file, its sidecar and the folder `config` into the folder. Then it opens the copy, and the rules use the copied folder `config`. For an example project (`flatsat/` or `project/`), it copies every file of the project (with its subfolders `config/` and `library/`) and opens its block diagram.

The Workbench never writes over a file. If the folder holds a file with the same name and other contents, the copy stops.

On the command line:

1. Copy the folder `src/hds/examples` of the repository, or use a folder that **File > Open example…** wrote. Go to that folder.
2. To check the rules, type `harness-design-studio drc power_lead.yml --config config`.
3. To write every output into a folder, type `harness-design-studio export power_lead.yml --config config -o out`.
4. To open the example in the Workbench, type `harness-design-studio gui power_lead.yml`. The Workbench uses the folder `config` next to the harness; **Design > Config and parts…** shows it.

Two exports of the same example give the same bytes. The tests of the repository check this. To see whether the outputs in `out` are still current, type `harness-design-studio export power_lead.yml --config config -o out --check`.

To see what changed in an example, copy it, change the copy, then type `harness-design-studio diff power_lead.yml copy.yml`.

## Every command and its Workbench entry

Each command of [the command line](CLI.md) has an entry in the Workbench, or a reason.

| Command | What it does | Workbench entry | Example |
| --- | --- | --- | --- |
| `render` | Makes the diagram, the BOM and the HTML page with WireViz. | **File > Export…** writes the SVG, PNG, HTML and BOM files. The **Preview** tab shows the diagram. | `power_lead.yml` |
| `drc` | Checks the design rules. With `--project DIR`, it prints the status table of a folder: errors, warnings, rules not checked, release blockers and whether the outputs are current, for each harness. | **Design > Check ECSS rules** (Ctrl+R). Click **Waive…** to add a waiver. **File > Project report…** writes the status table of a folder as the sheet *Status* of one `.ods` file, with the other project tables. | `power_lead.yml`, `waived_lead.yml` |
| `plan` | Writes the harness plan (`.ods`) and verifies it. With `--retest`, lists the tests to repeat after a change. | **File > Export…** writes the plan and verifies it. **File > Retest list…** writes the retest list. | `splice_ground.yml` |
| `export` | Writes the diagram, the BOM, the plan, the rule report and the provenance file. With `--check`, it tells whether the outputs in the folder are current. | **File > Export…**. When you choose a folder, the window tells whether its outputs are current. | `power_lead.yml` |
| `config` | Makes a config folder, writes the opt-in profile, or sets and unsets one key (`--set`, `--unset`), also in the folder of one harness kind (`config config/kinds/Bench --set ...`). | **Design > Config and parts…**: **Use folder**, **Write profile** (with the profile list), and **Set** and **Unset** for one key; **For harness kind** chooses the kind folder. The Workbench has no entry for `--reviewed`: review the files, then set the key `placeholder` of each file to `false` with **Set**. | `config/derating.json` |
| `import-parts` | Merges a parts list into `config/parts.json`. | **Design > Config and parts…**: **Import parts…**. **Parts list…** there adds, changes or removes one part and has no command. | `config/parts.json` |
| `wires` | Imports or exports the wire list. With `--config`, the import renames signals with the signal map of `naming.json`. With `--project DIR`, it writes the connection list of a folder: the box pins that its harnesses reach, and each box pin that two of them claim; the `.ods` export and `--format json` add the interfaces between devices (device to device, by interface name and harness) and the box pins with their pin data, ICD fields and traced far ends. | The **Wires** tab: paste rows (Ctrl+V) to import them, copy rows (Ctrl+C) to export them. A paste uses the signal map of the config folder that you chose in **Design > Config and parts…**. **File > Project report…** writes the connection list, the interfaces and the box pins of a folder (the sheets of the `.ods` export) and the trace matrix of `--trace`. `--since` has no entry: it compares with a Git revision. Type the command. | `signal_pair.yml` |
| `schema` | Writes the JSON Schemas of the sidecar and the config files, and a settings file for VS Code. | The Workbench has no entry: the schemas are for a text editor. Type the command. | `config/naming.json` |
| `diff` | Lists what changed between two harnesses and their sidecars, also against a Git revision. With `--project DIR --rev REV`, lists what changed in the whole project since the revision. | **File > Changes in the project since…** is `diff --project DIR --rev REV`. **File > Compare with file…** compares the open harness with another version of it (`diff OLD NEW`). Both take harness `.yml` files only: a sidecar, `system.blocks.yaml` or another YAML file without a harness is refused with code `2`. | `power_lead.yml` |
| `verify` | Checks the harness against an ICD wire list or a KiCad netlist: missing, crossed, miswired, extra and duplicated wires, and other signal names. | **Design > Check against ICD…**: choose the ICD file; the window lists the same differences, and **Copy** gives the report of the command. To try it, export the wire list of an example with `wires --export`, change a row and verify against it. | `power_lead.yml` |
| `changes` | Lists the change register of a harness (text or JSON, with the next version), adds a row with the next version of `plan.json` `change_version` (writes only the sidecar, the old one kept as `.bak`), or prints the text that Suggest from Git… proposes. | **Design > Change register…**: the table lists the rows; **Add change** adds one; **Suggest from Git…** proposes its text. Rows are changed and removed in the window, where undo exists. | `flatsat/W201.yml` |
| `library` | Lists the entries of a connector library, adds a library connector to a harness, or saves a connector of a harness to the library. | **Insert > Connector library…**: the search box (name or part number), the column Kind, **Add to harness** (a connector or a cable) and **Save selection**. **Insert > Devices…** for the devices (`devices`, `add-device`, `import-device`, `import-kicad`). In the connector library window, **Update from library** is `update` and **Update harnesses of the project…** is `update --project`; the *Used in* line under the preview is `used`. | `power_lead.yml` |
| `parts` | `parts replace OLD NEW --project DIR` replaces a part number (a generic part of the materials list) by the actual part in every harness of the project: the change list per harness first (`--dry-run` stops there), then each harness once with its `.bak`; a file that cannot be written is named and not touched. | **Design > Parts of the project…**: choose the row, pick or type the actual part, **Replace…**. | `flatsat/W104.yml` |
| `import-tool` | Imports a harness file of the tool format (`pinlevel`, `pinfunction`, parts through anchors of a templates folder) as a pure WireViz `.yml` file with its sidecar; several files or a folder go into one output folder, with a summary. Over a harness that is there, the HDS data of its sidecar is kept and the change list comes first (`--dry-run`, `--replace-sidecar`). `library import-templates` writes the part templates of that tool to the library. | **File > Import > Harness from the tool format…** (the result opens as a new harness that is not saved) and **File > Import > Part templates into the library…**. | No example: the input is the file of another tool. See [the tool format](CLI.md#the-tool-format). |
| `blocks` | Checks, lists, draws, verifies and compares the block diagram of a project (`system.blocks.yaml`): blocks, subsystems and the interfaces between blocks; `verify` compares the harnesses of the folder with the planned interfaces; `diff --since` lists the changes since a Git revision; `rename` renames a block and the `mates_device` values that name it; `propose` proposes which links not built yet go together into one harness (`--create` writes them). | **File > Block diagram…** shows the diagram on the System tab, where you draw and use it: **Check** there shows `check` and `verify`; in the **Diagram** menu, **Export picture…** writes what `export` writes, **Export subsystem picture…** what `export --subsystem` writes and **Export list…** what `list --export` writes, **Export picture with changes marked…** what `export --mark-changes` writes, **Export picture…** with a **Highlight** on what `export --highlight` writes, **Import list…** what `import-list` does, **New harnesses…** what `new-harness` does (with no link selected: `new-harness --not-built`) and **Propose harnesses…** what `propose` shows (**Create n** is `propose --create`, **Export…** writes the text or JSON of `propose`). **File > Project report…** writes the result of `verify` as the sheets *Planned interfaces* and *Diagram findings*. `diff` has no entry: it compares with a Git revision. Type the command. `rename` is the **Name** field of a block on the System tab: a window lists the sidecars that follow. | `system.blocks.yaml`, `project/system.blocks.yaml` |
| `rename-connector` | Renames a connector of a harness, and each `mates_connector` of the other sidecars of the folder that names it (the other half of an inline pair). | **Name** of a connector in the Inspector: a window lists the sidecars that follow, which change when you save the harness. | `flatsat/W204.yml` (its connector P2 mates J1 of W205.yml) |
| `rename-signal` | Renames a signal (each pin label and wire label that is `OLD`, case and all) in every harness of a folder: the places per harness first (`--dry-run` stops there), the case twins and the config files and library entries that name it listed and not changed; a name that is a signal of such a harness already stops it, a name that is a signal of another harness is listed (they become one signal); then the harnesses as one step, each with its `.bak`. | **Edit > Rename signal…**: the selected pin or wire gives the name; **List places**, then **Rename** (the open harness changes in one undo step). | `flatsat/W202.yml` (its pin label +BAT goes on in W203.yml) |
| `types` | Lists, adds, renames and removes the block types, models, interface types, harness kinds, pin terminations and pigtail colour codes of a project (`config/types.json`); a rename or a removal goes through the block diagram, the sidecars and the kind folders. | **Design > Types of the project…** (the same entry is in the **Diagram** menu while the System tab shows): **Add…**, **Edit…**, **Rename…** and **Remove…**. **Edit…** of an entry sets its **Picture** (`picture`), the **Lines it must carry** (`lines`), the colours of a pigtail colour code (`code`) and **Takes a box connector alone** (`kind-alone`); **Fields…** of a block type or an interface type is `field`, `field-rename` and `field-remove` (the fields of the harness kinds have no command); **Set prefix** next to **New solder joints start with** and **New splices start with** is `joint-prefix` and `splice-prefix`. | `project/system.blocks.yaml` |
| `standard` | Saves the config folder of a project as a team standard, lists the standards and applies one to a config folder (a new project starts from it; files that the project changed stay unless `--replace`). | **Design > Team standards…**: **Save this config as standard…**, **Apply to this config…**, **Change folder…**. | `project/config/plan.json` |
| `gui` | Opens the Workbench. | This command starts the Workbench. | `power_lead.yml` |

## Every Workbench entry and its command

Each menu entry of the Workbench has a command, or a reason.

| Workbench entry | Command |
| --- | --- |
| **File > New…** | No command: the command line does not edit a harness. Write the `.yml` file in a text editor, and the harness kind into its sidecar (`harness.kind`). |
| **File > Open…** | No command: each command reads the `.yml` file that you give it. |
| **File > Open example…** | No command: copy an example and its `config` folder from the folder of the examples (see [The examples](#the-examples)). |
| **File > Open recent** | No command: give the file name to the command. |
| **File > Import** | `import-tool`, `library import-templates` (the two entries below). |
| **File > Import > Harness from the tool format…** | `import-tool`. The Workbench opens the result as a new harness that is not saved (over a harness that is there: the change list, then the import as one undo step with the HDS data kept); several files chosen at once go into a folder, with one summary. |
| **File > Import > Part templates into the library…** | `library import-templates` |
| **File > Block diagram…** | `blocks check`, `blocks list`, `blocks export` and `blocks verify` on the folder of the open harness. Drawing on the System tab has no command: edit the diagram file in a text editor. |
| **File > Close** | No command: a command reads its file and stops; nothing stays open. |
| **File > Save** | No command: the command line does not edit a harness. `wires --import` saves the file that it changes. |
| **File > Save as…** | No command: copy the `.yml` file and its sidecar. |
| **File > Export…** | `export`; the tick **Connection overview (PDF)** is `export --overview-pdf`, the tick **Label list (.csv)** is `export --labels` |
| **File > Export project…** | `export --project DIR` (the harnesses that are not current); `export --project DIR --all` when you tick every one; the ticks **PDF for print**, **Connection overview (PDF)** and **Label list (.csv)** are `export --project DIR --pdf`, `export --project DIR --overview-pdf` and `export --project DIR --labels` (their papers: `export --project DIR --overview-pdf --paper A2`) |
| **File > Project report…** | `drc --project DIR --export FILE.ods`, `wires --project DIR --export FILE.ods`, `wires --project DIR --trace FILE` and `blocks verify DIR`, in one spreadsheet file with a sheet *Report* first. |
| **File > Retest list…** | `plan FILE --retest` (the tests to repeat after a change; **Choose…** for another plan is `plan FILE --retest --plan PLAN`) |
| **File > Changes in the project since…** | `diff --project DIR --rev REV` (the harnesses, the block diagram and the change register rows added since a Git tag); **Export…** is `diff --project DIR --rev REV --export FILE` |
| **File > Compare with file…** | `diff OLD NEW` (the open harness, with its unsaved changes, as OLD; the file dialog offers harness files only; **Copy** gives the report of the command) |
| **File > Quit** | No command: a command stops when it is done. |
| **Edit > Undo** | No command: the command line does not edit a harness. |
| **Edit > Redo** | No command: the command line does not edit a harness. |
| **Edit > Cut** | No command: the command line does not edit a harness. |
| **Edit > Copy** | No command: the command line has no selection. Copy the connectors in the `.yml` file in a text editor. |
| **Edit > Paste** | No command: the command line does not edit a harness. |
| **Edit > Delete** | No command: the command line does not edit a harness. |
| **Edit > Select all** | No command: the command line has no selection. |
| **Edit > Find…** | No command: search the `.yml` file in a text editor; on the System tab, `blocks list` lists the blocks and links. |
| **Edit > Go to…** | No command: it opens a harness, block, link or requirement ID of the project by its name; `ls *.yml`, `blocks list` and `wires --project DIR --trace FILE` list them. |
| **Edit > Rename signal…** | `rename-signal OLD NEW --project DIR` (**List places** is `rename-signal OLD NEW --project DIR --dry-run`) |
| **Edit > Next connector** | No command: Tab on the Harness canvas selects the next connector, splice or joint (near end, splices and joints, far end); the arrow keys move the selection (saved in the sidecar `layout`, as a drag does). |
| **Edit > Previous connector** | No command: Shift+Tab on the Harness canvas selects the block before. |
| **Edit > Preferences…** | No command: the preferences belong to the Workbench on this computer (colour scheme, text size, your name, folders); a project and its exported files never depend on them. |
| **Insert > Add connector** | No command: add the connector to the `.yml` file in a text editor. |
| **Insert > Add splice** | No command: add the splice to the `.yml` file in a text editor. |
| **Insert > Add solder joint…** | No command: the command line does not edit a harness. |
| **Insert > Connector library…** | `library` |
| **Insert > Devices…** | `library devices`, `library add-device`, `library import-device` (a CSV or ODS table), `library import-kicad` (a KiCad netlist) |
| **Insert > Save as device…** | `library import-device` writes a device from a table with the same columns (box side, part, ICD, pin signal, role and current). |
| **Insert > Wire** | `wires --import` adds the wires of a wire list. |
| **Insert > Connect by signal names…** | `wires --import` adds the wires of a wire list. The command does not compare signal names. |
| **Insert > Connect pins…** | `wires --import` adds the wires of a wire list, one row for each wire. The command does not expand lists or ranges of pins. |
| **Insert > Split wire at a splice** | No command: add the splice and the second wire to the `.yml` file in a text editor. |
| **Insert > Group into one cable** | No command: the command line does not edit a harness. |
| **Insert > Group into a bundle** | No command: the command line does not edit a harness. |
| **Insert > Ungroup cable** | No command: the command line does not edit a harness. |
| **View > System** | `blocks list`, `blocks check` and `blocks export` read the block diagram of a folder; the command line has no tabs. |
| **View > Harness** | No command: the command line draws no canvas. |
| **View > Wires** | `wires FILE --export LIST.csv` writes the wires as a wire list. |
| **View > Pin matrix** | `plan` writes the harness plan; its sheet *Pin matrix* has the same rows. |
| **View > Preview** | `render` writes the WireViz diagram. |
| **View > Connection overview** | `export --overview-pdf` writes the same overview as a PDF page, with the pin faces. |
| **View > Zoom in** | No command: the command line draws no canvas (`render` writes the diagram). |
| **View > Zoom out** | No command: the command line draws no canvas. |
| **View > Fit to window** | No command: the command line draws no canvas. |
| **View > Arrange blocks** | No command: the command line draws no canvas (`export --overview-pdf` places its boxes in the same columns). |
| **Design > Check ECSS rules** | `drc` |
| **Design > Check against ICD…** | `verify --against` |
| **Design > Config and parts…** | `config`, `import-parts` |
| **Design > Types of the project…** | `types list`, `types add`, `types rename`, `types remove`, `types picture`, `types lines`, `types code`, `types kind-alone`, `types field`, `types field-rename`, `types field-remove`, `types joint-prefix`, `types splice-prefix` |
| **Design > Team standards…** | `standard list`, `standard save`, `standard apply` |
| **Design > Requirements…** | No command: it writes config/requirements.csv, which `config DIR` checks and `wires --project --trace` lists. |
| **Design > Parts of the project…** | `wires --project DIR --parts FILE` writes the same list; `parts replace OLD NEW --project DIR` replaces a part number in all harnesses. |
| **Design > Change register…** | `changes FILE` lists the rows (`changes FILE --json` as JSON), `changes FILE --add --text TEXT` adds a row (**Add change**) and `changes FILE --suggest REV` prints the text of **Suggest from Git…**. Rows are changed and removed only in the window. `plan` and `export` print the register (sheet *Change_Register*, *Cover*, the PDF title frame) and `diff` compares it. |
| **Help > Find command…** | No command: it finds a menu entry of the Workbench by its name; `--help` lists the commands. |
| **Help > User manual** | No command: read [Quick start](QUICK_START.md) and [Getting started](GETTING_STARTED.md) (`F1` opens the part about the tab or window you are in). |
| **Help > Example and manual on the start card** | No command: it shows the row **Open example…** and **User manual** of the start card again after **Hide** (or hides it). |
| **Help > About** | `--version` |

The **Diagram** menu holds the actions of the block diagram while the System tab shows. Their commands are in the row `blocks` of [Every command and its Workbench entry](#every-command-and-its-workbench-entry).
