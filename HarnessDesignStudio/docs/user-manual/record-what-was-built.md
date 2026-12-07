# Record what was built

This page is for the technician who records what was built and measured, and for the person who reviews it. Examples of records are serial and lot numbers, the cut and strip lengths and the crimp tool. Other examples are who built, who inspected, and the result of each test. The page tells you how to read the records into the project. It tells you how the tool compares them with the design and the test limits, and how to get an as-built report. Use it at the bench, after the harness is built and tested, and for a review of what was built.

**Example** (practice project): `harness-design-studio new practice --template build-data-and-as-built` makes a finished example: the record of W001 read from an EXAMPLE sheet, with an EXAMPLE cut-length tolerance of 10 mm that one wire is out of (25 mm too long), so `asbuilt` names one value out of its limit and ends with exit code 1.

> **New in the transparency work, stage S9 (decisions D-191, D-193; requirement R6).** Before, the build workbook was write-only: the tool did not read back what you typed into it. The tool keeps the records in an optional file, `asbuilt/records.json`. A project with no records is saved, hashed and exported byte for byte as before.
>
> **The tool does not say that a harness passed, and it does not sign anything off.** A value is *within its limit*, *out of its limit*, *not compared* or *missing*. A value that is out of its limit stays so until a person records a different value.
>
> The app steps come from the texts and the tests of the program. Nobody did them on a screen. The commands were run, and the output is what they printed.

## Contents

