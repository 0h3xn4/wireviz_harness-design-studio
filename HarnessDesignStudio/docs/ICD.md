# Interface Control Document

## Introduction

### Purpose

This document identifies every external interface of Harness Design Studio. For each interface, it gives the two sides, the direction of the data, the format, the rules for versions and compatibility, the behaviour when an error occurs, the security measures and the tests that verify the interface.

Use this document to:

- connect the tool to your own scripts, build servers and data systems;
- assess the tool for use in your organisation (IT, quality, safety);
- plan a change to the tool that touches one of its interfaces.

### Scope

This document applies to the version of the tool that its Issue field names. It covers the interfaces between the tool and its users, other programs, the file system and the operating system. It does not cover the internal interfaces between the modules of the program, with one exception: the helper process of the rule check (IF-16), because it is a separate process that the operating system can see.

The tool has no network interface. It sends nothing and receives nothing over a network (section [IF-13](#if-13-operating-system)).

### How to use this document

1. Find the interface in the [interface list](#interface-list).
2. Read its section. The table at the start of each section identifies the interface.
3. For the details of a format (every key, every column, every option), read the reference document that the section names.

Each section has the same parts: **Identification**, **Characteristics**, **Errors**, **Security** and **Verification**. A statement in this document comes from the code of the tool. Where a reference document gives more detail, the reference document and this document agree.

### Reference documents

| Number | Title | Use it for |
| --- | --- | --- |
| HDS-CLI | Command Line Reference | every command, option and JSON key |
| HDS-FMT | Project File Format Specification | every file and key of a project |
| HDS-CFG | Configuration Reference | every key of `config/*.json` |
| HDS-IMP | Import Reference | every import, its columns and its units |
| HDS-OUT | Output Reference | every output file and its columns |
| HDS-RUL | Design Rules Reference | every design rule and its finding |
| HDS-DEV | Developer Guide | the Python interface, the extensions and the plug-in API |
| HDS-SEC | Security Description | the threats and the measures |
| HDS-INS | Installation Guide | the packages, their checksums and the offline check |
| HDS-UM | User Manual | the tasks that use each interface |

### Terms and abbreviations

| Term | Meaning |
| --- | --- |
| API | application programming interface; here, the Python module `harness_design_studio.api` |
| CLI | command-line interface; the program `harness-design-studio` |
| CSV, TSV | text tables separated by commas or by tab characters |
| Device | a unit of equipment; the files call it a *unit* (`units`, `unit_id`) |
| DRC | design rule check |
| GUI | graphical user interface; the editor `harness-design-studio-gui` |
| ICD | interface control document |
| JSON | JavaScript Object Notation, RFC 8259 |
| Model hash | the SHA-256 hash of the design files of a project; outputs show its first 12 hexadecimal characters |
| ODS | OpenDocument spreadsheet |
| Project | a folder with the files of one design (IF-03) |
| XLSX | Office Open XML workbook |

## Interface overview

### Context

![The tool in the centre with its editor, command line and Python interface over one core. Around it: the engineer, shell scripts and CI jobs, Python programs, the project folder, the outputs folder, files to import, device libraries, extensions, the configuration, the settings and environment, Git and CI, the operating system and the release packages, each with its interface number](img/icd-context.svg)

The editor, the command line and the Python interface use one core. The three give the same results for the same project. A change that one of them makes goes through the same checks, the same project lock and the same change journal.

### Interface list

| ID | Interface | Type | Direction (from the tool) | Other side | Details |
| --- | --- | --- | --- | --- | --- |
| IF-01 | Command line | program, person | in and out | shell, script, CI job | HDS-CLI |
| IF-02 | Python scripting interface | program | in and out | Python program in the same process | HDS-DEV |
| IF-03 | Project folder (format 5) | file | in and out | file system, Git, other people | HDS-FMT |
| IF-04 | JSON Schemas of the project files | file | out | JSON editors | HDS-FMT |
| IF-05 | Outputs folder | file | out (and in for the check) | production, AIT, spreadsheet programs | HDS-OUT |
| IF-06 | Open data and derivations | file | out | scripts, spreadsheets | HDS-OUT |
| IF-07 | Imports | file | in | spreadsheets, parts lists, KiCad, ICD tables, as-built sheets | HDS-IMP |
| IF-08 | Device and subsystem libraries | file | in and out | shared library folders | HDS-FMT, HDS-UM |
| IF-09 | Extensions and Python plug-ins | file, program | in | project authors, plug-in developers | HDS-DEV |
| IF-10 | Project configuration | file | in and out | engineers | HDS-CFG |
| IF-11 | Settings and environment | file, operating system | in and out | the user account, administrators | HDS-INS |
| IF-12 | Version control and CI | file | in and out | Git, CI services | HDS-UM |
| IF-13 | Operating system | operating system | in and out | Ubuntu, Windows | HDS-INS, HDS-SEC |
| IF-14 | Editor | person | in and out | the engineer | HDS-UG, HDS-UM |
| IF-15 | Release packages | file | out | installers, administrators | HDS-INS |
| IF-16 | Helper process of the rule check | program (internal) | in and out | a second process of the same program | this document |

### Common characteristics

These rules apply to every interface that carries design data.

**Identifiers.**

| Item | Rule |
| --- | --- |
| Object ID (device, connector, wire, harness, interface, link, part) | 1 to 64 characters: a letter first, then letters, digits, `_`, `.` or `-`; no dot at the end; not a reserved name of Windows (`CON`, `PRN`, `AUX`, `NUL`, `COM1` to `COM9`, `LPT1` to `LPT9`, compared before the first dot, in any case). Unique without regard to case. Connector IDs and wire IDs are unique in the whole project. |
| Pin name | 1 to 16 characters: a letter or a digit first, then letters, digits, `_`, `.` or `-`; no dot at the end |
| Harness version | `MAJOR.MINOR.PATCH`, each part 0 to 9999, no leading zero; the first version is `1.0.0` |
| Date | `YYYY-MM-DD`, a real calendar date |
| Web link | `http://` or `https://`, no space, at most 2000 characters |

**Default names.** The tool makes IDs with these patterns. The project can change them in `config/naming.json` (HDS-CFG).

| Object | Pattern | Example |
| --- | --- | --- |
| Harness | `W{n:03d}` | `W001` |
| Device connector | `{unit}-J{n:02d}` | `OBC1-J01` |
| Cable connector | `{harness}-P{n}` | `W001-P1` |
| Wire | `{harness}-{n:03d}` | `W001-001` |
| Shield | `{harness}-S{n}` | `W001-S1` |
| Branch point | `{harness}-B{n}` | `W001-B1` |
| Segment | `{harness}-L{n}` | `W001-L1` |
| Splice | `{harness}-X{n}` | `W001-X1` |

**Text.** A name has 1 to 200 characters. A label has 0 to 200 characters. A reason has 1 to 500 characters and is not blank. A free text has at most 5000 characters. The tool refuses control characters (but keeps line feed and tab), lone surrogates, U+FFFE, U+FFFF, U+2028, U+2029, U+FEFF and characters of the private use areas.

**Units.** The stored unit is part of the key name. The tool converts a value on import (IF-07) and stores it in the unit below.

| Quantity | Unit | Example key | Limits |
| --- | --- | --- | --- |
| Wire and segment length | m | `length_m` | 0 to 10 000 |
| Strip length, accessory length | mm | `strip_a_mm`, `length_mm` | 0 to 100 000 |
| Depth of a connector or backshell | mm | `depth_mm` | above 0, at most 1000 |
| Wire gauge | AWG | `gauge_awg` | whole number 0 to 40 |
| Current | A | `current_a`, `max_current_a` | above 0; a pin current at most 1000 |
| Voltage | V | `voltage_v` | |
| Impedance, resistance | Ω | `impedance_ohm`, `test_continuity_max_ohm` | |
| Insulation resistance | MΩ | `test_isolation_min_mohm` | |
| Mass | g, g/m | `mass_g`, `mass_per_m_g` | |
| Temperature | °C | `max_temp_c` | |

**Numbers and dates in text.** Every interface uses a decimal point and ISO dates. The tool does not use the locale of the computer.

**Determinism.** The same project gives the same bytes in every file that the tool writes, on Ubuntu and on Windows. Files do not hold the time, a user name or an absolute path. The one exception is the run record (`run_record.json`, IF-05), which you ask for with `--run-record`.

**Identity.** The tool records only a name that a person types (`--author`, the environment variable `HARNESS_AUTHOR`, or a field in the editor). It does not look up a user name, a computer name or the name in the Git configuration.

## IF-01 Command line

### Identification

| Item | Value |
| --- | --- |
| Type | program to program, and person to program |
| Sides | a person, a shell script or a CI job ↔ the process `harness-design-studio` |
| Programs | `harness-design-studio` (the command line) and `harness` (an alias); `harness-design-studio-gui` (the editor) and `harness-gui` (an alias) |
| Entry points | `harness_design_studio.cli.main:main`, `harness_design_studio.gui.app:main` |
| Implementation | `src/harness_design_studio/cli/` |
| Details | HDS-CLI (made from the program's own argument parser) |

### Characteristics

**Call.** `harness-design-studio [--author NAME] COMMAND [ARGUMENTS] [--json]`. The global options come before the command:

- `--version` writes `harness VERSION` and stops with exit code 0.
- `--author NAME` gives the author of the changes of this run to the change journal. Without it, the tool uses the environment variable `HARNESS_AUTHOR`, then `unknown`.
- `-h` or `--help` writes the help.

**Commands.** The command line has 56 commands. The table gives each command and whether it can write to the project. A command that writes takes the project lock first (IF-03).

| Command | Purpose | Writes to the project |
| --- | --- | --- |
| `new` | make a project from an example | makes a new folder |
| `templates` | copy the import templates to a folder | no |
| `schema` | write the JSON Schemas of the project files (IF-04) | no |
| `validate` | check a project for errors | no |
| `check` | `validate`, and find problems that a Git merge left | no |
| `migrate` | upgrade a project of an older format | yes |
| `merge-fix` | repair a project after a Git merge (IF-12) | yes |
| `generate` | make the harnesses from the interfaces | yes |
| `drc` | run the design rule check and write the report | no |
| `verify` | verify the harnesses independently; `--outputs` also checks `outputs/` | no |
| `export` | write the outputs (IF-05) | writes `outputs/` |
| `export-data` | write every result as JSON and CSV (IF-06) | no (writes to `--out`) |
| `icd` | write the interface control document of the project as a PDF (IF-05) | writes `icd.pdf` (or the `--output` file) |
| `explain` | explain a wire, harness, interface, connector, pin, part or finding | no |
| `routing` | show the routing tree of a harness | no |
| `settings` | list every setting; `--set` and `--unset` change one | with `--set`, `--unset`, `--annotate`, `--no-annotate` |
| `workflow` | list the steps of the work and where the project is | no |
| `journal` | write the change journal; `--start` starts one | with `--start` |
| `override` | set or clear a value of a generated wire, with a reason | when it sets or clears |
| `waive` | list, add or remove waivers of warnings | when it adds or removes |
| `deviation` | list, accept or remove deviations | when it accepts or removes |
| `review` | send a draft harness to review | yes |
| `release` | release a harness | yes |
| `new-version` | start a new version of a released harness (`revise` is its older name) | yes |
| `diff` | show the changes since a baseline | no |
| `compare` | compare two project folders | no |
| `log` | write the change log | no |
| `document` | show or set the data of the harness plans | when it sets |
| `pin-rows` | show or set the row layout of a connector | when it sets |
| `config` | list the engineering values, or set one with an option | with `--ampacity-csv`, `--apply-profile`, `--counterparts`, `--distinct-roles`, `--review-checklist`, `--far-device-names`, `--signal-map` |
| `library` | show or set where the parts library comes from | when it sets |
| `import-parts` | import an approved parts list | yes |
| `import-lengths` | import segment lengths | yes |
| `import-build-data` | import strip lengths, contacts, accessories, crimp tools, cable ends and shield ends | yes |
| `import-netlist` | read device pinouts from a KiCad netlist | yes |
| `import-pinout` | import the pinout of a device | yes |
| `import-interfaces` | import interfaces from a table | yes |
| `import-connections` | import connections between connectors | yes |
| `import-devices` | add devices from a device library file | yes |
| `import-subsystem` | add a subsystem from a file | yes |
| `import-plugin` | read a file with the importer of a trusted plug-in | yes |
| `import-asbuilt` | read a filled as-built sheet | yes |
| `export-pinout` | write the pinout of one device | no |
| `export-devices` | write devices to a device library file | no |
| `export-subsystem` | write devices and their connections as a subsystem file | no |
| `export-asbuilt` | write the as-built sheet to fill in | no |
| `asbuilt` | report the as-built records | no |
| `imports` | list the import records and the source files that changed | no |
| `libraries` | list the device libraries, or add or remove one | `--add` and `--remove` change `device-libraries.json` |
| `add-device` | add a device from a device library | yes |
| `update-device` | show or apply the changes of a library device | with `--apply` |
| `save-device` | save a device to a library and link it | yes |
| `device-checked` | mark a device as checked against its ICD, or clear the mark | yes |
| `extensions` | list the extensions and their state | with `--enable` or `--disable` |
| `trust` | trust a Python plug-in, or revoke the trust | writes the trust store (IF-11), not the project |

A command with `--dry-run` writes nothing and takes no lock.

**Exit codes.**

| Code | Meaning |
| --- | --- |
| 0 | the command is complete; warnings are possible |
| 1 | the project has errors, or a step is blocked (for example a release gate, an import that found a problem, a project that another program has locked, `imports --check` that found a changed source) |
| 2 | a usage error, or a project or file that the tool cannot read (also a project with damaged files) |
| 3 | the editor only: a system library is missing, or there is no display |
| 130 | the user stopped the command with Ctrl+C |

A script must test the exit code. Do not read the text of a message to find the result: the text can change between versions.

**Output streams.**

- The result goes to standard output. An error goes to standard error as `error: SENTENCE`. A blocked step adds one line `  - REASON` for each reason.
- When standard output is a file or a pipe, the tool writes UTF-8. A terminal keeps its own encoding. A character that the stream cannot hold becomes a replacement character.
- When the reader closes the pipe (for example `| head -1`), the command does not stop. It completes its work and saves.
- A message about a value that the tool refuses names the field, not the value. Design data can be export-controlled.

**JSON output.** Most commands take `--json`. Then the command writes one JSON document to standard output:

- UTF-8, not ASCII-escaped, indented by 2 spaces.
- The first key is `ok`. It is `true` when the exit code is 0.
- The other keys of each command are fixed. HDS-CLI lists them for each command. A test fails when a key changes.
- Two exceptions: `explain OBJECT --json` writes a list, and `settings --json` has no key `ok`.
- The document has no time, no user name and no absolute path. Lists have a fixed order.
- When the command cannot run, standard output stays empty and the message goes to standard error.

The JSON document has no version key. The keys follow the stability rules of the Python interface (IF-02): a key is added in a minor version and is removed or renamed only in a major version.

### Errors

- A project with damaged files (a file that is not valid, a link, a file larger than 64 MB, a file that cannot be read) stops every command that reads it with exit code 2. The message names the damaged file. Only `validate` and `check` read such a project; they list the damage and stop with exit code 1.
- A project that the editor or another command has locked stops a writing command with exit code 1. Nothing is written.
- An import is all or nothing: one bad row stops it and nothing changes. `import-interfaces --skip-bad-rows` is the one exception.

### Security

- The tool trusts the paths on the command line: they come from the user.
- The tool writes only inside the project folder, and in the output folder that you give with `--out`. It does not write through a link.

### Verification

`tests/test_cli.py`, `tests/test_cli_json.py`, `tests/test_cli_project.py`, `tests/test_audit_cli.py`, `tests/test_cli_lock_writes.py`, `tests/test_no_names_looked_up.py`, `tests/test_startup_help.py`, and the test that HDS-CLI is current (`tests/test_docs.py`).

## IF-02 Python scripting interface

### Identification

| Item | Value |
| --- | --- |
| Type | program to program, in one process |
| Sides | a Python program ↔ the module `harness_design_studio.api` |
| Version | `API_VERSION` = 1 |
| Implementation | `src/harness_design_studio/api.py`, `src/harness_design_studio/core/records.py` |
| Details | HDS-DEV (*The scripting interface: what is stable*), HDS-UM (*Script the tool*) |

### Characteristics

- **Calls.** The module has 43 functions. A path is a `str` or an `os.PathLike`. A function that reads takes a project folder or a loaded `Project`.
- **Results.** A result is a frozen dataclass with `to_dict()`. That dictionary is the same as the JSON document of the matching command (IF-01).
- **No side effects.** The module does not use Qt, does not print and does not stop the process.
- **Exceptions.** All exceptions come from `HarnessError`: `LoadError` (with `ProjectDamagedError`), `SaveError`, `ProjectLockedError`, `TransactionError`, `EditError` (with `ConfigValueError`), `TemplateError`, `ReadOnlyProjectError` and `NoOutputsError`. A refusal that comes from the design is a result with `ok` false, not an exception.
- **Lock.** A function that writes takes the same project lock as the command line and the editor.
- **Versions.** `API_VERSION` changes only for a change that breaks a name or a signature. An addition does not change it. The file `tests/fixtures/api_snapshot.json` holds every public name and signature; a test compares the module with it.

The functions:

| Group | Functions |
| --- | --- |
| Projects | `create_project`, `load_project`, `save_project`, `list_templates`, `validate`, `run_checks`, `verify`, `list_rules` |
| Generate and export | `generate`, `export`, `export_data`, `write_derivations`, `write_icd` |
| Explain | `explain`, `explain_all`, `explain_finding`, `get_workflow` |
| Settings | `get_config`, `set_config`, `get_settings`, `annotate_config` |
| Overrides, waivers, deviations | `get_overrides`, `set_override`, `clear_override`, `waive`, `remove_waiver`, `list_waivers`, `accept_deviation`, `remove_deviation`, `list_deviations` |
| Journal | `get_journal`, `start_journal` |
| Devices and connectors | `set_device_checked`, `clear_device_checked`, `row_layout_of`, `set_row_layout`, `clear_row_layout`, `set_length_reference`, `set_shield_end` |
| As-built | `get_asbuilt`, `import_asbuilt`, `write_asbuilt_sheet` |
| Extensions | `list_extensions` |

### Errors

A function raises an exception from the tree above. It does not stop the process. A function that writes changes nothing when it raises.

### Security

The module runs in the process of the caller, with the rights of the caller.

### Verification

`tests/test_api.py`, `tests/test_api_stability.py`, `tests/test_scripting_examples.py`, `tests/test_s4_json_api.py`.

## IF-03 Project folder

### Identification

| Item | Value |
| --- | --- |
| Type | file |
| Sides | the tool (editor, command line, Python interface) ↔ the file system, and through it Git, text editors and other people |
| Version | format 5: `"schema_version": 5` in `project.json` |
| Implementation | `src/harness_design_studio/core/io/`, `src/harness_design_studio/core/model/` |
| Details | HDS-FMT |

### Characteristics

**Layout.** A project is one folder of small JSON files.

| Path | Content |
| --- | --- |
| `project.json` | name, description, `schema_version`, `tool_version` (of the tool that saved last), and the optional document data of the harness plans |
| `config/NAME.json` | the configuration (IF-10): `segmentation`, `segregation`, `derating`, `naming`, `emc`, `titleblock`, `generation`; optional `model`, `harness_plan` |
| `library/manifest.json`, `library/CATEGORY.json` | the parts library: where it comes from, and the parts of each category (connector, contact, backshell, wire, sleeving, label; `splice` when a splice part exists) |
| `logical/interface_types.json` | the interface types |
| `logical/layout.json` | the zones and the places of the devices on the diagram |
| `logical/units/GROUP.json` | the devices |
| `logical/interfaces/GROUP.json` | the interfaces |
| `logical/links.json` | the connections between connectors (when there are some) |
| `physical/connectors/GROUP.json` | the device connectors |
| `physical/harnesses/ID.json` | one harness: its connectors, wires, splices, shields, branch points, segments and accessories |
| `generated/generation.json` | the record of the last generation |
| `changelog.json`, `baselines/HARNESS/ID.json` | the change log and the frozen copies of each release |
| `waivers.json` | the waivers |
| `journal.jsonl` | the change journal (optional) |
| `imports/records.json` | the import records (IF-07) |
| `asbuilt/records.json` | the as-built records |
| `diagram/marks.json` | the marks on the diagram |

The tool also writes files that are not part of the format: `.gitignore` and `.gitattributes` (IF-12), the lock files `.harness.lock` and `.harness.lock.takeover`, the autosave folder `.harness-recovery/`, the backups `*.bak` and `.migration-backup-vN/`, and, after a recovery, `quarantine.json` and `quarantine/files/`. The folders `outputs/` (IF-05) and `extensions/` (IF-09) and the file `device-libraries.json` (IF-08) have their own interfaces.

**Content rules.**

- UTF-8 without a byte order mark, keys in sorted order, an indent of 2 spaces, line feed line ends, a line feed at the end.
- Lists are in the order of their IDs. Exceptions: the ends of a link, the signals of an interface and the pins of a connector keep their order.
- A key that has its default value is left out. `null` means *not decided yet*.
- The reader refuses a duplicate key, `NaN`, `Infinity`, a number too large for a float, a lone surrogate, nesting deeper than 1000 levels and an unknown key.

**Change journal (`journal.jsonl`).** One JSON object on each line, keys sorted, no spaces. The tool only adds lines. Each entry has `when` (UTC, `YYYY-MM-DDTHH:MM:SSZ`), `author`, `kind`, `object`, `field`, `old`, `new`, `reason`, `tool_version`, `chain` and `parent`. The chain is a hash of each line of work, so a Git merge with `merge=union` keeps it valid.

**Versions and compatibility.**

| The project is in | The tool does |
| --- | --- |
| format 5 | reads and writes it |
| format 0 to 4 | reads it, upgrades it in memory and shows that it did so; refuses to save it in its folder until you upgrade it with `migrate` or the question of the editor |
| a format newer than 5 | opens it read-only and shows a warning |

The upgrade makes a backup (`.migration-backup-vN/`), writes the record `MIGRATION.json`, checks its own result and goes back to the backup when the check fails. `migrate --dry-run` shows what the upgrade will do. A format is frozen once a version of the tool that writes it is published.

**Model hash.** The model hash is the SHA-256 hash of the path and the bytes of every design file, in sorted order. It leaves out `tool_version`, the format number, the comments `_about`, the journal, the import records and the folders `extensions/`, `asbuilt/` and `diagram/`. Every output shows its first 12 characters (IF-05).

**Save.** The tool writes each changed file to a temporary file, flushes it to the disk and then puts it in place. The earlier copy stays as `FILE.bak`. The journal is written first, `generated/generation.json` and `project.json` last. The tool does not write through a link. On Windows it uses long paths (`\\?\`).

**Lock.** A program that writes takes the lock `.harness.lock` first. The lock holds the process number, a random install ID, the time and the boot of the computer. It does not hold a user name or a computer name. The tool takes over a lock whose process has stopped. A live lock stops the second writer (IF-01 exit code 1, IF-02 `ProjectLockedError`).

**Autosave.** The editor writes the project to `.harness-recovery/session.json` 1.5 s after the last change. It removes the file when you save, and offers it again when the project opens after a crash.

### Errors

The tool refuses to save in these cases, and the message says why:

- the project is read-only (its format is newer);
- the format is older and the save is not the upgrade;
- the project was recovered from damaged files: use *Save as* to a new folder;
- the project has integrity errors;
- the files changed on the disk since the tool read them (for example after `git pull`): open the project again.

A damaged file (not valid, a link, larger than 64 MB, unreadable) puts the project in recovery mode. A message never quotes the content of a file.

### Security

- The tool does not follow a link in a project and does not read a file larger than 64 MB.
- An ID cannot hold a path separator or a control character.
- The tool writes nothing outside the project folder (test `tests/test_security.py`).

### Verification

`tests/test_io.py`, `tests/test_format5.py`, `tests/test_migrate.py`, `tests/test_migration_safety.py`, `tests/test_atomic_lock.py`, `tests/test_fs_safety.py`, `tests/test_recovery.py`, `tests/test_journal.py`, `tests/test_json_nesting.py`, `tests/test_integrity.py`, `tests/test_units_ids.py`, `tests/test_security.py`.

## IF-04 JSON Schemas of the project files

### Identification

| Item | Value |
| --- | --- |
| Type | file |
| Sides | the tool → a JSON editor (for example VS Code) |
| Call | `harness-design-studio schema FOLDER` |
| Implementation | `src/harness_design_studio/core/schemas.py` |
| Details | HDS-FMT (*Editing files by hand: JSON Schemas*) |

### Characteristics

The command writes one file `NAME.schema.json` (JSON Schema, draft 2020-12) for each kind of project file, and for the extension files, `device-libraries.json` and the one-device library file. It also writes `editor-settings.json`, a part of `.vscode/settings.json` that connects each schema to its files. The tool makes the schemas from the same models that read the files, so a schema cannot differ from the reader.

### Verification

`tests/test_schemas.py`.

## IF-05 Outputs folder

### Identification

| Item | Value |
| --- | --- |
| Type | file |
| Sides | the tool → production, AIT, reviewers, spreadsheet programs; the folder → the verifier of the tool (`verify --outputs`) |
| Call | `export` (IF-01), `api.export` (IF-02), **Export** in the editor |
| Place | `PROJECT/outputs/`, or the folder of `export --out` |
| Implementation | `src/harness_design_studio/core/outputs/` |
| Details | HDS-OUT |

### Characteristics

**Files.**

| Path | Files |
| --- | --- |
| `harnesses/ID/` | `wirelist.csv`, `pinouts.csv`, `bom.csv`, `mass_length.csv`, `tests.csv`, `labels.csv`; `accessories.csv` and `segments.csv` when the harness has them; `wireviz.yaml`; `ID.xlsx` (all tables); `ID_build.xlsx` (the build workbook) |
| `harnesses/ID/` with `--drawings` | `drawing_A4.pdf`, `drawing_A3.pdf`, `drawing_A3_sN.svg` |
| `harnesses/ID/` with `--harness-plan` | `ID_plan.ods` (the harness plan) |
| `system/` | `bom.csv`, `mass_length.csv`, `mating_matrix.csv`, `traceability.csv`, `box_pinouts.csv`, `drc_findings.csv`, `drc_report.md`, `changelog.csv`, `version_report.md`, `export.json`, `provenance.json`, `system.xlsx`, `block_diagram.svg` and `.pdf`, `harness_overview.svg` and `.pdf`; `connections.csv` and `.xlsx` when the project has connections; `asbuilt_report.md` and `.csv` when it has as-built records; `extensions/NAME.csv` for each table of an extension |
| top level | `README.txt` (the notice), `manifest.json`; `run_record.json` with `--run-record` |

**Formats.**

- **CSV:** UTF-8 without a byte order mark, comma, line feed. The first two lines are comments: `# harness-design-studio VERSION model HASH12` and `# NOTICE`. A cell that starts with `=`, `+`, `-`, `@`, tab or carriage return and is not a number gets a leading `'`, so a spreadsheet does not run it as a formula.
- **XLSX:** each workbook has a sheet *About* and the notice in the print footer.
- **ODS:** the harness plan, written by the tool's own writer. Its formulas use only `IF`, `ISNA`, `VLOOKUP`, `MATCH` and `SUMIF`, and each formula cell also holds its value.
- **SVG and PDF:** vector drawings, written by the tool's own code.
- **JSON:** `system/export.json` has `"format": "harness-design-studio-export"` and `"version": 2`; `system/provenance.json` has `"format": "harness-design-studio-provenance"` and `"format_version": 1`.

**Manifest and check.** `manifest.json` has `"format": "harness-design-studio-outputs"`, `"format_version": 1`, the model hash, a hash of the content and, for each file, its path, its SHA-256 hash and its size. `export` makes all files in memory and gives them to an independent verifier first. It writes the files only when the verifier finds no error. Otherwise it writes nothing and stops with exit code 1. `verify --outputs` reads the folder again and checks it against the project. `export` deletes only the files that the earlier manifest lists.

**Run record.** `run_record.json` (only with `--run-record`) holds the UTC time, the operator (`--author` or `HARNESS_AUTHOR`), the tool, its version, the platform, the Python version, the model hash and the extensions. It is outside every hash.

### Errors

`export` refuses an output folder that is a link, or that has a subfolder that is a link.

### Verification

`tests/test_outputs.py`, `tests/test_output_hashes.py`, `tests/test_output_notices.py`, `tests/test_build_workbook.py`, `tests/test_harness_plan.py`, `tests/test_ods.py`, `tests/test_verify_plan.py`, `tests/test_provenance.py`, `tests/test_numbers_snapshot.py`.

## IF-06 Open data and derivations

### Identification

| Item | Value |
| --- | --- |
| Type | file |
| Sides | the tool → scripts and spreadsheets |
| Call | `export-data PROJECT --out FOLDER`; `explain PROJECT --all --out FOLDER` |
| Implementation | `src/harness_design_studio/core/open_data.py`, `src/harness_design_studio/core/derive_export.py` |
| Details | HDS-OUT (*Open data and the run record*), HDS-MOD |

### Characteristics

- `export-data` writes each table as a pair: `NAME.json` (with `format` 1, the tool version, the model hash, the columns with their units, and the rows) and `NAME.csv` (headings with units, for example `Current (A)`). It also writes `configuration.json` and `provenance.json`.
- The tables are `wire_sizing`, `segmentation_groups`, `segmentation_interfaces`, `pin_allocation`, `rule_results`, `readiness`, `lengths`, `segment_lengths`, `parts`, `mass`, `mass_wires`, `bom`, `bom_contributions`, `findings`, `test_limits`, `settings` and `devices`.
- Numbers have 12 significant digits. The files hold no time, no user and no path.
- `import-lengths` and `import-parts` can read `segment_lengths` and `parts` again.
- `explain --all --out` writes `derivations.json` (`format` 3) and a CSV: how the tool made each number.

### Verification

`tests/test_open_data.py`, `tests/test_derivations.py`.

## IF-07 Imports

### Identification

| Item | Value |
| --- | --- |
| Type | file |
| Sides | files from other programs (spreadsheets, parts lists, KiCad, ICD tables, as-built sheets) → the project |
| Calls | the `import-*` commands (IF-01), the import wizard of the editor (IF-14), `api.import_asbuilt` (IF-02) |
| Implementation | `src/harness_design_studio/core/imports.py` and the import modules of `core/` |
| Details | HDS-IMP |

### Characteristics

**Files.** CSV, TSV and JSON (a list of records) must be UTF-8, with or without a byte order mark. XLSX and XLSM: the tool reads the first visible sheet, values only. The CSV separator (comma, semicolon or tab) comes from the heading line. A number has a decimal point or one decimal comma.

**Columns.** The tool finds a column by its heading, not by its position: lower case, letters and digits only, a unit in brackets removed. Each import accepts some other names for a heading (for example `from device`, `source` or `a` for `from`). A column that the tool does not read is named in a warning. The one exception is `import-lengths`, which reads harness, segment and length in this order.

| Import | Command | Required columns |
| --- | --- | --- |
| Interfaces | `import-interfaces` | `id`, `type`, `from`, `to` (`redundancy` optional) |
| Approved parts | `import-parts` | `id`, `category`, and the part data (HDS-IMP) |
| Segment lengths | `import-lengths` | harness, segment, length (`--unit`, default mm; stored in m) |
| Ampacity table | `config --ampacity-csv` | gauge, current |
| Build data | `import-build-data` | the headings choose the kind: strip lengths, contacts, accessories, crimp tools, cable ends, shield ends |
| Device pinout | `import-pinout` | connector, pin, signal (and optional columns, HDS-IMP) |
| KiCad netlist | `import-netlist` | a KiCad netlist (S-expression or XML) |
| Connections | `import-connections` | `from_connector`, `from_pin`, `to_connector`, `to_pin` (`connection` optional) |
| Device library file | `import-devices`, `add-device` | IF-08 |
| Subsystem | `import-subsystem` | IF-08 |
| As-built sheet | `import-asbuilt` | the sheet that `export-asbuilt` writes |
| A plug-in importer | `import-plugin` | defined by the plug-in (IF-09) |

`templates FOLDER` copies a starting file for each import.

**Units.** A length can be in mm, cm, m, in or ft; a mass in g, kg, lb or oz; a current in A or mA. The tool takes the unit from `--unit`, `--mass-unit` or the heading, converts the value and lists each conversion.

**Import record.** An import that changes the project adds a record to `imports/records.json`: the kind, the file name, the SHA-256 hash of the file, the sheet, the rows read, the columns read and left out, the rows dropped with the reason, the values converted and the unit. The record has no time and no absolute path. `imports --check` compares each recorded hash with the file now and stops with exit code 1 when a file changed.

**Behaviour.** An import is all or nothing. `--dry-run` shows the result and changes nothing. An import that a release blocks stops with exit code 1. An import that changes nothing writes `Already up to date.` and stops with exit code 0, so a build can run it each time.

### Errors

| Limit | Value |
| --- | --- |
| File size (table) | 8 MiB |
| Rows | 20 000 (100 000 scanned) |
| Columns | 200 |
| Unpacked size of an XLSX | 64 MiB, at most 2000 entries |
| KiCad netlist | 32 MiB, nesting depth 64 |

A file that is not UTF-8 gets the message *Save it as CSV UTF-8*.

### Security

The tool reads only regular files (not pipes or devices). An XML file with a `DOCTYPE` or an `ENTITY` is refused. The tool does not connect to a parts database: an InvenTree export is a file.

### Verification

`tests/test_imports.py`, `tests/test_data_import.py`, `tests/test_import_records.py`, `tests/test_cli_import_interfaces.py`, `tests/test_cli_import_connections.py`, `tests/test_inventree_import.py`, `tests/test_kicad.py`, `tests/test_pinout_import.py`, `tests/test_build_data.py`, `tests/test_s9_asbuilt.py`, `tests/test_import_wizard_kinds.py`, `tests/test_template_files.py`.

## IF-08 Device and subsystem libraries

### Identification

| Item | Value |
| --- | --- |
| Type | file |
| Sides | the tool ↔ a library folder that a team shares (a network drive or a Git checkout) |
| Calls | `libraries`, `add-device`, `update-device`, `save-device`, `device-checked`, `import-devices`, `export-devices`, `import-subsystem`, `export-subsystem`; the Library window of the editor |
| Implementation | `core/device_library.py`, `core/device_file.py`, `core/library_folder.py`, `core/library_pointer.py`, `core/subsystem_library.py` |
| Details | HDS-FMT (*Device library file*, *Subsystem library file*), HDS-UM (*Use the library*) |

### Characteristics

| File | Format key | Version | Content |
| --- | --- | --- | --- |
| `NAME.device.json` | `harness-device-library` | 1 to 4 | one device with ID `NAME`, with every part and interface type that it needs; no project data |
| device library file | `harness-device-library` | 1 to 4 | devices, parts and interface types (at most 500 devices, 5000 parts) |
| `library.json` (optional, in a library folder) | `harness-device-library-folder` | 1 | the name and description of the folder |
| subsystem file | `harness-subsystem-library` | 1 to 3 | devices and their connections (at most 100 devices, 2000 connections) |
| `device-libraries.json` (in a project) | `harness-project-libraries` | 1 | the library folders of the project, as relative paths (at most 8) |

- The tool writes each file at the lowest version that can hold its content, so an older tool can read it.
- The tool reads a library folder to a depth of three levels and at most 2000 JSON files. It does not follow a hidden folder or a link.
- The tool refuses a conflict with a plain sentence: one ID in two files, or two files with the same name.
- The tool reads the Git state of a library folder without starting Git (IF-12).
- `device-libraries.json` is not part of the project format: it is in no hash and no output. The command line can replace it for one run with `--library FOLDER`. The command line never reads the library folder of the editor.
- A device added from a library has an import record and a link to its library. `device-checked` records who checked it against which ICD, and when.

### Security

A path in `device-libraries.json` must be relative. The tool refuses an absolute path, `~` and `\`.

### Verification

`tests/test_device_library.py`, `tests/test_device_folder.py`, `tests/test_library_pointer.py`, `tests/test_library_link.py`, `tests/test_library_git.py`, `tests/test_subsystem_library.py`, `tests/test_e2e_device_library.py`, `tests/test_device_check.py`.

## IF-09 Extensions and Python plug-ins

### Identification

| Item | Value |
| --- | --- |
| Type | file, and program to program (code in the process of the tool) |
| Sides | project authors and plug-in developers → the tool |
| Place | `PROJECT/extensions/`; installed Python packages with an entry point in the group `harness_design_studio.plugins` |
| Version | extension files: `FORMAT_VERSION` 1; plug-in API: `PLUGIN_API_VERSION` 1 |
| Implementation | `src/harness_design_studio/core/extensions/` |
| Details | HDS-DEV (*Extensions*), HDS-UM (*Extend the tool*), HDS-SEC |

### Characteristics

**Declarative extensions.** A file `extensions/NAME.json` (at most 1 MiB) with `"format": "harness-design-studio-extension"` holds parameters, lookup tables (`exact`, `next_up`, `next_down`, `interpolate`), rules and output tables. A rule gets the ID `x-ID` and applies to a wire, a connector, an interface or a harness. A table goes to `outputs/system/extensions/NAME.csv`. The expressions use the tool's own parser; the tool does not run them as Python. An expression has at most 600 characters and 120 nodes.

**Python plug-ins.** A file `extensions/plugins/NAME.py` (at most 2 MiB) or an installed package. The module has a literal `PLUGIN = {"name": ..., "version": ..., "api": 1, "kinds": [...]}` and a function `register(api)`. The kinds are `rule`, `field`, `table` and `importer`. The tool reads `PLUGIN` without running the module.

**Switch on.** `extensions/enabled.json` (`"format": "harness-design-studio-extensions-enabled"`) lists the files and plug-ins that are on. `extensions --enable` and `--disable` change it.

**Trust.** The tool imports a plug-in only when all these conditions are true:

1. `enabled.json` lists it;
2. the trust store of the user (IF-11) has its name and the SHA-256 hash of its exact source;
3. its declaration is valid and its API version is 1;
4. no policy of the computer stops Python plug-ins (IF-11).

The tool runs the bytes that it hashed. A plug-in has one of these states: loaded, disabled, untrusted, failed, invalid, blocked.

### Security

A trusted plug-in runs with the rights of the user. **There is no sandbox.** A plug-in can do what a Python program can do, also use the network. Trust a plug-in only after you read its source. An administrator can stop all Python plug-ins on a computer (IF-11). `manifest.json` and `run_record.json` list the extensions of each export.

### Verification

`tests/test_extensions_declarative.py`, `tests/test_extensions_expr.py`, `tests/test_extensions_plugins.py`, `tests/test_extensions_cli.py`, `tests/test_plugin_switch.py`, `tests/test_import_wizard_plugins.py`.

## IF-10 Project configuration

### Identification

| Item | Value |
| --- | --- |
| Type | file |
| Sides | engineers ↔ the tool |
| Calls | edit the file; `settings --set` and `--unset`; `config` and its options; **Settings > All settings** in the editor; `api.set_config` |
| Implementation | `src/harness_design_studio/core/model/config.py`, `src/harness_design_studio/core/settings.py`, `src/harness_design_studio/core/configcheck.py` |
| Details | HDS-CFG |

### Characteristics

- Each file `config/NAME.json` has the shape `{"name": NAME, "placeholder": true|false, "values": {...}}`, and the optional comments `_about`.
- `placeholder` stays `true` until an engineer reviews the file. A value `null` is *not set*. The tool ships no engineering values. A standard profile can fill some (`config --apply-profile`).
- The configuration files are part of the model hash; the comments `_about` are not.
- The tool checks each value against its range when it reads the file and before it uses the value. A value out of range is an error and the tool does not use it.

### Errors

A key that the tool does not know puts the file in quarantine, and the tool uses its own placeholder for that file.

### Verification

`tests/test_validate_config.py`, `tests/test_config_about.py`, `tests/test_configcheck_values.py`, `tests/test_settings.py`, `tests/test_settings_edit.py`, `tests/test_profiles.py`, `tests/test_plan_config.py`.

## IF-11 Settings and environment

### Identification

| Item | Value |
| --- | --- |
| Type | file and operating system |
| Sides | the account of the user, the administrator of the computer ↔ the tool |
| Implementation | `src/harness_design_studio/gui/app.py`, `src/harness_design_studio/core/extensions/trust.py`, `src/harness_design_studio/core/extensions/policy.py` |
| Details | HDS-INS (*Where things are stored*) |

### Characteristics

**Places.**

| What | Linux | Windows |
| --- | --- | --- |
| Settings of the editor (theme, scale, role, window layout, recent projects; no design data) | `~/.config/HarnessDesigner/HarnessDesigner.ini` | `%APPDATA%\HarnessDesigner\HarnessDesigner.ini` |
| Settings folder of the tool: `install-id`, `trusted_plugins.json` | `$XDG_CONFIG_HOME/harness-design-studio/` or `~/.config/harness-design-studio/` | `%APPDATA%\HarnessDesignStudio\` |
| Policy of the computer for Python plug-ins | `/etc/harness-design-studio/policy.json` | `%ProgramData%\HarnessDesignStudio\policy.json` |

The policy file is optional and at most 64 KiB. Python plug-ins stay off unless the file holds `{"python_plugins": "allowed"}`. When the tool cannot read the file, the plug-ins stay off.

**Environment variables.**

| Variable | Effect |
| --- | --- |
| `HARNESS_AUTHOR` | the author of the changes and the operator of a run record, when `--author` is not given |
| `HARNESS_DESIGN_STUDIO_CONFIG_DIR` | another settings folder of the tool |
| `HARNESS_DESIGN_STUDIO_NO_PLUGINS` | a value other than empty or `0` stops all Python plug-ins |
| `XDG_CONFIG_HOME`, `APPDATA`, `PROGRAMDATA` | the base folders above |
| `HARNESS_DRC_INPROCESS` | `1` runs the rule check of the editor in the editor process (no helper process, IF-16) |
| `HARNESS_UI_TIMING` | `1` writes timing data of the editor (for diagnosis) |
| `QT_QPA_PLATFORM`, `DISPLAY`, `WAYLAND_DISPLAY` | the display of the editor |

The tool sets `OPENPYXL_LXML` to `False` in its own process.

### Security

The settings hold no design data. The install ID is a random number: it is not a user name or a computer name.

### Verification

`tests/test_settings.py`, `tests/test_ui_settings.py`, `tests/test_no_names_looked_up.py`, `tests/test_plugin_switch.py`, `tests/test_atomic_lock.py`.

## IF-12 Version control and CI

### Identification

| Item | Value |
| --- | --- |
| Type | file |
| Sides | the tool ↔ Git (through the files of the project and of `.git`), CI services |
| Calls | `check`, `merge-fix`, `diff`, `compare`, `log`, `templates` |
| Implementation | `src/harness_design_studio/core/vcs/`, `src/harness_design_studio/core/mergefix.py` |
| Details | HDS-UM (*Use Git and CI*), HDS-CLI (*merge-fix*) |

### Characteristics

- **The tool does not start Git.** It reads `.git` (the current branch, the references, the objects and the index) itself, with limits on the size of each object.
- `.gitattributes` uses the drivers of Git: `generated/generation.json merge=binary` and `journal.jsonl merge=union`. There is no merge driver of the tool. `new` writes the file, and a save or an upgrade adds the journal line when it is missing.
- `check` finds conflict markers and paths that Git did not merge.
- `merge-fix` repairs a project after a merge: it keeps `generation.json` of this branch, keeps both sides of the journal, gives a new ID to a harness or connection of the other branch whose ID is taken, adds a journal entry, generates and checks. It refuses to rename an ID that has a release history.
- A released harness is locked in the design: the tool refuses a change to it, to its interfaces, pins, parts and types, and to the configuration that it uses.
- `templates` copies `ci/build.sh` (`check`, `generate`, `verify`, `drc`, `export`, `verify --outputs`), `ci/github-actions.yml` and `ci/gitattributes`. A CI job uses the exit codes and the JSON output of IF-01.

### Verification

`tests/test_merge_fix.py`, `tests/test_merge_ids.py`, `tests/test_journal_merge.py`, `tests/test_gitinfo.py`, `tests/test_change_control.py`, `tests/test_release_freeze.py`.

## IF-13 Operating system

### Identification

| Item | Value |
| --- | --- |
| Type | operating system |
| Platforms | Ubuntu 24.04 or newer on x86-64; Windows 10 and 11 on x86-64 |
| Run time | Python 3.14 or newer; Qt for Python (PySide6-Essentials) for the editor. The packages bring their own Python and Qt (IF-15) |
| Details | HDS-INS, HDS-SEC, *Verify it yourself in 30 minutes* in HDS-INS |

### Characteristics

| Resource | Use |
| --- | --- |
| Network | **none**. The tool has no network code, no telemetry and no update check. A test fails when a module of the tool imports a network module. A web link is copied to the clipboard; the tool does not open it. |
| Files | the project folder, the output folder, the files that you import, the library folders, the settings places of IF-11 |
| Processes | the helper process of the rule check (IF-16). The packaged editor on Linux can start `zenity`, `kdialog` or `xmessage` to show a start error. Nothing else. |
| System opener | only for a local folder (*Reveal in folder*, *Show folder*); never for a file or a web address |
| Clipboard | text only: links, paths and table cells; the tables accept pasted cells |
| Printing | none in the program; print the PDF, XLSX or ODS files |
| Display (editor) | at least 1280 × 720; on Linux the libraries `libGL.so.1`, `libEGL.so.1` and `libxcb.so.1` |

### Errors

The packaged editor checks the display and the system libraries at the start. When one is missing, it shows the cause and the fix, and stops with exit code 3. In a package, `harness-design-studio-gui --check-system` does only this check.

### Security

A trusted Python plug-in (IF-09) can use the network. The policy of IF-11 can stop all plug-ins.

### Verification

`tests/test_offline.py`, `tests/test_offline_evidence.py`, `tests/test_security.py`, `tests/test_startup_help.py`, `tests/test_fs_safety.py`.

## IF-14 Editor

### Identification

| Item | Value |
| --- | --- |
| Type | person to program |
| Sides | the engineer ↔ `harness-design-studio-gui` |
| Implementation | `src/harness_design_studio/gui/` (Qt Widgets) |
| Details | HDS-UG, HDS-UM |

### Characteristics

- **Areas.** The rail on the left opens the areas: Next step, Home, Model (diagram and devices), Checks, Drawings, Outputs, As-built, Review, Versions and Settings. Around them are the top bar (Generate, Check, Release, Role), the project tree, the Inspector and the Problems panel. Other windows: Library, the import wizard, Export, the guide (F1) and the command palette (Ctrl+K).
- **Roles.** Systems engineer, Electrical engineer and AIT engineer. A role hides tools. It does not hide places: every area has an entry in the **Go** menu in every role.
- **Keyboard.** Settings > Keyboard shortcuts lists every shortcut. Examples: Ctrl+K command palette, Ctrl+G generate, F5 check, Ctrl+E export, Ctrl+Z undo.
- **Accessibility.** Each control has an accessible name. The text is at least 10 px at each scale. The colours meet WCAG 2.2 AA, and colour is never the only sign. The scale goes from 100 % to 200 %. *Reduce motion* stops the animations. The fonts come with the program.
- **Diagram export.** *Export diagram* writes `NAME_block_diagram.svg`, `.pdf` and `.png` to a folder that you select. It writes nothing into the project.
- **Changes.** Each change is one undo step and goes through the same checks, lock and journal as the command line.

### Verification

`tests/test_accessibility.py`, `tests/test_tokens.py`, `tests/test_fonts.py`, `tests/test_ui_layout_sweep.py`, `tests/test_gui_smoke.py`, `tests/test_ui_export_diagram.py`, `tests/test_feature_reach.py`.

## IF-15 Release packages

### Identification

| Item | Value |
| --- | --- |
| Type | file |
| Sides | the release workflow of the project → the administrator or the user who installs the tool |
| Place | the release page of each version |
| Details | HDS-INS |

### Characteristics

| File | Install |
| --- | --- |
| `harness-design-studio_VERSION_amd64.deb` | into `/opt/harness-design-studio`; the programs go on the path; menu entry |
| `harness-design-studio-VERSION-linux-x86_64.tar.gz` | `install.sh` into `~/.local/opt/harness-design-studio` (or `--system`, `--prefix`); `uninstall.sh` |
| `harness-design-studio-VERSION-windows-x86_64-setup.exe` | for one user, no administrator rights |
| `harness-design-studio-VERSION-windows-x86_64.zip` | portable; unpack and run |
| `harness-design-studio-VERSION-release-bundle.tar` | the SBOMs, the notices, the offline audit report and the sources of the LGPL and GPL components |
| `SHA256SUMS`, `SHA256SUMS.sigstore.json` | the checksums of all files, and their signature |

Each package has its own Python and Qt. Check a download with `sha256sum -c SHA256SUMS` (Linux) or `Get-FileHash` (Windows). The Windows files have no code signature.

### Verification

`tests/test_installers.py`, `tests/test_packages_windows.py`, `tests/test_packaging_metadata.py`, `tests/test_release_bundle.py`, `tests/test_scf.py`.

## IF-16 Helper process of the rule check

### Identification

| Item | Value |
| --- | --- |
| Type | program to program, on the same computer (internal) |
| Sides | the editor process ↔ a child process of the same program |
| Start | `python -P -m harness_design_studio.core.drc.worker`; in a package, `harness-design-studio-gui --drc-worker` |
| Implementation | `src/harness_design_studio/gui/drc_process.py`, `src/harness_design_studio/core/drc/worker.py` |

### Characteristics

- The editor runs the rule check in a child process, so the window stays responsive.
- The two processes use only the standard input and output pipes of the child. Each message is a length of 8 bytes (big-endian) and a Python pickle. The editor sends the project; the child sends the findings and then `done`, or `error` with the cause.
- The child does not have the current folder on its module path (`-P`).
- The check stops after 180 s. When the child stops, does not answer or cannot start, the editor runs the check in its own process. `HARNESS_DRC_INPROCESS=1` always does this.

### Security

The pickle format runs code when it is read. The tool accepts it here because both ends are the same program and the data goes only through the pipes of the child.

### Verification

`tests/test_drc_process.py`, `tests/test_exit_with_worker.py`, `tests/test_security.py`.

## Verification summary

| Interface | What the tests check |
| --- | --- |
| IF-01 | every command and option, the exit codes, the JSON keys of each command, the lock of each writing command |
| IF-02 | every public name and signature against the snapshot, the results, the exceptions |
| IF-03 | the format, the content rules, the upgrade from each older format, the save, the lock, the recovery, the limits |
| IF-04 | that each schema accepts the files that the tool writes |
| IF-05 | each output file against stored copies, the notices, the independent verifier |
| IF-06 | the tables, their units and that the tool can read them again |
| IF-07 | each import, its columns, units, limits and record |
| IF-08 | each library file, the folder rules, the links and the conflicts |
| IF-09 | the declarative files, the expressions, the trust rules, the policy switch |
| IF-10 | the ranges of each value, the comments, the profiles |
| IF-11 | that no name is looked up, the trust store, the policy |
| IF-12 | the merge repair, the conflict check, the release locks |
| IF-13 | that no module imports a network module, the start checks |
| IF-14 | the accessible names, the colours, the layout at each scale, that each feature has an entry |
| IF-15 | the content of each package, the checksums, the bundle |
| IF-16 | the start of the helper, its path, the fallback |

`tests/test_icd_document.py` checks that this document names every command of the program, every environment variable that the tool reads and the version numbers of the formats.
