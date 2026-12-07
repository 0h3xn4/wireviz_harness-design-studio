# See what the tool assumes

This page is for the person who must know what the tool takes as given when it makes a number. It tells you how to see the values that the tool reads from your project and the choices that are in the tool. It also tells you the source of each one. Use it before you use a result, and in a review when someone asks *why is this number what it is?*

**Example** (practice project): `harness-design-studio new practice --template lengths-to-the-face` makes a finished example of a selectable model: the length model `path_loops_allowance_twist` with an EXAMPLE cut allowance (0.03 m) and take-up of twisting (0.02), which `settings practice` lists with where each value comes from.

## Contents

- [Before you start](#before-you-start)
- [1. List the settings and the assumptions](#1-list-the-settings-and-the-assumptions)
- [2. Read a line](#2-read-a-line)
- [3. Change a setting](#3-change-a-setting)
- [4. Use the data in a spreadsheet or a script](#4-use-the-data-in-a-spreadsheet-or-a-script)
- [5. Put the same text into the files you edit by hand (optional)](#5-put-the-same-text-into-the-files-you-edit-by-hand-optional)
- [Choose how a number is made](#choose-how-a-number-is-made)
- [What the electrical checks assume](#what-the-electrical-checks-assume)
- [What names and ports assume](#what-names-and-ports-assume)
- [What format 5 assumes](#what-format-5-assumes)
- [Common mistakes](#common-mistakes)

## Before you start

- A **setting** is a value that a result depends on and that you can select. Most settings are in `config/*.json` ([the reference](../CONFIG.md)). The choices that were in the program before are in `config/model.json`.
- An **assumption** is something that the tool takes as given when it calculates. An example: the tool counts a power wire two times in the voltage drop. Each assumption has an ID, for example `A-ROUND-TRIP`. The explanation of a number names the assumptions that it uses ([wire sizing](../models/wire-sizing.md)).
- A **definition** is a fixed part of a calculation that is not an engineering choice. An example is the formula of the AWG cross-section.

## 1. List the settings and the assumptions

```
harness-design-studio settings wheel-link
```

The output has three parts:

1. each setting with its value;
2. the assumptions of the tool (*Assumptions built into the tool*);
3. the fixed definitions (*Fixed definitions (not engineering choices)*).

In the editor, **Help > Assumptions…** shows the same text in the window **What the tool assumes**. The text is read-only, and you can select it. The first line tells how to change a setting. The button **Change settings…** opens **Settings > All settings** (since 5.2.0), where each setting has a field ([section 3](#3-change-a-setting)). **Close** closes the window.

## 2. Read a line

This line comes from `settings practice` in the practice project of the Example:

```
  bundle_derating = 0.8   [set by the project (placeholder: not reviewed)]
      Bundle derating factor. One factor K for the wires of a bundle. Used by: wire sizing, wire current check. Source: the engineer, from the program's standard (placeholder until reviewed).
```

- **The value** and its unit. If a value is not set, the line says *not set* and tells what stays undecided or excluded until you set it.
- **Where the value comes from:**
  - *set by the project*: a file of the project has the value. The line adds *placeholder: not reviewed* while the file has this mark.
  - *the tool's own default*: the behaviour of the tool before the setting existed. If you do not set the value, no number changes.
  - *not set*.
- **Used by** tells what depends on the value. **Source** tells who decides it, or the clause that it comes from when a standard profile supplied it.
- In the second part, each assumption lists the settings that it uses, with their values. For example, `A-SERVICE-LOOP` shows the `service_loop_m` of your project and the number of loops.
- **The tool shows a wire gauge with its cross-section.** When the screen or an explanation names a gauge, the cross-section follows it: `24 AWG (0.205 mm²)`. It has three significant digits: `40 AWG (0.00501 mm²)`, `16 AWG (1.31 mm²)`. In a table of ampacities, it is `AWG 24 (0.205 mm²): 2.0`.
  - The cross-section is that of a solid round conductor with the AWG diameter (the definition `D-AWG`). The voltage drop uses the same value.
  - It is for reading only. The files that the tool writes (the drawings, the lists, the workbook, the design rule report) keep the gauge without the cross-section. The values that you type and the files that you edit use the gauge number only.

## 3. Change a setting

**In the editor (since 5.2.0):**

1. Open **Settings > All settings**. The page has one row for each setting, below a heading for each file (`config/naming.json`, `config/model.json` ...). The settings of the harness plans are at the end.
2. To find a setting, type a part of its name or key in **Find a setting** at the top, for example `pair` or `naming.wire`.
3. Type the value in the field of the row. Then press **Enter**, or leave the field. A choice and a yes-or-no setting have a list. The first item of the list is the default of the tool.

Each change is one step. **Edit > Undo** removes it.

- **A row** shows the name and the unit, a field for the value, and the range below it. It also shows where the value comes from: *Set by the project*, *The tool's own default* or *Not set*. To see what the setting does and what uses it, put the pointer on the name.
- **If the tool refuses a value**, the value stays in the field, with the reason below it. Nothing changes. Correct the value, or press **Reset**.
- **Reset** removes the value from the file. The default of the tool applies again.
- **A setting with a place of its own** shows its value and a link: **Change in Engineering values…**, **Change in Settings > Project**, **Change in Wire colours…** or **Change in Settings > Harness plan**. The link opens that place at the value. You change these settings only there.
- **If a release froze a value**, its field is off. The line below it gives the reason.

**On the command line:**

```
harness-design-studio settings wheel-link --set model.service_loops_per_wire=0
```

```
model.service_loops_per_wire = 0
1 value(s) set.
```

`--set FILE.KEY=VALUE` changes one setting. Since 5.2.0, it accepts each setting of the list, and also the three settings of the harness plans (`harness_plan.colour_rule`, `harness_plan.colour_codes`, `harness_plan.notes`; [export the harness plans](export-the-harness-plans.md)).

- **The value.** Write it as JSON (a number, `true`, a list, a table), or as text as you type it in a field:
  - a word (`spread`);
  - `yes` or `no`;
  - names with commas between them (`project, harness_id, title`);
  - pairs (`+ -, P N` or `TX=RX`);
  - a table (`TXP: TX+, TXN: TX-`).

  A pattern with braces is also text: `naming.harness='H{n:03d}'`.
- **A value from a file.** `--set FILE.KEY=@PATH` reads the value as JSON from the file `PATH`. Use it for a long table or a colour code. To write a value that starts with `@`, write `@@`.
- **Back to the default.** `--unset FILE.KEY` removes the value from the file. The default of the tool applies again. The output gives the default, for example `model.mass_model = not set (the tool's default: connectors_and_wires)`.
- **More than one value.** Repeat `--set` and `--unset`. The command checks all values and sets them as one step.
- **The check.** The command checks each value against the range of its setting.
  - It refuses a name pattern that Generate cannot use, and gives the reason ([naming and title block](naming-and-title-block.md#1-name-patterns-confignamingjson)).
  - It refuses a value that a release froze.
  - If it refuses one value, **nothing changes**, and the exit code is 1. For example: `error: config/model.json: service_loops_per_wire must be a whole number from 0 to 4.` and `Nothing was changed.`
- **The output.** One line for each value, as the file keeps it, then the count. If the value is set already, the line says `(already set)`.

A change of a setting changes a result by the rule of the setting. The explanation of the number tells you so: `explain wheel-link W001-001` shows *0 × service loop*. Generate again to apply the change to the harnesses. You can also change the values of the engineering files in the editor ([fill in the engineering values](fill-in-engineering-values.md)).

## 4. Use the data in a spreadsheet or a script

`harness-design-studio settings wheel-link --json` prints the same information as data:

- for each setting: its ID, label, unit, value, origin, default, what it does, what uses it, its source and its range;
- the settings of the harness plans, under the key `plan` (since 5.2.0);
- for each assumption: the IDs of its settings.

To keep the settings with a result, run `harness-design-studio export-data wheel-link --out FOLDER`. It writes them as `settings.json` and `settings.csv` next to all tables of the design. It also writes the configuration files as the tool used them ([export the data](export-the-data.md)).

## 5. Put the same text into the files you edit by hand (optional)

JSON has no comments. Thus `config/derating.json` shows a number but not its unit, range or source. Run:

```
harness-design-studio settings wheel-link --annotate
```

```
Comments written to config/derating.json, config/emc.json, config/generation.json, config/model.json, config/naming.json, config/segmentation.json, config/segregation.json, config/titleblock.json.
```

Each config file of the project then gets a top-level key `_about`. For each setting, it gives the unit, the range, the source of the number, what uses it, its default and its assumption. This is the text of [section 2](#2-read-a-line), next to the value, in the editor that you use.

- `--no-annotate` removes the text again.
- The text is off until you ask for it. `new --annotate-config` starts a project with it.
- The text is only a comment. It is not a setting. It does not change a number or a written file. A project with the text has the same model hash as a project without it.
- `validate` and `config` give a warning when the text in a file is out of date. `--annotate` updates it.
- In the editor, the tooltip of each value box in the **Engineering values** window shows the range and the source.

Details: [`CONFIG.md`](../CONFIG.md#comments-in-the-files-about).

## Choose how a number is made

You can make some numbers in more than one way. `config/model.json` holds these choices:

- the bundle basis, the length model, the voltage drop model and the mass model;
- the pin order, the pin fit strategy and the choice of a connector;
- the label format;
- what blocks *Ready to build*;
- the spare contacts and the allowance on the wire in the bill of materials. These two are 0 until you set them.

The default is what the tool did before the setting existed.

To change a choice, use **Settings > All settings**, or `--set` as in [section 3](#3-change-a-setting), for example `settings wheel-link --set model.mass_model=full_bom`. The page [selectable models](../models/selectable-models.md) gives each choice, its equation and its default. `explain` names the model in use.

The choices added in 1.15.0 are all in `config/model.json`. Until you set them, the tool works as before:

| Setting | Values (the default first) | What it changes |
| --- | --- | --- |
| `model.pin_fit_strategy` | `first_fit`, `last_fit`, `spread` | which free pins an interface takes on a connector (`explain DIR CONNECTOR.PIN` names it) |
| `model.connector_choice` | `first_free`, `fewest_spare_pins`, `most_spare_pins` | which connector the tool selects for an interface at a device (`explain DIR CONNECTOR` lists the candidates) |
| `model.label_format` | `standard`, `compact`, `descriptive`, `custom` (with `model.label_wire_template` and `model.label_connector_template`), `harness_device_connector` (`W001:MTQ1:J01`; the format of a new project since 4.1.0) | the text of the labels |
| `model.bom_contact_spare_fraction` | 0 | spare contacts that the bill of materials adds (a fraction of the contacts used, from 0 to 1) |
| `model.bom_wire_allowance_fraction` | 0 | an allowance on the metres of each wire part in the bill of materials (from 0 to 1) |

**Help > Assumptions…** shows them (read-only). Change one on **Settings > All settings** or with `settings DIR --set`, then **Generate** again. The list also has the tolerances of the as-built lengths (`asbuilt_cut_tolerance_mm`, `asbuilt_strip_tolerance_mm`, in `config/generation.json`) and the release gate (`release_requires_asbuilt`, in `config/naming.json`). Refer to [record what was built](record-what-was-built.md).

## What the electrical checks assume

The four design rules of 4.2.0 (*Twisted pairs*, *Shielded signals*, *Signal levels*, *Directions of drawn wires*) add two settings and four assumptions. `settings DIR` and **Help > Assumptions…** list all of them.

| Setting | Default | What it changes |
| --- | --- | --- |
| `segregation.level_pairs_to_separate` | not set | the pairs of level words that a wire, a net or a pair of a connection must not join (`[["28V", "3V3"]]`). While it is not set, the rule *Signal levels* checks nothing and tells you so where a pin has a level. The tool supplies no level word: the words are those of your ICDs. In the editor: the **Engineering values** window (**Design > Engineering values…**), *Signal levels kept apart* (`28V + 3V3`). To set a word that contains `+` or `,`, use `settings DIR --set`. |
| `naming.pair_suffixes` | `+ -`, `P N`, `H L` | the endings that make two signal names a pair where no interface type pairs them (`TX+` and `TX-`, `TXP` and `TXN`, `CANH` and `CANL`). If your team uses names that end in `…H` and `…L` for other signals, remove that pair, for example `settings DIR --set naming.pair_suffixes='[["+", "-"], ["P", "N"]]'`. |

| Assumption | Kind | Summary |
| --- | --- | --- |
| `A-PAIR-NAMES` | setting | Two wires without an interface are a pair when they connect the same two connectors and their signals are a pair. The signals are a pair of an interface type, or they differ only by an ending of `naming.pair_suffixes`. A wire part with two conductors does not twist. |
| `A-SHIELD-BY-TYPE` | built in | A wire of a harness that Generate did not make needs a shield when each interface type that has its signal shields it. A signal of no type needs no shield. |
| `A-LEVEL-WORDS` | setting | Two levels meet when one net, or one pair of a connection without a harness, has device pins of both. The tool compares them as full words, without regard to case and outer spaces. Thus `3V3` and `3.3V` are two different words. |
| `A-DIRECTION-AT-DEVICE` | built in | The directions of a net of drawn wires are those of the device pins that it ends on: the direction of the pin, or else that of its interface types. The tool does not examine a net with a loose end. |

The long texts are on [shield groups and shield ends](../models/shields.md) (the first two) and [the limit of every design rule](../models/rule-limits.md) (the last two).

## What names and ports assume

4.4.0 adds two settings and one assumption. `settings DIR` and **Help > Assumptions…** list all of them.

| Setting | Default | What it changes |
| --- | --- | --- |
| `naming.far_device_names` | `false` | `true`: a pin or port name that names a device (`TTC1_TX+`) belongs to the interface or the connection to that device. Generate gives an interface the port with the name of its far device. The verifier checks it. The pairing of a connection reads the name of the other device from a pin name. In the editor: *Settings > Project*, *Signal names name the far device*. |
| `naming.signal_map` | not set | a table of the signal names of a team and the names of the interface types (`TXP` for `TX+`). `import-pinout` and `import-netlist` apply it, also in a port. The tool supplies no name. In the editor: *Settings > Project*, *Signal map*. |

| Assumption | Kind | Summary |
| --- | --- | --- |
| `A-FAR-DEVICE` | setting | With `naming.far_device_names` on, a name can name a device. It starts with a device ID and `_`, `.` or `-`, or it ends with one of these characters and an ID. The longest ID applies. A name of two devices names neither of them. Off (the default): the tool reads names as in 4.3.0. |

While the setting is on, `explain DIR OBC1-J01.5` lists `A-FAR-DEVICE` under *Rests on*. The long text is on [pin allocation](../models/pin-allocation.md#ports-named-after-the-far-device).

## What format 5 assumes

5.0.0 adds one setting and three assumptions, and changes the text of a fourth assumption. `settings DIR` and **Help > Assumptions…** list all of them.

| Setting | Default | What it changes |
| --- | --- | --- |
| `model.length_reference` | `rear` | the point to which the tool measures a routing segment that ends at a cable connector: `rear` (where the wires leave the connector body or its backshell; the meaning of all lengths before 5.0.0) or `face` (the mating face). A cable connector can have its own value (*Lengths measured to* in the Inspector, or a table of cable ends; [lengths to the face](lengths-to-the-face.md)). In the editor: *Settings > Project*, *Segments are measured to*. |

| Assumption | Kind | Summary |
| --- | --- | --- |
| `A-LENGTH-TO` | setting | A segment goes to the rear of a cable connector unless the project or the connector says the face. At a face end, the tool subtracts the depth of the connector part and of each backshell on it from each wire. The tool does not assume a depth: without a depth, the wire has no length. |
| `A-ONE-SOURCE` | built in | The pin currents of a net describe one source and its loads: the largest current is the sum of the others. The tool does not calculate a net whose currents do not add up (`current_unbalanced`). A net in which an end has no current takes the current of the interface, as before. |
| `A-PARALLEL-SHARE` | built in | Wires between the same two pins, with one gauge and one length, share the current equally. The tool does not calculate parallel wires that are different, or a net whose wires make another loop (`current_not_worked_out`). |

`A-CONTACT-SHARED` keeps its meaning for an interface: its full current against each contact at its ends. It has one more sentence: *A pin that states its own current (format 5) is judged with it instead, and the interface only for its pins at that connector that state none.*

`explain DIR W001-001` lists `A-LENGTH-TO` under *Rests on* for a wire with a length, and names the pin currents that its current comes from. The long texts are on [wire length](../models/wire-length.md) (the face end and the depth) and [the current of a wire](../models/wire-current.md) (the net, the sums and the example).

## Common mistakes

- **You read *the tool's own default* as an approved value.** It is the number that the tool always used, not a number from a standard. You decide if it is correct for your programme. To make it your value, set it.
- **You expect a setting to change a harness immediately.** A setting changes what the next **Generate** makes. The explanations and the checks use it immediately.
- **A key that is not a setting.** `validate` and `config` report a wrong key in `model.json` by name: `nonsense is not a setting of the model`. `settings --set` refuses a wrong key with exit code 2.

Next: [export the data](export-the-data.md), [fill in the engineering values](fill-in-engineering-values.md), [the models](../models/README.md), [the configuration reference](../CONFIG.md)