- [What is recorded](#what-is-recorded)
- [Before you start](#before-you-start)
- [1. Write the sheet to fill in](#1-write-the-sheet-to-fill-in)
- [2. Fill it in](#2-fill-it-in)
- [3. Read it back](#3-read-it-back)
- [4. See what is missing and what is out of its limit](#4-see-what-is-missing-and-what-is-out-of-its-limit)
- [Optional: ask for the records at the release](#optional-ask-for-the-records-at-the-release)
- [5. The as-built report](#5-the-as-built-report)
- [In the app](#in-the-app)
- [Who recorded it, and when](#who-recorded-it-and-when)
- [Common mistakes](#common-mistakes)

## What is recorded

There is one record for each item about which a technician writes something: a harness, a part, a wire, a connector, a pin or a test.

| Kind | `Item` in the sheet | What you can record |
| --- | --- | --- |
| harness | the harness ID | serial number(s), who built it, who inspected it, notes, a non-conformance |
| part | the part ID | the lot or batch of that part in this harness, for the wire parts and connector parts that the harness uses |
| wire | the wire ID | the cut length (m) and the strip length at each end (mm), as built; serial number(s); notes, a non-conformance |
| connector | the connector ID | serial number(s), notes, a non-conformance |
| pin | `CONNECTOR.PIN` | the crimp tool and its calibration ID, who built it |
| test | the test number of the Tests sheet (`T001`) | the result (`pass` or `fail`, as the person wrote it), the measured continuity resistance (ohm) or insulation resistance (Mohm), the test voltage that was applied (V), notes, a non-conformance |

- Names of people are **text that you type**. The tool does not authenticate a person.
- The record holds no time and no user name. If the project keeps a change journal, the journal tells who saved the records and when.
- The headings of the sheet and the names of the fields give the units (`cut_length_m`, `strip_a_mm`, `continuity_ohm`, `isolation_mohm`, `test_voltage_v`).

## Before you start

- You need a generated project with the test limits set. The limits are those of the Tests sheet (`config/generation.json`: `test_continuity_max_ohm`, `test_isolation_min_mohm`, `test_isolation_voltage_v`; refer to [test limits](../models/test-limits.md)). Without them, the tool records a measured value but does not compare it.
- The practice project of this page is the `flatsat` example, which has test limits:

```
harness-design-studio new flatsat-build --template flatsat
```

## 1. Write the sheet to fill in

```
harness-design-studio export-asbuilt flatsat-build asbuilt-sheet.csv --harness W001
```

```
84 rows written to asbuilt-sheet.csv. Fill in the as-built columns and read the sheet back with `import-asbuilt`.
```

- For an Excel sheet, use `.xlsx` and not `.csv`.
- Without `--harness`, the sheet holds all harnesses.
- The sheet starts with two comment lines (`# harness-design-studio …`). It has one row for each item that you can record:
  - the harness;
  - each part lot;
  - each wire, with the **designed** length and strip lengths next to the empty columns;
  - each connector;
  - each crimped pin that is in use;
  - each test of the Tests sheet, with its limit.
- The as-built columns are empty, or they hold the values that are recorded already. Thus you can fill in a sheet again.

## 2. Fill it in

1. At the bench, fill in the as-built columns: *Serial number*, *Lot*, *Cut length (m)*, *Strip A (mm)*, *Strip B (mm)*, *Crimp tool*, *Crimp tool calibration ID*, *Built by*, *Inspected by*, *Result*, *Continuity (ohm)*, *Isolation (Mohm)*, *Test voltage (V)*, *Notes*, *Non-conformance*.
2. If you have nothing to record in a cell, leave it empty.
3. Do not change the columns *Kind*, *Harness* and *Item*. They tell which item the row is about.

You can remove rows and columns that you do not need. The tool reads a file with only the columns that you filled in in the same way:

```
Kind,Harness,Item,Serial number,Lot,Cut length (m),Built by,Inspected by,Result,Continuity (ohm),Isolation (Mohm),Test voltage (V)
harness,W001,W001,SN-0042,,,A. Technician,B. Inspector,,,,
part,W001,EX-WIRE-SINGLE,,LOT-2611-A,,,,,,,
wire,W001,W001-001,,,"3,46",,,,,,
wire,W001,W001-002,,,3.45,,,,,,
test,W001,T001,,,,,,pass,0.4,,
test,W001,T002,,,,,,pass,1.4,,
test,W001,T019,,,,,,pass,,250,500
```

The heading of a number column gives its unit:

- lengths: `(m)`, `(mm)`, `(cm)`, `(in)` or `(ft)`;
- resistance: `(ohm)` or `(mOhm)`, `(Mohm)` or `(Gohm)`;
- voltage: `(V)` or `(kV)`.

If a heading gives no unit, the tool reads the value in the unit that it keeps (m, mm, ohm, Mohm, V). The tool reads a decimal comma (`"3,46"`) as a point, and the import tells you so.

## 3. Read it back

Save the file of step 2 as `bench.csv`. First, read it with `--dry-run`:

```
harness-design-studio import-asbuilt flatsat-build bench.csv --dry-run
```

```
Read 7 row(s) of as-built records from bench.csv (sha256 3c74980a263f).
Columns read: Kind -> kind, Harness -> harness, Item -> item, Serial number -> serial_numbers, Lot -> lot, Cut length (m) -> cut_length_m, Built by -> built_by, Inspected by -> inspected_by, Result -> result, Continuity (ohm) -> continuity_ohm, Isolation (Mohm) -> isolation_mohm, Test voltage (V) -> test_voltage_v
Converted, row 4: 3,46 m = 3.46 m
row 2: OK harness W001: serial number, built by, inspected by
row 3: OK part EX-WIRE-SINGLE: lot
row 4: OK wire W001-001: cut length (m)
row 5: OK wire W001-002: cut length (m)
row 6: OK test T001: result, continuity (ohm)
row 7: OK test T002: result, continuity (ohm)
row 8: OK test T019: result, isolation (Mohm), test voltage (V)
7 added, 0 changed, 0 unchanged, 0 refused, 0 left out (nothing recorded in them).
Dry run: nothing was changed.
```

The import shows what it read and the columns that it left out, with a warning. It also shows the values that it converted, and each row with its result. The other imports do the same (`import-lengths`, `import-build-data`).

**If the import refuses a row, it changes nothing.** The import refuses a row in these conditions:

- The row is about a harness, wire, connector, pin or test that the design does not have.
- The type or the wire of a test is not the one that the design has now. The test list changed: write the sheet again.
- A result is not `pass` or `fail`.
- A value is not a number.

An empty cell does not clear a record.

Then run the command without `--dry-run`:

- The tool keeps the records in `asbuilt/records.json`.
- It records the file in `imports/records.json`: its name, SHA-256, rows and conversions ([import data](import-data.md)).
- In the editor, the change is one undo step.
- The import leaves out the rows that have no values (for example a sheet as it was given out) and counts them.
- If you import the same sheet again, nothing changes.

## 4. See what is missing and what is out of its limit

```
harness-design-studio asbuilt flatsat-build
```

```
W001: incomplete; 10 of 137 values recorded, 127 missing, 1 out of limit, 2 within limit, 1 different from the design, 0 not compared, 0 stale.
...
OUT OF LIMIT: W001 test T002: continuity resistance (ohm): 1.4 ohm measured, limit at most 1 ohm; recorded as passed: the tool does not accept it
DIFFERS FROM DESIGN: W001 wire W001-001: cut length (m): 3.46 m was built, 3.45 m is designed (+10 mm); no tolerance applied
MISSING: W001 part EX-MICROD-9-M: lot: to record
MISSING: W001 wire W001-003: cut length (m): to record
...
```

The other harnesses say *not started*. This page does not show all the lines of the missing values.

- The command ends with exit code 1 when a value is out of its limit. With `--complete`, it also ends with exit code 1 when a value is missing.
- `--json` prints the report as one document.

What the report says:

- **Missing.** A value that the sheet asks for a harness with records, and that nobody recorded:
  - the serial number of the harness, and the names of who built it and who inspected it;
  - the lot of each wire part and connector part;
  - the cut length of each wire, and the strip lengths of the wires that have strip lengths in the design;
  - the crimp tool and its calibration ID for each crimped pin in use;
  - the result and the measured value of each test.

  A harness with **no** record is *not started*. Nothing is missing from it.
- **Out of limit.** The measured value is on the wrong side of the limit of the project: a continuity resistance above its limit, or an insulation resistance below its limit. A value is also out of limit when the person who tested it wrote `fail`. The report gives the actual value, the limit and the margin. A result `pass` next to a value that is out of its limit does not change this. The line tells you so.
- **Within limit.**
- **Not compared.** The project has no limit for the value. The tool does not make one up.
- **Differs from design.** A cut length, a strip length or a test voltage is not the designed value. The report gives the difference. **By default, the tool applies no tolerance.** A person decides if 10 mm too long is acceptable.
- **A tolerance of the project (optional).** The project can set `asbuilt_cut_tolerance_mm` and `asbuilt_strip_tolerance_mm` in `config/generation.json`, in millimetres. They are not set by default ([the settings](../CONFIG.md)).
  - In the editor, they are the two fields below *Release needs complete as-built records*, in the group **Release rules** of **Settings > Project** (since 5.2.0).
  - On the command line, `harness-design-studio settings DIR --set generation.asbuilt_cut_tolerance_mm=10 --set generation.asbuilt_strip_tolerance_mm=1` sets both.

  Then a length that differs from the design by no more than the tolerance is **within limit**. A length that differs by more is **out of limit**, with the margin, as for a measured value. For example, with 3.5 m recorded for W001-002:

  ```
  OUT OF LIMIT: W001 wire W001-002: cut length (m): 3.5 m was built, 3.45 m is designed (+50 mm); tolerance +/-10 mm (config/generation.json: asbuilt_cut_tolerance_mm, A-ASBUILT-TOLERANCE): OUT OF TOLERANCE by 40 mm
  ```

  The tolerance is the same for all wires. The tool supplies no value.
- **Stale record.** The record is about an item that the design does not have now.

`explain flatsat-build W001.T002` shows how the tool compared one measured value (kind `asbuilt-result`): the measured value and where it is recorded, the limit and its key, the margin and the check. [As-built results](../models/asbuilt.md) is the page of the model.

## Optional: ask for the records at the release

A project can make a release depend on the records. Set `release_requires_asbuilt` to `true` in `config/naming.json`. Then `release` is blocked in these conditions:

- the harness has no records;
- values that the sheet asks for are missing;
- a length is out of the tolerance of the project.

To release all the same, the person who releases gives a reason with `--accept-asbuilt REASON`. The change log keeps the reason. In the app, the **Release** window asks for the **Reason for releasing without complete as-built records** and keeps it in the same way.

To turn the gate on or off:

- In the editor, select *Release needs complete as-built records* in the group **Release rules** of **Settings > Project** (since 5.2.0).
- On the command line, `harness-design-studio settings DIR --set naming.release_requires_asbuilt=true` turns it on, and `=false` turns it off.

It is off by default. The release does not freeze the records. Refer to [release a harness](release-a-harness.md#optional-as-built-records-before-a-release) and [as-built results](../models/asbuilt.md#the-release-gate-optional).

## 5. The as-built report

`export` writes two more files **only when the project has as-built records**:

- `outputs/system/asbuilt_report.md`, to print;
- `outputs/system/asbuilt_report.csv`, the same lines for a spreadsheet.

The build workbook of a harness with records also has the sheet **As-built**, before *Review* and *About*.

- A project without records writes the same files as before, byte for byte. The output hashes do not change.
- If the records changed after the export, the outputs are out of date, although the design did not change. The editor tells you so.
- The first lines of the report say that it is not a sign-off and that it does not say that a harness is compliant.
- The report lists the summary of each harness. Then it lists the values out of their limit, missing, different from the design, stale and not compared. Then it lists the notes and the non-conformances.

## In the app

- The AIT engineer and the Electrical engineer roles ([choose your role](choose-your-role.md)) show the area **As-built** on the rail (the Electrical engineer since 5.1.0).
- All roles have **Go > Go to As-built** (the Systems engineer since 5.1.0).
- The Next step page of the AIT engineer has the button **As-built records…**.

The page shows:

- the number of records;
- a table of the values that need attention: out of limit, stale, different from the design, missing;
- a box **Show every value**;
- two buttons: **Import the filled-in sheet…** and **Save the sheet to fill in…**.

The same two commands are **File > Import > Import as-built sheet…** and **File > Save the as-built sheet…**. The Systems engineer role does not list these two in the File menu. Use Ctrl+K to find them. An import is one undo step. If the design cannot accept a row, the message names the row, and nothing changes.

## Who recorded it, and when

The records hold no time and no user name. If the project keeps a change journal (`journal DIR`), each record that you add or change is an entry of kind `asbuilt`:

- the author: `--author` or `HARNESS_AUTHOR`, else `unknown`. The tool does not look up a name;
- the time (UTC);
- the old and the new values.

If one save makes more than 25 records, the journal has one entry for all of them.

A non-conformance or a note in a sheet is part of the record. To record that a person accepted a deviation of the **design**, use the function of the tool for it ([override and keep a history](override-and-keep-a-history.md)). An as-built value that is out of its limit is not a finding of a design rule.

## Common mistakes

- **You type values into the build workbook and expect the tool to read them.** The tool does not read the build workbook. Write the sheet with `export-asbuilt`, fill it in, and import it.
- **The sheet is older than the last change of the design.** After a change, a test number can be about a different test. The import refuses the row and tells what the design has now. Write the sheet again. It holds the values that are recorded already.
- **You read a green row as a pass.** *Within limit* says that a number is inside the limit of the project. The project set this number. While its file is a placeholder, nobody reviewed it. *Within limit* does not say that the harness is good.
- **You type `>200` for an insulation value.** A cell must be a number. If the instrument shows *greater than*, write the number that it showed, and write in the note what the instrument showed.

Next: [follow the workflow](follow-the-workflow.md), [as-built results](../models/asbuilt.md), [enter the build data](enter-the-build-data.md), [import data](import-data.md), [export the outputs](export-the-outputs.md).
