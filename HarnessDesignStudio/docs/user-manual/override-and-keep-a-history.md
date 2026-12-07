# Override a value and keep a history

This page tells you how to set a value of a generated wire yourself and give the reason. It tells you how the tool keeps this value and shows it in all places. It tells you how to accept an error of an electrical rule as a recorded deviation. It also tells you how to keep and read the change history of a project. The history gives who changed what, when, the values before and after, and why. Use this page when a review asks *who changed this, and for which reason?*

**Example** (practice project): `harness-design-studio new practice --template overrides-and-deviations` makes a finished example: the gauge of W002-001 overridden with its reason, the two errors that this causes (`current-over-wire.W002-001`, `voltage-drop.W002-001`) accepted as deviations, and a warning waived. The example itself has no journal; `new` starts one, so the journal records who and when from then on.

> **Since stage S4 of the transparency work** (decision D-191). This page describes the steps in the editor from the code and the tests of the program. Nobody watched the program on a screen for this page. This page does not say that a design meets a requirement. An override or a deviation records that **a person decided**. It does not make the design correct.

## Contents

- [Before you start](#before-you-start)
- [1. Override a value, with a reason](#1-override-a-value-with-a-reason)
- [2. See what the override does](#2-see-what-the-override-does)
- [3. Give a value back to the design](#3-give-a-value-back-to-the-design)
- [4. Where an override is shown](#4-where-an-override-is-shown)
- [5. Accept an error as a deviation](#5-accept-an-error-as-a-deviation)
- [6. Keep a history](#6-keep-a-history)
- [7. Read the history](#7-read-the-history)
- [8. What the journal is not](#8-what-the-journal-is-not)
- [Common mistakes](#common-mistakes)

## Before you start

- An **override** is a gauge, a wire type, a colour or a length that you set on a **generated** wire. It replaces the value that the design gives. A wire that you drew yourself has no generated value. Thus its gauge is not an override and needs no reason.
- The tool keeps the **reason** with the wire in the design file. It keeps **who** and **when** only in the journal. No design file, hash or written output holds a name or a time. Thus the same design always gives the same bytes.
- A wire that was locked in an earlier version has no reason. It stays locked. The Locked column shows *Locked*, and the Edit wire tab shows *Locked, no reason recorded: Generate keeps the gauge, type, colour and length.* The file does not change until you override a value of the wire.
- The harness must not be released. For a released harness, start a new version first ([change a released harness](change-a-released-harness.md)).

## 1. Override a value, with a reason

**In the editor:**

1. Select the wire (see [edit a wire](edit-a-wire.md)).
2. Change its gauge, type, colour or length. A **Reason** box comes into view below the fields.
3. Type the reason. **Apply** stays off until the box holds text.
4. Click **Apply** (Ctrl+Enter).

The same applies in **Edit all wires…**.

**On the command line:**

```
harness-design-studio override wheel-link W002-001 gauge_awg 20 --reason "Heater load added after the design review, see change request CR-114"
```

`FIELD` is `gauge_awg`, `part_id`, `colour` or `length_m`.

**The tool refuses an override without a reason**: in the editor, on the command line and in the model. The reason cannot be empty or only spaces:

```
error: An override needs a reason: say why wire W002-001 gets this gauge in place of the value the design gives.
```

If you override more than one value on a wire, each value keeps its own reason.

When you click **Generate** again, the tool keeps the values that you overrode. The other values of the wire follow the design. If you set the length, the tool sizes the gauge for that length.

## 2. See what the override does

```
harness-design-studio explain wheel-link W002-001
```

The first part is **Overridden by the engineer**. For each value that you overrode, it shows:

- the value that you set, and the reason;
- the value that the design gives, and how the design decides it;
- the result: the check of the value that you set, with the actual value, the limit and the margin.

This is the first part for the practice project `overrides-and-deviations`:

```
Wire W002-001. Overridden by the engineer: Gauge 24 AWG (0.205 mm²)
  Equation: the value set by the engineer is used in place of the value the design gives
  Inputs:
    Gauge set by the engineer = 24 AWG (0.205 mm²)   [wire W002-001: overridden by the engineer, reason: EXAMPLE: the thinner wire of a bench cable]
    Gauge the design would give = 22 AWG (0.326 mm²)   [wire-sizing: ampacity: AWG 22 (0.326 mm²) carries 2.16 A derated (factor 0.72) for 2 A; voltage drop: AWG 22 (0.326 mm²) gives 0.443825 V over 2 conductor(s), limit 0.5 V]
  Check: the wire carries 2 A and the limit is 1.44 A: over the limit by 0.56 A
...
```

The `override` command shows the same text after it saves. `override DIR WIRE` without a field also shows it. The other calculations of the wire (length, current limit, voltage drop, mass) use the value that you set. `derivations.json` and `derivations.csv` ([every derivation as files](../models/README.md#every-derivation-as-files)) also hold it.

## 3. Give a value back to the design

```
harness-design-studio override wheel-link W002-001 --clear gauge_awg
```

```
gauge_awg of W002-001 is given back to generation: run `generate` to give it the design's value.
```

The command removes the override and clears the value. The next **Generate** gives the wire the value of the design. If it was the last override of the wire, the wire is unlocked.

In the editor, **Reset to generated** in the Edit wire tab does this for all values of the selected wires.

## 4. Where an override is shown

The places below show an override only when the project has one. A project without an override writes the same files as before. The tool writes the reason, but no name and no time. *Who* and *when* are in the journal (`deviation DIR` and `journal DIR` show them). A written file that holds a name or a time changes with the day.

| Place | What it shows |
| --- | --- |
| The wire table and the Edit wire tab | The word *Overridden* in the Locked column, the reason in its tooltip and in the line below the form |
| `wirelist.csv` and its sheet | A last column *Overrides*: the fields and their reasons |
| The build workbook | A column *Override* on the cut list, and a section *Overrides and deviations* on *Start here* |
| `tests.csv` and the *Tests* sheet | A last column *Deviations* for a test of a wire that has an override or a deviation (`override gauge_awg: reason; deviation current-over-wire: reason`). On the *Tests* sheet, also the band *Overrides and deviations* above the table. |
| The as-built report | The note of a measured test line repeats it (`design: override ...`) |
| The drawing | Lines *OVERRIDE …* below the diagram |
| `explain` and the derivation files | The derivation *Overridden by the engineer* |
| The release record | The comment of the release gives how many values were overridden, and which values |
| The baseline | The released harness holds its overrides, with their reasons |

## 5. Accept an error as a deviation

You cannot waive an error of an electrical rule as you waive a warning. The electrical rules are: wire current, voltage drop, contact current, bundle current, working voltage of a wire or connector, temperature margin and signal levels.

You can **accept the error as a deviation**. The finding stays on each list and output, marked **DEVIATION**, with the reason. It does not block a release.

**In the editor:**

1. In the Problems list, find the card of the error.
2. Click **Accept as deviation…**.
3. Type the reason (10 characters or more).

**On the command line:**

```
harness-design-studio deviation wheel-link current-over-wire.W002-001 --reason "Accepted by the review board, NCR-17"
harness-design-studio deviation wheel-link                      # list them, with who and when
harness-design-studio deviation wheel-link current-over-wire.W002-001 --remove
```

The finding ID comes from `drc`. The first command shows:

```
DEVIATION recorded for current-over-wire.W002-001: the error stays visible and is marked as a deviation. This accepts the error; it does not meet the requirement.
```

A deviation does **not** meet the requirement. It records that a person accepted the error. These places show it:

- the Problems list and the Checks panel, with who and when;
- `drc` and `drc_report.md` (a section *Deviations*);
- `drc_findings.csv`, where *Waived* is `deviation`;
- the drawing, and the *Start here* and *Tests* sheets of the build workbook of the harness;
- the column *Deviations* of `tests.csv`, for the tests of the related wires:
  - for a finding on a wire: the wire itself;
  - for a finding on a connector of an interface: the wires of the interface;
  - for the temperature margin of a connector part: the wires that end on the connector;
- the release record.

If the finding changes later (the numbers in its text change), the deviation does not apply any more, and the error is open again.

## 6. Keep a history

A project has a change journal only if it has the file `journal.jsonl` (one entry on each line). A project of format 1 has `journal.json`, which the upgrade moves.

- `harness-design-studio new` and **New project** in the editor start a journal. `new --no-journal` does not.
- For a project that exists, use `harness-design-studio journal wheel-link --start`, or **Help > Change history…** and then **Start a journal**.
- The tool opens and saves a project without a journal as before, byte for byte.

The tool makes entries when you **save** the project. It compares the files that changed with the files on the disk. Thus it records each method of change: the editor, the command line and a script. Generate makes one entry for each harness that it changed, not one entry for each field. The entry gives the wires added, changed and removed, and the model hash before and after.

The tool finds the author in this sequence:

1. the global option `--author NAME` (before the command);
2. the environment variable `HARNESS_AUTHOR`;
3. `unknown`.

The tool does not look up a name. It does not use the name of Git (`git config user.name`) or the user name of the computer (decision D-222).

## 7. Read the history

```
harness-design-studio journal wheel-link
harness-design-studio journal wheel-link --object W002-001
harness-design-studio journal wheel-link --since 12 --json
```

Each line has this form:

```
#10 2026-12-07T08:13:24Z Designer 1 [override] wire:W002-001 gauge_awg: 22 -> 20 (reason: Heater load added after the design review, see change request CR-114)
```

- `--object` takes `W002-001`, `wire:W002-001` or a configuration key such as `derating.bundle_derating`.
- `--since 12` shows the entries with a number above 12.
- `explain` of an object also shows its history when the project has a journal.
- In the editor, **Help > Change history…** shows the same list, with a filter box.

**Other entries.**

- An import is an entry (`kind` `import`, object `import:KIND:FILE`). It gives the file that the tool read, by its hash, and how many rows it read, dropped and converted. The full record is in `imports/records.json`.
- A change to `extensions/enabled.json` or to a file in `extensions/` is an entry (`kind` `config`, object `extension:FILE`). These files are design inputs. Thus the journal keeps the SHA-256 of each file before and after, from the bytes on the disk when you save the project.

With `--json`, the commands `journal`, `override` and `deviation` each show one JSON document. [`CLI.md`](../CLI.md) gives the keys. A script gets the same data from `harness_design_studio.api` (`get_journal`, `set_override`, `clear_override`, `get_overrides`, `list_deviations`, `accept_deviation`, `remove_deviation`, `start_journal`).

**What the journal records:**

- a change of a design input (devices, interfaces, connectors, links, harness fields, wire fields, library parts);
- a configuration value;
- an override, with its reason;
- a waiver or a deviation, with its reason;
- the approval of a part;
- a review, a release or a new version, with the comment;
- a generation.

**What it does not record:** the positions of the devices on the diagram.

**You can only add to the journal.** You cannot change or remove an entry. Each entry has a chain value made from the entry before it on its branch. If an entry is changed, removed or inserted, `validate` reports that the change journal is damaged and exits with 1. For example:

```
ERROR   journal_damaged: The change journal is damaged: the entry on line 5 was changed after it was written. [journal.jsonl]
```

The editor does not save over a damaged journal. The tool shows the entries by time, then by author. It shows a kind of entry that this version does not know (from a later version) as `other`. The file cannot show if somebody removed the last entries. Keep the project in Git for this purpose (see [use Git and CI](use-git-and-ci.md)).

## 8. What the journal is not

- It is **not** part of the model hash, the baseline or a written output.
- It is **not** a proof of who typed. The name is the one that `--author` or `HARNESS_AUTHOR` gave. If a project must connect a name to a person, use the roles of [release a harness](release-a-harness.md) and the history of Git.
- It is **not** a record of what a merge brought in. When two persons add entries on different Git branches, Git keeps the lines of the two sides (`journal.jsonl merge=union` in `.gitattributes`). The two sides stay valid. `harness-design-studio merge-fix` then adds one `merge` entry that names the last entry of each branch ([the journal after a merge](use-git-and-ci.md#the-change-journal-after-a-merge)). The changes from the other branch are in the entries of that branch and in the history of Git. The merge makes no entry for each of them.
- It is **not** an approval. A release has its own steps.

## Common mistakes

- **A reason that says nothing.** The tool refuses an empty reason. It cannot refuse a sentence with no meaning. A review reads the reason.
- **You expect a cleared override to change the wire immediately.** `--clear` removes the override and the value. **Generate** gives the value of the design.
- **You edit `journal.jsonl` in a text editor.** The tool reads the file as a record, and a change makes it damaged. To correct a wrong entry, make a new change. Do not edit the file.
- **You start the journal late.** The history starts at the first save after the journal exists. Earlier changes are only in Git, if you used it.

Next: [edit a wire](edit-a-wire.md), [read and fix problems](read-and-fix-problems.md), [release a harness](release-a-harness.md), [see what the tool assumes](see-what-the-tool-assumes.md)
