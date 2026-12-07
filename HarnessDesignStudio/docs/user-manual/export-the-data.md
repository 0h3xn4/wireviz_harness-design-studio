# Export the data

This page is for the person who checks the numbers of a design. It tells you how to write each intermediate and final result of a design as files that a spreadsheet or a script can read. It also tells you how a colleague can check a number from those files alone, without the tool and without your project. Use it for a review, for a trade study, or when somebody asks *show me how you got that gauge*.

**Example** (practice project): all examples can be used. `harness-design-studio new practice --template flatsat` makes a project that is already generated, so `export-data` has a harness to write immediately. [Examples](examples.md) lists the example of each feature.

## Contents

- [Before you start](#before-you-start)
- [1. Write the data](#1-write-the-data)
- [2. Read the files in a spreadsheet](#2-read-the-files-in-a-spreadsheet)
- [3. Read the files in a script](#3-read-the-files-in-a-script)
- [4. Reproduce a number from the files](#4-reproduce-a-number-from-the-files)
- [5. Record who ran it and when](#5-record-who-ran-it-and-when)
- [6. Read a file back into the tool](#6-read-a-file-back-into-the-tool)
- [Common mistakes](#common-mistakes)

## Before you start

- You have a generated project: `harness-design-studio new wheel-link --template first-steps`, then `harness-design-studio generate wheel-link`.
- The examples have example values, not engineering data. Without a derating table, the sizing columns are empty and tell you what is missing.
- You build the harness from the outputs of `export` (the build workbook, the wire lists, the drawings). You check the design with the data files. They contain the numbers *behind* the outputs, one row for each wire, rule or part, with no layout.
- The command does not change a number or the project. It reads the design and writes files to the folder that you give.

## 1. Write the data

```
harness-design-studio export-data wheel-link --out wheel-link-data
```

```
37 data files written to wheel-link-data (model <hash>).
```

The folder gets two files, `NAME.json` and `NAME.csv`, for each result:

| Result | What one row is |
| --- | --- |
| `wire_sizing` | A wire: its current, gauge, cross-section in mm², base ampacity, bundle size and factor K, temperature factor, derated limit, length, resistivity, conductors counted, voltage drop, the largest drop permitted, the two margins and verdicts, and what is missing. |
| `lengths` | A wire: its length and the source of the length (the path through the segments, the service loops, a length stored on the wire). |
| `segment_lengths` | A routing segment that has a length (the input of the wire lengths). |
| `segmentation_groups`, `segmentation_interfaces` | A group of interfaces that share a harness. An interface and the group, class, chain, devices and zones that decided its group. |
| `pin_allocation` | A pin of a device connector or of a cable connector: signal, interface, wires, spare. |
| `rule_results` | A limit with which a design rule compares a number: actual, limit, margin, unit, verdict. |
| `findings` | A finding of the design rule check, waived findings included, with actual, limit and margin when its rule has them. |
| `readiness` | A check of *Ready to build* of a harness: how many items are open, which items, and if it blocks. |
| `mass`, `mass_wires` | A harness. A wire. |
| `bom`, `bom_contributions` | A line of the bill of materials. Each connector, contact, wire and accessory that adds to it. |
| `test_limits` | A test of the test sheet, with its limit and test voltage. |
| `parts` | A part of the library: masses, conductors, approval, ratings. |
| `settings` | A setting that applies: its value, unit and origin (the project, the default of the tool, or not set). When a wire has an override, a row `overrides.wires` counts the overrides. |
| `devices` | A device: who checked it against its ICD (*Checked by*), the day (*Checked on*), and the ICD and its version (*Checked against*). *Check* says if it changed after the check: checked, changed since the check, not checked. |

The folder also gets these files:

| File | What it is |
| --- | --- |
| `configuration.json` | The files `config/*.json` as the tool used them, each with its placeholder flag. |
| `provenance.json` | The tool version, the model hash, the library, and the files that the project imported (name, SHA-256, kind, rows). It also says if the project keeps a change journal (`design.journal`: `present` or `absent`), and gives the SHA-256 of each other file of the folder. The journal itself is never in the folder, because it contains a time and a name. |
| `README.txt` | The notice. The JSON and CSV files cannot contain a comment line, so the notice is in this file. |
| `run_record.json` | Only with `--run-record`: see [section 5](#5-record-who-ran-it-and-when). |

**The structure of the files.**

- Each JSON file starts with `format` (1), `table` (the name of the result), `title`, `about`, `tool_version` and `model_hash`. Then come `columns` and `rows`, with one row on each line.
- Each column has `key` (the name in the rows), `name`, `unit`, `header` (the heading in the CSV file) and `what`.
- The CSV file has the same rows. Its first line has the headings with the unit in each, for example `Current (A)`, `Cross-section (mm²)`, `Resistivity (Ω·m)`.
- A number has 12 significant digits, so a sum has no floating-point noise.
- A value that is not set is an empty cell (`null` in the JSON), never a zero.

**The same design gives the same bytes.** No file contains a time, a user name or a path. Thus you can write the folder two times and keep it in Git. A diff then shows what a change of the design, of a configuration value or of the tool did. The gauge is the plain AWG number, as in all files that the tool writes. Its cross-section is the column `area_mm2`.

With `--json`, the command prints the list of files instead of the line of text. From Python: `api.export_data(folder, out)`.

**From the Export window.**

1. Press **Export…** (Ctrl+E).
2. Tick **Include the open data (JSON and CSV of every result)**. It is off until you tick it. The window then keeps your choice.
3. Press **Export**. The result list says, for example, *Open data: 37 files in …/outputs/data.*

- The export then also writes the same files as `export-data` into the folder `data/` of the outputs folder (`outputs/data/`). For the same design, the bytes are the same as from the command.
- `manifest.json` does not list them, and the self-check (`verify --outputs`) does not read the folder. The other outputs are the same bytes, with or without the tick.
- If you untick the box later, the files of the earlier export stay. Their `provenance.json` names the design that they were made from.

## 2. Read the files in a spreadsheet

Open `wire_sizing.csv` as UTF-8 text, because the headings contain `²` and `Ω`:

- In Excel, use **Data > From Text/CSV** and choose *65001: Unicode (UTF-8)*.
- In LibreOffice, choose *Unicode (UTF-8)* in the import dialog.

Then:

- To see each wire over its limit, filter *Current verdict* or *Drop verdict* on `fail`. To see what the project has not set, filter *Missing*.
- To find the worst wire, sort *Voltage drop (V)*. *Drop margin (V)* is the remaining margin.
- Add your own column, for example `=Current/Derated current limit` for the load of each gauge. All inputs are in the row.
- Filter `rule_results.csv` on *Rule* `current-over-wire`. You get actual, limit and margin for each wire, also for the wires that passed.
- Make a pivot table of `bom_contributions.csv`, with the sum by *Part* and *Unit*. You get the bill of materials of `bom.csv`.

## 3. Read the files in a script

The JSON files contain typed rows. A short Python script can read them without a part of the tool. In `first-steps`, no wire has a voltage drop yet, so use the `flatsat` example, which has lengths and currents:

```
harness-design-studio new flatsat --template flatsat
harness-design-studio export-data flatsat --out flatsat-data
```

```
import json
doc = json.load(open("flatsat-data/wire_sizing.json", encoding="utf-8"))
worst = max((r for r in doc["rows"] if r["voltage_drop_v"] is not None), key=lambda r: r["voltage_drop_v"])
print(worst["wire"], worst["voltage_drop_v"], "V of", worst["max_voltage_drop_v"], "V")
```

The script prints `W004-005 0.697162327012 V of 1.0 V`. A table without rows has `"rows": []`.

## 4. Reproduce a number from the files

A colleague who has only the folder can calculate the sizing again. This section uses the folder `flatsat-data` of [section 3](#3-read-the-files-in-a-script). The script [`docs/examples/open-data/reproduce.py`](../examples/open-data/reproduce.py) does it:

- It imports only `csv`, `json`, `math`, `sys` and `pathlib`.
- It reads the CSV files and `configuration.json`.
- It calculates again with the equations of [wire sizing](../models/wire-sizing.md).

```
python docs/examples/open-data/reproduce.py flatsat-data
```

```
wires 103, areas 40, limits 40, gauges 40, drops 40, skipped 63, bom_lines 8
Every recomputed number agrees with the files to 9 decimals.
```

These numbers are those of the `flatsat` example. `skipped` counts the wires that have no gauge yet. The script calculates these values again:

- the cross-section of each gauge;
- the derated current limit: base ampacity × bundle factor K × temperature factor, with K for the bundle size, and its verdict;
- if the gauge is at least as large as the current needs;
- the voltage drop of each wire and its verdict;
- the metres of each line of the bill of materials, from its contributions.

It prints the differences and ends with exit code 1 if there are differences. A test runs it on each example.

**By hand.** For the wire `W001-001` of the `flatsat` example, from one row of `wire_sizing.csv`:

| From the row | Value |
| --- | --- |
| Current, gauge, cross-section | 0.8 A, AWG 24, 0.204730 mm² (the diameter is 0.127 mm × 92^((36 − 24)/39); the area is π/4 × d²) |
| Base ampacity of the gauge, K, temperature factor | 2.0 A, 0.6 (18 wires in the bundle), 0.9 |
| Derated limit | 2.0 × 0.6 × 0.9 = **1.08 A**. The wire carries 0.8 A: margin 0.28 A, verdict pass. |
| Length, resistivity, conductors counted | 3.45 m, 1.7e-08 Ω·m, 2 (the way out and back) |
| Voltage drop | 0.8 × 1.7e-08 × 3.45 / (0.204730e-06) × 2 = **0.458359 V**. Limit 1.0 V, margin 0.541641 V. |

`harness-design-studio explain flatsat W001-001` prints the same steps, with the source of each input.

## 5. Record who ran it and when

The data files contain no time and no name. This is on purpose: it makes the files comparable. But a reviewer wants to know when a set of files was made, and by whom. The tool writes this in a separate file, **only when you ask for it**. The file is beside the other files, never in one of them.

**In the app**

1. Choose **File > Export…**.
2. Tick **Write a run record (who and when, kept outside the checked files)**. It is off at the start, and the window does not keep it for the next export.
3. Press **Export**. The record goes beside the outputs, outside the checked files. No other file changes.

**On the command line**, add `--run-record` to `export-data`, `export` or `generate`:

```
harness-design-studio export-data wheel-link --out wheel-link-data --run-record --author "A. Engineer"
harness-design-studio export wheel-link --run-record
harness-design-studio generate wheel-link --run-record
```

**What the record contains.** `run_record.json` contains `format`, `time_utc` (to the second), `operator`, `tool`, `tool_version`, `platform`, `python`, the `model_hash` of the design, and `extensions`. `extensions` lists the extensions that apply. It is empty when the project enables none. The record contains no path.

- `--author` gives the name. Without it, the tool uses the environment variable `HARNESS_AUTHOR`, else `unknown`. The tool does not look for a name anywhere else (not Git's `user.name`, not the user name of the system).
- `platform` names the operating system and its version, never the computer.
- For `export` and `generate`, the record goes into the `outputs` folder of the project (or the folder of `--out`).
- `manifest.json` does not list it, `verify --outputs` does not call it an unlisted file, and no hash includes it. The outputs are the same, byte for byte, with and without it.
- If you run `export-data` again without `--run-record`, an old record stays. Its `model_hash` tells you if it agrees with the files.

## 6. Read a file back into the tool

The importers can read two of the files, so you can read an export again:

| File | Read by | Command |
| --- | --- | --- |
| `segment_lengths.csv` | `import-lengths` (harness, segment, length, in this sequence) | `harness-design-studio import-lengths DIR wheel-link-data/segment_lengths.csv --unit m` |
| `parts.csv` | `import-parts` | `harness-design-studio import-parts DIR wheel-link-data/parts.csv --approved approved --pending pending --rejected not_approved` |

- `segment_lengths.csv` lists only the segments that have a length, because `import-lengths` stops on a row without a length.
- The other files are results, not inputs. The tool does not read them.
- To write and read a device pinout, use `export-pinout` and `import-pinout`. [Importing outside data](../IMPORTS.md#which-export-is-read-by-which-importer) lists all pairs.

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| You look for a time or a name in the data files. | There is none, on purpose. Use `--run-record`. |
| You look for the area in the gauge column. | The gauge column has the plain number, as in all files of the tool. The area has its own column (`area_mm2`, `Cross-section (mm²)`). |
| A number that you calculated again is different from the CSV in the last digit. | The files have 12 significant digits. Compare to 9 decimals. |
| You read an empty cell as zero. | An empty cell is a value that is not set. The column *Missing* tells you which value. |
| The headings show incorrect characters. | The headings contain `²` and `Ω`. Open the CSV as UTF-8. |
| The folder was written for another version of the design. | Compare `model_hash` in `provenance.json` with the hash that `export` prints. |

Next: [see what the tool assumes](see-what-the-tool-assumes.md), [script the tool](script-the-tool.md), [the models](../models/README.md), [export the outputs](export-the-outputs.md)
