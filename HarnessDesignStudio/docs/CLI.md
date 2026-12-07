# Command line reference

Generated from the program by `python -m tools.gen_cli_docs`; do not edit by hand. `project` is a project folder. Run `harness-design-studio COMMAND --help` for the same text in a terminal. `harness` still works as a short alias of `harness-design-studio` (the same program).

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | success (warnings are allowed) |
| 1 | the project has errors, or a step is blocked (for example a release, or an import or `config` that found problems and changed nothing, or an import of a file with nothing in it) |
| 2 | usage error, or a project or file that could not be read |
| 130 | interrupted with Ctrl-C |

A project with damaged files (a file that is not valid, a link, over 64 MB or unreadable) is refused with exit 2 and the damaged file named by every command that reports on it or changes it: `drc`, `verify`, `export`, `generate`, `config`, `library`, `log`, `diff`, `compare`, `review`, `release`, `new-version` (and its older name `revise`), `migrate` and the imports. Only `validate` and `check` read it and list the damage (exit 1), so you can see what to repair. With Ctrl-C a command prints `interrupted` and ends with 130 (if it was saving, run `harness-design-studio validate`). A reader that closes the pipe (`harness-design-studio generate | head -1`) does not stop the command: it still finishes and saves.

An import whose file says what the project already holds changes nothing, prints `Already up to date.` and ends with 0, so it can run again on every build. Every command that changes a project takes the same lock as the app, so the two never write at once. The commands that import data (`import-parts`, `import-lengths`, `import-build-data`, `import-netlist`, `import-pinout`, `import-devices`) and `add-device` accept `--dry-run`: they show what they would do and change nothing; `config --ampacity-csv` does not. The option `--author NAME` (given before the command) names who is making the changes of a run in the change journal of a project that has one; the environment variable `HARNESS_AUTHOR` does the same, and without either the journal records `unknown`: no name is looked up (not Git's `user.name`, not the user of the computer).

What an import prints. Every import that reads a file says what it read before it lists the rows: `Read 12 row(s) of segment lengths from lengths.csv (sha256 117043908312).`, `Columns read: harness -> harness, segment -> segment, length -> length`, a line `warning: the column 'Notes' is not read; its values are not imported.` for every column that is left out, and the unit: `Unit: length in mm (assumed; --unit says another).` or `Unit: length in in (given with --unit).`. A value that is converted is shown with the value as written, its unit and the value stored: `Converted, row 2 (ZZ-1): 0.25 kg = 250 g`; `import-lengths` shows it on the line of its row, `row 2: OK W001 / W001-L1: 850 mm = 0.85 m`. A row that is dropped says why: `row 3: ERROR Harness 'W009' does not exist`. An import that is applied (not with `--dry-run`) records the file in the project, in `imports/records.json` (kind, file name, SHA-256, rows read, rows dropped with the reason, values converted, columns read and left out, unit, tool version; no time and no absolute path), and ends with `Import record: lengths:lengths.csv written to imports/records.json.`; importing the same file again replaces its record, and an unchanged file changes nothing. `harness-design-studio imports` lists the records and shows whether a source file has changed since. With `--json` every import prints the same facts as the last key, `import` (the record, with `record_written` true when this run wrote it, and the `warnings` of `import-build-data`), and `imports --json` prints `records_file`, `count`, `sources_changed` and the `imports` with their `status` and `current_sha256`.

The device library (`libraries`, `add-device`, `update-device`, `save-device`): the libraries are the folders of `--library FOLDER` (repeatable; they replace the rest for the run), else those of the project's `device-libraries.json`; the command line never reads the editor's library folder. These commands end with 1 when a change is refused and nothing was changed (an ID the project has already, a device in two libraries, a change a released harness locks, a part conflict, a device file that differs without `--replace`) and when `update-device --check` finds a device that follows a library and differs from it; with 2 when a device or a library cannot be found or read. `update-device` without `--apply` changes nothing. `libraries --add` and `--remove` change `device-libraries.json` at once, outside undo and the change journal.

The examples show the form of each command with example names. They do not all work on any project: `release` is blocked until its conditions are met (placeholder configuration, unapproved parts, missing gauges and lengths; see [`GETTING_STARTED.md`](GETTING_STARTED.md)), and `new-version` works only on a released harness.

## Contents

- [JSON output](#json-output): `--json` on every command that has a result in data form
- Start: [`new`](#harness-design-studio-new), [`templates`](#harness-design-studio-templates), [`schema`](#harness-design-studio-schema)
- Check: [`validate`](#harness-design-studio-validate), [`check`](#harness-design-studio-check), [`drc`](#harness-design-studio-drc), [`verify`](#harness-design-studio-verify)
- Explain: [`explain`](#harness-design-studio-explain), [`routing`](#harness-design-studio-routing), [`settings`](#harness-design-studio-settings), [`workflow`](#harness-design-studio-workflow)
- Overrides and change history: [`override`](#harness-design-studio-override), [`waive`](#harness-design-studio-waive), [`deviation`](#harness-design-studio-deviation), [`journal`](#harness-design-studio-journal)
- Generate and export: [`generate`](#harness-design-studio-generate), [`export`](#harness-design-studio-export), [`export-data`](#harness-design-studio-export-data), [`document`](#harness-design-studio-document), [`icd`](#harness-design-studio-icd)
- Team use with Git: [`merge-fix`](#harness-design-studio-merge-fix)
- Bring in data: [`config`](#harness-design-studio-config), [`library`](#harness-design-studio-library), [`import-parts`](#harness-design-studio-import-parts), [`import-lengths`](#harness-design-studio-import-lengths), [`import-netlist`](#harness-design-studio-import-netlist), [`import-pinout`](#harness-design-studio-import-pinout), [`pin-rows`](#harness-design-studio-pin-rows), [`wires`](#harness-design-studio-wires), [`import-devices`](#harness-design-studio-import-devices), [`import-subsystem`](#harness-design-studio-import-subsystem), [`import-build-data`](#harness-design-studio-import-build-data), [`import-interfaces`](#harness-design-studio-import-interfaces), [`import-connections`](#harness-design-studio-import-connections), [`imports`](#harness-design-studio-imports)
- Write data out: [`export-pinout`](#harness-design-studio-export-pinout), [`export-devices`](#harness-design-studio-export-devices), [`export-subsystem`](#harness-design-studio-export-subsystem)
- Device library: [`libraries`](#harness-design-studio-libraries), [`add-device`](#harness-design-studio-add-device), [`update-device`](#harness-design-studio-update-device), [`save-device`](#harness-design-studio-save-device), [`device-checked`](#harness-design-studio-device-checked)
- Record what was built: [`export-asbuilt`](#harness-design-studio-export-asbuilt), [`import-asbuilt`](#harness-design-studio-import-asbuilt), [`asbuilt`](#harness-design-studio-asbuilt)
- Review, release and change: [`review`](#harness-design-studio-review), [`release`](#harness-design-studio-release), [`new-version`](#harness-design-studio-new-version), [`revise`](#harness-design-studio-revise), [`diff`](#harness-design-studio-diff), [`log`](#harness-design-studio-log), [`compare`](#harness-design-studio-compare)
- Extend the tool: [`extensions`](#harness-design-studio-extensions), [`trust`](#harness-design-studio-trust), [`import-plugin`](#harness-design-studio-import-plugin)
- Maintenance: [`migrate`](#harness-design-studio-migrate)

## JSON output

Every command that has a result in data form takes `--json`. The usual text lines are then not printed; one JSON document is, and the exit code is the one the command has without the option (the table above). It has no time, no user name and no absolute path, its lists are in a fixed order (by ID, as the text shows them) and the same design gives the same bytes, so it can be compared and kept in Git. `ok` comes first and is true when the exit code is 0. A command that cannot run at all (a project that cannot be read, a wrong option) writes its message to the standard error as before and prints nothing to the standard output; a command that ran and was refused (`generate` with errors, `export` that failed its check, `release` that is blocked) still prints its document, with `ok` false and the reasons in it. The same documents are what the Python interface gives ([`user-manual/script-the-tool.md`](user-manual/script-the-tool.md)).

`explain OBJECT --json` prints a list of derivations (each with the keys of the row `explain OBJECT` below; `model_page` is the page of `docs/models/` that explains the kind of derivation, and a derivation whose result is a text also has `text` after `missing`) and `settings --json` the document of settings, definitions and assumptions, both without an `ok`; `explain --all --out FOLDER --json` prints the document below, and `explain DEVICE --json` for a device the document `explain DEVICE` (the library device it follows, its state and the import record that links it; null where there is none). `export --out FOLDER` writes the outputs to FOLDER instead of `<project>/outputs`. `export` and `generate` take `--run-record [--author NAME]`: the record of the run (`run_record.json`) is then written into the outputs folder, outside every hash, and their document gains the key `run_record` (the name of the file); without the option no record is written and the document is as listed. `config` prints every engineering value with its unit, its use, whether it is set and where it came from, and the values it refused, in the order of the hand-over list; `comment_warnings` lists the comments `_about` of the config files that are out of date. `settings --annotate` and `--no-annotate` print the document `settings --annotate`. `pin-rows` prints the record of `row_layout_of` of the Python interface with `changed` before it: `kind` is `part` or `connector`, `rows` the rows from the top of the face (for a connector only its pins, a row keeping its number, so a row none of whose names is a pin is an empty list), `rings` whether they are the rings of a circular insert, `source` where they come from (`own`, `part`, `mated`: the device connector a connector of a harness plugs into, or `none`), `source_id` that part or connector, and `text` the short form (`1–11 / 12–21`). `import-pinout` lists in `row_layouts` the connectors that a *Pin row* column gave rows of their own. `wires` gives `harness` (its ID), `wires` (one `FROM TO signal` line per wire, the form `--import` takes), `added` (how many wires `--import` added), `problems` (the lines it could not take; nothing is changed then) and `changed`.

| Command | Keys of the document |
| --- | --- |
| `new` | `ok`, `name`, `template`, `devices`, `interfaces` |
| `new --list` | `ok`, `templates` |
| `templates`, `schema` | `ok`, `count`, `files` |
| `validate`, `check` | `ok`, `devices`, `interfaces`, `connectors`, `harnesses`, `errors`, `warnings`, `issues` |
| `drc` | `ok`, `model_hash`, `rules_run`, `open_errors`, `open_warnings`, `open_notes`, `waived`, `placeholder_config`, `findings` |
| `verify` | `ok`, `interfaces_checked`, `wires_checked`, `stale`, `issues` |
| `settings` | `settings`, `plan`, `definitions`, `assumptions` |
| `settings --annotate` | `ok`, `action`, `files`, `unchanged`, `changed` |
| `explain --all` | `ok`, `count`, `without_value`, `files` |
| `explain DEVICE` | `ok`, `device`, `name`, `follows`, `state`, `library`, `file`, `record`, `message` |
| `explain OBJECT` | `id`, `subject`, `quantity`, `value`, `unit`, `equation`, `inputs`, `steps`, `check`, `assumptions`, `reference`, `missing`, `model_page` |
| `routing` | `ok`, `harness`, `name`, `origin`, `branches`, `connectors`, `segments`, `branch_points`, `lengths_missing`, `wires_without_route`, `splices` |
| `export-data` | `ok`, `count`, `model_hash`, `files`, `run_record` |
| `generate` | `ok`, `saved`, `added`, `changed`, `unchanged`, `removed`, `frozen`, `kept_locks`, `findings`, `interfaces_checked`, `wires_checked`, `verify_issues` |
| `export` | `ok`, `written`, `blocked`, `model_hash`, `drawings_removed`, `harness_plans_removed`, `file_count`, `files`, `harness_plans`, `issues` |
| `merge-fix` | `ok`, `result`, `conflicts`, `problem`, `generate`, `check`, `dry_run`, `renamed`, `versions` |
| `config` | `ok`, `set_count`, `total`, `values`, `problems`, `placeholder_files`, `waiting_for_decision`, `counterpart_pairs`, `release_distinct_roles`, `comment_warnings`, `changes` |
| `library` | `ok`, `name`, `version`, `source`, `date`, `changed` |
| `import-parts` | `ok`, `dry_run`, `changed`, `ready`, `problems`, `left_out`, `rows`, `library`, `import` |
| `import-lengths` | `ok`, `dry_run`, `changed`, `ready`, `problems`, `hint`, `rows`, `import` |
| `import-build-data` | `ok`, `dry_run`, `changed`, `kind`, `counts`, `rows`, `import` |
| `import-interfaces`, `import-asbuilt` | `ok`, `dry_run`, `changed`, `counts`, `rows`, `import` |
| `import-connections` | `ok`, `dry_run`, `changed`, `connections`, `harnesses`, `rows` |
| `import-netlist` | `ok`, `dry_run`, `changed`, `rows`, `warnings`, `unmatched_signals`, `renamed_signals`, `import` |
| `import-pinout` | `ok`, `dry_run`, `changed`, `connectors`, `pins`, `rows`, `warnings`, `unmatched_signals`, `ports`, `row_layouts`, `renamed_signals`, `import` |
| `import-devices` | `ok`, `dry_run`, `changed`, `rows`, `notes`, `import` |
| `import-devices --list` | `ok`, `devices` |
| `import-subsystem` | `ok`, `dry_run`, `changed`, `name`, `connections`, `rows`, `notes`, `import` |
| `imports` | `ok`, `records_file`, `count`, `sources_changed`, `imports` |
| `libraries` | `ok`, `source`, `changed`, `libraries`, `problems`, `devices` |
| `add-device` | `ok`, `dry_run`, `changed`, `devices`, `sources`, `records`, `notes`, `skipped`, `taken` |
| `update-device` | `ok`, `apply`, `check`, `differ`, `changed`, `devices` |
| `save-device` | `ok`, `device`, `library`, `file`, `changed`, `record`, `notes` |
| `device-checked` | `ok`, `device`, `changed`, `checked`, `icd_from_connectors` |
| `import-subsystem --show` | `ok`, `name`, `description`, `devices`, `connectors`, `connections`, `device_list` |
| `export-pinout` | `ok`, `device`, `pin_rows`, `columns`, `rows`, `written` |
| `export-devices` | `ok`, `devices`, `connectors`, `notes` |
| `export-subsystem` | `ok`, `name`, `devices`, `connectors`, `connections` |
| `icd` | `ok`, `written`, `file`, `pages`, `model_hash`, `open_items` |
| `document` | `ok`, `changed`, `harness`, `system`, `title`, `company`, `contact`, `plans` |
| `pin-rows` | `ok`, `changed`, `object`, `kind`, `rows`, `rings`, `source`, `source_id`, `text` |
| `wires` | `ok`, `changed`, `harness`, `added`, `problems`, `wires` |
| `review`, `release` | `ok`, `action`, `by`, `notes`, `blockers`, `outputs` |
| `new-version`, `revise` | `ok`, `action`, `by`, `kind`, `notes`, `blockers`, `outputs` |
| `diff` | `ok`, `harness`, `from`, `to`, `read_as`, `added`, `removed`, `changed`, `changes` |
| `compare` | `ok`, `added`, `removed`, `changed`, `changes`, `not_compared` |
| `log` | `ok`, `harness`, `entries` |
| `migrate` | `ok`, `migrated`, `from_version`, `to_version`, `backup`, `record`, `self_check`, `gitattributes`, `outputs_version` |
| `migrate --dry-run` | `ok`, `dry_run`, `up_to_date`, `from_version`, `to_version`, `files`, `counts_before`, `counts_after`, `model_hash_before`, `model_hash_after`, `hash_equal`, `exports_equal`, `baselines_intact`, `journal_entry`, `lost`, `notes`, `versions`, `nothing_but_versions`, `versions_mapped` |
| `journal` | `ok`, `has_journal`, `count`, `entries` |
| `journal --start` | `ok`, `started`, `file` |
| `override` | `ok`, `wire`, `action`, `changed`, `overrides`, `derivation` |
| `waive` | `ok`, `action`, `finding`, `count`, `waivers` |
| `deviation` | `ok`, `action`, `finding`, `count`, `deviations` |
| `workflow` | `ok`, `steps` |
| `asbuilt` | `ok`, `records`, `complete`, `missing`, `out_of_limit`, `within_limit`, `not_compared`, `differs_from_design`, `stale_records`, `harnesses`, `lines` |
| `export-asbuilt` | `ok`, `rows`, `columns`, `written` |
| `extensions` | `ok`, `has_folder`, `python_plugins_blocked`, `enabled_declarative`, `enabled_plugins`, `files`, `plugins`, `items`, `issues` |
| `trust` | `ok`, `action`, `name`, `version`, `sha256`, `lines`, `where`, `trusted`, `changed` |
| `import-plugin` | `ok`, `dry_run`, `changed`, `importer`, `rows`, `notes` |

## Start

### harness-design-studio new

Create a project folder from one of the bundled examples. `harness-design-studio new --list` shows them. The folder must not exist yet or be empty. The new project starts a change journal (journal.jsonl: who changed what, when and why) unless you give --no-journal.

`harness-design-studio new [folder] [options]`

| Argument | Meaning |
| --- | --- |
| `folder` | the new project folder |
| `--template TEMPLATE` | which example to start from (default blank) |
| `--name NAME` | project name (default: the example's name) |
| `--list` | list the examples and exit |
| `--no-journal` | do not start a change journal (journal.jsonl) for the new project |
| `--annotate-config` | write the unit, range, source and use of every setting into the config files as comments (`_about`); off by default |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio new --list
harness-design-studio new --list --json
harness-design-studio new my-design --name "My first design"
harness-design-studio new wheel-link --template first-steps
harness-design-studio new wheel-link --template first-steps --annotate-config
```

### harness-design-studio templates

Copy the bundled templates for the imports, CI scripts and the review checklist. The folder must not exist yet or be empty.

`harness-design-studio templates folder [options]`

| Argument | Meaning |
| --- | --- |
| `folder` | where to put the templates |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio templates my-templates
harness-design-studio templates my-templates --json
```

### harness-design-studio schema

Write one JSON Schema per kind of project file, made from the program's own model, and a settings fragment that maps the files to them. For people who edit project files by hand. Nothing is downloaded. The folder must not exist yet or be empty.

`harness-design-studio schema folder [options]`

| Argument | Meaning |
| --- | --- |
| `folder` | where to put the schemas (for example my-design/schemas) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio schema my-design/schemas
harness-design-studio schema my-design/schemas --json
```

## Check

### harness-design-studio validate

check a project folder for errors and inconsistencies

`harness-design-studio validate project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio validate my-design
harness-design-studio validate my-design --json
```

### harness-design-studio check

validate, plus detect problems left behind by Git merges

`harness-design-studio check project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio check my-design
harness-design-studio check my-design --json
```

### harness-design-studio drc

run the design rule check and print the report (waived findings included)

`harness-design-studio drc project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio drc my-design > drc-report.md
harness-design-studio drc my-design --json > drc-findings.json
```

### harness-design-studio verify

independently verify the generated harnesses against the interfaces

`harness-design-studio verify project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--outputs` | also check <project>/outputs against the design |

Examples:

```
harness-design-studio verify my-design
harness-design-studio verify my-design --outputs
harness-design-studio verify my-design --json
```

## Explain

### harness-design-studio explain

Show how the numbers and decisions of one object were made. For a wire: its length, the choice of its gauge (the gauges tried, the limit of each after derating, its drop, the first that passes; not part of --all), the current its gauge may carry after derating, the voltage drop over it and its share of the mass, then its label, its colour, its shield group and the pins at its ends. For a harness: its mass, whether it is ready to build and each check behind that, its test limits, why its interfaces share it, its shield groups and its connectors; HARNESS.T001 explains the limits of one test. For an interface: which harness carries it and why, its connectors, the contact current and its pins. For a connector: why it is the connector (or the mating part), its pin rows with where they come from (its own, its part's or those of the device connector it plugs into; only while it has rows) and its label; for CONNECTOR.PIN: why the signal is on that pin; for a shield group (W001-S1): why it exists and its ends. For a segment of the routing (W001-L3): its two nodes, its length and where the length came from (entered or imported; kept by Generate on a harness Generate made) and the wires through it; for a branch point (W001-B2): the segments that meet it and the connectors beyond each; for a splice (W001-X1): its part and, for each node, the ends of the net it joins. For a part: why the bill of materials has its quantity. For INTERFACE.CONNECTOR (the object of a current-over-contact finding): the limit of the contacts. For a finding, by the ID `drc --json` gives it (current-over-wire.W001-001, part-unapproved.EX-WIRE-SINGLE, a note of the checks not run such as unchecked-config.emc): what the editor's Explain shows, the limit the rule checked and how it was derived, or, for a rule that is a yes/no check, what it compares, the statement of the finding, the configuration the rule reads and what it saw; an ID is looked up among the findings only when it names no object, so an object keeps its meaning. For each: the equation, the inputs with their units and where each comes from (a key of config/*.json, a field of the design or the program), the intermediate results, what the result is checked against, and the assumptions built into the program that it rests on. The numbers are the ones `generate` and `drc` use. The last line names the page of docs/models/ that explains the model behind each kind of number shown (`Model page: docs/models/wire-sizing.md`). `--json` prints the same as data (a list; each derivation also has the key `model_page`). With `--all --out FOLDER` it writes every derivation of the project to FOLDER as `derivations.json` and `derivations.csv`: no time, user or path is in them, so the same design gives the same files; with `--json` as well it prints how many it wrote instead of the line of text. Without `--out` nothing is written.

`harness-design-studio explain project [OBJECT] [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `OBJECT` | a wire (W001-001), a harness (W001), a test (W001.T001), an interface (IF-001), a connector (GPSU1-J01), a pin (MTQ1-J01.1), a shield group (W001-S1), a segment (W001-L3), a branch point (W001-B2), a part (EX-WIRE-SINGLE), INTERFACE.CONNECTOR (IF-001.GPSU1-J01) or a finding (unconfirmed.IF-001, as drc --json gives its ID) |
| `--json` | print the derivations as JSON |
| `--all` | every derivation of the project (instead of OBJECT) |
| `--out OUT` | with --all: the folder for derivations.json and derivations.csv |
| `--library FOLDER` | for a device: a device library folder to use instead of the project's device-libraries.json (repeat for more) (repeatable) |

Examples:

```
harness-design-studio explain wheel-link W001-001
harness-design-studio explain wheel-link W001
harness-design-studio explain wheel-link EX-WIRE-SINGLE
harness-design-studio explain wheel-link --all --out wheel-link-derivations
harness-design-studio explain wheel-link IF-001.GPSU1-J01
harness-design-studio explain wheel-link W001-001 --json
harness-design-studio explain wheel-link PCDU1
harness-design-studio explain wheel-link --all --out wheel-link-derivations --json
harness-design-studio explain flatsat-build W005-L3
harness-design-studio explain flatsat-build W005-B1
```

### harness-design-studio routing

Show the routing tree of one harness, read only. For each segment (in natural ID order): its two nodes (a cable connector with the device connector it plugs into, or a branch point with its name), its length and where the length came from (entered; imported, with the file and the row of the import record; not set) and, on a harness Generate made, that Generate keeps it; then the wires through it, those whose one path between their connectors takes the segment. For each branch point: the connectors beyond it on each segment that meets it. For each splice (a node of the tree like a connector): its part and the wires on each node. The rows are those of segments.csv and of the sheet Routing that `export` writes for a harness with a branch point. A harness with no branch point prints its segments, if any, and says that it does not branch. Changes nothing. Lengths are entered in the editor or with `import-lengths`; `explain DIR SEGMENT` and `explain DIR BRANCH-POINT` explain one of them.

`harness-design-studio routing project HARNESS [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `HARNESS` | the harness (W001) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio routing flatsat-build W005
harness-design-studio routing flatsat-build W005 --json
```

### harness-design-studio settings

The Assumptions page on the command line. For every setting: the value in force, its unit, whether it is set by the project, the tool's own default (the behaviour before the setting existed) or not set, what depends on it and where the number comes from; then the assumptions built into the tool, each with the settings that parameterise it, and the fixed definitions, and the settings of the harness plans (config/harness_plan.json) in a section of their own. `--json` prints the same as data (the harness plans under `plan`). `--set FILE.KEY=VALUE` changes one value of any setting listed, the harness plans included: VALUE is JSON (model.service_loops_per_wire=0, naming.harness='"H{n:03d}"') or text as a person types it (a word, yes or no, names separated by commas); `FILE.KEY=@PATH` reads the value as JSON from a file (a long table, a colour code), and `@@` stands for a value that starts with @. `--unset FILE.KEY` takes a value out, so the tool's default applies again. All values of one run are checked together and set as one step; one that is refused (outside its range, a name pattern that Generate would not use, frozen by a release) changes nothing. `--annotate` writes the unit, range, source and use of every setting into the config files themselves, under the reserved key `_about` (comments for a person with an editor; opt-in; never a setting; outside every hash and every written output) and refreshes them; `--no-annotate` takes them out again. Neither creates a file. With `--json` they print the files written.

`harness-design-studio settings project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the settings as JSON |
| `--set FILE.KEY=VALUE` | set one value (VALUE as JSON or as text, @PATH for a JSON file, for example model.service_loops_per_wire=0); repeat for several (repeatable) |
| `--unset FILE.KEY` | take one value out, so the tool's default applies again; repeat for several (repeatable) |
| `--annotate` | write (or refresh) the comments `_about` in every config file: unit, range, source and use of each setting |
| `--no-annotate` | take the comments `_about` out of every config file |

Examples:

```
harness-design-studio settings wheel-link
harness-design-studio settings wheel-link --json
harness-design-studio settings wheel-link --set model.service_loops_per_wire=0
harness-design-studio settings wheel-link --annotate
harness-design-studio settings wheel-link --no-annotate --json
```

### harness-design-studio workflow

The workflow in one table: define the devices, connect them, set the engineering values, generate, check, enter the build data, write the outputs, release, record what was built. For each step: what it uses (project files, configuration, outputs), what it makes, the command and the place on screen, the intermediate results you can look at and, where the tool allows it, change (the sizing of a wire, the segmentation groups, the pin allocation, the readiness checks, the derived lengths), and where the project stands: done, to do, pending (values or build data are missing), stale (older than the design), needs attention (a check failed, an as-built value is out of its limit) or blocked (with the steps before it that are not done). The status is worked out from the project and, with --outputs, from the folder the outputs were written to; nothing is changed. The same table is the page docs/user-manual/follow-the-workflow.md.

`harness-design-studio workflow project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--outputs FOLDER` | the folder the outputs were written to (default: <project>/outputs) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio workflow wheel-link
harness-design-studio workflow wheel-link --json
harness-design-studio workflow wheel-link --outputs wheel-link-outputs
```

## Overrides and change history

### harness-design-studio override

Override a value of a generated wire deliberately: `override DIR WIRE FIELD VALUE --reason TEXT` (FIELD is gauge_awg, part_id, colour or length_m). A reason is required and is refused when it is empty. The tool keeps the value when the harnesses are generated again, records the reason with the wire (who and when in the journal), flags the wire everywhere, and explains the consequences: the value the design would give, and the current limit and voltage drop of the value you set. `--clear FIELD` gives one field back to generation (the value is cleared; the next `generate` gives the wire the design's value). With no FIELD it shows the overrides of the wire. A released harness cannot be changed.

`harness-design-studio override project wire [field] [value] [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `wire` | wire ID, for example W001-001 |
| `field` | gauge_awg, part_id, colour or length_m |
| `value` | the value to set |
| `--reason REASON` | why (required with a value) |
| `--clear FIELD` | give this field back to generation |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio override wheel-link W001-001 gauge_awg 20 --reason "Heater load added after CDR, see ECR-114"
harness-design-studio override wheel-link W001-001 length_m 2.4 --reason 'Measured on the mock-up'
harness-design-studio override wheel-link W001-001
harness-design-studio override wheel-link W001-001 --clear gauge_awg
```

### harness-design-studio waive

A waiver accepts a warning with a reason: the finding is closed for the release and the exit codes, and stays listed as waived. `waive DIR` lists the waivers, with who and when from the journal, and says `no longer fits` where the finding changed since (such a waiver does not apply); `waive DIR FINDING --reason TEXT` waives one (FINDING is the finding ID of `drc`, for example spare-pins.OBC1-J01; the reason is at least 10 characters; a waiver that no longer fits is replaced); `--remove` takes it back, and the finding is open again. An error of an electrical rule is accepted with `deviation`. The journal keeps every waiver and every removal. Exit 2 for an unknown finding or a missing reason, 1 when the waiver is refused.

`harness-design-studio waive project [finding] [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `finding` | the finding ID |
| `--reason REASON` | why the warning is accepted (at least 10 characters) |
| `--remove` | take the waiver back |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio waive wheel-link
harness-design-studio waive wheel-link spare-pins.OBC1-J01 --reason "Spare pins agreed with the customer, MoM-12"
harness-design-studio waive wheel-link spare-pins.OBC1-J01 --remove
```

### harness-design-studio deviation

A deviation accepts an error of an electrical rule (wire current, voltage drop, contact current, bundle current, working voltage, temperature margin, signal levels) with a reason, keeps it visible everywhere marked as a deviation, and lets a release go on. `deviation DIR` lists them, with who and when from the journal; `deviation DIR FINDING --reason TEXT` records one (FINDING is the finding ID of `drc`, for example current-over-wire.W001-001; the reason is at least 10 characters); `--remove` takes it back. A deviation does not meet the requirement: it records that a person accepted the error.

`harness-design-studio deviation project [finding] [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `finding` | the finding ID |
| `--reason REASON` | why the error is accepted (at least 10 characters) |
| `--remove` | take the deviation back |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio deviation wheel-link
harness-design-studio deviation wheel-link current-over-wire.W001-001 --reason "Accepted by the PA board, NCR-17"
harness-design-studio deviation wheel-link current-over-wire.W001-001 --remove
```

### harness-design-studio journal

The change journal: an entry for every change of a design input, a configuration value, an override, a waiver or deviation, a part approval and a release, with who made it, when (UTC), the value before and after, and the reason where the model holds one. Entries are made when the project is saved, so every way of changing it is recorded; generation is one entry for each harness. The journal is the file journal.jsonl (one entry per line), which a project has only if you start one (`new` starts one; `--start` starts one for an existing project): it is append-only, an entry cannot be changed or removed, and a damaged journal is reported by `validate`. Git keeps the entries that two branches added (`merge=union` in `.gitattributes`); `merge-fix` then records the merge. The entries are numbered in the order of the journal (by time, then author), so a merge can give the later entries new numbers. A kind of entry this version does not know is shown as `other`. It is not part of the model hash or of any written output. The author is the global option `--author`, else the environment variable HARNESS_AUTHOR, else `unknown` (no name is looked up). `--json` prints the entries as one document; `--object` selects one object (W001-001, wire:W001-001, derating.bundle_derating); `--since SEQ` the entries after number SEQ.

`harness-design-studio journal project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--since SEQ` | only entries numbered above SEQ |
| `--object ID` | only entries about this object |
| `--start` | start a journal for a project that has none (writes journal.jsonl) |

Examples:

```
harness-design-studio journal wheel-link
harness-design-studio journal wheel-link --start
harness-design-studio journal wheel-link --object W001-001
harness-design-studio journal wheel-link --since 12 --json
harness-design-studio --author 'A. Engineer' override wheel-link W001-001 colour red --reason 'Colour code of the program'
```

## Generate and export

### harness-design-studio generate

generate harnesses from the interfaces and save the project

`harness-design-studio generate project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--run-record` | also write run_record.json (time in UTC, operator, tool version, platform, Python version, model hash) next to the files: it is outside every hash, and written only with this option |
| `--author NAME` | with --run-record: who ran it (default: the environment variable HARNESS_AUTHOR, else unknown; no name is looked up) |

Examples:

```
harness-design-studio generate my-design
harness-design-studio generate my-design --json
harness-design-studio generate my-design --run-record
```

### harness-design-studio export

write the build workbook of every harness, the tables and exports to <project>/outputs and verify them (add --drawings for the PDF drawings, --harness-plan for the harness plans, --icd for the interface control document)

`harness-design-studio export project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--run-record` | also write run_record.json (time in UTC, operator, tool version, platform, Python version, model hash) next to the files: it is outside every hash, and written only with this option |
| `--author NAME` | with --run-record: who ran it (default: the environment variable HARNESS_AUTHOR, else unknown; no name is looked up) |
| `--generate` | generate first when the design changed after the last generate, then export (without it, an export from out-of-date plans warns and writes the files of the last generated plans) |
| `--drawings` | also write the PDF and SVG drawings of the harnesses (off by default: the build workbook is the main output) |
| `--harness-plan` | also write the harness plan of each harness, harnesses/<ID>/<ID>_plan.ods (a spreadsheet with formulas in the users' layout; off by default). An export without it into a folder whose last export had the plans removes them |
| `--icd` | also write the interface control document, system/icd.pdf (off by default; the command icd writes it with a number, an issue and a date) |
| `--out OUT` | the folder to write the outputs to (default: <project>/outputs) |

Examples:

```
harness-design-studio export my-design
harness-design-studio export my-design --drawings
harness-design-studio export my-design --harness-plan --json
harness-design-studio export my-design --icd
harness-design-studio export my-design --out my-outputs --json
harness-design-studio export my-design --run-record --author "A. Engineer"
```

### harness-design-studio export-data

Write the numbers behind the outputs to FOLDER as open data. For each result a JSON file (with a format number, the tool version, the model hash, the columns with their units and the rows) and a CSV file with the same rows and the unit in each heading: wire_sizing (current, gauge and its cross-section in mm², ampacity, the derating factors, the bundle size, the limit, the length, the voltage drop and its limit and margin, the part), segmentation_groups and segmentation_interfaces, pin_allocation, rule_results (actual, limit, margin, verdict), readiness, lengths (with the basis of each), mass and mass_wires, bom and bom_contributions, findings, test_limits, settings (every setting in force with its value, unit and origin) and devices (who checked each device, when, against which ICD, and whether it changed since); also configuration.json (the configuration files as the tool used them, with their placeholder flags) and provenance.json (tool version, model hash, the files imported, and a hash of every other file written). No file holds a time, a user name or a path, so the same design written twice gives the same bytes. With --run-record, run_record.json is written beside them (time, operator, tool version): it is not part of the set. The project is not changed. `--json` prints the list of files.

`harness-design-studio export-data project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--out OUT` | the folder for the files (made if missing) |
| `--run-record` | also write run_record.json (time in UTC, operator, tool version, platform, Python version, model hash) next to the files: it is outside every hash, and written only with this option |
| `--author NAME` | with --run-record: who ran it (default: the environment variable HARNESS_AUTHOR, else unknown; no name is looked up) |
| `--json` | print the list of files as JSON |

Examples:

```
harness-design-studio export-data my-design --out my-design-data
harness-design-studio export-data my-design --out my-design-data --json
harness-design-studio export-data my-design --out my-design-data --run-record --author "A. Engineer"
```

### harness-design-studio document

The document data that the harness plans (`export --harness-plan`) show on their Cover. Without an option it is shown. For the project: `--set system=…`, `--set title=…`, `--set company=…` and the contact lines `--contact LABEL=VALUE` (a line with that label gets the value, else a line is added at the end; an empty VALUE removes the line; at most eight lines). With `--harness ID`: `--set number=…`, `--set version=…` (the plan document's own version; while it is empty the Cover shows the harness version), `--set release=…` and `--set title=…` of that harness's plan. `--clear FIELD` empties a field (`--clear contact` removes every contact line). The change is one step, recorded in the change journal when the project keeps one, and a release does not lock it. The data goes into project.json, so into the project's Git history: a team that prefers it can give a role address in place of a person's name and phone.

`harness-design-studio document project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--harness ID` | the harness whose plan the fields belong to (number, version, release, title) |
| `--set FIELD=VALUE` | set one field: system, title or company; with --harness number, version, release or title (repeat for several) (repeatable) |
| `--contact LABEL=VALUE` | set the contact line LABEL, for example E-mail=plans@example.org; an empty VALUE removes it (repeat for several; not with --harness) (repeatable) |
| `--clear FIELD` | empty a field (contact: every contact line); repeat for several (repeatable) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio document my-design
harness-design-studio document my-design --set company="Example Ltd" --contact E-mail=plans@example.org
harness-design-studio document my-design --harness W001 --set number=HP-W001 --json
harness-design-studio document my-design --clear contact
```

### harness-design-studio icd

Write the interface control document of the project as a PDF: the cover with the approval table, the document control, the contents, the devices with their connectors and pins (signal, role, direction, level, current, far end, harness and wire), the interfaces and connections with their pin pairs and shields, the harnesses, the open items and the interface types. It is made from the design model alone: a value the design does not hold is written TBD and listed as an open item with what to set and where. --number, --issue, --date and --status give what the model does not hold; they are not stored in the project. Without --date the date is the day of the latest release record, else TBD. The same design and options give the same file. The command changes no project; export --icd writes the same document into the outputs (system/icd.pdf).

`harness-design-studio icd project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--output, -o FILE` | the PDF file to write (default: icd.pdf in the project folder) |
| `--number TEXT` | the document number (default ) |
| `--issue TEXT` | the issue, for example 1 or 1.A (default ) |
| `--date YYYY-MM-DD` | the date of the issue (default ) |
| `--status TEXT` | the status of the issue (default: Draft) (default ) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio icd my-design
harness-design-studio icd my-design --output my-design-icd.pdf --number ICD-EX-001 --issue 1 --date 2026-11-30
harness-design-studio icd my-design --status "For review" --json
```

## Team use with Git

### harness-design-studio merge-fix

After a Git merge. When two people each pressed Generate, `generated/generation.json` conflicts: this command keeps this branch's version of that file, then runs `generate` (which writes the record again for the merged design) and `check`. When both added entries to the change journal (`journal.jsonl`), Git keeps the lines of both (`merge=union` in `.gitattributes`); if it stopped on the journal instead, this command keeps both sides' lines. Then it adds one `merge` entry to the journal that names the last entry of each side. When both branches made a harness or a link with the same ID (`W005`, `L7`) and different content, this branch's keeps the ID and the other branch's gets the next free one, with the IDs inside the harness and every link, waiver and diagram mark of the other branch that names it; it prints each rename and adds one journal entry that names them. It refuses to rename a harness or link with a release history (released IDs never change). When a branch still in format 2 was merged into a project in format 3, it rewrites the old key and letter of each harness version that the merge brought in by the rule of the upgrade (A is 1.0.0, B is 2.0.0), in the harness files, the change log and the baselines (a baseline moves to its new name), and prints each one. It refuses, and changes nothing, when any other file of the project is in conflict, and it writes nothing itself apart from those files, the journal and what `generate` writes. Commit the result afterwards.

`harness-design-studio merge-fix project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--dry-run` | show what merge-fix would do (the files it resolves, the renames) and write nothing |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio merge-fix my-design
harness-design-studio merge-fix my-design --json
```

## Bring in data

### harness-design-studio config

Hand-over checklist for the engineering values (derating, grounding, test limits ...). Exit 1 while something is missing or invalid.

`harness-design-studio config project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `--ampacity-csv AMPACITY_CSV` | CSV with a gauge column and an amperes column; sets derating.ampacity_a_by_awg |
| `--counterparts WORDS` | the words that are the two ends of one line, for the link review and the pairing, for example 'TX=RX, MOSI=MISO' (sets naming.signal_counterparts); 'default' goes back to the table the tool ships with, 'none' pairs equal names only |
| `--distinct-roles DISTINCT_ROLES` | on: a release needs an author, a checker and a person who releases that are three different people, a date that is not earlier than the project's change log and not more than a day ahead; every name is typed (sets naming.release_distinct_roles); off: the setting is taken out again (the default) (one of off, on) |
| `--review-checklist FILE` | set the project's review checklist from the list items of a text or Markdown file (UTF-8, at most 64 KiB; the file design-review-checklist.md of `templates` is one): each list item is a point, or, in a file without list items, each line that is not empty and is not a heading; sets naming.review_checklist (at most 100 points of 1 to 300 characters, each once); 'none' takes the checklist out |
| `--far-device-names FAR_DEVICE_NAMES` | on: a pin or port name that names a device of the project by its ID (TTC1_TX+, TTC1_PPS) belongs to the interface or the connection to that device: Generate gives an interface the port named after the device at its other end, and the pairing of a connection reads the other device's name off a pin name (sets naming.far_device_names); off: the setting is taken out again (the default) (one of off, on) |
| `--signal-map FILE` | set the project's signal map from a file of pairs of a team's signal name and the signal name of an interface type, read as import-netlist --signal-map FILE reads it (a CSV of two columns with an optional heading row, or a JSON object; the file signal-map.csv of `templates` is one): import-pinout and import-netlist then write the type's name, also inside a port (TTC1_TXP becomes TTC1_TX+); sets naming.signal_map (at most 1000 names of 1 to 200 characters, none mapped to itself, no signal name that is also a team name); 'none' takes the map out |
| `--apply-profile NAME` | fill the unset values from a standard profile (ecss-q-st-30-11c, ecss-e-st-20-07c); values you already set are kept; the files stay placeholders until you review them |
| `--reviewed FILES` | mark configuration files as reviewed ("placeholder": false), for example 'derating,emc' or 'all' (every file that is a placeholder now): your statement that a person checked the values; a release then needs no --accept-placeholders for them |
| `--placeholder FILES` | mark configuration files as placeholders again ("placeholder": true), for example 'derating' |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio config my-design
harness-design-studio config my-design --json
harness-design-studio config my-design --ampacity-csv ampacity.csv
harness-design-studio config my-design --apply-profile ecss-q-st-30-11c
harness-design-studio config my-design --counterparts "TX=RX, MOSI=MISO, OUT=IN"
```

### harness-design-studio library

Without options: print the library's name, version, source and date. With options: record them. The date is the date of the data (YYYY-MM-DD) and is entered by you; the tool never reads the clock into a project.

`harness-design-studio library project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `--library-name LIBRARY_NAME` | name of the parts library |
| `--library-version LIBRARY_VERSION` | version of the parts data |
| `--library-source LIBRARY_SOURCE` | where the data comes from (default for import-parts: the file name and its SHA-256) |
| `--library-date YYYY-MM-DD` | date of the data |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio library my-design
harness-design-studio library my-design --json
harness-design-studio library my-design --library-version 4 --library-source "ESCC part data, supplier file" --library-date 2026-09-30
```

### harness-design-studio import-parts

Import parts with their approval status. Say what the approval values in your list mean; unknown values are rejected, never guessed. A column headed with the name of a rating (contact_current_a, rated_voltage_v, dielectric_withstand_v, max_temp_c, mating_cycles, shield_insulated, conductive_finish) is read into the ratings of the part. Masses are read in grams unless --mass-unit says another unit. A column Depth (mm) (or Depth, Connector depth) gives a connector or backshell part its depth in millimetres, which is taken off the wires at a cable connector measured to its face. A row whose category is not a harness category (a resistor, a screw, a circuit board in an InvenTree export) is left out and listed, not counted as an error; a category path such as Connectors/Contacts is read by its deepest step (contact). One row with an error stops the import and nothing is changed, unless --skip-bad-rows imports the good rows and lists the others. The import says which columns it read and which it left out, and records the file (name, SHA-256, rows, columns, conversions) in imports/records.json; see `harness-design-studio imports`.

`harness-design-studio import-parts project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the file to read |
| `--approved APPROVED` | a value of the approval column that means approved (repeat) (repeatable) |
| `--pending PENDING` | a value that means not decided yet (repeat) (repeatable) |
| `--rejected REJECTED` | a value that means not approved (repeat) (repeatable) |
| `--category CATEGORY` | category for rows that have none (connector, contact, backshell, wire, sleeving, label) |
| `--mass-unit MASS_UNIT` | unit of the mass columns (mass per metre: this unit per metre); default g, the unit the columns have always been read in (one of g, kg, lb, oz) |
| `--dry-run` | show the preview only |
| `--skip-bad-rows` | import the good rows and list the others |
| `--library-name LIBRARY_NAME` | name of the parts library |
| `--library-version LIBRARY_VERSION` | version of the parts data |
| `--library-source LIBRARY_SOURCE` | where the data comes from (default for import-parts: the file name and its SHA-256) |
| `--library-date YYYY-MM-DD` | date of the data |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-parts my-design parts.csv --approved Approved --pending Review --rejected Rejected --dry-run
harness-design-studio import-parts my-design parts.csv --approved Approved --dry-run --json
harness-design-studio import-parts my-design connectors.xlsx --approved Yes --category connector
harness-design-studio import-parts my-design erp-export.csv --approved Released --mass-unit kg
```

### harness-design-studio import-lengths

Import segment lengths, for example exported from the mechanical CAD. The columns are read by position (harness, segment, length), not by their headings. Numbers are written with a point (12.5) or, in a quoted cell, a decimal comma (12,5). The unit of the length column is millimetres unless --unit says another. The command echoes what it did: the unit, and for every row `row N: OK HARNESS / SEGMENT: READ UNIT = STORED m` (the value as written, the unit it was read in, the metres that were stored); a row that is dropped says why (`row N: ERROR reason`); a column that is not read is named in a warning. The file (name, SHA-256, rows, the conversions) is recorded in imports/records.json.

`harness-design-studio import-lengths project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the file to read |
| `--unit UNIT` | unit of the length column (default mm, the unit it has always been read in; the echo says whether the unit was given or assumed) (one of cm, ft, in, m, mm) |
| `--dry-run` | show what would be done and change nothing |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-lengths my-design lengths.csv --unit mm --dry-run
harness-design-studio import-lengths my-design lengths.csv --dry-run --json
harness-design-studio import-lengths my-design lengths-in-inches.csv --unit in
```

### harness-design-studio import-netlist

Create or update the box connectors of one device from a KiCad netlist (the .net file the schematic editor exports, or kicad-cli sch export netlist; S-expression and XML both work). Pins get fixed signals; generation connects interfaces to the pin of the same name. The import record keeps the design source of the netlist (the name of the schematic file) and the KiCad pin type of every pin, and says which parts of the components it did not import. A name that --signal-map does not hold is read against the project's signal map (config --signal-map; none by default), also inside a port (TTC1_TXP becomes TTC1_TX+); each rename is listed and kept in the import record. The user guide has a chapter on it.

`harness-design-studio import-netlist project netlist [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `netlist` | the netlist file to read |
| `--device, --unit DEVICE` | the device these connectors belong to, for example OBC1 (--unit is the older name) |
| `--ref REF` | reference of a connector in the netlist, for example J1 (repeat; default: every component starting with --prefix) (repeatable) |
| `--prefix PREFIX` | reference prefix that marks connectors (default J) |
| `--connector REF=ID` | connector ID for a reference, for example J1=OBC1-J01 (default: the symbol field HarnessConnector, else <device>-<ref>) (repeatable) |
| `--part REF=PART` | library part for a new connector (default: the symbol field HarnessPart, or the existing connector's part) (repeatable) |
| `--signal-map NAME=SIGNAL|FILE` | translate a KiCad net name to an interface signal name (repeatable), or a CSV (net name, signal) or JSON object file of such pairs; whole names only, and a name given here wins over the project's signal map (repeatable) |
| `--pin-function` | use the pin names of the symbol instead of the net names as signals |
| `--pin-direction` | also set the direction of a pin that has none from the KiCad pin type (input, output, bidirectional; other types set nothing) |
| `--dry-run` | show what would be done and change nothing |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-netlist my-design wheel.net --device RW1 --prefix J --connector J1=RW1-J01 --signal-map CAN_H=CANH --dry-run
harness-design-studio import-netlist my-design wheel.net --device RW1 --dry-run --json
harness-design-studio import-netlist my-design wheel.net --device RW1 --pin-direction
```

### harness-design-studio import-pinout

Create or update the box connectors of one device from a table: one row per pin with the connector, the pin, the signal, whether the device fixes it, a contact size and a termination. Columns are matched by their headings (Connector, Pin, Signal, Mode or Fixed, Contact size, Termination, Function, Direction, Level, Part, Gender, Port, Source, Source version, Source link, Pin row); a Port column writes the port into the signal name (RS422_2 and TX+ give RS422_2_TX+), and the preview lists the ports of each connector; columns the project cannot store, such as remarks or a voltage, are named in a warning and left out. The sheets of the harness plan are read in their own words: a Function column without a Signal column is the signal and Description is the function; the Direction words PWR, PWR-RET, GND, SGND, SHIELD and SPARE set the role of the pin, IN, OUT and IN/OUT its direction, and any other word (TEST) sets neither and is listed in the import record; a Pinout column is read as the pin with --column pin=Pinout. Source (also ICD), Source version and Source link say where the pinout of a connector comes from; its rows give one value. A Pin row column (also Row or Contact row) gives the row of each pin on the face of its connector, a whole number from 1, the pins of a row in the order of the lines (an empty cell: in no row); when the rows differ from the ones the connector has, they become its own rows (pin-rows shows them, and pin-rows --to-part gives them to its part), and a sheet without the column changes no rows. A Current column (also Current (A), Pin current, Max current; Current (mA) in milliamperes) gives the current through the contact of each pin from the ICD: a number, or a number followed by A or mA, above 0 and at most 1000 A; an empty cell states none, and each value read in mA is listed in the import record. The project's signal map (config --signal-map; none by default) renames a team's name in the Signal or Function cell before the port is written into it, also inside a port (TTC1_TXP becomes TTC1_TX+); each rename is listed and kept in the import record. A row with a problem stops the whole import; nothing is changed then. A new connector needs a library part (a Part column, --part J1=PART or --default-part). The user guide has a chapter on it.

`harness-design-studio import-pinout project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the file to read |
| `--device, --unit DEVICE` | the device the connectors belong to, for example GYRO1 (--unit is the older name) |
| `--new-device NAME` | create the device with this name when it does not exist |
| `--subsystem SUBSYSTEM` | subsystem of a new device (default: the most used one) |
| `--part REF=PART` | library part for a new connector, for example J1=MY-HD-9-F (repeat) (repeatable) |
| `--default-part DEFAULT_PART` | library part for new connectors that have none |
| `--gender GENDER` | gender of new connectors (default: the part's) (one of female, male) |
| `--connector CONNECTOR` | connector for rows of a table that has no Connector column (default J01) |
| `--column FIELD=HEADING` | use this column for a field when the headings are not recognised, for example pin=Contact or port=Channel (repeat) (repeatable) |
| `--replace` | drop the pins of an existing connector that the table does not name (default: keep them) |
| `--dry-run` | show the preview only |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-pinout my-design gyro-pinout.csv --device GYRO1 --default-part MY-HD-9-F --dry-run
harness-design-studio import-pinout my-design gyro-pinout.csv --device GYRO1 --default-part MY-HD-9-F --dry-run --json
harness-design-studio import-pinout my-design icd.xlsx --device CAM1 --new-device "Camera" --part J1=MY-HD-9-F --part J2=MY-HD-15-M
```

### harness-design-studio pin-rows

The row layout of a connector: the rows of pins from the top of its face, and in each row the pins in order along it. A device connector has its own rows when it has them, else those of its part; a connector of a harness has the rows of its part, else those of the device connector it plugs into, and is shown read only. Without an option the rows are shown with where they come from. `--set` takes the short form: rows separated by /, the pins of a row by spaces or commas, a run of numbered pins written 1–11 (an en dash) or 1:11, and (rings) at the end for the rings of a circular insert, from the outer ring inwards; - and .. are part of a pin name, never a run. `--lengths 11,10` gives rows numbered one after the other: on a part 1–11 / 12–21, on a device connector its pins in pin order, eleven then ten. `--clear` removes the part's rows, or the device connector's own rows (it then takes the rows of its part). `--to-part` moves the own rows of a device connector to its part, so that every connector of the part has them, and clears the equal own rows of the other connectors of that part; it is refused when the part has other rows. A pin twice, a name that is not a pin of the device connector or more names than the part has pins are refused with the reason. The change is one step, recorded in the change journal when the project keeps one, and a release does not lock it. A read-only project refuses it.

`harness-design-studio pin-rows project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--part ID` | a connector part of the library |
| `--connector ID` | a device connector (GYRO1-J01), or a connector of a harness (shown read only) |
| `--set TEXT` | the rows in the short form, such as '1–11 / 12–21' or '1 3 5 / 2 4 6' |
| `--lengths N,N…` | the length of each row, such as 11,10 (rows numbered one after the other) |
| `--clear` | remove the rows of the part, or the own rows of the device connector |
| `--rings` | each row is a ring of a circular insert (its last pin is next to its first) |
| `--no-rings` | the rows are straight rows |
| `--to-part` | with --connector: use its own rows for every connector of its part |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio pin-rows my-design --part MY-MICROD-21-F --lengths 11,10
harness-design-studio pin-rows my-design --connector GYRO1-J01 --set "1–11 / 12–21"
harness-design-studio pin-rows my-design --connector GYRO1-J01 --to-part
harness-design-studio pin-rows my-design --connector W001-P1 --json
harness-design-studio pin-rows my-design --connector GYRO1-J01 --clear
```

### harness-design-studio wires

The wires of a harness, one per line: the two ends and the signal, such as P1.3 P2.5 28V. An end is a connector (its name or ID) and a pin, written P1.3 or P1:3, or two columns of a spreadsheet. `--import FILE` adds the wires of such a list (a text or CSV file: columns separated by tabs, semicolons, commas or spaces); it takes exactly what the editor's Paste wires window takes. Empty lines, lines that start with # and a first line of column titles are skipped. When a line cannot be a wire (an unknown connector or pin, a wire with the same pin at both ends), nothing is changed and every such line is listed. The wires are added as one step. With one harness in the project, --harness can be left out.

`harness-design-studio wires project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--harness ID` | the harness (its ID or name); needed when the project has more than one |
| `--import FILE` | add the wires of this list (one wire per line) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio wires my-design
harness-design-studio wires my-design --import wires.csv
harness-design-studio wires my-design --harness "Test lead A" --import wires.txt --json
```

### harness-design-studio import-devices

Add the devices of a device library file with their connectors, pinouts, parts and interface types. A device never replaces one of the project: a taken ID gets the next free one (GYRO1 becomes GYRO1-2). Parts and interface types the project already has are kept as they are. Use --list to see what the file holds.

`harness-design-studio import-devices project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the file to read |
| `--device, --unit DEVICE` | a device of the file to add (repeat; default: all; --unit is the older name) (repeatable) |
| `--list` | list the devices of the file and stop |
| `--dry-run` | show the preview only |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-devices my-design device-library.json --list
harness-design-studio import-devices my-design device-library.json --dry-run --json
harness-design-studio import-devices my-design device-library.json --device GYRO1 --dry-run
```

### harness-design-studio import-subsystem

Add the devices of a subsystem library file with their connectors and pinouts, and the connections between them, as one step. The subsystem of every added device becomes the name of the subsystem. Nothing of the project is replaced: a taken device ID gets the next free one (OBC1 becomes OBC1-2) and the connections follow. It is all or nothing: when one device or connection cannot be added, nothing is. Use --show to see what the file holds.

`harness-design-studio import-subsystem project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the file to read |
| `--show` | show what the file holds and stop |
| `--dry-run` | show the preview only |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-subsystem my-design wheel-drive.json --show
harness-design-studio import-subsystem my-design wheel-drive.json --dry-run
harness-design-studio import-subsystem my-design wheel-drive.json --dry-run --json
```

### harness-design-studio import-build-data

Import the build data of a technician from a table. The kind is told by the column headings (any case; other columns are ignored): strip lengths (Wire, Strip A (mm), Strip B (mm); Harness is optional while the wire ID is unique), pin contacts (Harness, Connector, Pin, Contact; Tool is optional and sets the crimp tool of that contact part), accessories (Harness, Kind, Part, Target, Position, Length (mm), Quantity, Note; ID is optional, else they are numbered ACC-001 ...) part tools (Part, Tool) cable ends (Connector, Lengths to: face, rear or project, the project's setting model.length_reference; Harness is optional while the connector ID is unique) or shield ends (Shield group, End: A or B, Pin and/or Backshell: the pin of the cable connector at that end a pigtail lands on, the backshell accessory on it; Harness is optional while the group ID is unique). An empty cell leaves the value as it is. A pin of a harness made by Generate takes its contact from the device's pin (Devices tab) and refuses the row. The preview lists every row; a row with a problem stops the whole import and nothing is changed. Templates: strip-lengths.csv, pin-contacts.csv and accessories.csv (harness-design-studio templates FOLDER).

`harness-design-studio import-build-data project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the file to read |
| `--unit UNIT` | unit of the strip and accessory lengths (default mm, the unit they have always been read in; they are stored in millimetres) (one of cm, ft, in, m, mm) |
| `--dry-run` | show the preview only |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-build-data my-design strip-lengths.csv --dry-run
harness-design-studio import-build-data my-design strip-lengths.csv --dry-run --json
harness-design-studio import-build-data my-design pin-contacts.csv
harness-design-studio import-build-data my-design accessories.csv
harness-design-studio import-build-data my-design strip-lengths-in-inches.csv --unit in
```

### harness-design-studio import-interfaces

Add interfaces from a table, as the import wizard of the app does. The columns are found by their headings (any case): Interface ID, Interface type, From device, To device, and the optional Redundancy (nominal, redundant or none); also the short names ID, Type, From, To. Optional too: Max current (A) (or Current; Max current (mA) in milliamperes; a cell may name its unit, 2 A or 500 mA) and Voltage (V) (28 or 28 V), the values the ICD states for the interface; a value that is not a number above 0 refuses its row, and a current read in mA is listed as converted. A file without these headings is refused: the command never takes a column by its position. Every row is checked (a free ID, a known type, two devices that exist and differ) and echoed. By default a row with a problem stops the import and nothing is changed; --skip-bad-rows imports the good rows and lists the others. An interface ID in use is refused: the import adds, it never changes. The import is recorded (imports/records.json, kind interfaces). Template: interfaces.csv (harness-design-studio templates FOLDER).

`harness-design-studio import-interfaces project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the file to read |
| `--skip-bad-rows` | import the good rows and list the others |
| `--dry-run` | show the preview only |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-interfaces my-design interfaces.csv --dry-run
harness-design-studio import-interfaces my-design interfaces.csv
harness-design-studio import-interfaces my-design interfaces.csv --skip-bad-rows --json
```

### harness-design-studio import-connections

Add connections between the connectors of devices of the project, as the Link window does. One row is one pair; the columns are found by their headings (any case): From connector, From pin, To connector, To pin, and the optional Connection (a name). The rows of one pair of connectors (and one name) are one connection, so a pin may stand in several rows (a junction or a parallel pair). --create-harness also makes the harness of each connection, as Create harness does; a connection with a junction needs --splice-part PART (a part of category splice). All or nothing: a row with a problem stops the import and nothing is changed. There is no import record. A harness drawn by hand, its wires, splices, loose ends and joins stay edits of the app.

`harness-design-studio import-connections project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the file to read |
| `--create-harness` | also make the harness of each connection |
| `--splice-part PART` | the splice part of a junction (with --create-harness) |
| `--dry-run` | show the preview only |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-connections my-design connections.csv --dry-run
harness-design-studio import-connections my-design connections.csv --create-harness
harness-design-studio import-connections my-design connections.csv --create-harness --splice-part EX-SPLICE-1
```

### harness-design-studio imports

List the import records of a project (imports/records.json): for every import the kind, the source file name, the number of rows read, dropped and converted, the unit, and a short SHA-256. A source that can be reached (its path inside the project folder, or a file you name with --source; the file of a device record is looked for in the project's device libraries, those of its device-libraries.json or of --library) is compared with the recorded SHA-256 and marked `source changed` when it differs; the other sources are marked `not checked (no path)` or `source not found`. The record holds no time and no absolute path. With --json the records and their status are printed as one JSON document. With --check the command ends with 1 when a source has changed, so a build can stop on it.

`harness-design-studio imports project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `--source FILE` | a file to compare with the record of the same file name, for a source outside the project folder (repeatable) |
| `--library FOLDER` | a device library folder to use instead of the project's device-libraries.json (repeat for more) (repeatable) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--check` | end with exit code 1 when a source has changed |

Examples:

```
harness-design-studio imports my-design
harness-design-studio imports my-design --check
harness-design-studio imports my-design --json --source cad/lengths.csv
harness-design-studio imports my-design --check --library ../acme-device-library
```

## Write data out

### harness-design-studio export-pinout

Write the rows of system/box_pinouts.csv that belong to one device (connector, pin, signal, interface, wires, spare) to a file, or to the screen as CSV, with the column Pin row while a connector of the device has a row layout, the column Current (A) while a pin of the device has a current, and the columns Level, Source, Source version and Source link while a pin or a connector of the device has a value for them. The format follows the file name (.csv, .tsv or .xlsx; another ending is refused). The rows are the ones export writes, so the file compares with an interface control document, and import-pinout reads the file back.

`harness-design-studio export-pinout project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `--device, --unit DEVICE` | the device to write, for example GYRO1 (--unit is the older name) |
| `--output, -o OUTPUT` | the file to write (default: CSV on the screen) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio export-pinout my-design --device GYRO1
harness-design-studio export-pinout my-design --device GYRO1 -o gyro-pinout.xlsx
harness-design-studio export-pinout my-design --device GYRO1 --json
```

### harness-design-studio export-devices

Write one or more devices, their box connectors with every pin (signal, function, contact size, termination), and the parts and interface types they name to a device library file (JSON). A file that exists is added to and the other devices in it stay. A device with the same ID in the file that differs is NOT replaced unless you say --replace; a part never gets a lower approval than the file has. What generation allocated in this project does not travel. The folder of the file must exist.

`harness-design-studio export-devices project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the device library file to write or add to |
| `--device, --unit DEVICE` | a device to save, for example GYRO1 (repeat for more; --unit is the older name) (repeatable) |
| `--replace` | replace a device of the same ID in the file that differs (without it that is refused) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio export-devices my-design device-library.json --device GYRO1
harness-design-studio export-devices my-design device-library.json --device OBC1 --device PCU1
harness-design-studio export-devices my-design device-library.json --device OBC1 --json
```

### harness-design-studio export-subsystem

Write devices with their connectors and pinouts, and the connections between them, to a subsystem library file (JSON), so the set can be added to another project in one step. A connection with an end on a device that is not chosen is left out. A file that exists is never replaced unless you say --replace. The folder of the file must exist.

`harness-design-studio export-subsystem project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | the project folder |
| `file` | the subsystem library file to write |
| `--device, --unit DEVICE` | a device of the subsystem, for example OBC1 (repeat for more; --unit is the older name) (repeatable) |
| `--name NAME` | the name of the subsystem |
| `--description DESCRIPTION` | what the subsystem is (optional) (default ) |
| `--notes NOTES` | notes for whoever adds it (optional) (default ) |
| `--replace` | replace the file when it exists |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio export-subsystem my-design wheel-drive.json --device OBC1 --device RW1 --name "Wheel drive"
harness-design-studio export-subsystem my-design wheel-drive.json --device OBC1 --name "Wheel drive" --json
```

## Device library

### harness-design-studio libraries

List the device libraries of a project: the folders of its device-libraries.json (or of --library), each with its name, its number of devices and its Git commit and branch (read from the folder; `git` is never run), and every file that could not be used. --add and --remove change device-libraries.json at once: it is not part of the design, so the change is outside undo and the change journal. With --devices every device of the libraries and of the project that has to do with them is listed with its state: not in project, up to date, library changed, changed here, same ID, not from the library, source not found, in more than one library.

`harness-design-studio libraries project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--add FOLDER` | name a library folder in device-libraries.json: relative to the project folder, written with / (an absolute path is turned into one relative to the project folder) (repeatable) |
| `--remove FOLDER` | take a library folder out of device-libraries.json (as the file names it) (repeatable) |
| `--devices` | also list every device with its state |
| `--library FOLDER` | a device library folder to use instead of the project's device-libraries.json (repeat for more; the folders given replace the project's list for this run) (repeatable) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio libraries my-design
harness-design-studio libraries my-design --add ../acme-device-library
harness-design-studio libraries my-design --devices --json
harness-design-studio libraries my-design --remove ../acme-device-library
```

### harness-design-studio add-device

Add a device of the project's device libraries with its connectors, pins, the parts and interface types the project lacks, and the import record of its file (`devices:<file>`), which links the device to the library: `update-device` then shows what the library changes. NAME is the device ID or a device name that only one device has. It is one undo step. An ID the project has already is refused: when that device follows the library, ask for copies with --count; when it does not, add the library's device under another ID with --as (an unlinked copy, no record), or link the project's device with `update-device DIR ID --apply --adopt`.

`harness-design-studio add-device project NAME [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `NAME` | a device of the library: its ID or its name |
| `--count N` | how many of this device the project has: the device and its copies (ID-R, ID-3 ...; at most 10; one NAME only) (default 1) |
| `--as ID` | add the device under another ID: a copy that does not follow the library (no import record; one NAME only) |
| `--dry-run` | show what would be added and change nothing |
| `--library FOLDER` | a device library folder to use instead of the project's device-libraries.json (repeat for more; the folders given replace the project's list for this run) (repeatable) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio add-device my-design PCDU00 --dry-run
harness-design-studio add-device my-design PCDU00 --count 2
harness-design-studio add-device my-design GYRO1 RW1 --json
harness-design-studio add-device my-design PCDU00 --as PCDU01
harness-design-studio add-device my-design PCDU00 --library ../acme-device-library
```

### harness-design-studio update-device

Compare the devices that follow a device library with the library: one row per changed field (device, connector, pin, field, in this project, in the library, and the released harness that locks it), what the change would touch (interfaces, wires and links on pins that go, drafts to generate again) and the notes. Without --apply nothing is changed. With --apply the library's version is taken, all or nothing per device and its copies, as one undo step each: the library-owned fields change (the connectors and pins, kind, mass relevance, notes, the check), the project's own stay (name, subsystem, zone, side, the place, and on each pin the interface, the lock and an allocated signal), missing parts and interface types are added, and the import record is replaced. A change that a released harness locks, a pin that a link pairs, or a part of another category or pin count refuses that device; the message names it, and nothing of it is changed. Without NAME every device that follows a library is compared.

`harness-design-studio update-device project [NAME] [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `NAME` | a device of the project (a copy names its library device); default: all |
| `--all` | every device that follows a library (with --apply) |
| `--apply` | take the library's version (needs NAME or --all) |
| `--check` | end with exit code 1 while a device that follows a library differs from it |
| `--adopt` | with --apply and NAME: link a device of the same ID that was not added from the library, and take the library's version |
| `--library FOLDER` | a device library folder to use instead of the project's device-libraries.json (repeat for more; the folders given replace the project's list for this run) (repeatable) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio update-device my-design
harness-design-studio update-device my-design --check
harness-design-studio update-device my-design PCDU00 --apply
harness-design-studio update-device my-design --all --apply --json
harness-design-studio update-device my-design PCDU00 --apply --adopt
```

### harness-design-studio save-device

Write a device of the project into a device library folder: into the device file that holds it already, else `<ID>.device.json` at the root of the folder. A different device of the same ID there is refused unless --replace. The project then gets the import record of the written file, so the device follows the library. The library is the folder of --library, else the library of the project that holds the device, else the project's only library. The tool never commits: commit the library to share it.

`harness-design-studio save-device project DEVICE [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `DEVICE` | the device to save, for example PCDU1 |
| `--library FOLDER` | the library folder to write into |
| `--replace` | replace a different device of the same ID in the library |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio save-device my-design PCDU00
harness-design-studio save-device my-design PCDU00 --library ../acme-device-library
harness-design-studio save-device my-design PCDU00 --replace --json
```

### harness-design-studio device-checked

Record that a person checked a device against its ICD: who (--by, required: no name is taken from Git or the computer), the day (--date, default today), the ICD and its version (--icd), and the SHA-256 of what was checked (the device's kind and mass relevance, and its box connectors and pins as the library holds them; not the notes or labels). Without --icd the ICD its connectors name is taken, while every box connector names the same document and version. The check is stored with the device (format 5), save-device carries it to the library, and update-device brings the library's. When the device changes later, check says device_check_stale; the check stays until it is made again or cleared. Anyone may mark a device checked. A release does not lock it. One undo step, in the journal. --clear takes the check away.

`harness-design-studio device-checked project DEVICE [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `DEVICE` | the device, for example TTC1 |
| `--by NAME` | who checked it (required) |
| `--icd TEXT` | the ICD and its version it was checked against (default: the one its connectors name) |
| `--date YYYY-MM-DD` | the day (default: today) |
| `--clear` | take the check away: not checked |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio device-checked my-design TTC1 --by "A. Example"
harness-design-studio device-checked my-design TTC1 --by "A. Example" --icd "ICD-TTC Issue 3" --date 2026-11-23
harness-design-studio device-checked my-design TTC1 --clear --json
```

## Record what was built

### harness-design-studio export-asbuilt

Write the as-built sheet to FILE (.csv or .xlsx): for each harness (or the one named with --harness) a row for the harness, each part lot, each wire (with its designed length and strip lengths), each connector, each crimped pin in use and each test of the Tests sheet (with its limit); the as-built columns are empty, or hold what is recorded already, so the sheet can be filled in again. Fill it in and read it back with `import-asbuilt`. The project is not changed.

`harness-design-studio export-asbuilt project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `file` | the sheet to write (.csv or .xlsx) |
| `--harness ID` | only this harness (default: all) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio export-asbuilt flatsat-build asbuilt-sheet.csv
harness-design-studio export-asbuilt flatsat-build asbuilt-sheet.xlsx --harness W001
harness-design-studio export-asbuilt flatsat-build asbuilt-sheet.csv --json
```

### harness-design-studio import-asbuilt

Read a sheet written by `export-asbuilt` (or any table with the same headings) and keep what is in it in asbuilt/records.json. The columns are found by their headings; the unit of a number column is the one in its heading (m, mm, cm, in or ft for lengths; ohm or mOhm; Mohm or Gohm; V or kV) and every value that is converted, and every decimal comma that is read as a point, is listed. An empty cell never clears a recorded value. A row about a harness, wire, connector, pin or test that the design does not have is refused with the reason; if any row is refused, nothing is changed. The command echoes what it read, dropped and converted, and records the file (name, SHA-256, rows, conversions) in imports/records.json. When the project keeps a change journal, the records are entered in it with who and when; the records themselves hold neither. The records are not part of the model hash.

`harness-design-studio import-asbuilt project file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `file` | the filled-in sheet (.csv, .tsv, .json or .xlsx) |
| `--dry-run` | show the preview only |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-asbuilt flatsat-build bench.csv --dry-run
harness-design-studio import-asbuilt flatsat-build bench.csv
harness-design-studio import-asbuilt flatsat-build bench.csv --dry-run --json
```

### harness-design-studio asbuilt

Report the as-built records of a project (asbuilt/records.json): for each harness that has records, what is recorded, what is missing (serial number, who built and inspected, the lot of each part, the cut and strip lengths, the crimp tool and its calibration ID, the result and measured value of each test), each measured value against the test limits of the project (actual, limit, margin), and each cut or strip length against the designed value (no tolerance is applied unless the project sets asbuilt_cut_tolerance_mm or asbuilt_strip_tolerance_mm: the difference is listed, or, with a tolerance, within it or out of it). A value that is out of its limit is shown as such and stays so until a person records something else; the tool does not accept it and does not say that a harness passed or is compliant. A harness with no record is 'not started'. Exit code 1 when a value is out of its limit, or, with --complete, when anything is missing. `--json` prints the report as one document. The same report is written as system/asbuilt_report.md and .csv by `export` (only for a project that has records) and is the As-built sheet of the build workbook.

`harness-design-studio asbuilt project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--complete` | end with exit code 1 also when a value is missing |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio asbuilt flatsat-build
harness-design-studio asbuilt flatsat-build --complete
harness-design-studio asbuilt flatsat-build --json
```

## Review, release and change

### harness-design-studio review

submit a draft harness for review

`harness-design-studio review project harness [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `harness` | harness ID, for example W001 |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--by BY` | your name, as you type it (recorded in the change log; required: no name is taken from Git or from the computer) |
| `--date DATE` | YYYY-MM-DD (default: today) |

Examples:

```
harness-design-studio review my-design W001 --by "A. Engineer"
harness-design-studio review my-design W001 --by "A. Engineer" --json
```

### harness-design-studio release

release a harness: baseline, change log entry and lock (blocked while checks fail)

`harness-design-studio release project harness [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `harness` | harness ID, for example W001 |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--by BY` | your name, as you type it (recorded in the change log; required: no name is taken from Git or from the computer) |
| `--comment COMMENT` | what changed or why (at least 10 characters) |
| `--date DATE` | YYYY-MM-DD (default: today) |
| `--checker CHECKER` | who checked it (title block; required in a project that requires different people) |
| `--accept-placeholders REASON` | release although configuration files are still placeholders: the reason (at least 10 characters) is kept in the change log and the baseline |
| `--accept-unapproved-parts REASON` | release although the harness uses parts that are not approved (or are example data): the reason (at least 10 characters) is kept in the change log and the baseline |
| `--accept-asbuilt REASON` | release although the as-built records of the harness are incomplete or a recorded length is out of tolerance (only asked for in a project that sets release_requires_asbuilt in config/naming.json): the reason (at least 10 characters) is kept in the change log and the baseline |
| `--accept-loose-ends REASON` | release although the harness has a loose end (a cable end with no connector chosen and not plugged into a device): the reason (at least 10 characters) is kept in the change log and the baseline |
| `--ticked POINTS` | the points of the project's review checklist (review_checklist in config/naming.json) that you say were ticked: all, none, or point numbers and ranges such as 1-5,7,9-14; the comment of the release records them with the list hash and names the points not ticked; points not ticked do not stop the release |

Examples:

```
harness-design-studio release my-design W001 --by "A. Engineer" --comment "First release" --checker "B. Checker"
harness-design-studio release my-design W001 --by "A. Engineer" --comment "First release" --json
```

### harness-design-studio new-version

start a new version of a released harness: --kind major (not compatible with the versions before it), minor (adds something and stays compatible) or patch (a fix that stays compatible); on a draft after a release, before its review, it chooses the kind again and works the version out again from the released one; `revise` is the older name of this command

`harness-design-studio new-version project harness [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `harness` | harness ID, for example W001 |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--by BY` | your name, as you type it (recorded in the change log; required: no name is taken from Git or from the computer) |
| `--comment COMMENT` | what changed or why (at least 10 characters) |
| `--date DATE` | YYYY-MM-DD (default: today) |
| `--kind KIND` | major: not compatible with the versions before it; minor: adds something and stays compatible; patch: a fix that stays compatible (from 1.4.2: 2.0.0, 1.5.0 or 1.4.3) (one of major, minor, patch) |

Examples:

```
harness-design-studio new-version my-design W001 --kind minor --by "A. Engineer" --comment "Connector change"
harness-design-studio new-version my-design W001 --kind minor --by "A. Engineer" --comment "Connector change" --json
```

### harness-design-studio revise

the older name of `new-version`: start a new version of a released harness (--kind major, minor or patch)

`harness-design-studio revise project harness [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `harness` | harness ID, for example W001 |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--by BY` | your name, as you type it (recorded in the change log; required: no name is taken from Git or from the computer) |
| `--comment COMMENT` | what changed or why (at least 10 characters) |
| `--date DATE` | YYYY-MM-DD (default: today) |
| `--kind KIND` | major: not compatible with the versions before it; minor: adds something and stays compatible; patch: a fix that stays compatible (from 1.4.2: 2.0.0, 1.5.0 or 1.4.3) (one of major, minor, patch) |

Examples:

```
harness-design-studio revise my-design W001 --kind patch --by "A. Engineer" --comment "Label fix"
```

### harness-design-studio diff

show what changed in a harness since a baseline (or between two baselines)

`harness-design-studio diff project harness [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `harness` | harness ID, for example W001 |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--from REV_FROM` | baseline version to compare from (default: latest); an old letter is read as its version (B is 2.0.0) |
| `--to REV_TO` | baseline version to compare to (default: the working design); an old letter is read as its version |

Examples:

```
harness-design-studio diff my-design W001
harness-design-studio diff my-design W001 --from 1.0.0
harness-design-studio diff my-design W001 --from A
harness-design-studio diff my-design W001 --json
```

### harness-design-studio log

print the change log

`harness-design-studio log project [harness] [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `harness` | limit to one harness |

Examples:

```
harness-design-studio log my-design
harness-design-studio log my-design W001
harness-design-studio log my-design --json
```

### harness-design-studio compare

Compare two project folders object by object.

`harness-design-studio compare old new [options]`

| Argument | Meaning |
| --- | --- |
| `old` | the project folder to compare from |
| `new` | the project folder to compare with |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio compare old-checkout new-checkout
harness-design-studio compare old-checkout new-checkout --json
```

## Extend the tool

### harness-design-studio extensions

Lists the extensions of a project (the folder `extensions/`): the declarative files (rules, tables and lookup tables written as data) and the Python plug-ins, each with its name, version, source, SHA-256, whether the project enables it and, for Python code, whether you trust it. Without options it lists what the extensions add; with --all it lists the built-in items too. Nothing in the folder runs unless the project enables it in `extensions/enabled.json`, and Python code is not even imported unless you have also trusted that exact code (`trust`), and never while Python plug-ins are switched off on this computer (the environment variable HARNESS_DESIGN_STUDIO_NO_PLUGINS or the machine-wide policy file, docs/SECURITY.md). --enable NAME and --disable NAME change enabled.json (NAME is a file such as min-gauge.json, or the name of a plug-in). Exit 1 while something the project enables is not applied.

`harness-design-studio extensions project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--all` | also list the built-in items |
| `--docs` | print the rules of the extensions as a Markdown page, in the form of docs/RULES.md (why, how to fix, requirement IDs, the file or plug-in each comes from) |
| `--enable NAME` | enable a declarative file (its file name) or a plug-in (its name) in extensions/enabled.json; repeat for several (repeatable) |
| `--disable NAME` | take a file or a plug-in out of extensions/enabled.json; repeat for several (repeatable) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio extensions my-design
harness-design-studio extensions my-design --all
harness-design-studio extensions my-design --docs > extension-rules.md
harness-design-studio extensions my-design --enable minimum-wire-gauge-power.json
harness-design-studio extensions my-design --json
```

### harness-design-studio trust

Python code is never loaded unless the project enables it and you trusted that exact code. Without NAME this lists the plug-ins of the project and whether each is trusted. With NAME it shows what the code is (name, version, file, SHA-256, number of lines) and asks you to type the plug-in's name to confirm; --yes confirms without asking (for scripts). The trust is kept in YOUR settings folder, not in the project, so a project you clone cannot trust itself; it is tied to the hash, so a change of the code takes it away. --revoke takes trust back. A plug-in runs with your rights: it can read and write the files you can and use the network of this computer. The tool has no sandbox. Trust it only if you have read it or you trust who wrote it.

`harness-design-studio trust project [NAME] [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `NAME` | the plug-in (as `extensions` lists it) |
| `--revoke` | take back the trust of this plug-in |
| `--yes` | confirm without asking (for scripts) |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio trust my-design
harness-design-studio trust my-design duplicate-signal-wires
harness-design-studio trust my-design duplicate-signal-wires --yes
harness-design-studio trust my-design duplicate-signal-wires --revoke
```

### harness-design-studio import-plugin

Run an importer registered by a plug-in of the project (see `extensions`) on a file. The importer proposes the changes; --dry-run shows them and changes nothing.

`harness-design-studio import-plugin project NAME file [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `NAME` | the importer, as `extensions` lists it |
| `file` | the file to read |
| `--dry-run` | show the preview only |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |

Examples:

```
harness-design-studio import-plugin my-design my-importer data.csv --dry-run
harness-design-studio import-plugin my-design my-importer data.csv --dry-run --json
```

## Maintenance

### harness-design-studio migrate

upgrade an old-format project in place (originals are kept, the upgrade is recorded and checks itself; --dry-run only shows what it would do)

`harness-design-studio migrate project [options]`

| Argument | Meaning |
| --- | --- |
| `project` | project folder |
| `--json` | print the result as one JSON document instead of text (same exit code; no time, user name or absolute path in it) |
| `--dry-run` | load the project, upgrade it in memory and write nothing: print the files that would change, the objects by kind before and after, the model hash before and after and anything that could not be carried over; exit 0 only if nothing would be lost |
| `--set-version HARNESS:OLD=VERSION` | the version of an old harness revision that the upgrade to format 3 cannot map by itself (it maps a letter to N.0.0: A is 1.0.0, B is 2.0.0); for example W001:A1=1.1.0; can be given more than once (repeatable) |

Examples:

```
harness-design-studio migrate my-design --dry-run
harness-design-studio migrate my-design --dry-run --json
harness-design-studio migrate my-design
harness-design-studio migrate my-design --json
```
