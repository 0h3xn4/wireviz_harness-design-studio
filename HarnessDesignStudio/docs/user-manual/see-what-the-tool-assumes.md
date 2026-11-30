# See what the tool assumes

This page shows how to find out what the tool takes for granted when it makes a number: the values it reads from your project, the choices that are built into it, and where each one comes from. Use it before you rely on a result, and in a review when someone asks *why is this number what it is?*

**Example** (practice project): `harness-design-studio new practice --template lengths-to-the-face` makes a finished example of a selectable model: the length model `path_loops_allowance_twist` with an EXAMPLE cut allowance (0.03 m) and take-up of twisting (0.02), which `settings practice` lists with where each value comes from.

## Contents

- [Before you start](#before-you-start)
- [1. List the settings and the assumptions](#1-list-the-settings-and-the-assumptions)
- [2. Read a line](#2-read-a-line)
- [3. Change a setting](#3-change-a-setting)
- [4. Use the data in a spreadsheet or a script](#4-use-the-data-in-a-spreadsheet-or-a-script)
- [5. Put the same text into the files you edit by hand (optional)](#5-put-the-same-text-into-the-files-you-edit-by-hand-optional)
- [What the electrical checks assume](#what-the-electrical-checks-assume)
- [What names and ports assume](#what-names-and-ports-assume)
- [What format 5 assumes](#what-format-5-assumes)
- [Common mistakes](#common-mistakes)

## Before you start

- A **setting** is a value a result depends on that you can choose. Most are in `config/*.json` ([the reference](../CONFIG.md)); the choices that used to be built into the program are in `config/model.json`.
- An **assumption** is something the tool takes for granted when it calculates, for example that a power wire is counted twice in the voltage drop. Each has an ID such as `A-ROUND-TRIP`; the explanation of a number names the ones it rests on ([wire sizing](../models/wire-sizing.md)).
- A **definition** is a fixed part of a calculation that is not an engineering choice, for example the formula of the AWG cross-section.

## 1. List the settings and the assumptions

```
harness-design-studio settings wheel-link
```

The output has three parts: every setting with its value, then the assumptions built into the tool, then the fixed definitions. In the editor, **Help > Assumptions…** opens the same text in a window (read-only, selectable, with a **Close** button). Its first line says how to change a setting. Its button **Change settings…** opens **Settings > All settings** (since 5.2.0), where every setting has a field ([section 3](#3-change-a-setting) below).

## 2. Read a line

```
  bundle_derating = 0.6   [set by the project (placeholder: not reviewed)]
      Bundle derating factor. One factor K for the wires of a bundle. Used by: wire sizing, wire current check. Source: ...
```

- **The value** and its unit. A value that is not set says *not set* and what stays undecided or excluded until it is.
- **Where it comes from.** *Set by the project* (it is in a file of the project; *placeholder: not reviewed* while the file still says so), *the tool's own default* (the behaviour of the tool before the setting existed: no number changes when you leave it), or *not set*.
- **Used by** and **Source**: what depends on it and who decides it, or the clause it comes from when a standard profile supplied it.
- In the second part, each assumption lists the settings that parameterise it with their values, so you see at once that `A-SERVICE-LOOP` is two loops of the `service_loop_m` of your project.
- **A wire gauge is shown with its cross-section.** Wherever the screen or an explanation names a gauge, the cross-section follows it: `24 AWG (0.205 mm²)` (three significant digits: `40 AWG (0.00501 mm²)`, `16 AWG (1.31 mm²)`), and in the table of ampacities `AWG 24 (0.205 mm²): 2.0`. The cross-section is that of a solid round conductor of the AWG diameter (the definition `D-AWG`), the one the voltage drop uses. It is for reading: the files the tool writes (the drawings, the lists, the workbook, the design rule report) keep the plain gauge, and the values you type and the files you edit are the plain number.

## 3. Change a setting

**In the editor (since 5.2.0).** Open **Settings > All settings**. The page has one row for every setting, under a heading for each file (`config/naming.json`, `config/model.json`, …). The settings of the harness plans are at the end.

- **A row** shows the name and unit, a field for the value, where the value comes from (*Set by the project*, *The tool's own default* or *Not set*), and the range under it. Hold the pointer on the name to see what the setting does and what uses it.
- **Change a value.** Type it, then press **Enter** or leave the field. A choice and a yes-or-no setting have a list. The first item of the list is the tool's default. Each change is one step: **Edit > Undo** takes it back.
- **A value that is refused** stays in the field, with the reason under it. Nothing is changed. Correct the value, or press **Reset**.
- **Reset** takes the value out of the file. The tool's own default applies again.
- **A setting with a place of its own** shows its value and a link, for example **Change in Engineering values…**, **Change in Settings > Project** or **Change in Wire colours…**. The link opens that place at the value. These settings are changed only there.
- **A value that a release froze** has its field off. The line under it gives the reason.
- **Find a setting**: type a part of its name or of its key in the field at the top (`pair`, `naming.wire`).

**On the command line:**

```
harness-design-studio settings wheel-link --set model.service_loops_per_wire=0
```

`--set FILE.KEY=VALUE` changes one setting. Since 5.2.0 it takes every setting of the list, and also the three settings of the harness plans (`harness_plan.colour_rule`, `harness_plan.colour_codes`, `harness_plan.notes`; [export the harness plans](export-the-harness-plans.md)).

- **The value.** Write it as JSON (a number, `true`, a list, a table) or as text, as you type it in a field: a word (`spread`), `yes` or `no`, names separated by commas (`project, harness_id, title`), pairs (`+ -, P N` or `TX=RX`), a table (`TXP: TX+, TXN: TX-`). A pattern with braces is text too: `naming.harness='H{n:03d}'`.
- **A value from a file.** `--set FILE.KEY=@PATH` reads the value as JSON from the file `PATH`. Use it for a long table or a colour code. A value that starts with `@` is written as `@@`.
- **Back to the default.** `--unset FILE.KEY` takes the value out of the file. The tool's own default applies again.
- **Several values.** Repeat `--set` and `--unset`. The command checks all of them and sets them as one step.
- **The check.** Each value is checked against the range of its setting. A name pattern that Generate would not use is refused, with the reason ([naming and title block](naming-and-title-block.md#1-name-patterns-confignamingjson)). A value that a release froze is refused. When one value is refused, **nothing is changed**, and the exit code is 1.
- **The output.** One line for each value, as the file stores it, then the count: `model.service_loops_per_wire = 0`, `1 value(s) set.`. A value that is set already says `(already set)`.

A change that moves a result moves it by the rule of the setting, and the explanation of the number says so: `explain wheel-link W001-001` shows *0 × service loop*. Generate again to apply it to the harnesses. Values of the engineering files can also be changed in the editor ([fill in the engineering values](fill-in-engineering-values.md)).

## 4. Use the data in a spreadsheet or a script

`harness-design-studio settings wheel-link --json` prints the same as data: for every setting its ID, label, unit, value, origin, default, what it does, what uses it, its source and range, the settings of the harness plans under the key `plan` (since 5.2.0), and for every assumption the IDs of its settings. To keep the settings in force with a result, `harness-design-studio export-data wheel-link --out FOLDER` writes them as `settings.json` and `settings.csv` beside every table of the design, and the configuration files as the tool used them ([export the data](export-the-data.md)).

## 5. Put the same text into the files you edit by hand (optional)

JSON has no comments, so `config/derating.json` shows a number and not its unit, range or source. Run

```
harness-design-studio settings wheel-link --annotate
```

and every config file of the project gets a top-level key `_about` with, for each setting, the unit, the range, where the number comes from, what uses it, its default and the assumption it belongs to: the text of step 2, next to the value, in the editor of your choice. `--no-annotate` takes it out again. It is off unless you ask (`new --annotate-config` starts a project with it) and it is only a comment: it is not a setting, it does not change any number or written file, and a project with it has the same model hash as one without. `validate` and `config` warn when the text in the file is out of date; `--annotate` refreshes it. In the editor, the box of each value on the engineering values page shows the range and the source as its tooltip. Details: [`CONFIG.md`](../CONFIG.md#comments-in-the-files-about).

## Choose how a number is made

Some numbers can be made in more than one way. `model.json` holds the choice (the bundle basis, the length model, the voltage drop model, the mass model, the pin order, the pin fit strategy, the choice of a connector, the label format, what blocks *Ready to build*, and the spare contacts and the allowance on the wire in the bill of materials, which are 0 until you set them), and the default is what the tool always did. Change it on **Settings > All settings** or with `--set` as above, for example `settings wheel-link --set model.mass_model='"full_bom"'`. Every choice, its equation and its default are on the page [selectable models](../models/selectable-models.md); `explain` names the model in force.

The choices added in 1.15.0, all in `config/model.json` and all as the tool always did until you set them:

| Setting | Values (the default first) | What it changes |
| --- | --- | --- |
| `model.pin_fit_strategy` | `first_fit`, `last_fit`, `spread` | which free pins an interface takes on a connector (`explain DIR CONNECTOR.PIN` names it) |
| `model.connector_choice` | `first_free`, `fewest_spare_pins`, `most_spare_pins` | which connector the tool picks for an interface at a device (`explain DIR CONNECTOR` lists the candidates) |
| `model.label_format` | `standard`, `compact`, `descriptive`, `custom` (with `model.label_wire_template` and `model.label_connector_template`), `harness_device_connector` (`W001:MTQ1:J01`; what a new project starts in since 4.1.0) | the text of the labels |
| `model.bom_contact_spare_fraction` | 0 | spare contacts the bill of materials adds (a fraction of the contacts used, from 0 to 1) |
| `model.bom_wire_allowance_fraction` | 0 | an allowance on the metres of every wire part in the bill of materials (from 0 to 1) |

The editor shows them in **Help > Assumptions…** (read-only). Change one on **Settings > All settings** or with `settings DIR --set` as above, then **Generate** again. The tolerances of the as-built lengths (`asbuilt_cut_tolerance_mm`, `asbuilt_strip_tolerance_mm`, in `config/generation.json`) and the release gate (`release_requires_asbuilt`, in `config/naming.json`) are listed there too; see [record what was built](record-what-was-built.md).

## What the electrical checks assume

The four design rules of 4.2.0 (*Twisted pairs*, *Shielded signals*, *Signal levels*, *Directions of drawn wires*) bring two settings and four assumptions, all listed by `settings DIR` and in **Help > Assumptions…**:

| Setting | Default | What it changes |
| --- | --- | --- |
| `segregation.level_pairs_to_separate` | not set | the pairs of level words that a wire, a net or a pair of a connection must not join (`[["28V", "3V3"]]`); while it is not set the rule *Signal levels* checks nothing and says so where a pin has a level. The tool ships no level word: the words are those of your ICDs. In the editor: *Settings > Engineering values*, *Signal levels kept apart* (`28V + 3V3`); a word with `+` or `,` in it is set with `settings DIR --set` |
| `naming.pair_suffixes` | `+ -`, `P N`, `H L` | the endings that make two signal names a pair where no interface type pairs them (`TX+` and `TX-`, `TXP` and `TXN`, `CANH` and `CANL`); a team that names other things `…H` and `…L` takes that row out, for example `settings DIR --set naming.pair_suffixes='[["+", "-"], ["P", "N"]]'` |

| Assumption | Kind | In short |
| --- | --- | --- |
| `A-PAIR-NAMES` | setting | two wires without an interface are a pair when they join the same two connectors and their signals are a pair of an interface type, else differ only by an ending of `naming.pair_suffixes`; a wire part with two conductors does not twist |
| `A-SHIELD-BY-TYPE` | built in | a wire of a harness Generate did not make asks for a shield when every interface type that has its signal shields it; a signal no type has asks for none |
| `A-LEVEL-WORDS` | setting | levels meet when one net, or one pair of a connection without a harness, has device pins of both; they are compared as whole words, case and outer spaces ignored, so `3V3` and `3.3V` are two words |
| `A-DIRECTION-AT-DEVICE` | built in | the directions of a net of drawn wires are those of the device pins it ends on, the pin's own first, else its interface types'; a net with a loose end is not judged |

The long texts are on [shield groups and shield ends](../models/shields.md) (the first two) and [the limit of every design rule](../models/rule-limits.md) (the last two).

## What names and ports assume

4.4.0 brings two settings and one assumption, all listed by `settings DIR` and in **Help > Assumptions…**:

| Setting | Default | What it changes |
| --- | --- | --- |
| `naming.far_device_names` | `false` | `true`: a pin or port name that names a device (`TTC1_TX+`) belongs to the interface or the connection to that device. Generate gives an interface the port named after its far device, the verifier checks it, and the pairing of a connection reads the other device's name off a pin name. In the editor: *Settings > Project*, *Signal names name the far device* |
| `naming.signal_map` | not set | a table of a team's signal names and the names of the interface types (`TXP` for `TX+`), which `import-pinout` and `import-netlist` apply, also inside a port. The tool ships no name. In the editor: *Settings > Project*, *Signal map* |

| Assumption | Kind | In short |
| --- | --- | --- |
| `A-FAR-DEVICE` | setting | with `naming.far_device_names` on, a name that starts with a device ID and `_`, `.` or `-`, or ends with one of them and an ID, names that device; the longest ID wins, and a name of two devices names neither. Off (the default): names are read as in 4.3.0 |

`explain DIR OBC1-J01.5` lists `A-FAR-DEVICE` under *Rests on* while the setting is on. The long text is on [pin allocation](../models/pin-allocation.md#ports-named-after-the-far-device).

## What format 5 assumes

5.0.0 brings one setting and three assumptions, and changes the text of a fourth; all are listed by `settings DIR` and in **Help > Assumptions…**:

| Setting | Default | What it changes |
| --- | --- | --- |
| `model.length_reference` | `rear` | where the routing segments that end at a cable connector are measured to: `rear` (where the wires leave the connector body or its backshell, the meaning of every length before 5.0.0) or `face` (the mating face). A cable connector may say otherwise for itself (*Lengths measured to* in the Inspector, or a table of cable ends; [lengths to the face](lengths-to-the-face.md)). In the editor: *Settings > Project*, *Segments are measured to* |

| Assumption | Kind | In short |
| --- | --- | --- |
| `A-LENGTH-TO` | setting | a segment runs to the rear of a cable connector unless the project or the connector says the face; at a face end the depth of the connector part and of each backshell on it is taken off each wire. A depth is never assumed: without one the wire has no length |
| `A-ONE-SOURCE` | built in | the pin currents of a net describe one source and its loads: the largest is the sum of the others. A net whose currents do not add up is not worked out (`current_unbalanced`); a net in which an end has no current takes the current of the interface, as before |
| `A-PARALLEL-SHARE` | built in | wires between the same two pins, of one gauge and one length, share the current equally; parallel wires that differ, or a net whose wires form another loop, are not worked out (`current_not_worked_out`) |

`A-CONTACT-SHARED` keeps its meaning for an interface (its whole current against every contact at its ends) and gains a sentence: *A pin that states its own current (format 5) is judged with it instead, and the interface only for its pins at that connector that state none.* `explain DIR W001-001` lists `A-LENGTH-TO` under *Rests on* for a wire with a length, and names the pin currents its current comes from. The long texts are on [wire length](../models/wire-length.md) (the face end and the depth) and [the current of a wire](../models/wire-current.md) (the net, the sums and the example).

## Common mistakes

- **Reading *the tool's own default* as an approved value.** It is the number the tool has always used, not a number a standard asked for. Whether it is right for your programme is your decision; set the value to make it yours.
- **Expecting a setting to change a harness at once.** A setting changes what the next **Generate** makes; the explanations and the checks follow it at once.
- **A key that is not a setting.** A typo in `model.json` is reported by name: `nonsense is not a setting of the model`.

Next: [export the data](export-the-data.md), [fill in the engineering values](fill-in-engineering-values.md), [the models](../models/README.md), [the configuration reference](../CONFIG.md)
