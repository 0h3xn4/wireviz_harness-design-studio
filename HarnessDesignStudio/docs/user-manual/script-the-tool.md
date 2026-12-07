# Script the tool

This page is for the person who runs the tool from a script. In a shell, use the option `--json` of the commands. In Python, use the Python interface `harness_design_studio.api`. Both give the numbers that the editor gives, as data that you can count, compare and keep.

**Example** (practice project): all examples are applicable; `harness-design-studio new practice --template first-steps` makes the project of this page, and `new --list --json` gives each example with its group (`start` or `feature`). [Examples](examples.md) lists the example of each feature.

## Contents

- [Before you start](#before-you-start)
- [1. Take a command's result as JSON](#1-take-a-commands-result-as-json)
- [2. Write the outputs to another folder](#2-write-the-outputs-to-another-folder)
- [3. The Python interface](#3-the-python-interface)
- [4. Check a design](#4-check-a-design)
- [5. Ask how a number was made](#5-ask-how-a-number-was-made)
- [6. Read and set engineering values](#6-read-and-set-engineering-values)
- [7. Generate and export](#7-generate-and-export)
- [8. Handle errors](#8-handle-errors)
- [9. Worked examples](#9-worked-examples)
- [Devices, connections and the known limit](#devices-connections-and-the-known-limit)
- [What stays the same](#what-stays-the-same)
- [Common mistakes](#common-mistakes)

## Before you start

- You have a practice project: `harness-design-studio new wheel-link --template first-steps`, then `harness-design-studio generate wheel-link`.
- For Python, install the tool in the Python that you use (Python 3.14 or newer; `pip install -e .` from the `HarnessDesignStudio` folder). The interface needs no screen and no Qt. It does not use the network.
- `generate`, `export`, `set_config` and the other functions that write change the project folder, as the commands with the same names do. Each function that writes takes the same lock as the editor and the command line. Thus a script and the editor do not write at the same time.
- The interface does not change a number. A function calls the same function of the tool as the command. Thus `run_checks` finds what `drc` finds, and `generate` makes what `harness-design-studio generate` makes.

## 1. Take a command's result as JSON

Add `--json` to a command. The command then prints one JSON document and no lines of text. The exit code is the same as without the option: 0 for no problem, 1 for errors or a blocked step, 2 for a project or an option that the command cannot use.

```
harness-design-studio generate wheel-link --json
```

```
{
  "ok": true,
  "saved": true,
  "added": [],
  "changed": [],
  "unchanged": [
    "W001",
    "W002"
  ],
  "removed": [],
  "frozen": [],
  "kept_locks": [],
  "findings": [],
  "interfaces_checked": 2,
  "wires_checked": 6,
  "verify_issues": []
}
```

The harnesses were generated before. A first run lists them under `added`. The first key of each document is `ok`. It is true when the exit code is 0.

All commands that have a result in data form accept `--json`, for example `new`, `validate`, `check`, `drc`, `verify`, `generate`, `export`, `config`, `pin-rows`, `icd`, `asbuilt`, the imports and exports of data, `review`, `release`, `new-version`, `diff`, `log`, `migrate` and `merge-fix`. The [command line reference](../CLI.md#json-output) gives the list and the keys of each document.

You can keep and compare the documents:

- They hold no time, no user name and no absolute path.
- Lists are in a fixed sequence (by ID, as in the text). The same design gives the same bytes.
- If a command cannot run (a project that it cannot read, a wrong option), it writes its message to the standard error. It prints nothing to the standard output.
- If a command ran and refused the work, it prints its document, with `ok` false and the reasons. Examples: `generate` with errors (`saved` is false), `export` that failed its check, `release` that is blocked (`blockers`).

These lines read a document, here the open errors and warnings of the design rule check:

```
harness-design-studio drc wheel-link --json > drc.json
python -c "import json; d = json.load(open('drc.json')); print(d['open_errors'], d['open_warnings'])"
```

```
0 10
```

The exit code of `drc` is 1 when an error is open. Thus `harness-design-studio drc wheel-link --json > drc.json || exit 1` stops the script, and `drc.json` still holds the findings.

- Each finding in `findings` has `id`, `rule`, `severity` (`error`, `warning` or `info`), `object_id`, `title`, `why`, `sources` (the requirement IDs of the rule), `can_waive`, `waived`, `waiver_justification` and `waiver_changed`.
- Each entry of `issues` (`validate`, `check`, `verify`, `generate`, `export`) has `severity`, `code`, `message`, `location` (a file of the project, relative to its folder) and `object_id`.
- `explain OBJECT --json` prints a list of derivations. Each has `model_page`, the page of `docs/models/` that explains its kind ([section 5](#5-ask-how-a-number-was-made)).
- `settings --json` prints its own document, without `ok`.
- `explain --all --out FOLDER --json` prints how many files it wrote.
- `export-data DIR --out FOLDER --json` lists the files of the open data ([export the data](export-the-data.md)).
- `export` and `generate` accept `--run-record` for a record of the run. This record is outside all hashes.

## 2. Write the outputs to another folder

`export` writes to `<project>/outputs`. To write the same files to a different folder, for example a build folder, add `--out`. The project does not change:

```
harness-design-studio export wheel-link --out build/wheel-link-outputs
```

```
35 files written to build/wheel-link-outputs (model <hash>).
Build workbooks: build/wheel-link-outputs/harnesses/W001/W001_build.xlsx, build/wheel-link-outputs/harnesses/W002/W002_build.xlsx.
```

- The files are byte for byte the same as the files of `export` without `--out`.
- If the folder does not exist, the command makes it.
- With `--json`, the document lists each file with its path in the folder, its size and its SHA-256, in path sequence. Thus you can compare two builds without opening a file.

Other commands that write files already have an argument for the location: `explain --all --out FOLDER`, `export-data --out FOLDER`, `export-pinout -o FILE`, `export-devices FILE`, `export-subsystem FILE`, `export-asbuilt FILE`, `icd --output FILE`, `templates FOLDER`, `schema FOLDER` and `new FOLDER`.

## 3. The Python interface

Import the names that you use from `harness_design_studio.api`. All names in `api.__all__` are part of the interface and stay stable ([what that means](#what-stays-the-same)). Other names are not part of the interface.

```
from harness_design_studio.api import create_project, generate, run_checks

create_project("wheel-link", "first-steps")
print(generate("wheel-link").ok)
result = run_checks("wheel-link")
print(result.open_errors, result.open_warnings)
```

```
True
0 10
```

The functions, by task:

| To ... | Call | It does what this does |
| --- | --- | --- |
| open a project | `load_project(folder)` returns a `Project` | opens the folder; writes nothing |
| save a `Project` that you changed | `save_project(project, folder)` | the save of the editor |
| list the examples | `list_templates()` | `new --list` |
| start a project | `create_project(folder, template, name)` | `new` |
| check the files | `validate(folder, merge_check=False)` | `validate`, and `check` with `merge_check=True` |
| run the design rules | `run_checks(project_or_folder)` | `drc` |
| list the rules | `list_rules()` | the rules of [`RULES.md`](../RULES.md) |
| check the harnesses and the outputs | `verify(folder, outputs=False)` | `verify` |
| make the harnesses | `generate(folder, run_record=False, operator=None)` | `generate` |
| write the outputs | `export(folder, out=None, drawings=False, run_record=False, operator=None, harness_plan=False, icd=False)` | `export` |
| write the interface control document | `write_icd(project_or_folder, out, number=..., issue=..., date=..., status=...)` | `icd` |
| ask how a number was made | `explain(project_or_folder, object_id)`, `explain_all(...)`, `explain_finding(..., finding_id)` | `explain` |
| write all the derivations | `write_derivations(project_or_folder, out)` | `explain --all --out` |
| write each result as JSON and CSV | `export_data(project_or_folder, out, run_record=False, operator=None)` returns a `DataFiles` | `export-data` |
| read the engineering values | `get_config(project_or_folder)` | `config` |
| read each setting and where its value comes from | `get_settings(project_or_folder)` | `settings` |
| set an engineering value | `set_config(folder, file, key, value)` | the *Engineering values* window of the editor |
| write or remove the comments `_about` in the config files | `annotate_config(folder, remove=False)` | `settings --annotate`, `--no-annotate` |
| read the row layout of a connector and where it comes from | `row_layout_of(project_or_folder, connector_id)` returns a `RowLayoutRecord` | `pin-rows --connector` ([pin rows of a connector](pin-rows-of-a-connector.md)) |
| give a connector part or a device connector its rows | `set_row_layout(folder, part=None, connector=None, rows=..., rings=False)` | `pin-rows --set`; `rows` as lists of pin names or as `"1–11 / 12–21"` |
| remove those rows | `clear_row_layout(folder, part=None, connector=None)` | `pin-rows --clear`; a device connector then takes the rows of its part |
| waive a warning, take a waiver back, list the waivers | `waive(folder, finding_id, reason)`, `remove_waiver(folder, waiver_id)`, `list_waivers(project_or_folder)` | `waive` |
| accept an error as a deviation, take it back, list them | `accept_deviation(folder, finding_id, reason)`, `remove_deviation(...)`, `list_deviations(...)` | `deviation` |
| set a value of a generated wire by hand, give it back, read it | `set_override(folder, wire_id, field, value, reason)`, `clear_override(...)`, `get_overrides(...)` | `override` |
| read the change journal, start one | `get_journal(project_or_folder)`, `start_journal(folder)` | `journal`, `journal --start` |
| read the steps of the work and where the project stands | `get_workflow(project_or_folder)` | `workflow` |
| list the extensions | `list_extensions(project_or_folder)` | `extensions` |
| write the as-built sheet, import it, read the report | `write_asbuilt_sheet(...)`, `import_asbuilt(folder, file, dry_run=False)`, `get_asbuilt(...)` | `export-asbuilt`, `import-asbuilt`, `asbuilt` ([record what was built](record-what-was-built.md)) |
| mark a device as checked, take the mark away | `set_device_checked(folder, device, by=...)`, `clear_device_checked(folder, device)` | `device-checked` |
| say where the segments of a cable connector are measured to | `set_length_reference(folder, harness, connector, to)` | *Lengths measured to* in the Inspector, or a table of cable ends and `import-build-data` ([lengths to the face](lengths-to-the-face.md)) |
| say where an end of a shield group lands | `set_shield_end(folder, harness, group, end, pin=None, backshell=None)` | the editor, or a table of shield ends and `import-build-data` |

`help(harness_design_studio.api.NAME)` gives the full description of a function.

- A function that reads accepts a folder or a `Project` that you loaded. A function that writes accepts a folder.
- The results are small frozen dataclasses (`ValidationResult`, `CheckResult`, `GenerateResult`, `ExportResult` ...). Read a field (`result.open_errors`), or call `result.to_dict()` to get the dictionary that `--json` prints. Thus a script and a shell pipeline get the same data.
- A function prints nothing and does not stop the program. A failure is an exception ([section 8](#8-handle-errors)).

## 4. Check a design

`run_checks` runs all design rules and the checks of the diagram. It returns the findings: errors first, then by ID.

```
from harness_design_studio.api import run_checks

result = run_checks("wheel-link")
print(result.rules_run, result.ok)
for finding in result.findings:
    if finding.severity != "info":
        print(finding.id, "-", finding.title)
```

```
43 True
part-unapproved.EX-MICROD-15-F - Part EX-MICROD-15-F is not approved yet but is used (2 place(s))
part-unapproved.EX-MICROD-21-F - Part EX-MICROD-21-F is not approved yet but is used (1 place(s))
...
```

- `ok` is false when an error is open. This is the same condition that gives `drc` exit code 1.
- A waived finding is in the list, with `waived` true and its reason in `waiver_justification`.
- `result.placeholder_config` names the configuration files that are still placeholders. A result that depends on them is not a statement about the design ([fill in the engineering values](fill-in-engineering-values.md)).
- `validate` reports problems of the files. `verify` reports the self-check of the harnesses against the interfaces.

## 5. Ask how a number was made

`explain` returns the derivations of an object: a wire, a harness, a part, or an interface at a connector. A derivation gives the equation, the inputs with their units and their sources, the steps, the check against its limit, and what is missing.

```
from harness_design_studio.api import explain, explain_finding, load_project, run_checks

project = load_project("wheel-link")
for derivation in explain(project, "W001-001"):
    print(derivation.id, derivation.value, derivation.unit)
```

```
wire-length None m
gauge None AWG
wire-current-limit None A
wire-voltage-drop None V
wire-mass None g
wire-label None 
wire-colour None 
shield-group None 
pin-allocation None 
pin-allocation None 
```

- The value `None` tells you that an input is not set. `derivation.missing` tells which input. In `first-steps`, for example, the lengths of the routing segments and the derating values are not set.
- `derivation.to_dict()` is the plain form with each input, step and assumption.
- `derivation.model_page` is the page of the models that explains its kind, for example `docs/models/wire-sizing.md`.
- `derivation.to_explain_dict()` is what `explain --json` prints (`to_dict` and `model_page`).
- `explain_all(project)` gives all derivations of the design.
- `explain_finding(project, finding_id)` gives the calculation that *Explain* of the editor shows for a finding. For a current or voltage-drop finding, it is the wire. For a contact-current finding, it is the contacts. For a finding of a different rule, the list is empty.
- `write_derivations(project, "out")` writes `derivations.json` and `derivations.csv`, the same files as `harness-design-studio explain --all --out out`.

The models are in [`docs/models/`](../models/README.md).

## 6. Read and set engineering values

`get_config` lists each engineering value with its unit, its use, whether it is set, and where the value comes from. `set_config` sets one value, and checks it as the editor does:

```
from harness_design_studio.api import ConfigValueError, get_config, set_config

report = get_config("wheel-link")
print(report.set_count, "of", report.total, "set")
bundle = report.value("derating", "bundle_derating")
print(bundle.label, bundle.missing, bundle.used_by)

print(set_config("wheel-link", "derating", "bundle_derating", 0.8).value)
try:
    set_config("wheel-link", "derating", "bundle_derating", 1.5)
except ConfigValueError as error:
    print(error)
```

```
0 of 17 set
Bundle derating factor True wire sizing, wire current check
0.8
Bundle derating factor must be a number above 0 and at most 1.
```

- `value` can be a number, text as a person types it (`"0,8"`, `"0.5 V"`, `"power + analog"`, `"20: 5, 22: 3.5"`), or `None` to clear it.
- A refused value changes no file.
- `placeholder=False` marks the file as reviewed. Use it only after a person reviewed the file.
- If a released harness uses a value, you cannot change the value (`TransactionError`, as in the editor).

## 7. Generate and export

`generate` plans the harnesses from the interfaces and checks them with a separate check. Then it saves the project, if there is no error. A refusal is a result, not an exception:

```
from harness_design_studio.api import export, generate

made = generate("wheel-link")
if not made.ok:
    for finding in made.findings:
        print(finding.severity, finding.message)
else:
    print(len(made.unchanged), "harnesses unchanged;", made.wires_checked, "wires checked")
    out = export("wheel-link", "build/outputs")
    print(out.written, len(out.files), "files")
```

```
2 harnesses unchanged; 6 wires checked
True 35 files
```

`export` returns the files with their size and SHA-256.

- It writes the PDF and SVG drawings only with `drawings=True`.
- It writes the harness plans (`harnesses/<ID>/<ID>_plan.ods`) only with `harness_plan=True`.
- It writes the interface control document (`system/icd.pdf`) only with `icd=True`.
- If there is nothing to export (`blocked` is `nothing_to_export`), or if the outputs fail their self-check (`outputs_failed_check`), it writes nothing, and `issues` tells why.

## 8. Handle errors

All refusals of the tool are exceptions of one tree. To catch all of them, catch `HarnessError`:

| Exception | When |
| --- | --- |
| `LoadError` | The folder is not a project, or the tool cannot read it. |
| `ProjectDamagedError` (a `LoadError`) | The project has damaged files. `.issues` lists them. `validate` reports the same problems without a refusal. |
| `ProjectLockedError` | The project is open in the editor or in a different script. |
| `SaveError` | The tool could not write a file. The earlier files stay as they were. |
| `TransactionError` | The tool refused a change, for example because a release froze the value. |
| `EditError` | The tool cannot do the edit. `explain` raises it for an ID that has nothing to explain. |
| `ConfigValueError` (an `EditError`) | A configuration value is not acceptable. |
| `TemplateError` | The example is not known, or the folder is not empty. |
| `ReadOnlyProjectError` | A newer version of the tool saved the project. |
| `NoOutputsError` | `verify(..., outputs=True)` found no outputs folder. |

## 9. Worked examples

[`docs/examples/scripting/`](../examples/scripting/README.md) holds three scripts. A test runs each script, so that it continues to work:

- `batch_projects.py` generates, checks and exports a number of projects and writes one summary table.
- `trade_study.py` copies the flatsat example and changes the bundle derating over a range. For each value, it generates again. It makes a table of the wire gauges, the findings and the worst voltage drop.
- `explain_everything.py` writes how each number of a project was made.

## Devices, connections and the known limit

A script makes the parts of a design with files and imports (since 5.2.0):

| What | How |
| --- | --- |
| A device | a device file and `import-devices` ([use the library](use-the-library.md)) |
| Devices with the connections between them | a subsystem file and `import-subsystem` |
| Interfaces between devices | a table and `import-interfaces` ([import data](import-data.md#on-the-command-line)) |
| Connections between device connectors, and their harnesses | a table and `import-connections`, with `--create-harness` ([connect two connectors](connect-two-connectors.md#connect-on-the-command-line-since-520)) |

**The known limit.** The command line cannot make a harness by hand, a wire, a splice, a loose end or a join. Each of them is a sequence of decisions that the editor checks at each click. If a script must make such a harness, it writes the files that the editor writes (`physical/harnesses/W001.json`). `harness-design-studio schema FOLDER` gives their JSON Schema. `check` and `validate` refuse a file that does not agree with it.

## What stays the same

- The names in `api.__all__`, the signatures of the functions and the fields of the results do not change without notice. A test compares them with a stored snapshot. Thus a change is always intentional.
- A new field or a new optional argument is permitted. To remove or rename one, the developers increase `API_VERSION` (now 1) and write it in the [CHANGELOG](../../CHANGELOG.md).
- The keys of a `--json` document follow the same rule.
- The rules for the people who change the interface are in [`api-stability.md`](../developer/api-stability.md).

The interface is not a statement about the design. The example values are placeholders. A script whose checks pass shows only that the checks passed.

## Common mistakes

- **You run a script on your only copy of a project.** `generate`, `export` and `set_config` write into the folder. Work on a copy, or keep the project in Git ([use Git and CI](use-git-and-ci.md)).
- **You read `ok` as "the design is correct".** `ok` says that the command ended with exit code 0. A design on placeholder values passes the checks that it could not do. Look at `placeholder_config`.
- **You parse the text of a command.** The text can change between versions. The JSON keys stay. Use `--json` or the Python interface.
- **You expect a document when a command fails early.** If the command cannot read the project, it writes a message on the standard error and gives exit code 2. It prints nothing on the standard output.
- **`ProjectLockedError`.** The editor or a different script has the project open. Close it, or wait.
- **You compare results of different versions of the tool.** A document holds the numbers of the version that made it. The model hash changes with the version.

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [use Git and CI](use-git-and-ci.md), [export the outputs](export-the-outputs.md), [fill in the engineering values](fill-in-engineering-values.md)
