# Command line reference

This page describes each command and each option of the Harness Design Studio command line. The command line works offline.

- To see the help, type `harness-design-studio --help` or `harness-design-studio <command> --help`.
- To see the version, type `harness-design-studio --version`. It shows the Harness Design Studio version and the WireViz version, for example `harness-design-studio 6.19.0 (WireViz 0.4.1)`.
- `hds` is a short name of the same command: `hds render` is the same as `harness-design-studio render`. `python -m hds.cli` is the same too.

## Contents

- [Exit codes](#exit-codes)
- [harness-design-studio render](#harness-design-studio-render)
- [harness-design-studio drc](#harness-design-studio-drc)
- [harness-design-studio plan](#harness-design-studio-plan)
- [harness-design-studio export](#harness-design-studio-export)
- [harness-design-studio config](#harness-design-studio-config)
- [harness-design-studio import-parts](#harness-design-studio-import-parts)
- [harness-design-studio wires](#harness-design-studio-wires)
- [harness-design-studio diff](#harness-design-studio-diff)
- [harness-design-studio verify](#harness-design-studio-verify)
- [harness-design-studio changes](#harness-design-studio-changes)
- [harness-design-studio schema](#harness-design-studio-schema)
- [harness-design-studio library](#harness-design-studio-library)
- [harness-design-studio parts](#harness-design-studio-parts)
- [harness-design-studio import-tool](#harness-design-studio-import-tool)
- [harness-design-studio blocks](#harness-design-studio-blocks)
- [harness-design-studio rename-connector](#harness-design-studio-rename-connector)
- [harness-design-studio rename-signal](#harness-design-studio-rename-signal)
- [harness-design-studio types](#harness-design-studio-types)
- [harness-design-studio standard](#harness-design-studio-standard)
- [harness-design-studio gui](#harness-design-studio-gui)

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | The command is done. For `harness-design-studio drc`: no open error. |
| `1` | The command found a problem: an open DRC error, a file that is missing or not correct, a WireViz error, a failed step of `export`, an output that `export --check` finds stale, modified or missing, a row that `import-parts` or `wires` cannot use, a library entry that cannot be read or saved. The message is on the standard error stream (for `export --check`, on the standard output stream). |
| `2` | Wrong use of the command: an unknown command or option, a missing argument, an unknown format or profile, `--reviewed` without `--apply-profile`, or an unknown file or key for `config --set` or `--unset`. Harness Design Studio without a command also gives `2`. |

The command `import-tool` also gives `3`: the files are written, but cable lengths without a unit are not written (no `--length-unit` was given; WireViz would read them in metres). The notes name their values, and Check reports each cable (`length-missing`) until its length is typed with its unit. See [harness-design-studio import-tool](#harness-design-studio-import-tool).

The command `diff` is different: it gives `0` when the harnesses are equal, `1` when they are different, and `2` for wrong use, a file that it cannot read or a file that holds no harness (a sidecar, `system.blocks.yaml`). See [harness-design-studio diff](#harness-design-studio-diff). The command `verify` is the same: `0` when the harness matches the ICD, `1` when it does not, and `2` for wrong use or a file that it cannot read. See [harness-design-studio verify](#harness-design-studio-verify).

`export --project` stopped with Ctrl+C gives `130`: see [Export every harness of a folder](#export-every-harness-of-a-folder).

A damaged file never gives a traceback. The command prints one message and gives code `1` (`2` for `diff` and `verify`). The message gives the file, the line and the column when they are known, for example:

```
harness-design-studio drc: bench.yml, line 3, column 7: not valid YAML: mapping values are not allowed here
```

These problems give such a message: a YAML syntax error, a key written two times, a file that is not UTF-8 text, a sidecar value of the wrong type, a sidecar key that names no object of the `.yml` file, and a JSON error in a config file. For an error of WireViz, the message gives the line of the connector or cable that WireViz names. The text after the position is the reason of WireViz. See [Sidecar and config format](META_FORMAT.md).

Text written to a file or a pipe (`> list.txt`, a script, a CI job) is UTF-8 in every installed package, also on Windows, where a console redirected to a file would use the code page of Windows (1252). A program installed with pip writes in the encoding of its output; a character that this encoding cannot hold, such as the `↔` of a link name in code page 1252, is written as `?`, and the command still gives its exit code. Before 6.38 such a character ended the command with code `1` after its files were written.

## Options that many commands share

The commands `drc`, `plan` and `export` read a harness through the sidecar and the config folder. They have these arguments:

| Argument | Meaning |
| --- | --- |
| `file` | The WireViz `.yml` file. |
| `--meta PATH` | The sidecar file. Default: `<file>.meta.yaml` next to the `.yml` file, when it exists. If you give `--meta` and the file does not exist, the command stops with code `1`. |
| `--config DIR` | The config folder. Default: the folder `config` next to the harness file when it exists, as the Workbench, `drc --project` and `export --project` find it; the command then names it first (`config folder: config (next to the harness; --config none for none)`; `drc` and `verify` on the standard error stream, so that the report stays as it is). `--config none`: no config folder. Without a config folder, each rule that needs a config value is *not checked*. If the folder given does not exist, the command stops with code `1`. |

The format of the sidecar and of the config folder is in [Sidecar and config format](META_FORMAT.md).

## harness-design-studio render

```
harness-design-studio render [-o OUTPUT] [--format FORMAT] file
```

Makes the WireViz outputs of a harness. WireViz (`wireviz.parse()`) makes each file. This command does not read the sidecar or the config folder.

| Option | Meaning |
| --- | --- |
| `file` | The WireViz `.yml` file. |
| `-o`, `--output OUTPUT` | The output folder. Default: the folder of the `.yml` file. The command makes the folder if it does not exist. |
| `--format FORMAT` | A comma list of formats. Default: `svg,png,html,tsv`. |

Formats and the files they make (`<stem>` is the name of the `.yml` file without its extension):

| Format | File |
| --- | --- |
| `svg` | `<stem>.svg` (the diagram) |
| `png` | `<stem>.png` (the diagram) |
| `html` | `<stem>.html` (the diagram with the BOM) |
| `tsv` | `<stem>.bom.tsv` (the bill of materials) |
| `gv` | `<stem>.gv` (the Graphviz source) |

The drawing (`svg`, `png` and the diagram of `html`) shows the revision at its bottom right: see [The revision on the drawing](#the-revision-on-the-drawing).

The command prints `wrote <path>` for each file. The messages of WireViz go to the standard error stream. An unknown format gives code `2`. A WireViz or Graphviz error gives code `1`.

## harness-design-studio drc

```
harness-design-studio drc [--meta META] [--config CONFIG] [--json] [--connector-hash ID | --release [--since REV]] file
harness-design-studio drc --project DIR [--config CONFIG] [--outputs DIR] [--release] [--json | --export FILE]
harness-design-studio drc --project DIR --to-fill-in [FILE] [--config CONFIG] [--json]
```

Checks the design rules of a harness. The rules are in [ECSS rules](ECSS_RULES.md). With `--project`, it prints the status table of all harnesses of a folder instead: see [The status table of a project](#the-status-table-of-a-project). With `--project` and `--to-fill-in`, it lists the values still to fill in of the folder: see [The values still to fill in](#the-values-still-to-fill-in).

| Option | Meaning |
| --- | --- |
| `file`, `--meta`, `--config` | See [Options that many commands share](#options-that-many-commands-share). |
| `--json` | Print the report as JSON. Default: a text report. |
| `--connector-hash ID` | Run no rule. Print the hash of what a check of connector `ID` against its ICD covers, as the line to copy into the sidecar (`connectors.ID.checked_sha256: ...`). See [The check of a connector](META_FORMAT.md#the-check-of-a-connector). Exit code `2` when the harness has no connector `ID`. |
| `--release` | Also run the release check: print its result after the rule report and give code `1` while a release blocker is open. See [The release check](#the-release-check). It does not go with `--connector-hash` (code `2`). |
| `--project DIR` | Print the status table of the harnesses in the folder `DIR`, not the report of one harness. Not with `file`, `--meta`, `--connector-hash` or `--since` (code `2`). |
| `--outputs DIR` | Only with `--project`. The folder where the outputs of the harnesses were exported (the `-o` folder of `export`). Default: for each harness, the folder of its last export: the folder of the harnesses or a subfolder of it (such as `out`) that holds `<stem>.provenance.json`, the newest when several do, else the one that holds the plan `<stem>.ods`. `Note` names a subfolder (`outputs in out/ (the folder of the last export)`). The head of the System tab and File > Project report… find the plans the same way. |
| `--export FILE` | Only with `--project`. Write the status table to `.ods`, `.csv` or `.tsv` instead of printing it. Not with `--json` (code `2`). |
| `--to-fill-in [FILE]` | Only with `--project`. List the values still to fill in of the folder instead of the status table; with `FILE`, write the list to `.ods`, `.csv` or `.tsv`. Not with `--export`, `--outputs` or `--release`, and `FILE` not with `--json` (code `2`). See [The values still to fill in](#the-values-still-to-fill-in). |
| `--since REV` | Only with `--release`. Also print what changed in the harness and its sidecar since the file of the Git revision `REV` (a tag of the last release, for example), as `harness-design-studio diff --rev REV file` prints it. The changes do not change the exit code. Code `2` when Git cannot read `REV`. |

The text report has these parts:

1. A summary line: the number of errors, warnings, waived findings and not-checked items.
2. `Findings`: each open finding with its severity, rule ID, target, text and requirement ID. The errors come first, then the warnings of the design rules, then the warnings of the review of the plan data (`part-number-missing`, `part-generic`, `level-missing`, `wire-colour`, `pigtail-colour`, `part-unused`, `length-missing`, `gauge-unit-missing`, `yaml-reads-as`, `wireviz-warning`). More than 5 warnings of one rule and one part or connector (`part-generic` by its generic part, `pigtail-colour` by its connector, any other rule as a whole) are one line: the count, the first 3 targets and the text of the first finding, for example `WARNING length-missing: 115 findings on W1, W2, W3 and 112 more; the first: ...`. The JSON report and the Check window list each finding; a waiver still names one target.
3. `How to fix`: for each rule with an open finding, what a person changes by hand. The tool changes nothing.
4. `Waived`: each waived warning with the reason of its waiver.
5. `Waivers without effect`: each waiver that matches no finding, or that names an error. A waiver whose rule ID no rule has says so, with the closest rule ID (`no rule is called lenght-missing (did you mean length-missing?)`).
6. `Not checked`: each rule (or part of a rule) that did not run, with the reason. Silence is not a pass.
7. `Notes on the method`: only when a rule gives one. How a rule judged, where the results must be read with it: `voltage-drop` adds no drop over the wire that carries the current back, `bundle-current` does not apply the factor L. A note is no missing value.
8. `Config files`: only with a config folder (`--config` or `config` next to the harness). The harness kind of the sidecar and, for each config file, the file that the rules used: the file of the kind folder over the base file (`kinds/FM/derating.json (kind FM) over derating.json (base)`: the kind file gives the keys that it holds, the base file the others), the base file (`emc.json (base)`, with `; kinds/FM/emc.json is a placeholder and not used` when the kind file is not reviewed) or `none`. See [Config files of a harness kind](META_FORMAT.md#config-files-of-a-harness-kind).
9. `Made by`: the Harness Design Studio version and the WireViz version. Then `Inputs (SHA-256)`: the name and the SHA-256 hash of each input file. See [Provenance](#provenance).

The JSON report has these keys: `harness`, `ok`, `counts` (`errors`, `warnings`, `waived`, `not_checked`), `findings` (each with `rule_id`, `severity`, `target`, `message`, `requirement` and `fix`, the text on how to fix it; `group`, the part or connector the report groups it by, when the rule gives one), `groups` (the findings by severity, rule and group, in the order of the text report: `severity`, `rule_id`, `group`, `count` and `targets`, all targets of the group), `waived`, `ignored_waivers`, `not_checked`, `rules` (the status `pass`, `fail` or `not_checked` of each rule), `notes` (only when a rule gives one, from 6.46: the notes on the method, each with `rule_id`, `requirement` and `text`, such as the note of `voltage-drop` that the drop over the return wire is not added; a reader of older reports finds the key missing), `config` (only with a config folder: `kind` and `files`, the file used for each config file or `null`) and `provenance` (`tool`, `tool_version`, `wireviz_version` and `inputs`). A harness with parts that WireViz makes from a template (`F.` in a connection) also gets `template_names`: the name drc gives each such part (`__F_1`, the WireViz name, which the sidecar and the waivers of that file use) and its name in the Workbench (`F1`). The text report says the same in one line above the findings. The Workbench shows the normal names, and a save in the Workbench writes them into the `.yml` and the sidecar.

Exit code: `0` when no open error remains. Warnings and not-checked rules do not change the exit code. `1` when an open error remains, or when a file cannot be read. With `--release`: `0` when no release blocker is open, else `1`.

### The release check

`drc --release` and `export --release` list what still blocks handing the harness over. A blocker is:

- an open error (an error cannot be waived),
- an open warning of `part-unapproved` (a part named by its part ID that is not approved, not in `parts.json`, or marked as unverified example data, or a part ID and a BOM number that name two parts), `wire-end-open` (a loose wire end) or `connector-check-stale` (a check of a connector against its ICD that no longer matches it),
- an open warning of a rule that the team lists in `plan.json` `release_blockers`, for example `["part-generic"]` (a generic part that is not replaced by the actual part yet). An ID that is no rule blocks nothing, and the release check says so under *Warnings (they block nothing)*, with the file, the entry and the closest rule ID, so a misspelt blocker is never taken as a gate (see [plan.json](META_FORMAT.md#planjson)). Without the key, only the rules above block. A typed part number that no approved record of `parts.json` holds (`part-number-unapproved`) blocks nothing unless the key lists that rule,
- a config file that the outputs read (`derating.json`, `emc.json`, `segregation.json`, `parts.json`, `plan.json`, `colours.json`) and that is still a placeholder (`config-placeholder`) or does not exist in the config folder (`config-missing`): the tool has none of its values, so the rules that read it are not checked,
- no config folder at all: one `config-missing` blocker with the target `config`.

A waiver with a written reason clears a blocking warning, as it waives any warning (see [waivers](META_FORMAT.md#waivers)). It also clears a config blocker: the waiver names the rule ID of the blocker (`config-placeholder` or `config-missing`) and its target as the release check prints it.

```yaml
waivers:
  - rule_id: config-placeholder
    target: config/plan.json
    reason: "EXAMPLE: the default label format of the plan is the one we use"
  - rule_id: config-missing
    target: config
    reason: "EXAMPLE: bench lead for a test only; no ECSS limits apply"
```

The other warnings and not-checked rules do not block; read them in the rule report. The check stores nothing: it writes no release record, journal or lock, and it does not change the rule report files of an export. A release of a harness is a Git tag of its `.yml` and `.meta.yaml`; `--since` shows what changed since that tag.

The text of `drc --release` is the rule report, then `Release check of <harness>: no blocker.` or `Release check of <harness>: <n> blocker(s). Not ready for release.`, each open blocker, the blockers that a waiver cleared with its reason, and the `config-placeholder` and `config-missing` waivers without effect. With `--since REV` it ends with `Changes since REV:` and the diff. The JSON report gets the key `release` (`harness`, `ready`, `blockers`, `cleared`, `ignored_waivers`; each blocker with `rule_id`, `severity` (`error`, `warning` or `config`), `target`, `message` and, when cleared, `reason`), and with `--since` the key `since` (the JSON of `diff`).

The Workbench shows the same check as one line in **Check ECSS rules**.

### The status table of a project

```
harness-design-studio drc --project harnesses
harness-design-studio drc --project harnesses --release
harness-design-studio drc --project harnesses --outputs out --export status.ods
```

Before a review or a delivery, the table tells which harnesses are ready. The command reads each `.yml` file of the folder (not of its subfolders) with its sidecar, runs the rules and the [release check](#the-release-check) on it, and checks its exported outputs as `export --check` does (see [Check the outputs](#check-the-outputs)). It prints one row for each harness:

| Column | Value |
| --- | --- |
| `Harness` | The file name. |
| `Kind` | The kind of the sidecar (`harness.kind`: FM, EM or TVAC). |
| `Revision` | The last entry of the WireViz `metadata.revisions`: the revision that the drawing shows. |
| `Errors`, `Warnings` | The open errors and open warnings of the rule report. The warnings add the inline connectors of the harness whose pair does not match (`inline-pair`, see below). |
| `Not checked` | The rules of the tool that did not run because a value is missing. The analyses outside the tool, which every report lists, are not counted. |
| `Blockers` | The open release blockers. |
| `Mass [g]` | The mass of the harness from its parts, as the sheet `Budget` of the harness plan works it out (the `mass_g` and `mass_g_per_m` of `config/parts.json`): the total, `at least <total> (<n> lines without a mass)` while a line has no mass, or `to fill in (<n> lines without a mass)` when no line has one. No mass is invented. |
| `Outputs` | The outputs in the outputs folder, from the provenance file `<stem>.provenance.json`: `current`, `stale` (an input or a version changed since the export), `modified` (an output was changed after the export), `missing` (an output is gone), `check failed` (the plan check of the export failed), `not exported` (no provenance file) or `unreadable`. `stale` is shown before `modified`, and `Note` still names an output changed by hand. A plan with test results written in it is test records, not a changed output: it reads `current`, and `Note` says how many results it holds. When the export warned that the change register has no new row, the outputs still read `current`, `Note` gives the warning while it stands, and the summary counts them (`Outputs: 13 current (1 with no new change row)`). `export --project --check` gives the same state (one function for both commands). |
| `Test results` | How far testing got, from the plan `<stem>.ods` in the outputs folder as the person filled it in: `<n> of <m> written` counts the tests of the sheet `Test` (the rows whose `Expected` is `continuity` or `isolation`) and those whose `Result` cell holds any text, then lists each distinct `Result` text with its count (`8 of 8 written: "PASS" 6, "FAIL 0.0 MOhm" 1, "TBD" 1`; past three texts the cell says how many more, and `Note` lists them all). The tool does not judge pass or fail: a written result counts whatever it says, and the texts show what was written. The columns `Result` and the tool columns are found by their headings, so an inserted column (a measured value) is not read as the result; a sheet without a heading `Result` reads `cannot be read`. A row typed again for a test (a retest after rework) is one test with two results, and a row that is no row of the export (a note) is named in `Note` and not counted. `not exported` (no plan), `plan changed since export: 1 new, 3 changed, 1 gone tests; see the retest list` (a row of the harness is missing in the plan or a test row differs: a wire, a pin or a signal changed, so the results were written for other tests; the counts are those of [the retest list](#the-tests-to-repeat-after-a-change), with `4 renamed` before `gone` when a signal was only renamed, JSON `retest`; `Note` says how many results were written), `<n> of <m> written (plan of rev A)` (the tests are the same, but the `Version` on the `Cover` of the plan is not the revision of the harness now: the results were measured on the article of that revision; not counted in the total), `no tests` (the harness has no test) or `cannot be read` (`Note` says why). When the harness or its sidecar changed after the export that wrote the plan (the provenance file in the outputs folder says what it was), the count ends with `(harness changed since this plan)`: the results were written for the harness as it was (JSON `harness_changed: true`). When the plan holds no result and `<stem>.xlsx` or `<stem>.xls` is next to it, or the plan has a copied sheet such as `Test (2)`, `Note` says that the results may be there. Sorting the rows of the sheet does not matter. When your team gives its own words for a passed and a failed test in `plan.json` `result_words` (for example `{"passed": ["PASS", "OK"], "failed": ["FAIL", "NOK"]}`, see [plan.json](META_FORMAT.md#planjson)), each test counts by the first word of its `Result` (in any case, a `.`, `,`, `;`, `:` or `!` at its end cut): `6 passed, 1 failed, 1 other ("TBD" 1), 2 not written of 10`. `passed` and `failed` are always given, `other` (a written text that is no word of the team, with the texts) and `not written` when there are some. A test typed again in a lower row (a retest) counts with the result written lowest in the sheet. The JSON of the harness gets `passed`, `failed`, `other` and `not_written`. Without the key, nothing is judged. |
| Own fields | One column for each own field of the harnesses (`harness_fields` of `config/types.json`, for example `Serial number` or `Mass measured [g]`), after `Test results` and before `Note`: the value of the sidecar `harness.fields`, as typed. The unit stands once, in the heading. In the `.ods`, a field that the kind of the harness has and no value gives reads `to fill in`; a field that its kind does not have stays empty. Without `harness_fields` the table has no such column. See [Own fields of a harness](META_FORMAT.md#own-fields-of-a-harness). JSON: `fields` (only for a harness with values). |
| `Note` | Why the outputs are not current, why the test results are not counted, or why the harness cannot be read. |
| `Sub-Version` | The version of the latest row of the change register of the harness (**Design > Change register…**, sidecar `changes`), for example `SV003`; `-` for a harness without a register. It is the last column, so the columns before it keep their places. In the text table it comes after `Test results` and the own fields (`Note` is listed under the table). JSON: `sub_version` (`null` without a register). |

The config folder is the one of `--config`, else the folder `config` in `DIR` when it exists (as the Workbench finds it next to a harness), else none: then each harness has the `config-missing` blocker. The first line of the text names the folder, the config folder and the outputs folder, for example `Status of the harnesses in harnesses (config: harnesses/config; outputs: harnesses)`. Without `--outputs`, `outputs:` names the folder of the harnesses, where the search for the last export of each harness starts: a harness whose outputs are in a subfolder still reads `current` or `stale`, and its note names the subfolder (`outputs in out/ (the folder of the last export)`). A value that is not given prints as `-` in the text, stays empty in `.csv` and `.tsv`, and reads `to fill in` in the `.ods` (one sheet `Status`, the same bytes each time). With `--release`, the text lists the open blockers of each harness under the table; with `--export`, they go to the standard error stream.

A harness that cannot be read is a row with its problem in `Note`; the other harnesses are still listed. The command writes nothing next to the harnesses and stores nothing.

**Inline pairs.** An inline, bulkhead or separation connector names the harness and the connector it plugs into (sidecar `mates_harness` and `mates_connector`, see [Inline connectors](META_FORMAT.md#inline-connectors)). The command checks each such pair across the folder. A pair that does not match is the warning `inline-pair`: the sidecar gives `mates_harness` without `mates_connector`, the other harness is not in the folder or cannot be read, it has no such connector, that connector does not name this one back, or the two connectors have different pin names (reported once, on the connector that sorts first). The text lists these warnings under `Inline pairs (warnings):`, one line each (`W010.yml P5: ... (inline-pair)`); the summary adds `<n> inline pairs do not match.`; the JSON adds the key `inline_pairs` (each with `code`, `harness`, `connector`, `message`), only when there is one. They are not release blockers: the other harness may not be drawn yet.

**Link lines.** When the folder has a block diagram `system.blocks.yaml` whose links have an interface type with `lines` (see [Lines a link must carry](BLOCKS_FORMAT.md#lines-a-link-must-carry)), the command compares each harness that builds such a link with the lines, as `blocks verify` does. A line with no wire is the warning `link-line-missing`, added to the `Warnings` of the harness. The text lists them under `Link lines (warnings):` (`W105.yml: WARNING link-line-missing IF-8: RS422 TM/TC (data): no wire for SYNC in W105 (signal names seen: ...)`); the summary adds `<n> links miss a line.`; the JSON adds the key `link_lines` (each with `harness`, `interface`, `missing`, `message`), only when there is one. They are not release blockers. A diagram that cannot be read or has an error is left out here (`blocks check` says why).

**Redundant pairs.** When the folder has a block diagram (`system.blocks.yaml`) whose links are marked as redundant pairs (`redundant_with`, see [Redundant pairs](BLOCKS_FORMAT.md#redundant-pairs)), the command lists under the table, as `Redundant pairs (warnings):`, each pair whose two links are built in the same harness or pass the same box connector (`redundant-shared`), and the summary counts them (`1 redundant pair shares a harness or connector.`). The JSON has the key `redundant_shared` (one object per warning: `severity`, `code`, `target`, `message`) only when there is one. They are warnings: the exit code does not change, and a diagram with an error, or a harness that cannot be read, gives none.

**Box connectors taken twice.** The rule `box-connector-shared` of each harness is in its `Warnings` count: a connector of the harness names a box connector (`mates_device` and `mates_connector`) that another harness of the same kind (a model, or a kind marked `alone_on_box` in `config/types.json`) names too, so only one of them can be mated (see [ECSS_RULES.md](ECSS_RULES.md)). `blocks verify` lists the same warning once for each box connector.

The summary under the table adds the test results of the project, `Test results: <n> of <m> rows filled in, in <k> of <h> plans`, over the plans that are counted, and names the others (`Test results: 12 of 40 rows filled in, in 2 of 14 plans (12 not exported)`). A filled-in row is not a passed test: the JSON gives each distinct `Result` text with its count (`tests.results` per harness and for the project), and File > Project report… lists them in the sheet `Test results`. An empty `Result` column is visible this way: a harness is not taken as tested because its plan exists. With the team's words of `plan.json` `result_words`, the summary counts by them (`Test results: 12 passed, 1 failed, 27 not written of 40 tests, in 2 of 14 plans`), the JSON of the project gets `tests.passed`, `tests.failed`, `tests.other` and `tests.not_written`, and the sheet `Test results` of the project report gets the column `Counts as` (`passed`, `failed` or `other` for each text). The summary ends with the mass of the project: `Mass: <total> g.` when every line of every harness has a mass, else `Mass: at least <total> g, incomplete (<n> lines without a mass, <k> harnesses not counted)` (a harness that cannot be read is not counted).

The JSON (`--json`) has the keys `format` (`hds-project-status`), `format_version` (`1`), `folder`, `config` and `outputs` (relative to the folder), `ready`, `ok`, `summary`, `mass` (`mass_g` as exact decimal text, `complete`, `lines_without_mass`, `harnesses_not_counted`), `tests` (`written` and `total` over the plans that are counted, `plans`: the count of plans in each state) and `harnesses`. Each harness has `file`, `kind`, `revision`, `ready` and either `problem` (it cannot be read) or `counts` (`errors`, `warnings`, `not_checked`, `blockers`), `blockers` (as in the release check), `mass` (`mass_g`, `complete`, `lines_without_mass`), `outputs` (`status` and `notes`), `tests` (`status`: `written`, `not exported`, `plan changed since export`, `no tests` or `cannot be read`; `written`, `total`, `retest` (`new`, `changed` and `gone` tests, and `renamed` when a test only has a new signal name) for a changed plan, and `note` when there is one), `fields` (the own fields with a value, by name; only when there is one) and `sub_version`.

Exit code: `0` when every harness can be read and has no open error; with `--release`, when every harness can be read and has no release blocker. Else `1`. A folder that does not exist or holds no `.yml` file, and a config or outputs folder that does not exist, gives `1`. The Workbench shows the table as the sheet *Status* of File > Project report…, and the head of the System tab gives the total of the test results short, the failed count first (`tests failed 1, passed 12 of 40`, `tests passed 16 of 16`, or `test rows filled in 12 of 40`), while it shows the status of the harnesses; its tooltip has the line whole, with the plans counted (`in 2 of 14 plans`), those that are not counted and `plans in out/` when they are in a subfolder. When the window is too narrow for the whole head, the highlight gives way first (the Highlight button and the status bar still say it), then the open harness, then the values to fill in; the state, the problems, the status counts and the tests always stay.

### The values still to fill in

```
harness-design-studio drc --project harnesses --to-fill-in
harness-design-studio drc --project harnesses --to-fill-in to-fill-in.ods
```

The tool never invents a value, so a young project has many cells that read `to fill in` and many rules that are *not checked*, spread over the plans, the sheets and the Check window. Before a review or an integration, this list puts them in one place: what is still open, where, what waits on it and where it is filled in. The command reads each `.yml` file of the folder (not of its subfolders) with its sidecar and the config folder (the one of `--config`, else the folder `config` in `DIR` when it exists), builds the plan of each harness in memory (it writes no plan) and runs its rules. Each harness gets these rows:

| Column | Value |
| --- | --- |
| `Place` | The harness file. |
| `Sheet` | The sheet of the plan (`Cover`, the harness sheet, a `CON_...` sheet, `Production`, `Cut list`, `BOM`, `Budget`, `Pinout`, `Labels`, `Test`, `Workmanship`), or `Rules` for a rule not checked. |
| `Missing` | The column heading of the cells (`Strip A [mm]`, `Length to (here)`, `Mass per piece [g]`), or the reason of the rule. |
| `Count` | How many cells of that sheet and heading read `to fill in`. |
| `Items` | The items of their rows, as the Workbench names them: the connector pin (`P1.3`) on *Production* and *Pinout*, the wire (`W1:2`) on *Cut list*, the item and end (`W1:2 A`) on *Labels*, the line (`connector P1`) on *Budget*, the test on *Test*. Empty on the sheets of the 5.3 layout. |
| `Cells` | The cells of the plan, as runs (`E6:E10, E12:E16`). |
| `Waits on` | The sheet of the plan that shows the value, with `for manufacture` for a value that manufacture needs (parts, lengths, gauges, colours, labels, terminations), as *Start here* of the plan splits them; for a rule, `rule <id> not checked`. |
| `Fill in at` | Where a person gives the value: the field of the Inspector and the sidecar key (`Inspector of the wire: Strip A (mm) (sidecar strip_a_mm)`), the config file and key (`config/parts.json: mass_g of the part`), or for a rule the config file that its reason names, the pin data of the connector for a pin value (`Inspector of the connector: Pin data (sidecar connectors.<c>.pins.<p>)`), the part and its ratings for a part value (`Inspector: Part (sidecar part_id), its ratings in config/parts.json`), `the sidecar (Inspector)`, or `as the reason says`. |

The values of a harness are the cells that the sheet *Start here* of its plan counts (both rows of values to fill in), so the count of a harness is the count of its *Start here*, but for the cells that only the printed plan can take: the *Location* of a splice or joint on *Workmanship* (WireViz holds no place along a harness, so you write it on the plan by hand). Those stay in the list, each with `Fill in at: by hand on the printed plan`, and are counted apart (`0 values to fill in; 3 values only on the printed plan (W104.yml 1, W201.yml 1, W206.yml 1)`), so a project with nothing left to give in the Workbench counts 0. A value shown on two sheets (a strip length on *Production* and on *Cut list*) counts on each, as *Start here* counts it. The rules are those of the rule report that did not run for a missing value or a missing or placeholder config file. The analyses outside the tool, which every report lists, are left out, as the status table leaves them out. So are the rules that no value of the harness can let run: the other end is outside this harness (`mate-mismatch`, `connector-manufacturer`), the rule needs all harnesses (`emc-class-split`), the harness cannot say which wires make one circuit or carry current together, a whole-connector mate, a net with an open end, a folder without a block diagram. The summary counts them, and the Check window lists them. A harness with no power pin and no pin that states a voltage level does not list the rules that need them (`No pin with a wire has the role power`, `No pin states a voltage as its level`): there they wait on nothing that is missing, so the summary counts them apart (`12 apply only to a harness with power pins or voltage levels, which it has none of`).

The `Expected` cells of the sheet *Mate* (`wires --project`) are not counted: they are no cells of a plan, and the tool stores no expected value, so they would stay open for ever. The list says so every time: the summary ends with `Not counted: the Expected values of the sheet Mate (266 pins at 30 matings), which you write on the bench sheet from your procedure.`, the sheet ends with a row `Mate`, `Expected` with their number, and the JSON has the key `mate_expected` (`count`, `matings`, `counted: false`; `count` is `null` while a harness cannot be read).

The text names each harness (`W001.yml: 181 values to fill in, 21 rules not checked for a missing value`; with cells only on the printed plan `W104.yml: 0 values to fill in, 1 only on the printed plan, 0 rules not checked for a missing value`), then a line for each row, and ends with the summary: `359 values to fill in, in 3 of 3 harnesses (W001.yml 181, W002.yml 89, W003.yml 89); 61 rules are not checked for a missing value (18 more need data outside the harness; 1 applies only to a harness with power pins or voltage levels, which it has none of: left out, the Check window lists them). Not counted: the Expected values of the sheet Mate (18 pins at 6 matings), which you write on the bench sheet from your procedure.` A line names at most six items and counts the rest. With `FILE`, the command writes the sheet *To fill in* (`.ods`) or the same columns (`.csv`, `.tsv`), and prints `wrote <path>` and the summary. The JSON (`--json`) has the keys `format` (`hds-to-fill-in`), `format_version` (`1`), `folder`, `summary`, `values`, `values_on_paper`, `rules_not_checked`, `rules_left_out`, `rules_not_for_this_harness`, `mate_expected` and `harnesses`: one object per harness with `file`, `values`, `values_on_paper`, `rules_not_checked`, `rules_left_out`, `rules_not_for_this_harness` and `rows` (each with `kind`, `value` or `rule`, `sheet` and `missing`; a value with `count`, `items`, `cells`, `waits_on` and `fill_in`; a rule with `rule` and `fill_in`), or `file` and `problem` for a harness that cannot be read. `values` counts the values to fill in without those only on the printed plan, which `values_on_paper` counts (up to 6.41, `values` counted both).

The list counts what the team has not given. It suggests no value and judges none, and an open value blocks nothing: an export, a check and the release check go on as before (the release check has its own blockers). File > Project report… has the same list as the sheet *To fill in*, and the head of the System tab shows the count (`359 values to fill in`) while it shows the status of the links, with the cells only on the printed plan apart (`0 values to fill in (3 on the printed plan)`); its tooltip says that the Mate values are not counted, and a harness whose plan cannot be built is named, not counted as 0 (`270 values to fill in (W002.yml not counted)`), and while a harness cannot be read the head says `values to fill in: not counted (W002.yml cannot be read)`. A harness that cannot be read is a row with its problem; the other harnesses are still listed. The command writes nothing next to the harnesses.

Exit code: `0`, also with values to fill in. `1` when a harness cannot be read (the list misses it), or when the folder does not exist or holds no `.yml` file.

## harness-design-studio plan

```
harness-design-studio plan [--meta META] [--config CONFIG] [-o OUTPUT] [--force] [--retest] [--plan PLAN] file
harness-design-studio plan --retest --project DIR [--config CONFIG] [--write]
```

Writes the harness plan (`.ods`) and then verifies it with an independent reader. With `--retest` it writes no plan: it lists the tests to repeat after a change (see [The tests to repeat after a change](#the-tests-to-repeat-after-a-change)), with `--project DIR` for every harness of a folder (see [The tests to repeat in the whole project](#the-tests-to-repeat-in-the-whole-project)).

| Option | Meaning |
| --- | --- |
| `file`, `--meta`, `--config` | See [Options that many commands share](#options-that-many-commands-share). |
| `-o`, `--output OUTPUT` | The `.ods` file. Default: `<file>.ods` next to the `.yml` file. The command makes the folder if it does not exist. With `--retest`: the retest list, default `<stem>.retest-<date>.ods` next to the plan compared. |
| `--force` | Replace a plan that holds written test results. A copy of the old plan is kept first. Not with `--retest`. |
| `--retest` | List the tests to repeat after a change: the new, changed and gone tests of the harness against its filled-in plan, and the unchanged ones with their results. Writes a new `.ods` file, never the plan. |
| `--project DIR` | With `--retest`: the tests to repeat of every harness of the folder, one line each. Not with a harness file, `--meta`, `--plan`, `-o` or `--force`. The config folder is `config/` in the folder when it exists (`--config DIR`, `--config none`). |
| `--write` | With `--retest --project`: also write the retest list `<stem>.retest-<date>.ods` of each harness with a new, changed or gone test next to its plan. A plan up to date gets none. |
| `--plan PLAN` | With `--retest`: the filled-in plan to compare. Default: `<stem>.ods` in the folder of the last export, or, when it holds no result, the newest copy `<stem>.results-<date>.ods` that an export kept there. |

When the `.ods` file is a plan that holds written test results (a `Result` cell with text in the sheet `Test`), the command writes nothing: it prints `<file> holds <n> written test results; nothing written.` and `give --force to replace it; the old plan with its results is then kept as <stem>.results-<date>.ods.` on the standard error stream and gives code `1`. `plan` carries no result over into a new plan; `export` does when nothing but the change register or the program version changed (see [harness-design-studio export](#harness-design-studio-export)). With `--force` it replaces the plan and keeps the old one with its results as `<stem>.results-<date>.ods` next to it (`<stem>.results-<date>-2.ods` when a copy of that day exists: a copy is never overwritten), and prints `kept a copy of the old plan as <path>`.

The plan starts with the sheets in the layout of the plan of HDS 5.3.0:

| Sheet | Contents |
| --- | --- |
| `Cover` | `Doc.-No.`, `Version` (the latest entry of the WireViz `metadata.revisions`), `Release`, the title (`plan.json` `cover_title`, else the WireViz `metadata.title`, else the harness name), the line `<harness> Harness Plan` (or `plan.json` `cover_plan_line`), the description (`metadata.description`), the company and the `Contact Information`. The document number, the release, the company and the contact come from `config/plan.json` (`cover_document_number`, `cover_release`, `cover_company`, `cover_contact`; the text of the WireViz `metadata.company` of the harness comes before `cover_company`; a logo tag there gives no text); see [plan.json](META_FORMAT.md#planjson). `Part No.` (`metadata.pn`), `Harness label`, `Harness kind` (sidecar `harness`) and `Sub-Version` (the version of the latest row of the sidecar change register `changes`) show only when the harness holds them. All other cells show `to fill in`. |
| `Change_Register` | One row for each entry of the WireViz `metadata.revisions`, in the order of the file: `Version` (the key), `Sub-Version` (empty), `Date`, `Name`, `Sheets` (the harness sheet) and `Description` (`changelog`). After each revision come the rows of the sidecar change register (`changes`, see [changes](META_FORMAT.md#changes)) that belong to it: `Version` (its `revision`), `Sub-Version` (its `version`), `Date`, `Name` (`by`), `Sheets` (else the harness sheet) and `Description` (`text`); a missing date, name or text reads `to fill in`. The rows of the register that belong to no revision of the harness follow at the end. With no entry, the sheet says so. `Name`, `Sheets` and `Description` wrap instead of being cut, and `Description` takes the rest of the width of the A4 landscape page. |
| `<harness>` | The harness sheet, named after the harness (with the prefix `Harness_` when the name is the name of another sheet), in the columns of the team template. The header gives the title, the harness name, `VERSION:` (V6, the latest key of `metadata.revisions` exactly as typed: write `v1.0.0` for `VERSION: v1.0.0`, and quote a key such as `"1.10"` so that YAML keeps it a text; when the sidecar change register has a row, the latest Sub-Version follows it: `VERSION: A, SV002`) and in Y6 `[no SGND*]` when a pin with the role `signal_ground` of a box connector has no wire, then `[no SGND, no ...]` for each signal that `plan.json` `label_not_connected` names and a connector leaves without a wire. Under it: `used Connectors` (`Quantity`, `Remark`: the `description` of the part in `config/parts.json`, `Connectors`: the connector IDs; a splice or solder joint is listed only when it names a part of its own), `used Cable Types` and `used Backshells` (`No backshells.`: the harness holds no backshells). `used Cable Types` has one row for each wire part (the `part_id` of the wires), numbered by the `plan_no` of the part in `config/parts.json` when it has one (the other types take the next free numbers in the order of their part IDs; the Cable / Type cells and the sums use the same numbers), with `Gauge`, `Conductors per cable` (the WireViz `wirecount`; 1 for a wire of a `bundle`), `Colours`, `Wires of the type in this harness`, `Wires of the type per cable (1 in a bundle)` and `Total length [mm] rear to rear`: a wire of a WireViz `bundle` is a part of its own (1), in another cable only the wires of that type count. A type with a wire that has no length reads `to fill in`. Wires without a `part_id` get one row for each cable that asks for the part number. The near and the far end follow the wiring: the connectors on the `IN` pins of a solder joint are near, those on its `OUT` pins far; the sidecar `plan_side` decides over it, and the rule `plan-ends` warns (with a row on *Start here*) when the wiring gives no clear split (see [Near and far ends](META_FORMAT.md#near-and-far-ends)). The title in H8 (`Harness <title>-<harness>: <near> <–> <far>`) and the title of each block name the connectors by their names in the harness (the WireViz connector IDs, as the team template names its CON blocks); `plan.json` `block_names: device` names the device and its connector instead. Then one block for each near connector, its pins in the order of the `CON_` sheet: `Device Side` (the data of its `CON_` sheet), `Harness Side` (pin, function, `Direction (device view)`, then the wire from the pin: colour, cable type, shielding and twisted pair, `Length [mm] rear to rear`; `Solder / Connection`, the solder joint or splice that the wire runs into; the wire after it: colour, cable type, length, shielding; the level) and the far end (cable type, colour, `Direction (device view)`, function and the pin of each far connector, with the head of each far connector, its label as over the harness side, above its pin column under its own `Harness Side`; the far device side of the first block has its title, `Device Side` and `Data from CON_…`). The near rows that run into one joint take the wires that leave it for far pins one each, in far order; the joint is named on the first row of such a run, and a row that finds no wire after the joint names its joint and has no far end. Each wire is on one row with its own length, so the plan shows where a wire is cut at a joint. A pin of the box with no wire has a yellow row. Wires that no row shows (for example a wire after a joint that no row takes) are listed under `Further wires`. Then `Total length of each cable type` (`Total length [mm]`, both wires of a row counted), and for each far box connector its pins with `Used in Row`, under the line of the team template `<device> Reference Pinout Sorted from Source: …` that says which order the pins are in (the ICD pin order of the sidecar `icd_order`, else the pin order of the harness). The two `Column Search String` boxes (`I3`, `M3`) mark the cells of their column that contain the text. Each colour is written in words with its WireViz code in brackets (`Red (RD)`, `White/Black (WHBK)`); a code that WireViz does not name stays as it is. A harness with a connector whose pigtail leads are spliced to the harness wires (sidecar `pigtail_splice: true`) has a column `Pigtail lead` after the near colour and after the far colour: the factory lead colour of each spliced end, with the length the leads are cut to when the sidecar gives `pigtail_length` (`Brown (BN), 150 mm`; `to fill in` when its code gives the pin no colour); the columns after them move one to the right, the Shielding search box to `N3`, and `Further wires` names the lead of each spliced end under `Pigtail leads`. |
| `Notes` | The team notes of `plan.json` `notes` (heading `Team notes`; a headed group as its heading in bold with its lines under it), the legend (`Legend of Harness Design Studio`: how to read the harness sheet: the direction words, the yellow rows, `[no SGND*]` and `[no ...]`, `Solder / Connection`, the formulas, the total length of a cable type, the search boxes and the change register) and a table for each pigtail colour code that a connector names: `Used by` with the `Lead length` of each connector (sidecar `pigtail_length`; `to fill in` for spliced leads without one, `not spliced` for leads that are the harness wires), `Pin` and `Color` up to the highest pin, and the source of the code. With a pigtail code and `plan.json` `notes_layout: beside` (the default) the tables stand in columns B and C, the team notes beside them in column E and the legend under both; otherwise (`stacked`) the team notes, the legend (in B5 without team notes) and the tables follow one another in column B. |
| `CON_<device>-<connector>` | One sheet for each box connector (a connector with `mates_device` and `mates_connector` in the sidecar): `Device`, `Connector ID`, `Interface Name`, `Connector Type` and `Gender` (the box connector of the device: sidecar `box_type` and `box_gender`, which a library device gives), `Number of Pins`, the name and the description (formulas; the name is the sidecar `box_name` as typed when the connector has one), a note beside the `Connector ID` (sidecar `icd_note`), `Link to ICD` and `ICD version`, `CON sheet copied from` and `This subsheet entry's last update` (sidecar `icd_copied_from` and `icd_updated`, else `to fill in`), then one row for each pin (in the order of the sidecar `icd_order`, the pins it leaves out after it; else the pin order of the harness): `Pinout`, `Function`, `Direction`, `Level`, `Description` (the sidecar pin data; the pin label when the pin has no `function`), and `Pin row` and `Current [A]` when the sidecar holds them. |

The near side and the far side: each box connector is a node, and all pins of a splice (or a solder joint) are one node. The connectors that a wire joins, also through splices, are on different sides. The larger side is the near side; for the same size, the side of the first connector in natural order. A connector that is not a box connector takes the place of a box connector on the harness sheet; it has no `CON_` sheet.

The plan reads no device library file: the data of the device side comes from the sidecar pin data of the harness connector (the editor copies the library data there when you add a device). The data of the 5.3 plan that the harness does not hold (the connector type and the gender of the device, backshells) shows `to fill in` or an empty table. The `About` and `Production` sheets of 5.3 are not written: `Provenance` and the 6.x `Production` sheet give their data.

Each direction column gives the direction as the device sees its pin, as the sidecar, the Workbench and the sheet `Pinout` do: `IN` and `OUT` are never swapped. The headings of the harness side say so: `Direction (device view)`.

The formulas of these sheets (the device side copies the `CON_` sheet, the harness side copies the device side, the far direction copies the far `CON_` sheet, the sums, the cable type lengths and `Used in Row`) are stored with their values, so a reader that does not calculate shows the same text. A formula cell is not counted as a value to fill in. The title in H8 is a text, not a formula: it stands in the heading rows (6 to 9) that print at the top of every page, where LibreOffice shows 0 for a formula. `Cover`, `Notes` and the `CON_` sheets print on A4 portrait, the `Change_Register` on A4 landscape and the harness sheet on A3 landscape, each at a fixed scale. The harness sheet is the layout the bench builds from: on A4 its text printed at about 5 pt, on A3 at about 7 pt (W104 of the flatsat example at 81 %, the other flatsat harnesses at 98 %). The `Cover` is one page wide at 100 %: its title, plan line and company wrap over the page width, and its value column is as wide as its longest value. On the harness sheet each column is at least as wide as the longest word of its headings, a colour of the near blocks stands on one line, and a text with a value to its right wraps instead of being cut; on the harness sheet, the `Cover`, the `Change_Register` and `Start here` the plan writes the height of each row that wraps, because LibreOffice sizes such rows itself only on the sheet it shows first. Column A of a `CON_` sheet is as wide as its longest label.

After these sheets, the plan has the eleven work sheets below. Two more come after `Test` only when they are used: `Workmanship` and `Requirements`. A plan without them keeps the eleven.

| Sheet | Contents |
| --- | --- |
| `Start here` | The open items: `Ends not decided` (each wire end on no connector), `Parts without a wire` (the connectors and cables of the `.yml` that no connection set uses; WireViz leaves them out of its outputs), `Connectors no family rates` (only when there are some: the connectors with a pigtail code or a family-like type that no family of `parts.json` matches, each with its MPN; see [Contact ratings by connector family](META_FORMAT.md#contact-ratings-by-connector-family)), `Values to fill in for manufacture` (the count of the cells that show `to fill in` in the columns of parts, lengths, gauges, colours, labels and terminations, for each sheet, the sheets of the 5.3 layout first), `Other values to fill in` (the other such cells), and the counts of the rule report: `Open errors`, `Open warnings`, `Waived warnings`, `Waivers without effect`, `Not checked`. `Not checked` is grouped by the config file or the sidecar data that would let the rules run, for example `config/derating.json: 8; …; see the sheet Review`. |
| `Production` | One block for each connector (the splices last), with one row for each wire end: where the wire goes, its part, colour (the WireViz code and `Colour name`), gauge, length (`Length [mm] (end to end)`), the point that the length is measured to at each end, label, shield end, the strip length at this end (`Strip (here) [mm]`) and an empty column `Done` to tick by hand. A pin with no wire shows `not connected`. When a wire has an `emc_class` in the sidecar, the last column `EMC class` gives the class of each wire (`to fill in` for a wire without one). |
| `Pin matrix` | One block for each connector that is the A end (the From end of WireViz) of a wire, in the order of `Production`. The block has every pin of the connector in ascending order, also a pin with no wire. Each wire that starts at a pin has one row: the pin, its pin label, the wire (`cable:wire`), the colour (code and `Colour name`), the gauge and the length. Then the columns of the far connectors follow, two for each far connector (pin and pin label): the row fills the pair of the connector where the wire ends, and the other pairs stay empty. A row under the heading of the block names the far connector of each pair. A pin with two wires has two rows; the pin and its label are on each row. A pin with no wire shows `not connected`. A pin where wires only end (B end) shows `B end:` and the wires; their rows are in the block of their A end. A wire to an open end has `open end` in the last pair. The `to fill in` cells of this sheet repeat values of `Production`: `Start here` and `Review` do not count them again. |
| `Cut list` | One row for each wire: wire, cable, colour (code and `Colour name`), gauge, length (`Length [mm] (end to end)`), the point that the length is measured to at each end, the cut length from rear to rear (`Cut length [mm] (rear to rear)`: the length less the `depth_mm` of each end measured to the face), the strip length at end A and end B, both ends and the label. See [The cut length](META_FORMAT.md#the-cut-length). |
| `BOM` | The WireViz bill of materials. A quantity of 0 or less (a cable without a length) shows `to fill in`. Under it, one line for each contact part of the sidecar (`contact_part`), with the count and the pins, one line for the open ends, and one line each for the connectors and the cables of the `.yml` that have no wire. These lines are not in the WireViz BOM. The WireViz BOM file (`.bom.tsv`) stays as WireViz makes it. |
| `Budget` | The mass and length budget. `Length per gauge`: the wires of each gauge, counted, and their length added up. `Length per cable`: each cable, its wire count and its length. `Mass`: one line for each connector (not a solder joint), each contact part (the pins that name it, counted), each wire part of a cable (its wires, counted, and their length), each shield and each accessory of a connector or a cable (`J1 accessory 2: Boot`, with the part of its row in the sidecar `accessories`: a length when its multiplier is `length` or `total_length` or its unit is `mm`, `cm`, `m`, `km`, `in` or `ft`, else its BOM quantity in `Count`), with the part, the `mass_g` (per piece) or `mass_g_per_m` (per metre) of the part in `config/parts.json` and the mass, worked out with exact decimals. Every wire of a cable counts, also one that no connection uses, over the length of the cable. A line without a part, without a mass of its part or without a length shows `to fill in` and says why in `Note`. The last line `total` adds up the lines that have a mass; its note is `complete`, or `incomplete: N lines without a mass`. The jacket of a cable belongs in the `mass_g_per_m` of the cable part. Not counted: anything that is neither a part nor an accessory (potting that is not listed as one, the `additional_bom_items` of the harness). No mass is invented: add `mass_g` and `mass_g_per_m` to the parts (see [parts.json](META_FORMAT.md#partsjson)). |
| `Pinout` | One block for each connector, with one row for each pin and the pin data of the sidecar. A pin with no wire asks for nothing: its empty cells do not show `to fill in`. `Crimp tool` is the `crimp_tool` of the contact part in `config/parts.json` (empty for a soldered pin). When a connector has `rows` in the sidecar, the last column `Pin row` gives the row of each pin on the face. |
| `Labels` | The label of the harness (sidecar `harness.label`, see [harness](META_FORMAT.md#harness)), the harness kind (sidecar `harness.kind`, for example `FM (flight model harness)`; `to fill in` when the sidecar has none), the label of each connector, and the label at each end of each wire. An open end shows `open end`. The connector label follows the label format of `config/plan.json`. See [plan.json](META_FORMAT.md#planjson). When a wire has an `emc_class` in the sidecar, the last column `EMC class` gives the class at each wire end (`to fill in` for a wire without one). |
| `Test` | The tests of each net, with the columns `Test`, `Net`, `Wires`, `From`, `To`, `Signal`, `Expected`, `Result` and `Checked by`. A net is the wires that are joined at connector pins and at splices. A splice or a solder joint is one node inside the insulation, so it is never a probe point. Each net has a `continuity` test from its first connector pin to each other connector pin of the net, with the wires on the way. A net with an open end or with only one pin has a row that says why it has no continuity test. With two nets or more, each net has an `isolation` test against every other net. The plan gives no limit values. The columns `Result` and `Checked by` stay empty for the person who tests. |
| `Workmanship` | Only when a reviewed `config/workmanship.json` (`"placeholder": false`) holds `references`. The processes of the harness, each with its items and its reference, then a block for each splice and joint with its location (`to fill in`), then the review list of `splice_checks` with an empty column `Done`. See [workmanship.json](META_FORMAT.md#workmanshipjson). |
| `Requirements` | Only when an item of the harness names a requirement ID (sidecar `reqs`). One row for each ID of each item, with the columns `Harness`, `Requirement`, `Title` and `Item`. See [Requirement IDs](META_FORMAT.md#requirement-ids). |
| `Review` | The rule report: the open findings, the waived findings with the reason, the waivers without effect, what was not checked and the notes on the method (*Kind* `note on the method`, for example that `voltage-drop` adds no drop over the return wire). Then the cells that show `to fill in`, one row per sheet and column heading: *Kind* `values to fill in`, *Item* the sheet and its cells (`Labels E6:E189, E191`: a run of rows as one range, which the Name Box of LibreOffice selects), *Text* the heading and the count (`Label: 368 cells`). Up to 6.41 the sheet had one row per cell, half of the plan of a big harness; a plan written then still opens, and an export over it carries the typed cells as before. Then the sources: the ICD of each connector (`icd_doc`, `icd_version`, `icd_link`) and the `link` of each part that the harness uses. The sheet has no release entry. |
| `Provenance` | The Harness Design Studio version, the WireViz version, and the name and SHA-256 hash of each input file. With a config folder, the row `Config set` tells which files the harness kind used. See [Provenance](#provenance). |

Every length of the plan is in mm, and each length heading names its unit, for example `Length [mm] (end to end)` and `Strip A [mm]`. The plan has no `Unit` column. WireViz holds a length in the unit of its cable (m unless the cable says otherwise); the plan turns mm, cm and m into mm with exact decimals. A length in another unit (`3 ft`) is shown as written, with its unit. The `Pin matrix` tab of the Workbench uses mm too.

A value that the `.yml` file, the sidecar and the config do not hold shows `to fill in`. The plan does not invent values. The plan reads `config/parts.json` only when a person has reviewed it (`"placeholder": false`).

The heading of a connector block shows its label (`label: ...`) when it has one. The heading of a splice block on `Production` shows its termination (`termination: crimp` for a crimp splice, `termination: solder` for a solder joint, or `termination: to fill in`). See [pins](META_FORMAT.md#pins). `Colour name` gives the name of the WireViz colour code in the words of WireViz, for example `red` for `RD` and `green/yellow` for `GNYE`. The background of the cell has the WireViz colour (the first colour of a code with more colours); a dark colour has white text. A code that WireViz does not know shows as it is, with no background. On `Production`, `Pin matrix` and `Cut list`, a note line under the title tells what a length runs from: the cable length of WireViz, between the points of the `Length to` columns (`rear` is the rear of the connector, `face` is its mating face). On `Cut list`, the note also tells how the cut length is found.

Each work sheet prints on A4 landscape at a fixed scale. The title, the note, the search boxes and the column headings print at the top of each page. On `Production`, `Pin matrix` and `Pinout`, a page starts before a connector block that does not fit on what is left of the page. The page break is an estimate from the row heights.

The command prints `wrote <path>`. With a config folder, it then prints the config files that it used, as the rule report does. If the verifier finds a problem, it prints `plan check: <problem>` on the standard error stream and the exit code is `1`. The verifier also hashes the input files again and compares them with the `Provenance` sheet. The same input always gives the same bytes.

### The tests to repeat after a change

After a rework the bench must know which tests to repeat. `plan W101.yml --retest` compares the tests of the harness now with the test rows of its filled-in plan (the sheet `Test`, as the person filled it in) and prints, then writes, the list:

```
compared W101.yml with out/W101.results-2026-12-25.ods (W101.ods holds no result; compared with W101.results-2026-12-25.ods, the plan the export kept)
retest: 1 new, 3 changed, 1 gone, 2 unchanged tests
  new         3  N3   J1.3 to J2.4  continuity
  changed     4  N1   J1.1 to every other net  isolation: pins of the other nets + J2.4, - J2.3
  changed     5  N2   J1.2 to every other net  isolation: pins of the other nets + J2.4, - J2.3
  changed     6  N3   J1.3 to every other net  isolation: pins of the net + J2.4, - J2.3
  gone        3  N3   J1.3 to J2.3  continuity (result before: "PASS")
wrote out/W101.retest-2026-12-25.ods
```

The row number (`Test`) and the net name (`Net`) of a test change when a net comes before it, so a test is known by its ends. A `continuity` test is the same test when it joins the same two pins (`From` and `To`, in either order); it is **changed** when it runs through other wires. An `isolation` test is the same test when its net starts at the same pin; it is measured between the pins of its net and the pins of all other nets, so it is **changed** when the pins of its net changed or when the pins of the other nets changed (a wire moved to a free pin, a net added or gone). The pins of each net are read from the rows of the sheet. A test whose only change is its `Signal` (a signal renamed, for example with `rename-signal`) is **renamed**: the bench measures the same pins against the same value, so it is listed with both names (`renamed  2  N2  J1.2 to J2.2  continuity: signal GND to SIG_GND (same pins, not to repeat)`) and counted apart (`0 new, 0 changed, 4 renamed, 0 gone, 8 unchanged tests`), not as a test to repeat; a test with another wire as well is changed (`wires W1:3 to W1:4; signal SIG to DATA`). A test of the harness that the plan does not have is **new**; a test of the plan that the harness no longer has is **gone**; the others are **unchanged**. A test typed in several rows (a retest after rework) counts with the result written lowest in the sheet. Sorting the sheet or inserting a column does not matter.

The plan compared is `<stem>.ods` of the folder of the last export, as for the [status table](#the-status-table-of-a-project). When it holds no written result and an export replaced it with `--force` (or **Replace them** in the Export window), the newest kept copy `<stem>.results-<date>.ods` is compared, and the first line says so. `--plan PLAN` names another plan. When there is no plan with results but a plan of the harness with results is kept under another name in the folder or in one of its subfolders (`W101-filled.ods`, known by its *Provenance*), the error names it: `W101.ods: no such plan; export the harness first. (W101-filled.ods holds 12 results of W101 but is not W101.ods: compare with plan --retest W101.yml --plan W101-filled.ods, or rename it)`. A plan of another harness is refused: its sheet *Provenance* names its harness file (`Harness file`, `W002.yml`), and `W002.ods is the plan of W002, not of W001` stops the command (exit 1) before anything is written, so the results of one harness are never taken for another one with the same connector names. A plan without that row is known by the line `<harness> Harness Plan` of its *Cover*; a team's own line (`plan.json` `cover_plan_line`, such as `FS-EGSE-W001 Harness Plan`) counts as the plan of the harness whose name it holds as a word. A plan with neither (made before the 5.3 layout) is compared.

The file `<stem>.retest-<date>.ods` (`-2`, `-3` when one of that day exists; never the plan) has the sheets:

| Sheet | Contents |
| --- | --- |
| `Retest` | The new and the changed tests in the columns of the sheet `Test` of the plan (`Test` and `Net` as the next export numbers them), with `Result` and `Checked by` empty, then `Change` (`new`, or `changed:` and what changed: `wires W1:3 to W1:4`, `signal SIG to DATA`, `pins of the net + J2.4, - J2.3`) and `Result before the change` (a changed test). |
| `Unchanged and gone` | The renamed, the gone and the unchanged tests as the plan has them, with `State` (`renamed, same pins: signal GND to SIG_GND`, `gone` or `unchanged`), the `Result before the change` and the `Checked by (before)` written for them (headed so: `Result` and `Checked by` are the fields to fill in of the sheet `Retest`). A pin change keeps its `+` or `-` with the pin by a no-break space, so a printed line does not part them. |
| `Notes` | The harness, the plan compared, the counts and the notes: the plan of another revision, the harness changed after the export although its tests are the same (a part, a length, a sidecar value), the plan holds no result. |

Nothing is carried over: the results of the unchanged tests were measured before the change, and whether the rework disturbed them is for the team to decide. The command reads the harness and the plan only. A plan that does not exist or cannot be read gives code `1` and writes nothing. In the Workbench: **File > Retest list…** (the harness in the editor, with its unsaved changes, against the plan; **Write retest list** writes the file next to the plan). The status table of a project gives the counts in its `Test results` cell, and the refusal of `export` over a filled plan names the command.

### The tests to repeat in the whole project

A rework at a unit connector or a part change touches several harnesses at once. Before the bench day is planned, `plan --retest --project DIR` makes the comparison above for every harness of the folder (its `.yml` files, not those of subfolders) against the filled-in plan of its last export, and prints one line for each harness, also for those that need nothing, so that the list is visibly complete:

```
W101.yml: 1 new, 3 changed, 1 gone, 22 unchanged tests
  note: compared with out/W101.ods
W102.yml: plan up to date (18 unchanged tests)
  note: compared with out/W102.ods
W103.yml: no plan with results
  note: no W103.ods
W105.yml: plan with results under another name
  note: W105-filled.ods holds 12 results of W105 but is not W105.ods: compare with plan --retest W105.yml --plan W105-filled.ods, or rename it
W104.yml: cannot be read
  note: W104.ods is the plan of W105, not of W104: its results are not those of W104. Choose the filled-in plan of W104.
retest: 1 of 5 harnesses changed since the filled-in plan (4 tests to repeat); 1 plan up to date; 1 plan with results under another name; 1 without a plan with results; 1 cannot be read
note: An isolation test is changed when ...
note: Nothing is carried over. ...
--write writes the retest list of the 1 changed harness next to its plan.
```

Each harness is in one of these states:

| State | Meaning |
| --- | --- |
| `<n> new, <n> changed, <n> gone, <n> unchanged tests` | The tests of the harness differ from those of its plan: repeat the new and the changed tests. |
| `plan up to date (<n> unchanged tests)` | The tests are those of the plan. A note says when the harness still changed after the export (a part, a length or a sidecar value) or when the plan is of another revision. |
| `signals renamed, same pins (<n> renamed, <n> unchanged tests)` | Only signal names changed: the tests are the same pins, nothing to repeat. A harness that also has a new, changed or gone test shows the counts (`0 new, 1 changed, 4 renamed, 0 gone, 8 unchanged tests`). The summary counts these harnesses apart (`1 with signals renamed only (4 tests, same pins, not to repeat)`). |
| `plan with results under another name` | There is no `<stem>.ods` with results, but a plan of the harness with results is kept under another name in the folder or in one of its subfolders (its *Provenance* names the harness file). The note names it and the command to compare with it. It is not compared and never counted as a harness without a plan: rename the plan, or compare it with `--plan`. |
| `no plan with results` | There is no plan (`no <stem>.ods`), or its plan holds no written result (`<stem>.ods holds no result`) and no copy that an export kept: there is nothing to repeat yet, the whole plan is still to be tested. |
| `cannot be read` | The harness or its plan cannot be read, or the plan is the plan of another harness; the note says why. |

The plan compared is the one `plan FILE --retest` takes: `<stem>.ods` in the folder of the last export, or the newest kept copy `<stem>.results-<date>.ods` when it holds no result. The harness is read with the config folder of the project. The command writes nothing unless `--write` is given: then it writes the retest list of each harness with a new, changed or gone test next to its plan, as `plan FILE --retest` writes it, and prints `wrote <path>` for each. Without `--write`, when a harness has tests to repeat, the last line says so (`--write writes the retest lists of the 2 changed harnesses next to their plans.`). Nothing is carried over.

Exit code: `0`, also with tests to repeat. `1` when a harness or its plan cannot be read, or when the folder does not exist or holds no `.yml` file. In the Workbench, **File > Project report…** has the same list as the sheet *Retest* (columns `Harness`, `State`, `To repeat`, `New`, `Changed`, `Renamed`, `Gone`, `Unchanged`, `Plan read` and `Note`), and its sheet *Report* has the line `Retest` with the summary.

## harness-design-studio export

```
harness-design-studio export [--meta META] [--config CONFIG] [-o OUTPUT] [--check] [--strict] [--release] [--force] [--pdf] [--overview-pdf] [--labels] [--paper A0|A1|A2|A3|A4] file
harness-design-studio export --project DIR [--config CONFIG] [-o OUTPUT] [--check] [--strict] [--release] [--force] [--all] [--pdf] [--overview-pdf] [--labels] [--paper A0|A1|A2|A3|A4]
```

Makes all outputs in one step: the WireViz outputs, the harness plan, the rule report and the provenance file. With `--project DIR`, it does so for every harness of a folder whose outputs are not current (see [Export every harness of a folder](#export-every-harness-of-a-folder)).

| Option | Meaning |
| --- | --- |
| `file`, `--meta`, `--config` | See [Options that many commands share](#options-that-many-commands-share). |
| `-o`, `--output OUTPUT` | The output folder. Default: the folder of the `.yml` file. The command makes the folder if it does not exist. |
| `--check` | Write nothing. Compare the provenance file in the output folder with the input files as they are now, and with the outputs. See [Check the outputs](#check-the-outputs). It does not go with `--strict`, `--release`, `--force`, `--overview-pdf` or `--labels` (code `2`). |
| `--strict` | Give code `1` when the design rules have an open error. The outputs are made all the same, so that you can read the rule report. |
| `--release` | Give code `1` while a release blocker is open (see [The release check](#the-release-check)), and print each blocker. An open error is a blocker, so `--release` includes `--strict`. The outputs are made all the same; they do not hold the release check. |
| `--force` | Replace outputs that were changed after the last export into the folder. Without it, the command writes nothing in that case and gives code `1`. |
| `--project DIR` | Export each harness of the folder `DIR` whose outputs are not current, up to three at the same time. Not with `file` or `--meta` (code `2`). See [Export every harness of a folder](#export-every-harness-of-a-folder). |
| `--all` | Only with `--project`. Export the harnesses whose outputs are current too. |
| `--pdf` | Also write `<stem>.pdf`, the drawing for the cable maker on a sheet with a title frame: landscape, portrait for a tall drawing, split over sheets at its natural size when it does not fit (see [The PDF for print](#the-pdf-for-print)). Off by default. Not with `--check` (code `2`). With `--project`, a current harness whose last export made no PDF is exported. |
| `--paper A0\|A1\|A2\|A3\|A4` | The paper of the PDF, landscape or (for a drawing taller than wide) portrait, and the landscape sheet of the connection overview. Default: `A3`; `A1` or `A0` take a drawing of many wires on fewer sheets and give the overview larger text. Only with `--pdf` or `--overview-pdf` (code `2`). |
| `--overview-pdf` | Also write the connection overview `<stem>.overview.pdf` (see [The connection overview](#the-connection-overview)), and name it in H7 of the harness sheet of the plan. Off by default. Not with `--check` (code `2`). With `--project`, a current harness whose last export made no overview is exported. An export without it warns when the folder holds a `<stem>.overview.pdf` of an earlier export. |
| `--labels` | Also write the label list `<stem>.labels.csv` for the software of a label printer (see [The label list](#the-label-list)). Off by default. Not with `--check` (code `2`). With `--project`, a current harness whose last export made no label list is exported. An export without it warns when the folder holds a `<stem>.labels.csv` of an earlier export. |

Outputs (`<stem>` is the name of the `.yml` file without its extension):

| File | Made by |
| --- | --- |
| `<stem>.svg`, `<stem>.png` | WireViz: the diagram |
| `<stem>.html` | WireViz: the diagram with the BOM |
| `<stem>.bom.tsv` | WireViz: the bill of materials |
| `<stem>.ods` | Harness Design Studio: the harness plan (see [harness-design-studio plan](#harness-design-studio-plan)) |
| `<stem>.drc.txt` | Harness Design Studio: the rule report as text (see [harness-design-studio drc](#harness-design-studio-drc)) |
| `<stem>.drc.json` | Harness Design Studio: the rule report as JSON |
| `<stem>.provenance.json` | Harness Design Studio: the provenance of the outputs (see [Provenance](#provenance)) |
| `<stem>.pdf` | Only with `--pdf`: the WireViz drawing and BOM rows on a print sheet with a title frame (see [The PDF for print](#the-pdf-for-print)) |
| `<stem>.overview.pdf` | Harness Design Studio, only with `--overview-pdf`: the connection overview (see [The connection overview](#the-connection-overview)) |
| `<stem>.labels.csv` | Harness Design Studio, only with `--labels`: the label list for a label printer (see [The label list](#the-label-list)) |

The command prints `wrote <path>` for each file and then, with a config folder, the config files that it used. If one step fails, the command makes the other outputs, prints `harness-design-studio export: <step>: <reason>` and gives code `1`. A plan check problem also gives code `1`; the provenance file records it (see [Provenance](#provenance)).

### When Graphviz dot does not finish

Each picture comes from one call of Graphviz `dot`. When `dot` does not finish a picture in time (30 seconds for a usual harness; more for a large one, up to 600 seconds for 20,000 wires), the command stops that `dot` process and tries the harness once more. A `dot` that has written its whole picture (and no error) and then does not end, as happens now and then on Windows, is ended after 2 quiet seconds, and its picture is used as it is. When the second try finishes, the export goes on and the warning says that it tried again:

```
Graphviz dot did not finish in 30 s and was stopped. Trying W101.yml once more.
```

When the second try does not finish either, the step fails and names the harness, the other outputs are made, and the command gives code `1`:

```
harness-design-studio export: diagram and BOM: W101.yml: Graphviz dot did not finish in 30 s and was stopped. It was stopped on a second try too; see Troubleshooting in the user manual.
```

The design rules and the plan of the same export do not draw the harness again: the rule `pdf-text-size` says `not checked: the drawing was stopped (Graphviz dot did not finish in 30 s)`, so the export waits at most twice. The files of an earlier export that are still in the folder (the drawing, the BOM, the HTML page) are named in a warning, because they do not show this harness:

```
W101.png, W101.svg, W101.html and W101.bom.tsv in out are from an earlier export (2026-12-26 07:26): they do not show this harness, because its drawing was not made. Export again, or delete them before the folder is sent.
```

With `--project`, the export goes on with the next harness, and the line `Trying W101.yml once more.` comes before the line of that harness. After two harnesses whose drawing was stopped on both tries, the drawing of each of the rest is tried once only, and a line says so. A script or a nightly export therefore always ends. The limit is about ten times the slowest picture of a harness of 20,000 wires on a slow computer, so a normal harness never comes near it. The Workbench (Export, Export project, the Preview, Check) tries once more in the same way. See [Graphviz dot did not finish](GETTING_STARTED.md#graphviz-dot-did-not-finish).

The installed program (the `.deb`, the `.tar.gz`, the Windows setup and the `.zip`) draws with its own Graphviz in `graphviz/bin` of the program folder, not with a `dot` on the PATH. To check that `dot`, type its full path with `-V`, for example `/opt/harness-design-studio/graphviz/bin/dot -V`; a plain `dot -V` checks another program. The Graphviz version that the provenance file records is read with a limit of 5 seconds: a `dot` that does not answer it is recorded as `null`, and no window waits for it.

### The label list

With `--labels`, the export writes `<stem>.labels.csv` for the software of a label printer that imports a list, so that nobody types the labels again from the *Labels* sheet of the plan (a `J2` typed as `J12` puts a wrong label on a connector). It holds one row per label to print, in the order of the *Labels* sheet and with exactly its text: the label of the harness, of each connector (in the label format of your team, `plan.json` `label_format`) and of each end of each wire.

| Column | Holds |
| --- | --- |
| `Harness` | The harness (the name of the `.yml` file) |
| `Item` | The harness, the connector (`PCDU_J7`) or the wire (`W1:1`), as *Item* on the *Labels* sheet |
| `Kind` | `harness`, `connector` or `wire` |
| `End` | `A` or `B` for a wire, else empty |
| `At` | Where that wire end is (`S1.IN1`, `open end`), else empty |
| `Label` | The text to print |
| `Count` | How many of the label to print: `1` |

The columns are always these, so a template of the printer software maps them once. The file is UTF-8 with a byte order mark and CRLF line ends, comma separated, as label printer programs on Windows read it. The row *harness kind* of the sheet is not a label and is not in the list.

- **A label that is not filled in is left out** (nobody prints *to fill in*): one that reads `to fill in` on the sheet, and one that holds it in part, such as `EX-DS09S-BS [W101:OBC:to fill in]` for a connector whose sidecar gives no `mates_connector` (the *Labels* sheet shows that cell in the colour of a cell to fill in too). The export warns and names each one with its kind: `W201.labels.csv: 1 label is not filled in, so it is not in the label list: harness label W201. The Labels sheet of the plan shows it as to fill in; fill it in and export again (the harness label in the Inspector with nothing selected, a wire label in the Inspector of the wire, a connector label from the fields of the label format: the device and the device connector it mates, its MPN or type).` A wire is named once (`wire W1:1 (both ends)`). **File > Export…** and **File > Export project…** show the same lines.
- **A label with a line break** stays in the list, as one quoted field, and the export names it (`the label of harness label W201 holds a line break`): some label printer programs read a list line by line and would split that row.
- **In a spreadsheet**, import the `Label` column as text, or do not edit the list there: a spreadsheet reads `0012` as the number 12, ` 3/4 ` as a date and `=...` as a formula, and saves what it shows.
- **An old list.** The provenance file lists the label list, so `export --check` finds a list that was changed by hand. An export without `--labels` leaves a `<stem>.labels.csv` of an earlier export where it is, warns (`W201.labels.csv in out is from an earlier export: its labels may not be those of this one. Delete it before labels are printed from it, or export with the label list again; until then export --check names it.`), and does not refuse on it when it was changed by hand (the warning says so). Until you delete it or export with `--labels` again, `export --check`, `export --project --check` and the project status name it (`old: W201.labels.csv (not written by the last export: from an earlier one)`) and do not call the outputs current. The same holds for a `<stem>.pdf` or `<stem>.overview.pdf` that the last export did not write.

### The connection overview

With `--overview-pdf`, the export writes `<stem>.overview.pdf`: one landscape page (A3, or the sheet of `--paper`: A0 to A4) with the harness as AIT plans it, the same picture as **View > Connection overview** of the Workbench.

- One box per connector with its connector label (`plan.json` `label_format`; by default `MPN [Harness:Device:Connector]`) and its item number in a circle, the row of *used Connectors* on the harness sheet. It is not the BOM Id of the PDF for print (both go out together): a line of the legend says so (`number in a circle = No. in the list "used Connectors" of the harness plan W201.ods (not the BOM Id of the PDF for print)`). A legend line wider than the picture wraps.
- The splices and solder joints as circles (all the pins of one are one node).
- The wires between the same two ends grouped by role class into one line with a count, `7 x power`, with their signals under it (`VBUS`). The class is that of the net of the wire (the stated roles of its pins: `power`; `return`, `ground`, `signal_ground`; `shield`; any other role is a signal; none is *no role*), so one net keeps one colour through every joint. Power is red, return black, signal green, shield grey, *no role* indigo and dashed; the label names the class too, and a legend in columns lists them (*no role* only when a line or a wired pin has no role: a hollow pin with no role is a grey ring, not a dashed line). Each line is labelled beside every box it reaches.
- The near end on the left and the far end on the right, as on the harness sheet of the plan (the inputs of a solder joint near, or the sidecar `plan_side`); the far boxes in the order of the near boxes they reach, and the lines of a box in the order of their other ends, so that lines cross only where they must; a line that does not enter a joint keeps clear of it. The picture is laid out for the room of the page, so that it fills its height as well as its width: the room between the lines and the boxes grows, and the pin faces sit beside the boxes or under them, whichever prints larger.
- Beside each connector, the picture of its pin face from its pin rows (sidecar `rows`), with the pin numbers and the side named: *Mating face, pin side* or *Mating face, socket side* (the mating face of its own insert, from the WireViz `subtype`: `female`, `socket`, `receptacle` or `F` is a socket insert, `male`, `pin`, `plug` or `M` a pin insert). With another subtype the face reads *Insert not known* and shows the rows as written (the Workbench and the Check say what to set). A wired pin is filled in the colour of its class, a pin without a wire is hollow. Beside each wired pin (and each pin with a stated role) a letter names its class, so that colour is never the only cue: `P` power, `R` return, `S` signal, `SH` shield, `?` wired with no role; a legend line says so. The letters print at least 2 mm high on the chosen sheet (larger than on the screen where the picture is shrunk, up to half the pin pitch, so that they never cover the number of the next pin). The pin numbers print at least 2 mm high too: on a small sheet the faces are drawn larger, as far as the smallest text of the page grows with them (the line `smallest text` of the command says what the page reached). A connector without rows reads *Pin face: rows not given*.
- A border and the title frame of the PDF for print at the foot of the page, in its layout and type, so that the two PDFs of a harness read as one document: the logo and the company of `metadata.company`, the title `Connection overview` with `metadata.title`, the harness, its part number (`metadata.pn`), its revision (the last of `metadata.revisions`, with its date) and, when the change register of the sidecar (`changes`) has rows, its latest `Sub-Version`, the Git revision of the `.yml` file (`not in Git` without one), the date, the page (`1 of 14` in a PDF of a project) and `Print at 100 % (actual size) · smallest text 2.8 mm`. A value that is not given reads `to fill in`. The disclaimer line is right above the title frame, as on the PDF for print.

It never shows a single wire, the routing of the pins, the BOM or the WireViz drawing. A wire with an open end is not drawn; the legend names it. The PDF is a picture at 300 dpi (lossless), written by the PDF writer of the block diagram, with the same invisible text layer of the labels (the names can be searched and copied). The provenance file lists it with the other outputs.

### The revision on the drawing

The drawing (`<stem>.svg`, `<stem>.png` and the diagram of `<stem>.html`) shows one line at its bottom right: `Revision <key> (<date>), P/N <pn>`. It is the last entry of the WireViz `metadata.revisions` (in the order of the file, the same entry as the version on the cover of the harness plan), its `date`, and `metadata.pn`; the date and the part number are left out when the harness has none. WireViz draws the line (a Graphviz label through its `tweak.append`); the `.yml` file does not change. A `tweak.append` of the harness comes after it, so a `label` of its own wins.

The file names stay `<stem>.*`, and `<stem>.bom.tsv` stays the table of WireViz, because other tools read them. The provenance file ties the `.bom.tsv` to its harness.

When the harness has no revision, the command prints `<file>: the WireViz metadata has no revision (metadata: revisions), so the drawing shows none. ...` on the standard error stream. The code does not change. The WireViz template `din-6771` (`metadata: template: name: din-6771`) also shows the revisions in a title block of the HTML page.

Open DRC errors do not stop the export. The command prints `design rules: <n> open error(s), see <stem>.drc.txt (export goes on)` on the standard error stream and gives code `0`, or code `1` with `--strict`. Read `<stem>.drc.txt` before you hand the outputs over. With `--release`, the command also prints `release check: <n> blocker(s) (--release: code 1)` and each blocker on the standard error stream and gives code `1`.

When an output that the last export wrote into the folder was changed after it (for example a harness plan that people filled in), or the plan `<stem>.ods` in the folder holds written test results (also when `plan` made it), the command writes nothing. It prints `<path> was changed after the last export.` for each such file (`<path> holds <n> written test results.` for the plan) and gives code `1`. With `--force` it replaces them; the old plan is kept first as `<stem>.results-<date>.ods` (never overwritten) and the command prints `kept a copy of the old plan as <path>`. Save a copy of any other changed file before you use `--force`. The Export window of the Workbench asks the same (*Replace them*), names the written test results of the plan, and keeps the same copy.

**A filled plan of a harness that did not change stays.** When the plan holds written test results, it is the only output changed after the last export, and nothing that made the outputs changed since (the harness, its sidecar, the config and library files it reads, the versions of the tool, WireViz and Graphviz, as the provenance file records them), the export needs no `--force`: it writes the other outputs (for example the PDF for print or the connection overview PDF that you ask for now), keeps the plan as people filled it in, and prints `plan kept: out/W101.ods (2 written results; the harness did not change since the plan was made, so it stays as people filled it in)`. When that export also writes the connection overview PDF (`--overview-pdf`) and the kept plan does not name it, the line ends with `; the kept plan does not name the overview W101.overview.pdf: hand the overview to the bench with the plan)`, as with `--project`. The new provenance file names the plan again, so the status, the project report and the trace matrix still count its results. The Export window asks nothing in that case and says *Plan kept*. When the harness changed, the export refuses as above.

**A new row of the change register over a filled plan.** When the plan holds written test results, it is the only output changed after the last export, and only the change register (or the layout of the connection overview) changed since, the tests of the plan are the same. The export then needs no `--force`: it writes the plan again, so that its *Cover* and *Change_Register* show the new row, and carries each written *Result* and *Checked by* over into the same test row, cell by cell. It also carries every other cell that people typed and that matches a row of the new plan into the same cell: the *Done* ticks and the joint *Location* of *Workmanship*, a *Label*, a fill-in of the *Cover* (a cell that the plan leaves empty or writes as `to fill in`; the rows are matched by their tool cells, so a sorted sheet or an inserted column is fine). This holds also when the plan holds no test result yet. It keeps the old plan as `<stem>.results-<date>.ods` too and prints `wrote out/W201.ods (plan rewritten for the change register; 2 written results and 3 other typed cells carried over)`. A typed cell that the new plan does not carry (a tool value written over, a row or a column that the plan does not have, a cell of *Change_Register*) is never dropped without a word: the export warns `W201.ods: 2 typed cells of the filled plan are not carried into the new plan (Labels E8; Workmanship F7); see the kept copy W201.results-2026-12-20.ods`, and the Export window says the same. *Start here* and *Provenance* are written from the harness and the export and are not compared. Before the export, the status says that only the change register changed since the plan and that the next export carries the results over. The Export window asks nothing in that case either. When anything else changed (a wire, a part, a config file), the rows of the old plan are not exactly the test rows of the harness (a row typed again for a retest, a note row), or a typed cell cannot be matched reliably (two rows of the plan fit a typed row, two typed rows fit one row, the column headings of a sheet are gone), the export refuses as above.

**A filled plan after an update of the program.** The same holds when another version of the program wrote the plan (or another version of WireViz or Graphviz made the export) and the harness, its sidecar design and every config and library file it reads are the same as the provenance file records them: the export needs no `--force`, writes the plan again as this version writes it (for example the harness sheet on A3), carries each written *Result* and *Checked by* over into the test row with the same tool cells, and prints `wrote out/W101.ods (plan rewritten by Harness Design Studio 6.47.0; the filled plan was written by Harness Design Studio 6.43.1; 3 written results carried over)`. A change register row added since is carried as above. A result is carried only when the test rows of the old plan are exactly the tests that this version makes for the harness: when this version makes other tests (a test row differs, is missing or is new), the export refuses as above. The version line of the *Cover* is read with the versions of now, and the rows of *Review* are not compared (they are the rule report of the version that wrote the plan); a text in a column that a person added to *Review* is named. A cell named as not carried then may hold a text of the other version: `... (Review F4): typed in, or written by Harness Design Studio 6.43.1 other than this version writes it; see the kept copy W101.results-2027-01-02.ods`. Before the export, the status says `W101.ods: written by Harness Design Studio 6.43.1; the harness and its tests are the same, so the next export carries the results over`.

**Why the results are not carried over.** When the export refuses over a plan with written test results, it says why after `holds <n> written test results.`: `its results are not carried over: the harness changed after the export that wrote this plan.`, `config/derating.json changed after the export that wrote this plan`, `W101.svg changed after the export too`, `its test rows are not exactly the tests that this version makes for the harness` or `a typed cell cannot be matched with a row of the new plan`, led by `written by Harness Design Studio 6.43.1; ` when another version wrote the plan. The status (`drc --project`, the project status, the System tab) gives the same reason in its note: `W101.ods: the next export does not carry the results over: config/derating.json changed after the export that wrote this plan; with --force it keeps this plan as W101.results-<date>.ods`. When the harness itself changed, the note says as before that the results were written for the harness as it was. When the plan holds no result and a kept copy next to it holds some, the note names the newest one: `earlier results are in the kept copy W101.results-2027-01-02.ods`. The Export window adds the same reason to its question (*Its results are not carried over: …*).

**The change register has no new row.** For a harness with a change register (**Design > Change register…**), the provenance file records the latest change version. When the harness changed after that version was exported (anything but the change register and the layout of the connection overview) and the register has no new row, the export warns on the standard error stream, in the result of the Export window and on the sheet *Start here* of the plan (row *Change register without a new row*): `W201 changed since SV003 was exported, but the change register has no new row: add one in Design > Change register… (Suggest from Git… can write it)`. The warning comes again at each export until the register has a new row. A new last row whose version does not move forward warns too, because the cable maker compares the Sub-Version with the one delivered: a version whose number by the pattern is not above the highest one of the register and of the version exported (`SV000` or `sv002` after `SV002`; letters count without case), `W201 changed since SV002 was exported, but the latest row of the change register, SV000, is not newer than SV002: add a row with a newer version in Design > Change register… (Suggest from Git… can write it)`, and a version that does not follow the pattern (`... the latest row of the change register, Rev-B, does not follow the pattern SV{n:03}, so the cable maker cannot tell that it is newer: ...`). This warning too comes again until a row with a newer version is added. After an export that wrote that older version, the warning says so without a change: `W201: the latest row of the change register, SV000, is not newer than SV002 (the highest version of the register), so the outputs carry an older Sub-Version than an earlier export: add a row with a newer version in Design > Change register… (Suggest from Git… can write it)`. While it stands, `export --check`, `export --project --check` and the project status (`drc --project`) name it too, with the outputs still `current`. A harness without a register gets no warning. The code does not change.

**A row of the change register that names nothing.** A row whose *Revision* is not a revision of the WireViz metadata of the harness, or whose *Sheets* names a sheet that the plan does not have (`all` is every sheet; separate several sheets with commas), is a warning of the export (`W201: change register: SV004: revision B is not a revision of the harness (A)`, `... SV004: CON_PCDU_J9 is not a sheet of this plan`) and a row *Change register rows to check* on *Start here*. Correct the row in **Design > Change register…**.

The command removes the provenance file of the last export first and writes the new one last. A folder that an export left half made has no provenance file, and `export --check` says so.

### The PDF for print

```
harness-design-studio export W101.yml --config config -o out --pdf
harness-design-studio export W101.yml --config config -o out --pdf --paper A4
```

WireViz writes no PDF, and a browser prints the HTML page at a scale of its own, often on two sheets and without the BOM. With `--pdf`, the export also writes `<stem>.pdf` on a fixed paper (A3 unless `--paper` says `A0`, `A1`, `A2` or `A4`; A3 is the common sheet of a harness drawing and most offices print it), landscape, or portrait when the drawing is taller than wide. It holds only what WireViz made:

- page 1: the PNG that WireViz drew of the harness (`<stem>.png`, the same picture with the revision line), fitted to the sheet; a small picture grows to at most twice its size. The drawing is not shrunk below its natural size (the size at which WireViz draws its text, 14 pt or 4.9 mm): a drawing that would be is split over several sheets at its natural size (see below). With the team limit `config/plan.json` `pdf_min_text_mm` (see [plan.json](META_FORMAT.md#planjson)) it may shrink down to that limit, and is split only below it;
- the rows of the WireViz BOM (the rows of `<stem>.bom.tsv`, in its column order) as a table: under or beside the drawing on page 1 when the whole table fits there without cutting a word or a number, else on the pages after it with its header on each page (a narrow column beside a tall drawing is never used when it would cut `1.5` over three lines). Each column is at least as wide as its longest word; only the text columns (Description, Designators, Manufacturer, Supplier) wrap, at spaces and commas, so a heading, an Id, a quantity, a unit and a part number (P/N, MPN, SPN) never break. The text stays at 8 pt: a long table takes more lines and pages. A quantity of 0 with a unit (a cable or wire without `length`, or a part counted by it) reads `to fill in`; the `.bom.tsv` keeps WireViz's `0`;
- when the bench splices the factory pigtail leads of a connector to the harness wires (sidecar `pigtail_splice`), a table *Pigtail leads* (connector, pin, lead colour, the harness wire and its colour). The tables follow one another on the same page, the leads after the BOM with a gap between them: both under or beside the drawing when they fit there, else on the page after it; a new page starts only when the next table does not fit on what is left of the page, and a table that fits on one page is not split;
- on every page a title frame: the title (`metadata.title`), the harness (file name and the `label` of the sidecar), the part number (`metadata.pn`), the last revision and its date, the kind and the own fields of its kind (`harness_fields` of `config/types.json`, the values of `harness.fields`), the Git revision of the file (`not in Git` outside a repository), the page (`1 of 3`), the paper and its orientation (`Print: A3 landscape`) with `Print at 100 % (actual size) · drawing 57 % · drawing text 2.8 mm` (the paper prints at 100 %, the drawing is at its own scale on it, and the height of the drawing's text as it prints; a page of tables only says `smallest text` and the height of the smallest text on it), and the logo and the company of `metadata.company`. A value that is not given reads `to fill in`. Inside the frame, right above the title frame (not in the margin of the paper, which many printers do not print), each page has one line with the short disclaimer: `Made with Harness Design Studio: no warranty, not certified for any use. Qualified engineers must check this document before it is used.` (see [Disclaimer](../DISCLAIMER.md)); the connection overview PDF has it in the same place, and the block diagram PDF under its drawing, inside the 10 mm margin of the page. On the sheets of a split drawing the title frame is lower: narrower cells, a long value over two of them, so that more of each sheet holds the drawing.

When the BOM and the leads table would start a page of their own under a drawing on one sheet, the drawing shrinks to keep them on page 1, never below the larger of 3 mm of text and your team's `pdf_min_text_mm`.

A drawing split over several sheets: each sheet holds one part of the picture at 100 %, row by row from the top left. A line above it says `Drawing sheet 2 of 8: row 1 of 4, column 2 of 2, at 100 % of its natural size`; the page cell of the title frame says `2 of 9 (drawing sheet 2 of 8)`. A second line names the sheets next to it and says how to lay them: `Next to it: sheet 1 (left), sheet 4 (below). Put each edge on the blue ticks of its neighbour (10 mm overlap, tinted).` Two neighbouring sheets share a 10 mm band. The marks stay in the margin around the part, never on the picture, so no mark can cross a part number or a pin label: on each side with a neighbour a light blue band beside the picture spans the 10 mm that both sheets hold, and a short blue tick at each end of it marks where the part of the neighbour ends. Lay the edge of one part on the ticks of the other. At least one line height of white separates the heading from the part. The command says why and how many: `W9.pdf: on one A3 sheet the drawing would print below its natural size, so it is split over 8 sheets (2 across, 4 down) at 100 % of its natural size; lay the edge of each part on the blue ticks in the margin of its neighbour (10 mm overlap, tinted). A0 takes it on 2 sheets.` A larger paper takes fewer sheets; grouping the wires that run between the same two connectors into one cable or bundle makes the drawing itself smaller.

Graphviz makes no PNG side longer than 32767 pixels: it draws a larger picture smaller as a whole. The natural size of the drawing is then the size of its SVG (the same layout), so the PDF still prints it at its true scale and the text heights and the team limit are the true ones; the picture has fewer dots per inch, and the command says so: `W9.pdf: Graphviz drew the picture of this harness at 59 % of its size (it makes no PNG over 32767 pixels). The PDF prints the drawing at its true size, but coarse (57 dots per inch): for sharp text print the SVG, or split the harness.`

Harness Design Studio draws nothing of the harness: the picture and the rows come from the same `wireviz.parse()` call as the other outputs. The text of the sheet is text in the Inter fonts (Inter, Inter SemiBold), so it prints sharp and can be searched. The fonts are embedded in the file, with only the letters that the sheet uses, so it prints the same on every computer and printer, and Latin, Greek and Cyrillic letters and signs such as `Ω`, `Č`, `µ` and `±` print as they are. The connection overview PDF and the block diagram PDF embed the same font. A character that Inter does not hold (for example a Chinese character) is printed as `?`, and the command names it. The PDF is not PDF/A. The drawing itself is the picture of WireViz and shows every character.

The command prints `wrote out/W101.pdf (A3 landscape, 1 page, drawing at 93 % of its natural size, drawing text 4.6 mm)`: the paper, its orientation, the pages, how far the drawing was shrunk or enlarged (`drawing at 100 % of its natural size on 8 sheets` for a split drawing) and the height of the drawing's smallest text as it prints; the Export window and the project export say the same. Print at 100 % (actual size), not *fit to page*; the page count `n of m` shows when a page is missing. When your team sets the smallest text it reads (`config/plan.json` `pdf_min_text_mm`, see [plan.json](META_FORMAT.md#planjson)), the drawing is never printed smaller (it is split instead), and the export warns only when the drawing's own text is smaller than the limit (a `tweak` that sets a small font): `W101.pdf: the smallest text of the drawing is 0.3 mm on A3, below the team limit of 0.5 mm (plan.json pdf_min_text_mm). ...`. The rule report that the same export writes (`<stem>.drc.txt`, `.drc.json`) judges the paper of the PDF (`--paper`, the paper of the Export window) and names it; without `--pdf`, and on **Check** and *Start here*, the rule `pdf-text-size` judges A3 and says `on A3`. A height just below the limit is written with two decimals (`1.96 mm on A4, below the team limit of 2 mm`), never rounded up to the limit. Without the key the drawing is split rather than shrunk at all: no height is built in.

The logo is the first local picture of `metadata.company` (as on the HTML page; **Logo…** in the Inspector): a PNG, JPEG, GIF, BMP or WebP file. An SVG logo cannot go on the PDF: the command says so, and the title frame shows the company text without it.

An export without `--pdf` into a folder that holds a `<stem>.pdf` prints `<stem>.pdf in <folder> is from an earlier export: it does not show this one. ...`: that PDF is not in the new provenance file. Export with `--pdf` again or delete it before the folder is sent. The Workbench has the tick **PDF for print** with its paper in **File > Export…** and **File > Export project…**; the choice is remembered.

### Export every harness of a folder

```
harness-design-studio export --project harnesses
harness-design-studio export --project harnesses --release --force
```

Before a delivery or a review, this exports the harnesses of a folder in one step and skips the ones whose outputs are current. The command reads each `.yml` file of the folder (not of its subfolders, as `drc --project`) with its sidecar and the config folder: the one of `--config`, else the folder `config` in `DIR` when it exists, else none. The list comes from the provenance check of `export --check`, not from memory. A harness is exported when it was never exported, an input or a version changed since its export, an output is missing, the plan check of its export failed, or an output was changed after it. A plan with written test results is test records: when nothing else changed, the harness counts as current and its plan is not touched.

Each harness is exported by the same code as `export FILE`, so its outputs are the same. Up to three harnesses are exported at the same time (fewer on a computer with fewer processors), by the one program: while one harness waits for Graphviz `dot`, the next one is read and checked. The files, the lines and their order are the same as when they are exported one after another. The outputs go into the folder of `-o` when it is given, else into the folder of the last export of the harness (the folder of the harnesses or a subfolder such as `out`, as `drc --project` finds it). A harness that was never exported goes where the others went when they all went into one folder, else next to it.

The command prints the config folder, then one line for each harness, then a summary:

```
config folder: harnesses/config
W101.yml: wrote 7 files in out/
W102.yml: current, skipped
W103.yml: wrote 7 files in out/, 2 open errors
W104.yml: current, skipped (its plan holds 40 written test results, kept as it is)
W105.yml: nothing written: W105.ods holds 12 written test results
W106.yml: cannot be read: ...
Exported 2 of 6 harnesses; 2 current, skipped; 2 failed: W105.yml, W106.yml; 2 open rule errors.
```

With `--pdf` or `--overview-pdf` the line of an exported harness also names the PDFs it wrote (`W101.yml: wrote 9 files in out/; PDF A3 landscape, 1 page, …; overview A3, 1 page`). When the export keeps a plan with written test results as it is (the harness did not change) and adds the overview, the line ends with `; the kept plan does not name the overview W101.overview.pdf: hand the overview to the bench with the plan`: the plan stays as people filled it in. A harness that cannot be read or exported is named, and the others are still exported. An output changed after the last export, and a plan with written test results, is not replaced without `--force`, as for one file; with `--force` the old plan is kept as `<stem>.results-<date>.ods`. When a plan with written test results stopped the export, the last line names `harness-design-studio plan --retest --project DIR`, which lists the tests to repeat in each harness before you use `--force`; after an update of the program alone (every output then reads `stale (made by … 6.37.0 …)`) it lists none, and `--check` ends with the same line. Since 6.47.0 such an update alone no longer stops the export: the results are carried over (see *A filled plan after an update of the program* above). The warnings of WireViz follow the line of their harness, indented, on the standard error stream. With `--check`, the command writes nothing and prints the state of each harness (`current`, `stale`, `modified`, `missing`, `check failed`, `not exported`, `unreadable` or `cannot be read`) and why; a harness whose plan holds written test results adds `plan holds 2 written test results: needs --force`, or `plan holds 2 written test results and 3 other typed cells: the export carries them over into the new plan; not carried: Workmanship F7` when only the change register changed since the export (the export writes the plan again with the results and the other typed cells, as for one file, and names those it does not carry; File > Export project… then does not ask either). A current harness whose export warned that the change register has no new row says it after `current`. The last line names the harnesses that need an export and, apart from them, those that cannot be read: `2 of 15 harness(es) need an export: W102.yml, W105.yml; 1 cannot be read: W199.yml. 12 of 15 are current.`, with `(1 with no new change row: W201.yml)` after it, also in `All 15 harness(es) are current (1 with no new change row: W201.yml).`

**One export into a folder at a time.** While an export writes into a folder, it holds the file `.hds-export.lock` there locked (the lock of the operating system, so a program that was killed leaves none; the file goes when the export ends). A second export into the same folder, from another command or the Workbench, is refused before it writes anything: `harness-design-studio export: Another export writes into harnesses now (it holds .hds-export.lock). Wait until it has ended, then export again: two exports into one folder at the same time spoil each other's files.` (code `1`). `export --project` takes the locks of all its output folders first.

**A harness whose export failed is not called current.** When a step of the export fails (the drawing, the plan, the rule report), no provenance file is written: the outputs of that harness do not count as exported, and the export warns `W101: no provenance file was written, because a step failed: the outputs in the folder do not count as exported. Fix the cause and export again.` `export --check`, `export --project --check` and the project status also name an output that every export writes (`.svg`, `.png`, `.html`, `.bom.tsv`, `.ods`, `.drc.txt`, `.drc.json`) when the provenance file does not list it: `missing: W101.svg`, or `old: W101.svg (not written by the last export: from an earlier one)` when a file of an earlier export is there. HDS 6.45 and older wrote a provenance file also after the drawing failed; such a folder now reads `missing` or `stale` until it is exported again.

**`X.yml` and `X.tmp.yml` in one folder.** WireViz draws `X` through a temporary file `X.tmp.svg`, which is the drawing of `X.tmp`. The export keeps that drawing aside while `X` is drawn and puts it back, and `export --project` starts `X` only after `X.tmp` has ended, so both harnesses get all their outputs.

**Stop with Ctrl+C.** Ctrl+C stops `export --project` cleanly: the harnesses that are being exported are finished (a harness is never left half written) and no other is started. Each harness still gets its line (`W107.yml: not exported, stopped before its turn`), the summary counts them (`5 not exported, stopped`) and the last line says `Stopped (Ctrl+C): 5 of 12 harnesses not exported; their outputs are as they were. Run the command again to export them.` The exit code is then `130`.

Exit code: `1` when a harness cannot be read or exported, refused to replace a changed output, or its plan check failed; with `--strict`, also when a harness of the folder has an open error; with `--release`, also while a harness of the folder has a release blocker (each blocker is printed as `release check: <file>: <blocker>`). Both cover the skipped harnesses too: the command runs their rules. With `--check`, `1` when a harness needs an export or cannot be read. A folder that does not exist or holds no `.yml` file gives `2`. The Workbench has **File > Export project…**.

The command gives the Graphviz package the full path of the `dot` program on the PATH. A `dot` program in the current folder never runs. When Python loads a WireViz that is not the copy of Harness Design Studio (for example the PyPI package `wireviz` in the same environment), each command prints a warning first.

### Provenance

The export writes `<stem>.provenance.json` next to the outputs. The harness plan (sheet `Provenance`) and the rule report hold the same versions and input hashes. The file holds:

| Key | Meaning |
| --- | --- |
| `format`, `format_version` | `harness-design-studio-provenance` and `2`. The check also reads files of version `1`. |
| `tool`, `tool_version` | `harness-design-studio` and its version. |
| `wireviz_version` | The version of WireViz that made the diagram and the BOM. |
| `graphviz_version` | The version of Graphviz `dot` that drew the diagram, or `null` when it could not run. |
| `python_version`, `platform` | The Python version and the operating system with its processor, for example `Linux x86_64`. |
| `install` | How the program is installed: `installer` (a package of a release), `wheel` (installed by pip) or `source` (a checkout, also `pip install -e`). |
| `harness` | The name of the `.yml` file without its extension. |
| `source_date` | Only when the environment variable `SOURCE_DATE_EPOCH` is set: that time in UTC, for example `2023-11-14T22:13:20Z`. If the value is not a whole number of seconds, the step `provenance` fails. |
| `inputs` | One entry for each input file: `file`, `role` (`harness`, `sidecar`, `config` or `library`) and `sha256`. A config file also has `placeholder` (`true` or `false`). A `library` input is a file that the rule `library-drift` reads: the library entry file of each connector whose sidecar names an entry (`connectors.<c>.library`), and the sidecar of that entry file. A harness without such a connector has no `library` input. See [Library files](#library-files). |
| `counts` | The number of `connectors`, `cables` and `wires`. |
| `plan_check` | `status` (`passed`, `failed`, or `not made` when the plan step failed) and the `problems` of the plan check. |
| `rule_check` | The counts of the rule report: `errors`, `warnings`, `waived`, `not_checked`. Missing when the rule step failed. |
| `change_register` | `latest_version`: the version of the latest row of the change register (`null` without a register); `design_sha256`: the SHA-256 of the harness as designed (the `.yml` file and the sidecar without its change register `changes` and its layout `layout`); `version_design_sha256`: the same at the first export that carried this latest version. The next export compares them to warn when the harness changed and the register did not, and to carry the written test results over when only the register changed. A file without this key (from an older version) is read as before. |
| `outputs` | One entry for each output file: `file` and `sha256`. |

The input files are the `.yml` file, the sidecar (when it exists) and each file of the config folder that exists, except `naming.json` unless it holds `line_ends`, `same_endings` or `prefixes` (then the rules read it). For a harness of a kind, the inputs are the file of the kind folder and the base file under it, for example `config/kinds/FM/derating.json` and `config/derating.json` (and a kind file that is a placeholder and not used), so a change of either makes `export --check` fail. The file names are relative to the folder of the `.yml` file, for example `config/derating.json`. A file outside that folder has its file name only. The output names are file names in the output folder. The file holds no absolute path, no user name and no host name. It holds no date unless `SOURCE_DATE_EPOCH` is set. Thus the same inputs give the same bytes on the same computer.

The WireViz outputs (`.svg`, `.png`, `.html`, `.bom.tsv`) stay as WireViz makes them, with one addition: the revision line at the bottom right of the drawing (`Revision B (2026-12-01), P/N W101`, a Graphviz graph label through WireViz's own `tweak.append`). A harness that gives its drawing a graph label of its own (`tweak`) gets no revision line, so that its label stays as WireViz draws it, and the export says so. The `.bom.tsv` is never changed. Their hashes are in the provenance file only.

#### Library files

The rule report and the harness plan depend on the library entries that the connectors name, because the rule `library-drift` compares each such connector with its entry (see [Library drift](META_FORMAT.md#library-drift)). So the provenance file, the rule report and the sheet `Provenance` of the plan (row `Library file`) list the files that the rule reads:

- for each entry name (`NAME` or `NAME:ITEM`): the entry file `NAME.yml` (or `NAME.yaml`) of the library folder of `config/library.json`, and
- its sidecar `NAME.meta.yaml`, when it exists.

A file in the harness folder is named relative to it (`lib/D38.yml`); a library outside the harness folder is named by the file name only (`D38.yml`). An entry file that cannot be read is listed all the same. An entry that the library does not have adds no file. Without a library folder, or when `config/library.json` cannot be read, no library file is listed: then the rule is not checked either. `library.json` itself is no input.

### Check the outputs

```
harness-design-studio export --check [--meta META] [--config CONFIG] [-o OUTPUT] file
```

Give the same `file`, `--meta`, `--config` and `-o` as for the export. The command writes nothing and draws nothing. It reads `<stem>.provenance.json` in the output folder and prints one line for each problem:

| Line | Meaning |
| --- | --- |
| `<input>: changed since the export` | The SHA-256 of the input file is different now. |
| `<input>: is a new input since the export` | The export did not use this file. For example, you added a sidecar or a config file. |
| `<input>: was an input of the export, is not an input now` | The file is gone, or you did not give the same `--meta` or `--config`. |
| `<file> (library): changed since the export` | A library file that the rule `library-drift` read changed: the rule report and the plan may be out of date. The other two lines above also come with `(library)` for a library file. |
| `made by ...; this is ...` | A different version of Harness Design Studio or WireViz made the outputs. |
| `made with Graphviz ...; this is Graphviz ...` | A different version of Graphviz drew the diagram. |
| `plan check failed at the export: <problem>` | The export made the plan, but its own check found it wrong. Fix the harness and export again. |
| `design rules: <n> open error(s) at the export; see the rule report` | For your information: it does not change the exit code. |
| `stale: <output>` | The output is as the export wrote it, but an input or a version changed. |
| `modified: <output> (changed after the export)` | A person or a program changed the output file. |
| `missing: <output>` | The output file is not in the folder. |
| `old: <file> (not written by the last export: from an earlier one)` | A `<stem>.labels.csv`, `<stem>.pdf` or `<stem>.overview.pdf` lies beside the outputs, but the last export did not write it: printed from, it shows an older harness. Delete it, or export with `--labels`, `--pdf` or `--overview-pdf` again. The last line then reads `9 output(s) are current, but 1 file(s) of an earlier export lie beside them. Delete them, or export with them again.` and the exit code is `1`. |

The last line is `<n> output(s) are current.` when all outputs are current. Then the exit code is `0`. When the harness changed since its latest change version was exported and the change register has no new row (the warning of the export, see [The change register has no new row](#harness-design-studio-export)), the outputs are current but the line says so: `9 output(s) are current; warning: W201 changed since SV002 was exported, but the change register has no new row: add one in Design > Change register… (Suggest from Git… can write it)`, code `0`. An export again does not clear it; a new row does. Else the exit code is `1` and the last line is `<n> of <m> output(s) are current. Export again.`; when a newer version of HDS made the outputs, it is `<n> of <m> output(s) are current. They were made by a newer version (6.42.0): export with that version, or update HDS on this PC.`, because an export here would replace them with older ones (the Export window says the same), or, when an output was modified, `... Save a copy of each modified output before you export again: the export replaces it.` When there is no provenance file, the command prints `<path>: there is no provenance file. Export first.` and gives code `1`.

The **Export** window of the Workbench does the same check for the folder that you choose. It compares the provenance file with the harness in the editor and shows one line: the outputs are current, or they are out of date. The window makes the same export as the command. It asks before it exports a harness with open rule errors, before it replaces outputs that were changed after the last export, and before it replaces another harness file of the same name in the folder. When the folder is the folder of the open harness, it saves the harness first, with the questions of **Save**. The export runs while the window stays usable, and the window shows each step.

## harness-design-studio config

```
harness-design-studio config [--apply-profile NAME] [--reviewed] [--add-family-pattern FAMILY PATTERN]... dir
harness-design-studio config [--set FILE.KEY VALUE]... [--unset FILE.KEY]... dir
```

Makes a config folder. The folder holds the values that the rules need. The command also sets or removes one key of a config file.

| Option | Meaning |
| --- | --- |
| `dir` | The config folder. The command makes it if it does not exist. |
| `--apply-profile NAME` | Write the values of a standard profile: `ecss-q-st-30-11c` (derating and segregation values of ECSS-Q-ST-30-11C), `mil-dtl-83513` (the family `Micro-D (MIL-DTL-83513)` in `parts.json`: 3 A per contact for the MPNs `M83513/*`, a maker's rating from the Glenair catalogue; the specification gives none) or `nasa-std-8739.4a` (the workmanship references of NASA-STD-8739.4A with Change 4 in `workmanship.json`). An unknown name gives code `2`. |
| `--add-family-pattern FAMILY PATTERN` | Add `PATTERN` to `match` of the family `FAMILY` of `parts.json`, for example `--add-family-pattern "Micro-D (MIL-DTL-83513)" "MDM-*"`. You can give it more than one time. A family that the file does not have gives code `2`: no family and no rating is made up. It does not go with `--reviewed`, `--set` or `--unset`. |
| `--reviewed` | Use with `--apply-profile` only. It records that a person reviewed the files of the profile. Without `--apply-profile` it gives code `2`. |
| `--set FILE.KEY VALUE` | Set the key `KEY` of the file `FILE.json`, for example `--set derating.contact_current_factor 0.5`. You can give `--set` and `--unset` more than one time. |
| `--unset FILE.KEY` | Remove the key `KEY` from the file `FILE.json`. |

What the command does:

1. For each missing file of `derating.json`, `emc.json`, `segregation.json`, `parts.json`, `plan.json`, `naming.json` and `colours.json`, it writes `{"placeholder": true}`. It does not change a file that exists. This holds for the base config folder only: into a kind folder (`config/kinds/<KIND>`) the command writes only the file of a key that you set, and `config config/kinds/FM` alone writes nothing. It writes no `workmanship.json`: that file is optional, and only the profile `nasa-std-8739.4a` or `--set` writes it.
2. With `--apply-profile NAME`, it writes each value of the profile where the key is missing or `null`. It keeps each value that a person set before, also when that value is different from the profile. It prints `kept <file>.<key> = <value> (the profile has <value>, <requirement ID>)` for each such value. The profile `mil-dtl-83513` adds one family to `families` of `parts.json` (key `families.Micro-D (MIL-DTL-83513)`): it does not touch the parts or the other families, and it keeps a family of the same name that a person wrote (`kept parts.families.Micro-D (MIL-DTL-83513) = ...`). It records the source of each new value under `_sources`. It sets `"placeholder": true` in each file that gets a new value. A file that a person had reviewed (`"placeholder": false`) and that gets a new value is named after the `wrote` lines: `parts.json was reviewed and is now a placeholder again: the rules do not use it until a person reviews it (config <dir> --apply-profile <NAME> --reviewed)`. The Config window says the same after Write profile.
3. With `--apply-profile NAME` or `--add-family-pattern`, it then prints one `note:` for each connector of the project folder (the folder that holds `dir`) with a pigtail code or a type like a family name whose MPN no family of `parts.json` matches, for example `note: J1 of W101.yml (MDM-9S, pigtail MIL-STD-681) matches no family of parts.json; its contact current is not checked. To add it: harness-design-studio config config --add-family-pattern "Micro-D (MIL-DTL-83513)" MDM-9S`. It adds nothing by itself.
4. With `--apply-profile NAME --reviewed`, it writes no value. It sets `"placeholder": false` only in files of the profile that exist and hold values.
5. With `--set` and `--unset`, it changes the keys in the order that you give them. See [Set one key](#set-one-key).

The command prints `wrote <path>` for each file, or `<dir>: nothing to write`. Then it reads each file of the optional kind folders `kinds/<KIND>/` (one for each harness kind of the project that needs its own values, for example `kinds/FM/` or `kinds/Bench/`) with the same checks and prints `checked kinds/FM/derating.json: its keys replace those of derating.json for harness kind FM`. A folder or a file there that is not a kind or a config file, or a value that is not correct, gives code `1`. When the folder has the optional `library.json`, the command checks it too (`folder`, `exclude` and `kicad`) and prints `checked library.json`. When the folder has the optional `requirements.csv`, the command checks it too and prints `checked requirements.csv: <n> requirement IDs`; an ID that is in the file twice, or a file that is not UTF-8 text, gives code `1` and a message that names the line (see [requirements.csv](META_FORMAT.md#requirementscsv)). Without `--set` and `--unset`, the command does not write `library.json`. The command does not write into the kind folders, unless `dir` is a kind folder (see [Set one key](#set-one-key)). See [Config files of a harness kind](META_FORMAT.md#config-files-of-a-harness-kind). The values of the profile are in [ECSS rules](ECSS_RULES.md#the-opt-in-profile).

### Set one key

`--set` and `--unset` use the same checks as the rules and the same function as **Design > Config and parts…** of the Workbench (**Set** and **Unset**).

- `FILE` is the name of a config file without `.json`: `derating`, `emc`, `segregation`, `parts`, `plan`, `naming`, `colours`, `workmanship` or `library`. `KEY` is a key of that file. The keys are in [Sidecar and config format](META_FORMAT.md#the-config-folder). An unknown file or key gives code `2`, and the message lists the known names.
- `VALUE` is JSON: `0.5`, `true`, `["CAN_H", "CAN_L"]`, `{"TEAM_TX": "UART1_TX"}`. For a key that holds a text, write the text as it is, for example `--set emc.shield_end_a pigtail`.
- A value that the rules cannot use gives code `1` and the message says what a good value is, for example `derating.contact_current_factor: give a number above 0 and at most 1, not 1.5.` The command then writes no file.
- `placeholder` is a key too. A person who reviewed a file types `--set derating.placeholder false`. A new value does not change `placeholder`. When the file stays a placeholder, the command says that the tools do not use the file yet.
- In `parts.json`, `generic_without_part_number` (`true` or `false`) says whether a part with no part number is a generic part (default: only the parts marked `generic`).
- In `parts.json`, you can set `families`, the contact ratings by connector family, as one JSON value, for example `--set parts.families '{"EXAMPLE micro": {"match": ["M83513/*"], "ratings": {"contact_current_a": 3}}}'`. A rating name that is no known rating, not the `derating.contact_rating_key` and not in the file already is refused (code `1`) with the nearest known name (`Did you mean contact_current_a?`). See [parts.json](META_FORMAT.md#partsjson).
- In `parts.json`, you can set the keys of the parts library `_library`: `parts._library.name`, `parts._library.version`, `parts._library.source` and `parts._library.date` (a day such as `2026-12-31`). A person types them. No tool fills them in.
- In `workmanship.json`, you can set one reference at a time: `--set workmanship.references.ferrule "EX-WI-07 ferrules"` (any process name: a termination of the project, `splice`, `joint`, `shield`, `sleeving`, `stripping`, `harness_identification`, `connector_mating`, `test`, or a process of your own), and its source with `--set workmanship._sources.references.ferrule TEXT`. `--unset workmanship.references.ferrule` removes it. See [workmanship.json](META_FORMAT.md#workmanshipjson).
- `dir` may be the folder of one harness kind, for example `config/kinds/FM`: the key then holds for the harnesses of that kind only. The command refuses (code `1`) a folder of a kind that the project does not have (with the kind of the nearest spelling: `Did you mean kinds/Flatsat?`), the folder `kinds` itself, a folder inside a kind folder and a `library.*` key in a kind folder, because any of them would stop the config of every harness from loading. A new kind is made first with `types add harness_kinds KEY` or **Design > Types of the project…**; the refusal names that command. `--set` writes only the file of the key into the kind folder. A new kind file is a placeholder until a person reviews it, and its line says what counts until then: `kinds/Bench/derating.json is a placeholder: the tools do not use it until a person reviews it and sets derating.placeholder false. Until then the harnesses of kind Bench use derating.json of the config folder; then this file changes only the keys that it holds, and the others still come from derating.json of the config folder.` When `--unset` leaves a file of a kind folder with no value, the file and the empty `kinds` folders are removed (`removed <path>`).
- In a kind folder, the value `null` for a top-level key means no value for that kind: the base value does not count (`config config/kinds/Bench --set plan.release_blockers null` prints `set plan.release_blockers = null (no value for this kind, was not set)`). `--unset` takes the `null` out again (`unset plan.release_blockers (was null)`), and the base value counts again. In the base folder `null` is not an empty value: a key that holds a number or a list refuses it.
- A file of a kind folder that is still a placeholder is not used: the base file counts for that kind (this also holds for the placeholder files with no value that `config --set` wrote into a kind folder before 6.47.0). See [Config files of a harness kind](META_FORMAT.md#config-files-of-a-harness-kind).
- The command does not set `_sources` (the profile writes it), the table `parts` or `_imports` (`import-parts` writes them).
- The command prints one line for each key, for example `set derating.contact_current_factor = 0.5 (was not set)`, `unset emc.shield_end_b (was "pigtail")` or `derating.contact_current_factor is already 0.5`. It writes each changed file through a temporary file in the same folder, with `placeholder` first and the keys sorted.

## harness-design-studio import-parts

```
harness-design-studio import-parts --config CONFIG file
```

Merges a parts list into `config/parts.json`. The import works offline. It records the file that it read.

| Option | Meaning |
| --- | --- |
| `file` | The parts list: `.csv`, `.tsv`, `.json`, `.xlsx` (also `.xlsm`) or `.ods`. Of a workbook, the command reads the first visible sheet (a hidden sheet is left out). An InvenTree part export (CSV or JSON, with a column `IPN`) is also accepted. |
| `--config CONFIG` | The config folder. This option is necessary. The folder must exist, else the code is `1`. |

Rules of the import:

- The first row holds the headings. The command finds the columns by their headings (for example `Part ID`, `Manufacturer`, `Approval`).
- A column with the name of a rating (`contact_current_a`, `rated_voltage_v`, `dielectric_withstand_v`, `max_temp_c`, `mating_cycles`, `shield_insulated`, `conductive_finish`, `resistance_ohm_per_km`) goes into the `ratings` of the part. The cell must be a plain number.
- A column `mass_g` (also `Mass [g]`, `Weight [g]`) goes into the `mass_g` of the part, a column `mass_g_per_m` (also `Mass [g/m]`, `Weight [g/m]`) into its `mass_g_per_m`. The cell must be a plain number. A heading without the unit (`Mass`, `Weight`) is not read: the unit would be a guess.
- A column `Unverified` (also `Example data`) sets the mark `unverified` of the part (see [parts.json](META_FORMAT.md#partsjson)): `true`, `yes`, `1` or a tick (`x`, `✓`) marks it as example data that nobody has verified, `false`, `no` or `0` clears the mark. Any other text is a problem of the row.
- A column `Generic` (also `Default`, `Placeholder`) sets the mark `generic` of the part in the same way: `true`, `yes`, `1` or a tick (`x`, `X`, `✓`) marks it as a generic part, a default of the team's materials list that stands in until the actual part number is chosen. The Workbench lists the generic parts first when you pick a part. A part without the mark is not generic, unless `parts.json` says `"generic_without_part_number": true` (`config --set parts.generic_without_part_number true`): then a part with no part number is generic too. The tool never decides that by itself.
- The command merges the rows by part ID. A filled cell replaces the stored value. An empty cell keeps the stored value.
- The command copies the approval status only when a column states it. It never guesses an approval status.
- Limits: 8 MB for the file, 20000 rows, 200 columns.

Each import adds the record `{"file": <file name>, "sha256": <SHA-256 of the file>}` to `_imports` in `parts.json`, and prints `recorded <file> (sha256 <hash>) in _imports`. The same file with the same content is recorded one time only. The import does not write `_library`: a person types it with `config --set parts._library.name ...`. See [parts.json](META_FORMAT.md#partsjson).

The command prints `parts: <n> added, <n> updated, <n> unchanged; wrote <path>` (with `, <n> left out (listed below)` before `; wrote` when rows had a problem, so the line does not read as complete), then `columns read: <heading> -> <field>, ...` and `columns left out: <heading>, ...` (or `none`). A list with other headings than the ones above shows at once which columns the import did not read: rename the heading and import again. It prints each row that it cannot use on the standard error stream (for example `row 3: no part ID`) and gives code `1`. It writes the other rows.

A new `parts.json` that the import makes is not a placeholder. An import into a `parts.json` that is a placeholder (for example one that `config` wrote) keeps it a placeholder, because only a person marks the file as reviewed, but says so: `note: parts.json is still a placeholder: the rules and the plan do not use it until a person sets placeholder false (config CONFIG --set parts.placeholder false)`. The Workbench (**Design > Config and parts…**, **Import parts…**) says the same and offers **Mark as reviewed**, which sets `placeholder` to `false` when you choose it.

## harness-design-studio wires

```
harness-design-studio wires (--import FILE | --export FILE) [--config CONFIG] file
harness-design-studio wires --project DIR [--export FILE] [--format {tsv,json}] [--force]
harness-design-studio wires --project DIR --since REV [--export FILE]
harness-design-studio wires --project DIR --trace FILE [--config CONFIG]
harness-design-studio wires --project DIR --mate DEVICE [--model MODEL] [--export FILE] [--force]
harness-design-studio wires --project DIR --parts FILE [--model MODEL]
harness-design-studio wires --project DIR --signal NAME [--format {tsv,json}]
harness-design-studio wires --project DIR --device DEVICE [--export FILE]
harness-design-studio wires --project DIR --link ID [--model MODEL] [--export FILE | --format {tsv,json}]
```

Imports or exports the wire list of a harness. You must give one of `--import` and `--export`, else the code is `2`. With `--project`, it writes the connection list and the interfaces between the devices of a folder of harnesses instead: see [The connection list of a project](#the-connection-list-of-a-project) and [The interfaces between devices](#the-interfaces-between-devices). With `--since REV`, it lists the interfaces and box pins that changed since a Git revision: see [Interface changes since a Git revision](#interface-changes-since-a-git-revision). With `--trace FILE`, it writes the requirement trace matrix of the folder: see [Requirement trace matrix](#requirement-trace-matrix). With `--mate DEVICE`, it writes the safe-to-mate sheet of one unit: see [Safe-to-mate and chain test sheets](#safe-to-mate-and-chain-test-sheets). With `--parts FILE`, it writes the parts list of the folder: see [The parts list of a project](#the-parts-list-of-a-project). With `--signal NAME`, it lists every wire of every harness that carries a signal: see [A signal in every harness](#a-signal-in-every-harness). With `--device DEVICE`, it lists every pin of a device and where it goes: see [The pins of a device](#the-pins-of-a-device). With `--link ID`, it lists the pins of one link of the block diagram as its harnesses build it: see [The pins of a link](#the-pins-of-a-link).

| Option | Meaning |
| --- | --- |
| `file` | The WireViz `.yml` file. Not with `--project`. |
| `--import FILE` | Read a wire list from `.csv`, `.tsv` (also `.txt`), `.xlsx` (also `.xlsm`) or `.ods`, and apply it to the harness. Of a workbook, the command reads only the first sheet. |
| `--export FILE` | Write the wire list to `.csv` or `.tsv`. With `--project`, write the connection list to `.tsv` or `.csv`, the connection list, the interfaces and the bench sheets to `.ods` (sheets *Connections*, *Interfaces*, *Devices*, *Mate*, *Chain test* and *Free pins*), or the interfaces to `.json`. With `--mate`, write the sheet *Mate* of the device to `.ods`, `.tsv` or `.csv`. |
| `--config CONFIG` | The config folder. Use with `--import`, or with `--project` and `--trace` (with `--export`, or with `--project` without `--trace`, the code is `2`). When the folder has a reviewed `naming.json`, the import renames the signals of its `signal_map`. With `--trace`, its `requirements.csv` gives the known requirement IDs (default: `config/` in `DIR`). |
| `--project DIR` | Write the connection list of the harnesses in the folder `DIR`: the box pins that they reach. Without `--export`, the list goes to the standard output as TSV. |
| `--force` | With `--project --export` (and `--mate`). Replace a file whose sheet *Mate* or *Chain test* holds filled-in rows; the old file is kept first as `<stem>.results-<date>` next to it. See [Safe-to-mate and chain test sheets](#safe-to-mate-and-chain-test-sheets). |
| `--mate DEVICE` | With `--project` only. Write the safe-to-mate sheet of the device `DEVICE` (the exact name of the sidecar `mates_device`): to the standard output as TSV, or with `--export` to `.ods` (the one sheet *Mate*), `.tsv` or `.csv`. Not with `--format`, `--since` or `--trace` (code `2`). |
| `--signal NAME` | With `--project` only. List every wire of every harness of the folder that carries the signal `NAME` (case ignored; `*` stands for any text, `?` for one character): TSV on the standard output, or JSON with `--format json`. Code `0` when a wire carries it, `1` when none does. Not with `--export` or the other options of `--project` (code `2`). See [A signal in every harness](#a-signal-in-every-harness). |
| `--device DEVICE` | With `--project` only. List every pin of each box connector of the device `DEVICE` (the exact name of a block or of a sidecar `mates_device`) and where it goes: TSV on the standard output, or with `--export` to `.ods`, `.csv` or `.tsv`. A device that the folder does not know gives code `2` and the list of the devices. See [The pins of a device](#the-pins-of-a-device). |
| `--link ID` | With `--project` only. List the pins of the link `ID` of the block diagram of the folder (`IF-5`) as its harnesses build it, per model: TSV on the standard output, JSON with `--format json`, or with `--export` to `.ods`, `.csv` or `.tsv`. A link that the diagram does not hold gives code `2` and the list of the links. See [The pins of a link](#the-pins-of-a-link). |
| `--parts FILE` | With `--project` only. Write the parts list of the folder to `.ods` (one sheet *Parts*), `.csv` or `.json`. See [The parts list of a project](#the-parts-list-of-a-project). |
| `--model MODEL` | With `--mate`, `--parts` or `--link` only. Only the harnesses of that kind (`FM`, `EM`, `Flatsat`, ...) and those without a kind, for the bench or the order of one unit; with `--mate`, the `claimed:` lines and the code count only that kind; with `--link`, the section of that model (and `any`). Default: all kinds (with `--mate` grouped by kind). |
| `--format {tsv,json}` | With `--project` only (else the code is `2`). Without `--export`: `tsv` (the default) writes the connection list to the standard output, `json` writes the interfaces (both levels) as JSON. With `--export`, the suffix of the file chooses the format; a `--format` that does not match it (`json` with a file that is not `.json`, `tsv` with a file that is not `.tsv`) gives code `2`. |

### Reading an .ods table

`wires --import`, `verify --against` and `library import-device` read an `.ods` file (OpenDocument spreadsheet, for example from LibreOffice Calc) with one reader and the same rules:

- Only the first sheet is read. The row numbers in a message are the row numbers of the sheet, empty rows included.
- The file must be a zip with a `content.xml` of at most 50 MB. It is read as safe XML (no DOCTYPE, no entities). An Excel workbook (`.xlsx`) given where an `.ods` file is read, such as a plan filled in with Excel, is named as such: save it as OpenDocument spreadsheet (`.ods`) in Excel with *File > Save As*, and give the `.ods` file.
- Repeated cells and rows count one time for each repeat. Empty cells at the end of a row and empty rows are ignored. A row has at most 1000 cells, and the sheet at most 100000 rows with text.
- The text of a cell is its text as shown, so the number `1` is the pin `1`, and `0.5` is shown as LibreOffice shows it.
- A file that breaks a rule gives code `1` (`2` for the ICD of `verify`, as for any ICD that cannot be read) and a message with the file name. Nothing is written.

The columns are `From`, `To`, `Cable`, `Wire label`, `Colour`, `Gauge`, `Length`, `Part` and `Note`. The headings are not case-sensitive. Some other names are also accepted, for example `Signal` for `Wire label`, `Color` and `Part ID`.

- `From` and `To` are `connector:pin`, for example `J1:3`. You can name a splice alone, for example `S1`. A wire that the `.yml` file writes in two connection sets (`J1 -> W1`, then `W1 -> J2`) is one row.
- `Wire label` is the WireViz wire label, not the signal of a pin. `Part` and `Note` go into the sidecar (`part_id`, `note`).
- `Colour` is the colour that WireViz draws, also when the cable has a `color_code`. A change of one wire's colour writes the full list of colours of the cable; the other wires keep their colours.
- `Gauge` needs its unit, for example `0.25 mm2` or `24 AWG`. A gauge without a unit (`24`) is a problem of the row.
- `Length` is the length of the cable with its unit, for example `1.5 m` or `1500 mm`. The export writes the unit in each cell. On import, a length in `mm`, `cm` or `m` is converted into the unit that the cable has. A number without a unit is in the unit of the cable; for a cable that is not in metres, it is a problem of the row (write the unit). A cable with no length takes the unit of the cell.
- The export adds the read-only columns `From signal` and `To signal` (the pin labels of the two ends) and `Printed label` (the sidecar `label` of the wire). They come after `Note`. The import does not set them: a cell that is not empty must give the value of the harness, else the row has a problem. So a list whose pin signals do not match the pins is found. Clear the cells, or set the label in the sidecar.
- When a wire of the harness has an `emc_class` in the sidecar, the export adds the column `EMC class` after `Printed label`. The import sets `emc_class` from it, as it sets `part_id` and `note`.
- When a connector of the harness has `rows` in the sidecar, the export adds the columns `From pin row` and `To pin row`: the row of the pin on the face of its connector, from 1. The cell is empty for a pin in no row. See [Pin rows](META_FORMAT.md#pin-rows).

Rules of the import:

- The import is all or nothing. If one row has a problem, the command changes nothing. It prints each problem, then `<file> is not changed: fix the rows above and import again.`, and gives code `1`.
- A row with the same ends as a wire (and the same cable, when the row gives one) changes that wire. Each other row adds a wire.
- A column that is not in the file keeps its values. An empty cell clears the value.
- With `--config`, the import first renames each `Wire label` cell that is a team name of `signal_map` in `naming.json` to its project name. The whole cell must be the team name (the spaces at the ends are not used). The command prints one line for each rename, for example `renamed: Row 3: signal EXAMPLE_CANH -> CAN_H`. Without `--config`, without `naming.json` or with a placeholder `naming.json`, it renames nothing. See [naming.json](META_FORMAT.md#namingjson).
- The import does not set, change or clear the `rows` of a connector. A cell of `From pin row` or `To pin row` must give the row that the sidecar gives, else the row has a problem. An empty cell is not checked.
- A cell that gives a wire label or another drawn text with `&`, `<` or `>` that Graphviz cannot draw (`A & B`) is a problem of its row, as in the Workbench: write `and` for `&`, or `&amp;`, which draws as `&`. A text that the harness held before the import does not stop it (the rule `text-not-drawable` names it).
- WireViz must accept the result. Then the command writes the `.yml` file and the sidecar, and prints `<n> wires added, <n> changed`. A gauge or length of a cable is the value of all its wires, so a change of one gets its own line: `cable C1: length 0.8 m -> 0.9 m (all its wires)`.
- The command keeps the old files as `<file>.bak` (one backup). It writes each file through a temporary file in the same folder.

### The connection list of a project

```
harness-design-studio wires --project harnesses
harness-design-studio wires --project harnesses --export connections.ods
```

The connection list shows which harness reaches which pin of which box (unit), across all harnesses of a folder, as an ICD-style table. The command reads each `.yml` file of the folder (not of its subfolders) through WireViz (`wireviz.parse()`) with its sidecar. It writes nothing next to the harnesses and stores nothing.

- A *box connector* is a connector whose sidecar gives `mates_device` (the box) and `mates_connector` (the connector of the box). [`library add-device`](#devices) writes both for each `<DEVICE>_<CONNECTOR>` that it adds. A connector without `mates_device` is not a box connector.
- Each pin of a box connector that a wire reaches is one row. A pin without a wire is not listed.
- The rows are sorted by device, box connector, pin, then harness.

| Column | Meaning |
| --- | --- |
| `Device` | The sidecar `mates_device`. |
| `Box connector` | The sidecar `mates_connector`. Empty when the sidecar does not give it (`to fill in` in the `.ods`). |
| `Pin` | The pin. The pin of the harness connector is the pin of the box connector that it mates. |
| `Harness` | The `.yml` file. |
| `Connector` | The connector of the harness. A part that WireViz makes from a template has the name that the Workbench gives it, for example `F1`. |
| `Wire` | The wires on the pin, as `cable:wire`. |
| `Far end` | The other pins of the same net in the harness, also through a splice or a joint. Through a splice or a joint only the pins on the other end of the harness count (the near and far ends of the plan, see [Near and far ends](META_FORMAT.md#near-and-far-ends)): the connectors on the inputs of a joint are no far ends of each other, and the far end names the splices and joints passed, for example `J2:3 (PCDU J1) via SJ1`. Where the wiring gives no clear split (the rule `plan-ends`), every pin of the net is a far end. A pin of a box connector shows its box, for example `J2:3 (PCDU J1)`. A pin of an inline connector whose pair matches (see [Inline connectors](META_FORMAT.md#inline-connectors)) is followed into the next harness, through any number of breaks: the list gives the pins reached there with the harnesses passed, for example `J1:3 (Payload J1) via W011.yml`. |
| `Signal` | The pin label of the pin. Without one, the sidecar `function` of the pin (which `library add-device` writes). Without one, the wire labels. |
| `Also claimed by` | The other harness connectors that reach the same pin of the same box connector, for example `W002.yml P1`. Only harnesses of the same kind claim a pin against each other (an FM and a Flatsat harness are for two units); a harness without a kind is compared with every harness. |

A box pin that two harness connectors reach is *claimed* two times: in two harnesses, or by two connectors of one harness. Two wires on one pin of one connector are no claim. The command prints one line for each claim on the standard error stream, for example:

```
claimed: OBC J5:3 is reached by W001.yml J1 and W002.yml P1
```

It also prints the number of connections to box pins and harnesses (on the standard error stream without `--export`, after `wrote <file>` with it). A box connector whose sidecar gives `mates_device` and no `mates_connector` is listed, but its pins are *not checked* for a second harness; the command prints `not checked: <file> <connector> (<device>)` for it.

Keep each kind of harness (for example the FM and the EM harnesses of one box) in its own folder: the harnesses of two kinds reach the same box pins, and the list would flag each of those pins.

The code is `0` when no box pin is claimed two times and `1` when one is. A folder without a `.yml` file or a harness that the command cannot read gives code `1` and no list: a list without that harness could miss a claim. Fix the file or move it out of the folder.

### The interfaces between devices

```
harness-design-studio wires --project harnesses --export project.ods
harness-design-studio wires --project harnesses --format json
harness-design-studio wires --project harnesses --export interfaces.json
```

The command gives the interfaces between the boxes (devices) of a folder at two levels. The `.ods` export holds them as the sheets *Interfaces* and *Devices*, after the sheet *Connections*; the sheet *Connections* is the same as before. The `.tsv` and `.csv` exports hold the connection list alone, as before. Like the connection list, both levels are read only: they store no device model and write nothing next to the harnesses.

A device can have many box connectors, in many harnesses, to many other devices: each one counts. A ground support equipment (GSE) is a device like the others: give its connector `mates_device` (for example `EGSE`) in the sidecar of the test cable.

**Interfaces** is the view of a systems engineer: which device connects to which, by which interface, through which harness. It has one row for each pair of devices and interface name:

| Column | Meaning |
| --- | --- |
| `Device A`, `Device B` | The two devices that the wires of a harness join, box connector to box connector, also through a splice or a joint (the far ends of the sheet *Devices*: through a joint, only devices on its two ends). A device joined to itself through a splice or joint gives no row. The device whose name sorts first is `Device A`. When the wires end at an inline or a bulkhead connector to the next harness whose pair matches (sidecar `mates_harness`, see [Inline connectors](META_FORMAT.md#inline-connectors)), the command follows them into that harness, through any number of breaks, to the far box. When they end at a connector that mates no box and has no matched pair, `Device B` is `inline, not traced`. |
| `Connectors of A`, `Connectors of B` | The box connectors (sidecar `mates_connector`) of each device that carry the interface; `to fill in` when the sidecar does not give one. For an inline end, the connectors of the harness. |
| `Interface` | The sidecar `interface` of the connectors at the two ends. When only one end gives it, that name; when the two ends give two names, both, as `CAN / CAN bus`; when neither gives one, `not given`. HDS does not guess it. |
| `Harnesses` | The `.yml` files that carry this interface between the two devices: for a link over inline connectors, all the harnesses of the chain, for example `W010.yml, W011.yml`; for a link through a splice or joint, the splices and joints after `via`, for example `W101.yml via SJ1`. |
| `Count` | The number of connector pairs that carry it: more than `1` when the same interface name runs over several connector pairs, for example `2` for `28V power` on J5 to J1 and on J15 to J11. Give two links two names (`RS422 data nominal`, `RS422 data redundant`) to list them as two rows. |

Two interfaces between the same two devices (for example `28V power` and `CAN bus` between the OBC and the PCDU) are two rows. For example:

| Device A | Connectors of A | Device B | Connectors of B | Interface | Harnesses | Count |
| --- | --- | --- | --- | --- | --- | --- |
| EGSE | P1 | OBC | J8 | Test UART | W004.yml | 1 |
| OBC | J7 | Payload | J1 | RS422 data | W003.yml | 1 |
| OBC | J5 | PCDU | J1 | 28V power | W001.yml | 1 |
| OBC | J4 | PCDU | J3 | CAN bus | W001.yml | 1 |
| OBC | J6 | inline, not traced | X4 | HK_UART | W002.yml | 1 |
| Payload | J2 | PCDU | J2 | 28V power | W003.yml | 1 |

**Devices** is the view for AIT: what each device exposes on each pin, and where that pin goes. It has one row for each row of the connection list (each pin of a box connector that a wire reaches), in the same order:

| Column | Meaning |
| --- | --- |
| `Device`, `Box connector`, `Pin` | As in the connection list. |
| `Signal` | As in the connection list. |
| `Direction`, `Level` | The sidecar `direction` and `level` of the pin of the harness connector. |
| `Current (A)` | The sidecar `current_a` of the pin. Empty when the sidecar does not give it. |
| `Function` | The sidecar `function` of the pin. Empty when the sidecar does not give it. |
| `Interface`, `ICD document`, `ICD version` | The sidecar `interface`, `icd_doc` and `icd_version` of the harness connector that mates the box connector. |
| `Harness`, `Connector`, `Wire` | As in the connection list. |
| `Far end` | The other pins of the same net in the harness, also through a splice or a joint (as in the connection list: through a joint only the pins on its other end, with `via SJ1`). A pin of a box connector is traced to its box as `device : box connector : pin`, for example `PCDU : J1 : 3`. A pin of a box connector beyond a matched inline pair names the harnesses passed: `Payload : J1 : 3 via W011.yml`. Any other pin shows as `X4:1 (inline, not traced)`. |

The sheet *Devices* writes `to fill in` where the sidecar does not give the box connector, the direction, the level, the interface, the ICD document or the ICD version.

`--format json` writes both levels as JSON, for the scripts of a model-based systems engineering tool. [`harness-design-studio schema`](#harness-design-studio-schema) writes its schema, `hds-interfaces.schema.json`. The document has these keys, each always present (except `via`, see below); a value that the sidecar does not give is `null`:

| Key | Meaning |
| --- | --- |
| `format`, `version` | `hds-interfaces` and `1`. |
| `folder`, `harnesses` | The name of the folder and its `.yml` files. |
| `devices` | The devices, in the order of the box pins. |
| `interfaces` | One object for each row of *Interfaces*: `device_a`, `connectors_a` (a list; `null` for a box connector that is not given), `device_b` (`null` when the link ends inline), `connectors_b`, `interface` (`null` when not given), `harnesses` (a list), `count` and `traced` (`false` when the link ends inline), and `joints` (the splices and joints passed) for a link through a splice or joint. |
| `pins` | One object for each row of *Devices*: `device`, `box_connector`, `pin`, `signal`, `direction`, `level`, `current_a` (a number), `function`, `interface`, `icd_doc`, `icd_version`, `harness`, `connector`, `wires` (a list) and `far_ends`. |
| `far_ends` | One object for each far end: `device` and `box_connector` (`null` for an inline end), `pin`, `harness_connector` (the connector of the harness at that end), `interface` (its sidecar `interface`) and `traced` (`true` for a box end). A far end beyond matched inline pairs adds `via`: the harnesses passed, ending with the one of `harness_connector`. A far end in the same harness has no `via`, so a folder without inline pairs gives the same JSON as before. A far end through a splice or joint adds `joints`: the splices and joints passed (left out for a direct wire). |
| `claims` | The box pins that two harness connectors reach: `device`, `box_connector`, `pin` and `claimants`. |
| `unchecked` | The connectors that give `mates_device` without `mates_connector`, as in the `not checked` lines. |
| `free_pins` | One object for each row of the sheet *Free pins* (see [Free pins of each box connector](#free-pins-of-each-box-connector)): `device`, `box_connector` (`null` for a library device file that cannot be read), `pins` (the pin list of the library, `null` when it is not known), `wired`, `free` (`null` when not known; unwired pins of the library role `spare` included, spare wires not), `spare`, `not_connected`, `harnesses` (the harness connectors on it, `W101.yml PCDU_J2 (Flatsat)`), `not_known` (why the pins are not known, else `null`), `not_counted`, `spare_wired` (the pins that every harness on them wires as a spare) and `case_only` (the harness connectors that name the device or connector only by a difference of case, `W107.yml OBC_J4 names obc (did you mean OBC?)`). New in 6.38; the document keeps version `1`. |

The codes and the lines on the standard error stream are those of the connection list.

### Safe-to-mate and chain test sheets

```
harness-design-studio wires --project harnesses --export project.ods
harness-design-studio wires --project harnesses --mate PCDU
harness-design-studio wires --project harnesses --mate PCDU --export pcdu-mate.ods
```

Two sheets of the project `.ods` are for the bench. They come from the same harness files and sidecars as the connection list, so they always match the drawings. They are read only: HDS stores nothing and writes nothing next to the harnesses. The cells for the measured values are yours; HDS never fills in an expected value (it does not invent engineering values).

**Mate** (safe-to-mate) is the sheet to work from before a harness connector is mated to a unit for the first time: you measure at the harness connector (for example no voltage on a pin that must be dead, the supply voltage on a supply pin, no short to chassis) and write down what you found. It has one row for each row of the connection list (each pin of a box connector that a wire reaches), sorted so that each mating (a device, its box connector, a harness and its connector) is one block of rows, the harnesses of one kind together, pins in natural order. Under the wired rows of a mating come the pins of the box connector that no wire of that harness connector reaches, one row each, with `not wired` in `Wire`: a voltage on an unused pin can short at the first mating too, so measure them as well. The pins of a box connector come from the connector library of the project (`config/library.json`): the connectors of the library device of the block (its `library` device, else the device of the block's name), else of the library device of the `mates_device` name. When they are not known, the mating gets one row with `pins not known` in `Wire` instead, and `Far end` says why and that only the wired pins are listed: the project has no connector library, the library has no such device or connector, the sidecar gives no `mates_connector`, the device file cannot be read, the connector has only the placeholder pin `1` of a port made on a block (no type, no part number), or the harness wires a pin that the library connector does not have. HDS never guesses the pins of a box connector:

| Column | Meaning |
| --- | --- |
| `Device`, `Box connector`, `Harness`, `Connector`, `Pin`, `Signal`, `Wire`, `Far end` | As in the connection list. `to fill in` for a box connector that the sidecar does not give. On a pin without a wire: `Wire` reads `not wired`, `Far end` is empty and `Signal` is the pin label of the harness connector, else that of the library device. On the one row of a mating whose pins are not known: `Pin` is empty, `Wire` reads `pins not known` and `Far end` says why. |
| `Kind` | The kind of the harness (`harness.kind`: the unit it is for, FM, EM, Flatsat, ...), empty for a harness without a kind. |
| `Pin data` | The sidecar `direction`, `level`, `current_a` and `function` of the pin, for example `direction out; level 28V; current 0.8 A; function Switched 28 V to the OBC`; for a pin without a wire, those of the harness connector, else those of the library device. A hint for the expected value, not the value. |
| `Also on this box connector` | The other harness connectors of the same kind (or without a kind) that reach a pin of the same box connector, for example `W102.yml P1`; a Flatsat harness is not named on the rows of an FM harness; `W102.yml P1 (same pin)` when they reach this pin too. A box connector that two harnesses reach is never shown as one harness only. |
| `Expected` | Always `to fill in` (also on a pin without a wire): write the value from your procedure. Empty on a `pins not known` row, which has no pin to measure. |
| `Measured`, `Checked by`, `Mated on` | Empty, for you. |

`--mate DEVICE` writes the sheet for one unit only, for example the PCDU, to print and take to the bench. The name must be the exact `mates_device` of a sidecar; another name gives code `2` and the list of the devices. With `--model MODEL` it keeps the harnesses of that kind and those without a kind. The code is `1` when a box pin of that device is reached by two harness connectors of one kind (the `claimed:` lines say which, with the kind), else `0`.

**Chain test** tests the nets that run through a matched inline pair (sidecar `mates_harness`, see [Inline connectors](META_FORMAT.md#inline-connectors)), for example unit, W204, umbilical W205, EGSE, end to end. It has the columns of the sheet *Test* of the harness plan (`Test`, `Net`, `Wires`, `From`, `To`, `Signal`, `Expected`, `Result`, `Checked by`):

- each chain net is named `C1`, `C2`, … in the order of its first end; its ends are its pins that are not one half of a matched pair (box pins first);
- a continuity test from the first end to each other end, with the wires on the way and their harness, for example `W204.yml C1:1, W205.yml C1:1` from `W204.yml SCOE_J1.1 (SCOE J1)` to `W205.yml OBC_J5.1 (OBC J5)`;
- a wire with an open end gives the row `no continuity test (open end)`, named from the first end of its chain net;
- an isolation test of each chain net against the other chain nets that end on one of its connectors (`chain nets C2, C3`).

`Result` and `Checked by` stay empty. A folder without matched inline pairs has an empty *Chain test* sheet. The `.ods` export prints one line for each sheet, for example `Mate: 115 wired pins, 151 not wired, at 30 matings of a harness connector to a box connector; Expected is to fill in.` (when the pins of some box connectors are not known it adds `The pins without a wire of 5 matings are not listed: the pin list of the box connector is not known (pins not known).`; `--mate` prints the same line for its unit) and `Chain test: 6 nets through matched inline pairs; 7 continuity and 6 isolation tests.` The project report of the Workbench (**File > Project report…**) holds both sheets too. The JSON (`--format json`) does not hold them.

**A filled-in sheet is never replaced without a word.** Before `--export` writes an `.ods` (or a `--mate` `.tsv`/`.csv`) over a file whose *Mate* rows have a `Measured`, `Checked by` or `Mated on`, or an `Expected` other than `to fill in`, or whose *Chain test* rows have a `Result` or `Checked by`, it writes nothing: it prints `<file> holds <n> filled-in bench rows (Mate or Chain test); nothing written.` and gives code `1`. With `--force` it replaces the file and keeps the old one as `<stem>.results-<date>.ods` next to it (`-2`, `-3`, … when a copy of that day exists; a copy is never overwritten), and prints `kept a copy of the old file as <path>`. **File > Project report…** asks the same before it replaces such a report (*Replace and keep a copy*) and keeps the same copy.

### Free pins of each box connector

The last sheet of the project `.ods`, *Free pins*, answers "is there room on OBC J4 for one more pair?" and "which pins of this unit stay unused?". It has one row for each box connector: each connector of the library device of each block of `system.blocks.yaml` (also one that no harness reaches yet: all its pins are free), and each box connector that a harness names (`mates_device`, `mates_connector`). A pin is free when no wire of any harness of the folder reaches it, of any kind (FM, Flatsat, Bench...): a pin that one harness uses is never offered as free. The pins come from the connector library, as on the sheet *Mate*:

| Column | Meaning |
| --- | --- |
| `Device`, `Box connector` | The block (or the `mates_device` of a sidecar) and the connector of its library device. |
| `Pins`, `Wired`, `Free` | How many pins the library gives, how many a wire reaches for a signal and how many are free, for example `9`, `2`, `7`. `Free` reads `pins not known` when the library does not give the pins; then nothing is counted. |
| `Free pins` | The free pins as runs of the pin list of the library, for example `2, 4 to 9` (`to`, not a dash: a pin name may hold one). |
| `Spare wires` | The pins that every harness on them wires with the sidecar pin role `spare`, each with its far end, for example `9 → CAMERA_J2:1 (CAMERA J2)`. Such a pin is not free: it carries a contact and a wire to another unit, and a late signal there re-uses that wire and its far end. `Free` then reads, for example, `0 of 9 pins free, 1 spare wire`. |
| `Harnesses` | The harness connectors that reach the box connector, with their kind, for example `W101.yml PCDU_J2 (Flatsat)`, so that two harnesses on one connector are seen. |
| `Notes` | `spare: 12, 13`: free pins without a wire whose library pin data has the role `spare` (a pin that one harness uses for a signal is taken, whatever the library says). `not connected on the board: 20 to 22`: free pins whose library pin data says so (the KiCad import writes it). Why the pins are not known (the same reasons as on the sheet *Mate*). `not counted: the pins of W102.yml P2, ...`: a harness connector names the device but no `mates_connector`, so a pin it takes may read as free here. `not counted: W107.yml OBC_J4 names obc (did you mean OBC?)`: a `mates_device` or `mates_connector` that differs from a block or a connector only in case; the pins it wires are not counted as free, and the row of the name as written says the same. |

The `.ods` export prints one line for the sheet, for example `Free pins: 151 of 266 pins free at 30 box connectors.`, with a sentence for the box connectors whose pins are not known and for the harness connectors not counted. The project report (**File > Project report…**) has the same sheet and line, the JSON has the key `free_pins`, and on the System tab the side panel of a block shows one line per connector of its library device (*J1 · 7 of 9 pins free: 2, 4 to 9*). HDS writes nothing next to the harnesses and never guesses a pin list.

**A mistyped device is named.** When the folder has a block diagram, `--mate` and the `.ods` export print one line for each harness connector whose `mates_device` is no block of the diagram, for example `not on a Mate sheet: W103.yml PCDU_J4 mates PDCU, which is no block of the block diagram; correct mates_device.` Its pins are on no *Mate* sheet. The sheet *Report* of the project report has the same line.

### A signal in every harness

```
harness-design-studio wires --project flatsat --signal '+28V*'
harness-design-studio wires --project flatsat --signal CAN_H --format json
```

`--signal NAME` answers "where does `+28V_OBC` go?" across every harness of the folder. A signal is named in each harness on its own, so one harness of a chain is easily missed; the list names every harness. It prints one row per wire (TSV, with a heading row):

| Column | Meaning |
| --- | --- |
| `Signal` | The label of the wire, else the signals of the pins at its ends (the pin label, else the sidecar `function` of the pin). A wire that carries neither, for example one from a splice on, takes the names of the other wires of its net, so that every branch of a supply is found. |
| `Harness`, `Kind` | The harness file and its kind (`harness.kind` of the sidecar). |
| `Wire` | The wire, `W1:3` (cable and wire), as **Edit > Find** selects it. |
| `From`, `To` | Each end of the wire: the device, connector and pin it mates (`PCDU J2 1`), the connector and pin of the harness (`X1:3`) or the splice or joint (`SP1`). An end on a matched inline connector is followed into the next harnesses, with the harnesses passed: `OBC J5 7 via W205.yml`. |

The name is compared without case. `*` stands for any text and `?` for one character, so `+28V*` finds `+28V_OBC` and `+28V_TRX`, and a signal named two ways (`VBAT`, `VBAT_28V`) is found by `VBAT*`. Without `*` or `?` the whole name must match; when none does, the summary names the signals that contain the text and the pattern to try (`+28V: no wire carries exactly this signal; 5 names contain it (+28V_ADCS, +28V_CAM, +28V_OBC, +28V_RW1, …): try '+28V*'`), and the heading row is left out. A wire without any name is never listed: find it with **Edit > Find** in its harness. The summary on the standard error names every harness, for example `+28V*: 5 wires in 3 harnesses (W101, W102, W103).`. With `--format json` the rows are objects with the keys `signal`, `names` (every name the wire is found by), `harness`, `kind`, `wire`, `from` and `to`, under `wires`. The code is `0` when a wire carries the signal and `1` when none does (or a harness cannot be read). The command writes nothing.

In the Workbench, **Edit > Go to…** lists the same rows once a word is typed (`Signal +28V_OBC · W101 (Flatsat) W1:1 · PCDU J2 1 → OBC J1 1`); Enter opens the harness with the wire selected. A word there is found as a part of a name (`+28V`), and a word with `*` or `?` is read as a pattern, as here (`+28V*`). After Enter the status bar says the signal, its wire and its ends (`+28V_OBC: wire W1:1 of W101, PCDU J2 1 to OBC J1 1`).

### The pins of a device

```
harness-design-studio wires --project flatsat --device OBC
harness-design-studio wires --project flatsat --device OBC --export OBC-pins.ods
```

`--device DEVICE` gives the rows of the window **Pins of OBC…** of the System tab for the unit team or the bench: every pin of each box connector of the device, one row per pin and harness connector on it. The first line is the heading row:

| Column | Meaning |
| --- | --- |
| `Connector`, `Pin`, `Signal` | The connector of the device, the pin and its signal (of the harness, or of the library for a free pin). |
| `Harness`, `Harness connector` | The harness that reaches the pin with its kind, `W101.yml (Flatsat)`, and its connector, `OBC_J1`. |
| `Wire`, `Far end` | The wires on the pin and the far ends of the connection list, with the splices, joints and harnesses passed. |
| `State` | `wired`, `free`, `spare`, `spare wire`, `pins not known` or `not counted`, as the window and the sheet *Free pins* count them. |
| `Notes` | `not connected on the board`, the other harness connectors on the pin, or why it is not counted. |

Without `--export` the rows go to the standard output as TSV and the summary of the device to the standard error (`OBC: 6 connectors, 66 pins: 33 wired, 33 free.`). `--export` writes `.ods` (one sheet *Pins of OBC*, a title line such as `Pins of OBC (flatsat): all 66 rows` above the heading row), `.csv` or `.tsv` (from the heading row, for a tool that reads the first row as the headings). A device name in other case (`obc`) is taken when one device of the folder has it, with a note. The command reads only; while a harness of the folder cannot be read it writes nothing and gives code `1`.

**Export…** in the window **Pins of OBC…** writes the rows shown in the same columns. With a filter only those rows are written, and the title line of the `.ods` and the line under the list say so: `Pins of OBC (flatsat): 4 of 66 rows, only those with "CAN" (the filter of the window)`; the file name suggested names the filter too (`OBC-CAN-pins.ods`). A filter that is the name of one connector of the device alone (`J1`) lists the pins of that connector only (`Pins of OBC (flatsat): 9 of 66 rows, only the connector J1`), and the line under the list says how many other rows name it, for example at a far end; `any J1` looks in every column. A filtered list is then never handed to the unit supplier as the whole pin-out.

**Two box-pin lists, two column orders.** The sheet *Connections* of `wires --project DIR --export FILE` and this list both have one row per box pin, in a different order on purpose. The connection list is a list of the folder, sorted by device first: `Device`, `Box connector`, `Pin`, `Harness`, `Connector`, `Wire`, `Far end`, `Signal`, `Also claimed by`, and it holds only the pins that a wire reaches. The pins of a device are a list of one device, so the device is in the title line, not in a column: `Connector`, `Pin`, `Signal`, `Harness`, `Harness connector`, `Wire`, `Far end`, `State`, `Notes`, with the free and spare pins too. A script that reads both takes the columns by their headings, not by their places.

### The pins of a link

```
harness-design-studio wires --project flatsat --link IF-5
harness-design-studio wires --project flatsat --link IF-8 --export IF-8-pins.ods
harness-design-studio wires --project flatsat --link IF-5 --model FM --format json
```

`--link ID` gives the rows of the window **Pins of IF-5…** of the System tab: the as-built pin table of one interface, the ICD that a systems engineer hands to the unit supplier and that the bench checks a mate against. It lists, for each model that the link needs (`Flatsat`, `EM`, `FM`, or `any` for a link to an EGSE, GSE or facility block), every pair of box pins that a wire of a harness of that model joins between the two blocks, through matched inline pairs too. The pins are those that **blocks verify** reads for the link: the connectors whose sidecar `interface` is the name of the link, else the connectors that carry no other planned link between the same two blocks. The first line is the heading row:

| Column | Meaning |
| --- | --- |
| `Model` | The model of the section (the harness kind). |
| `From block`, `From connector`, `From pin` | The block at the from end of the link, its box connector and pin (`not given` when the sidecar names no `mates_connector`). |
| `Signal (OBC / TRX)` | The signal on the pin; `TC_TX+ / TC_RX+` when the two ends name it differently: the name at the from block first, as the heading names the blocks. |
| `Line` | The line of the interface type (`config/types.json` `lines`) that the wire carries, as the warning `link-line-missing` matches them, at the from block; `other` for a wire that carries none of them (a supply wire); empty when the type lists no lines (not checked). |
| `To block`, `To connector`, `To pin` | The same at the to end. |
| `Harness` | The harness with its kind, `W103.yml (Flatsat)`; every harness of a chain of inline pairs, `W204.yml, W205.yml (Bench)`. |
| `Wire` | The wires on the pin at the from end, and those at the to end when that is in another harness: `C1:1; W205.yml C1:1`. |
| `State` | `wired`; `missing` for a line of the type that no wire of the harness carries; `no wire yet` for a harness that names the link but has no wire between the two blocks; `problem` for a harness that names the link but does not mate its blocks as the diagram names them; `open` for a model that no harness builds yet. |
| `Notes` | The splices and joints passed (`via S1`: a net with a splice gives one row for each pin at one end and each pin at the other), the rules of a wire with a finding on the wire of the row (`Check: power-return-short, wire-signal-mismatch`; the summary counts those rows), or why a row is missing, a problem or open. |

Without `--export` the rows go to the standard output as TSV (or JSON with `--format json`, format `hds-link-pins`) and the summary of the link to the standard error (`IF-5 (PCDU ↔ CAMERA, 28 V power camera), type power: Flatsat: 2 pin pairs, 2 wires in W103, every line of the type carried.`). `--export` writes `.ods` (one sheet *Pins of IF-5*, a title line such as `Pins of IF-5 (PCDU ↔ CAMERA, 28 V power camera) (flatsat): all 2 rows` above the heading row), `.csv` or `.tsv` (from the heading row). `--model FM` keeps the section of one model. An id in other case (`if-5`) is taken when one link has it, with a note. The command reads only; a folder without `system.blocks.yaml` or a diagram with errors (`blocks check`) gives code `1` and nothing is written. A harness that cannot be read is left out: the rows of the others are written, the summary and the title line of the `.ods` name it, and the code is `1`, as a pin that it carries is missing.

**Export…** in the window **Pins of IF-5…** writes the rows shown in the same columns. With a filter only those rows are written, and the title line and the file name say so (`Pins of IF-5 (...) (flatsat): 1 of 2 rows, only those with "RTN" (the filter of the window)`, `IF-5-RTN-pins.ods`). How to use the window, step by step: [See the pins of one link](GETTING_STARTED.md#see-the-pins-of-one-link).

### Interface changes since a Git revision

```
harness-design-studio wires --project harnesses --since v1.0
harness-design-studio wires --project harnesses --since v1.0 --export changes.ods
```

For a change request: what changed between the boxes since a baseline. `--since REV` reads every `.yml` file of the folder (not of its subfolders) as it was at the Git revision `REV` (a tag such as `v1.0`, a branch or a commit), with its sidecar of that revision, through the local `git show` (as [`diff --rev`](#harness-design-studio-diff)). It compares them with the files of the folder now, at both levels of [the interfaces between devices](#the-interfaces-between-devices). It writes nothing next to the harnesses, and Git only reads the local repository.

- **Interfaces** (for the systems engineer): a row (device pair and interface name) that is new is *added*, one that went away is *removed*, and one whose `Connectors of A`, `Connectors of B`, `Harnesses` or `Count` differ is *changed*, with the values before and after. An interface that moved to another harness is changed (`Harnesses: W003.yml -> W005.yml`). An interface with a new name is one removed and one added row: HDS does not guess that two names mean one interface.
- **Box pins** (for AIT), grouped by device: a box pin (device, box connector, pin) that a wire now reaches is *added*, one that no wire reaches any more is *removed*, and one with another value in a column of the sheet *Devices* (`Signal` to `Far end`) is *changed*, one line for each column. An added or removed pin lists its values that are given.

For example:

```
Interface changes in harnesses since v1.0
Harnesses: added W005.yml; removed W002.yml
Interfaces: 1 added, 1 removed, 0 changed
  added: OBC J9 - Payload J3: SpaceWire (W005.yml)
  removed: OBC J6 - inline, not traced X4: HK_UART (W002.yml)
Box pins: 4 added, 2 removed, 1 changed
  OBC
    changed: J7:1
      Signal: TX+ -> TXD+
    added: J9:1: signal SPW_D; interface SpaceWire; harness W005.yml; connector X1; wire W9:1; far end Payload : J3 : 1
    ...
```

| Option | Meaning |
| --- | --- |
| `--since REV` | With `--project` only (else the code is `2`). The Git revision to compare with. When `REV` has no `.yml` file in the folder (the folder is newer), every interface and box pin is added, and the text says so. |
| `--export FILE` | Also write the changes to `.ods` (the sheets *Interface changes* and *Pin changes*, one row for each changed column of a box pin, the same bytes each time) or `.txt` (the text). Another suffix, or `--format`, gives code `2`. |

The code is `0` when no interface, box pin or harness file changed, `1` when one did, and `2` for wrong use, a folder or a harness (of now or of `REV`) that cannot be read, a folder outside a Git repository, a missing Git or a revision that Git does not know. Claims are not listed with `--since`: run `wires --project` for them.

### Requirement trace matrix

```
harness-design-studio wires --project harnesses --trace trace.ods
harness-design-studio wires --project harnesses --trace trace.csv --config harnesses/config
```

For the verification matrix of a project: which harness, connector or wire meets which requirement. `--trace FILE` reads every `.yml` file of the folder (not of its subfolders) with its sidecar and writes one row for each requirement ID that a harness, a connector or a wire names in its sidecar field `reqs` (see [Requirement IDs](META_FORMAT.md#requirement-ids)), and for each one that a block or an interface of the block diagram `system.blocks.yaml` of the folder names (see [Requirement IDs](BLOCKS_FORMAT.md#requirement-ids)). It writes nothing next to the harnesses and looks nothing up.

| Column | Meaning |
| --- | --- |
| Requirement | The requirement ID. |
| Title | Its title in `config/requirements.csv`; `not in config/requirements.csv` when the file does not list the ID; empty without the file. |
| Harness | The harness file, or `system.blocks.yaml` for a block or an interface of the block diagram; empty for a requirement that is not traced. |
| Item | `harness`, `connector J1` or `wire W1:1`; `block OBC` or `interface IF-3 (OBC ↔ Payload, RS422 data nominal)` in the block diagram; `not traced` for a requirement of `config/requirements.csv` that no item names. |
| Built by | Who builds the item, each harness without `.yml` and with its kind (the model it is for), as `blocks verify` ties them (see [Harnesses against the block diagram](BLOCKS_FORMAT.md#harnesses-against-the-diagram)). For a harness, a connector or a wire: the harness (`W101 FM`), in the worst state of the planned links it builds, as its interface rows show it. A harness that names the link but has no wire between its blocks yet reads `W102 FM (no wire yet)`; one that builds the link without a wire for some lines of its interface type reads `W105 FM (lines missing: SYNC)`, also on its own rows (HF7-09); one with a problem on one of its links reads `W101 FM (problem)`. For an interface: the harnesses that build the link, per model, then the models that no harness builds yet (`W101 FM, W111 EM (problem); not built yet: QM`; a link to an EGSE, GSE or facility block needs one harness of any kind, so it reads `not built yet` alone). For a block: the harnesses of all the links of the block, then the links still to build (`not built yet: IF-3 EM, IF-7`); `no interface` for a block without a link. `no model in common` for an interface between blocks that share no model. While `system.blocks.yaml` has an error, the rows of the block diagram read `not checked: system.blocks.yaml has errors (blocks check)`. Empty for a requirement that is not traced. |
| Test results | For each harness of *Built by*, what the person wrote in its own plan, as the column `Test results` of [`drc --project`](#harness-design-studio-drc) counts it: `W101 FM: 40 of 40 written: "PASS" 40`, or the state of the plan (`W111 EM: not exported`, `plan changed since export`, ...). The plan is read from the folder of the last export of the harness. Each entry names the harness and its model, so a link that passed on the EM is not read as tested on the FM. The tool never says *verified*: it shows what is built and what was written (it does not judge the texts). |

The rows are in natural order of the requirement, then of the file (`system.blocks.yaml` first, then the harness files), then in the order of the file (the harness, the connectors, the wires of a sidecar; the blocks, then the interfaces of the block diagram). A harness that implements an interface does not take the IDs of the interface: the matrix lists the interface row and the harness rows side by side. Without `config/requirements.csv`, nothing is listed as `not traced`. The last line on the standard output counts the IDs that are traced, the known requirements that are not traced and the IDs that the file does not list, for example `requirements: 12 IDs traced to 30 items in 4 harness files; 3 of 15 known not traced; 0 not in config/requirements.csv` (with `and system.blocks.yaml` after the harness files when the block diagram names IDs).

The `.json` file holds `format` (`hds-trace-matrix`), `format_version` (`1`), `folder`, `summary` and `rows`: one object per row with `requirement`, `title`, `harness` (`null` for a requirement that is not traced), `item`, `built_by` (a list of `harness`, `model` (`null` for a harness without a kind) and `state`, `done`, `not-wired` (no wire between the blocks yet), `lines-missing` (with `missing`, the lines it has no wire for) or `problem`; read it as open-ended, a later version may add a state), `not_built` (a list of `interface` and `model`, `any` for a link to a block without models), `test_results` (one object per harness of `built_by`: `harness`, `model` and the keys of `tests` of a harness in `drc --project --json`: `status`, `written`, `total`, and `results`, `plan_revision` or `note` when there are some) and `note` when *Built by* says why it is not filled in.

| Option | Meaning |
| --- | --- |
| `--trace FILE` | With `--project` only (else the code is `2`). Write the matrix to `.ods` (one sheet *Trace matrix*, the same bytes each time), `.tsv`, `.csv` or `.json`. Another suffix, or `--export`, `--since` or `--format`, gives code `2`. |
| `--config CONFIG` | The config folder whose `requirements.csv` lists the known requirement IDs. Default: `config/` in the folder `DIR`, when it exists. |

The code is `0` when the matrix is written, `1` for a folder or a harness that cannot be read, a `system.blocks.yaml` that cannot be read, or a `requirements.csv` that cannot be read (the message names the line), and `2` for wrong use. Untraced requirements do not change the code: the rule `req-unknown` of `drc` warns about an unknown ID.

### The parts list of a project

```
harness-design-studio wires --project harnesses --parts parts.ods
harness-design-studio wires --project harnesses --parts parts-fm.csv --model FM
```

To order the connectors, cables and wires of a set of harnesses at once. `--parts FILE` reads every `.yml` file of the folder (not of its subfolders) and adds up the BOM rows that WireViz makes for each harness (the rows of its `.bom.tsv`) per part. A part is its manufacturer part number (WireViz `mpn`), else its own part number (WireViz `pn`, the part ID that a pick from the parts list writes), else the description as WireViz writes it (`Connector, D-sub 9, female, 9 pins`), and its unit. The quantities and units are those of WireViz: pieces, and the length unit of the cable. A row that WireViz gives no part number takes the part of the sidecar: a cable whose wires all have one sidecar `part_id` (for example a single wire of the materials list) is listed, and marked *Generic*, by that part ID; a solder joint is listed by its sleeve part (the sidecar `part_id` of the joint), and a joint without one is left out of the list with a note, so that the list never asks for an n-pin connector for a joint. It writes nothing next to the harnesses.

| Column | Meaning |
| --- | --- |
| Part number | The part, as above. |
| Kind | `Connector`, `Cable`, `Wire` (a wire of a bundle) or `Item` (an additional component), from the WireViz row. |
| Description | The description of the WireViz row. |
| Manufacturer | The WireViz `manufacturer`. |
| Qty | The quantity of all harnesses together; `at least 12.5` when a harness has a cable without a length (see *Length missing*). |
| Unit | The unit of the WireViz row (empty for pieces). |
| Harnesses | Each harness that uses the part, without `.yml`, with its quantity: `W101 (2), W104 (1)`. |
| Harness kinds | The kinds of these harnesses (`FM`, `Bench`, `no kind`). |
| Length missing | The harnesses whose cable has no length: they add 0 m, so too little would be ordered. |
| Generic | `yes` for a generic part of the reviewed `parts.json` of the project (`config/parts.json`, or the file of the kind folder): by its part ID (WireViz `pn`, or the sidecar `part_id` of a connector of the row) or by its part number. Replace it with [`parts replace`](#harness-design-studio-parts) or **Design > Parts of the project…**. |

The generic parts come first, then the rows by kind and part number. A part that the harnesses give in two units is two rows, and the summary names it. There is no spare factor and no rounding to pack sizes: the list holds what the harnesses hold. The last line on the standard output counts the part numbers, the harnesses and the generic parts, for example `29 part numbers in 14 harnesses; 4 generic`. The `.json` file holds `folder`, `model`, `harnesses` and `parts`: one object per row with `part`, `kind`, `description`, `manufacturer`, `mpn`, `pn`, `qty`, `at_least`, `unit`, `harnesses` (harness -> quantity), `harness_kinds`, `length_missing` and `generic`. The project report (**File > Project report…**) has the same list as its sheet *Parts*.

`--parts` does not go with `--export`, `--since`, `--trace`, `--mate`, `--format` or `--config` (code `2`). The code is `0` when the list is written, `1` for a folder or a harness that cannot be read.

## harness-design-studio diff

```
harness-design-studio diff [--format {text,json}] old new
harness-design-studio diff --rev REV [--format {text,json}] old
harness-design-studio diff --project DIR --rev REV [--format {text,json}] [--export FILE]
```

Lists what changed between two harnesses. The command reads each harness through WireViz (`wireviz.parse()`) and reads its sidecar. It does not read the config folder.

| Option | Meaning |
| --- | --- |
| `old` | The old harness: a `.yml` file, or `REV:PATH`, a file of a Git revision (for example `HEAD~1:harness.yml`). With `--rev`, the file to compare. |
| `new` | The new harness: a `.yml` file, or `REV:PATH`. Do not give it with `--rev`. |
| `--rev REV` | Compare the file `old` with its version in the Git revision `REV` (a commit, a branch or a tag). |
| `--project DIR` | With `--rev`: list what changed in the whole project folder `DIR` since `REV`. See [What changed in the project since a revision](#what-changed-in-the-project-since-a-revision). Do not give `old` or `new` with it. |
| `--export FILE` | Only with `--project`: also write the list to `FILE`, an `.ods` file, a `.csv` file or a `.txt` file. |
| `--format {text,json}` | `text` (default): a report to read. `json`: the same data as JSON. |

Examples:

```
harness-design-studio diff old/harness.yml harness.yml
harness-design-studio diff --rev HEAD harness.yml
harness-design-studio diff --rev v6.1.0 harness.yml --format json
harness-design-studio diff HEAD~1:harness.yml harness.yml
```

The command compares these objects. Each object is *added*, *removed* or *changed*. For a changed object, the report gives each changed field with its old and new value.

| Object | Fields |
| --- | --- |
| `harness` | The WireViz `metadata`, `options`, `tweak` and `additional_bom_items`. |
| `connector` | The WireViz attributes, for example `type`, `subtype`, `pincount`, `manufacturer`, `mpn`, `pn`, `color`, `notes`. |
| `pin` | `label` (the WireViz pin label) and `colour`. The ID is `connector:pin`, for example `J1:3`. |
| `cable` | The WireViz attributes, for example `wirecount`, `gauge`, `length`, `shield`, `color_code`. In WireViz, gauge and length are values of the cable. |
| `wire` | `colour` and `label`. The ID is `cable:wire`, for example `W1:2`. The shield is wire `s`. |
| `connection` | `ends`: the ends of the wire, for example `J1:1 -> J2:1`. |
| `mate` | `shape` (the WireViz mates). |
| `sidecar harness`, `sidecar connector`, `sidecar pin`, `sidecar wire` | The fields of the sidecar. See [Sidecar and config format](META_FORMAT.md). |
| `waiver` | `reason`. The ID is `rule @ target`. |
| `change` | `date`, `by`, `text`, `revision` and `sheets` of a row of the change register (sidecar `changes`). The ID is the version, for example `SV003`. |
| `layout` | `x` and `y` of the Workbench layout. |

A field without a value and a field that is not there are equal. WireViz keeps only the connectors and cables that a connection uses, so the command does the same. The part data of a bundle of one wire (`pn`, `manufacturer`, `mpn`, `supplier`, `spn`) is compared as its value, also in the list form that HDS 6.43 wrote (`pn: [FS-W26]` and `pn: FS-W26` are equal).

A file that holds no harness is refused with code `2`, not compared as an empty harness: the sidecar of a harness (`W101.meta.yaml is the sidecar of a harness: choose the .yml file of a harness.`), the block diagram `system.blocks.yaml`, or another YAML file that holds no connectors, cables or connections. An empty harness file of WireViz (only `metadata`, or `connectors: {}`) is a harness.

The text report starts with `Harness diff: <old> -> <new>`. Then it gives the counts (`<n> added, <n> removed, <n> changed`) and the objects by kind. When the harnesses are equal, it prints `The harnesses are equal.`

The JSON report has the keys `old`, `new`, `equal`, `counts` and `changes`. Each change has `kind`, `id`, `change` (`added`, `removed` or `changed`) and `fields` (each with `name`, `old` and `new`).

### A baseline in Git

- `REV:PATH` reads `PATH` as Git does: from the top of the repository. Start `PATH` with `./` to read it from the current folder.
- `--rev REV file` reads the file of the same name in the same folder of `REV`.
- The command also reads the sidecar `<name>.meta.yaml` of the same revision. If the revision has no sidecar, the old harness has no sidecar data.
- The command calls the local `git` program (`git show`). It reads the repository on your disk only. It does not fetch or push, and it does not use the network.
- If Git is not installed, or the revision or the file does not exist, the command prints the reason and gives code `2`.
- A file name that exists, or a Windows path such as `C:\work\harness.yml`, is always a file and never `REV:PATH`.

### What changed in the project since a revision

`diff --project DIR --rev REV` gives one list of what changed in the project folder `DIR` since the Git revision `REV` (a tag such as `CDR`, a branch or a commit). Use it for a review board, a delivery note to the bench or a change note. **File > Changes in the project since…** in the Workbench shows the same list.

```
harness-design-studio diff --project flatsat --rev CDR
harness-design-studio diff --project flatsat --rev CDR --export flatsat-changes-since-CDR.ods
harness-design-studio diff --project flatsat --rev v6.26.0 --format json
```

The list has four parts:

- **Harnesses.** The `.yml` files of the folder (not of its subfolders) that are *added*, *removed*, *renamed* or *changed*, and the count of the unchanged ones. A harness is the same harness when it has the same file name. A harness that went away and a new one are one *renamed* harness when at least half of their objects are the same (places on the canvas are not counted) and neither has another such twin. Otherwise they stay removed and added: nothing is guessed. A removed and an added harness that share less but are each other's closest match (some objects the same, and no other harness as close) stay removed and added, and both are named: `added: W209.yml (possibly W207.yml renamed, 40 % the same)` and `removed: W207.yml (possibly renamed to W209.yml, 40 % the same)`; under the added one the text lists what changed if it is that harness renamed. For a changed or renamed harness, the list gives the same objects and fields as `diff` above, sidecar included. A harness that cannot be read at `REV` or now (a file that a strict reader of today refuses, a sidecar that names a connector the harness no longer has) is one row, `cannot be read: W209.yml: at CDR: <why>`, and every other harness and the block diagram are still listed; a block diagram that cannot be read is named the same way (`Block diagram: cannot be read: <why>`).
- **Block diagram.** The changes of `system.blocks.yaml`, as `blocks diff --since REV` lists them (blocks, subsystems, interfaces and their renames). See [Block diagram format](BLOCKS_FORMAT.md).
- **Change register rows added.** The rows of the sidecar `changes` with a version that the harness did not have at `REV`.
- **Changed without a new change register row.** The changed and renamed harnesses that have no new change register row. A change of places on the canvas only, or of the register only, does not need one. The next line, **Removed or new without a change register row**, names the removed harnesses and the added ones that are possibly a renamed harness and hold no new row (`W209.yml (new, possibly W207.yml renamed), W207.yml (removed)`); an added harness with no such counterpart is not named. Check that the change board saw these harnesses.

The text starts with `Project changes in <folder> since <REV>`. The JSON has `format` (`"hds-project-diff"`), `version` (`1`), `folder`, `rev`, `changed`, `notes`, `complete` (`false` when a harness or the block diagram cannot be read), `harnesses` (each with `name`, `change` (`added`, `removed`, `renamed`, `changed` or `cannot be read`), `was` (the old file name of a renamed harness, or `null`), `counts`, `changes` as in the JSON of `diff`, `register`, `possibly` (`name` and `share` of the possible counterpart of a removed or added harness, or `null`) and `note` (why it cannot be read, or `null`)), `unchanged` (the file names), `block_diagram` (`null` when there is no block diagram now or at `REV`; else `note` and `changes`, each with `change`, `kind`, `name`, `about` and `fields`), `change_register` (each with `harness`, `version`, `date`, `by`, `text`, `revision` and `sheets`) and `without_register_row` (the file names, the removed and possibly renamed ones included).

The `.ods` file has the sheets *Harnesses* (with a column *Note* for a possible rename or why a harness cannot be read), *Harness changes* (one row for each changed field; a list value is written as its items joined by `; `, the ends of a connection with an arrow: `PCDU_J6:2 → ADCS_J2:2`), *Block diagram changes* and *Change register*. A sheet with nothing to list has one row that says so (`No subsystem, block or interface changed since CDR.`), not a bare heading row. The `.csv` file has one table with the column *Part* (`harness`, `harness change`, `block diagram` or `change register`). The `.txt` file holds the text that the command prints. With `--format json`, the line `wrote FILE` goes to the standard error output, so the standard output stays JSON.

The command only reads. It keeps no baseline and signs nothing off. It reads Git as `diff --rev` does: with the local `git` program, without the network. The code is `0` when nothing changed, `1` when something changed or a harness or the block diagram cannot be read on one side (the rest is listed), and `2` for wrong use, for a folder that is not in a Git repository and for a revision that Git does not know.

## harness-design-studio verify

```
harness-design-studio verify [--meta META] [--config CONFIG] --against ICD [--format {text,json}] file
```

Checks a harness against an ICD wire list: the from/to pin list that the harness was drawn from. It finds connections that are missing, extra, crossed or duplicated, and signal names that differ. The command reads the harness through WireViz (`wireviz.parse()`) and its sidecar, reads the ICD for this check only, and writes nothing. In the Workbench, **Design > Check against ICD…** runs the same check on the open harness (see [Check against the ICD](GETTING_STARTED.md#check-against-the-icd)).

| Option | Meaning |
| --- | --- |
| `file` | The WireViz `.yml` file. |
| `--against ICD` | The ICD: a wire list in `.csv`, `.tsv` (also `.txt`), `.xlsx` (also `.xlsm`) or `.ods` (the first sheet), or a KiCad netlist (`.net`). You must give it, else the code is `2`. |
| `--meta META` | The sidecar file. See [Options that many commands share](#options-that-many-commands-share). |
| `--config CONFIG` | The config folder. When it has a reviewed `naming.json`, the command first renames each signal name of the ICD that is a team name of `signal_map` to its project name and prints one line for each rename (`renamed: row 4: signal EXAMPLE_CANH -> CAN_H`). The KiCad settings of `library.json` choose the connector parts of a netlist. |
| `--format {text,json}` | `text` (default): a report to read. `json`: the same data as JSON. |

Examples:

```
harness-design-studio verify harness.yml --against icd.csv
harness-design-studio verify harness.yml --against icd.xlsx --config config --format json
harness-design-studio verify harness.yml --against icd.ods
harness-design-studio verify harness.yml --against interconnect.net
```

The ICD:

- A wire list has the columns of [harness-design-studio wires](#harness-design-studio-wires): one row for each wire, `From` and `To` as `connector:pin` (`J1:3`), a splice named alone (`S1`). The command reads `From`, `To`, `Wire label` (or `Signal`), `From signal` and `To signal`. It does not compare the other columns (cable, colour, gauge, length, part, note). So the list that `wires --export` writes for a harness matches that harness.
- A row with one end names a pin that the ICD joins to nothing.
- A row number is the line of the file or sheet: the header is line 1, so the first wire is `row 2`.
- A KiCad netlist (KiCad 5 to 9, S-expression) is read as for [A device from a KiCad netlist](#a-device-from-a-kicad-netlist). Give the netlist of the interconnect schematic: the reference designator of each connector symbol is the connector name of the harness. Each net joins the pins of the connector parts on it, and the net name (with or without its sheet path) is its signal name. A name that KiCad made (`Net-(...)`) is no signal name.
- A part that WireViz makes from a template (`F.`) has the name that the Workbench and `wires --export` give it, for example `F1`.

The check:

- Each side becomes nets: the connector pins that the wires (or rows) join, also through a splice. All pins of a splice or a joint are one point. A wire that the `.yml` file writes in two connection sets is one wire. So the ICD can list a net pin to pin (`J1:2` to `J2:2` and `J1:2` to `J3:2`) or wire by wire through the splice (`J1:2` to `S1`, `S1` to `J2:2`, `S1` to `J3:2`).
- A net of the ICD that the harness has with the same pins matches. The order of the rows and of the two ends of a row does not matter.

The command reports these differences:

| Kind | Meaning |
| --- | --- |
| `missing` | The ICD joins pins that the harness does not join to another pin, or it lists more wires between two pins than the harness has. The message names a connector or pin that the harness does not have. |
| `crossed` | The harness joins the pins of nets of the ICD in other groups, with no pin more or less. For example the ICD joins `J1:3` to `J2:3` and `J1:4` to `J2:4`, and the harness joins `J1:3` to `J2:4` and `J1:4` to `J2:3`. One finding names both rows and both wires. |
| `miswired` | Another mix: a wire to the wrong pin, a net split in two, two nets joined. The message gives what the ICD joins and what the harness joins. |
| `extra` | The harness joins pins that the ICD does not join. |
| `duplicated` | The harness has more wires between two pins than the rows of the ICD list. A netlist gives no number of wires, so it is not counted. |
| `signal` | A signal name of the ICD (`Wire label`, the net name of a netlist) that the harness does not give the net: the harness gives a net the wire labels of its wires and the pin labels of its pins. Also a `From signal` or `To signal` cell that is not the pin label of that pin. |

The text report starts with `<file> against <ICD>:`. Then it gives `the harness matches the ICD (<n> connections).`, or the number of differences by kind and one line for each difference, for example:

```
harness.yml against icd.csv: 1 difference (1 crossed) in 4 connections of the ICD
  crossed: the ICD joins J1:3 to J2:3 (row 4) and J1:4 to J2:4 (row 5), but the harness joins J1:3 to J2:4 (C1:1) and J1:4 to J2:3 (C1:2).
```

The JSON report has the keys `harness`, `icd`, `match`, `connections`, `counts`, `findings` and `renamed`. Each finding has `kind`, `message`, `icd` (the rows or nets of the ICD) and `harness` (the wires of the harness, `cable:wire`).

The code is `0` when the harness matches the ICD and `1` when it does not. A harness or ICD file that does not exist or that the command cannot read (an unknown column, a row without `From` and `To`, an end that is not `connector:pin`) gives code `2`.

## harness-design-studio changes

```
harness-design-studio changes <file.yml> [--json] [--config DIR]
harness-design-studio changes <file.yml> --add [VERSION] --text TEXT [--by NAME] [--date YYYY-MM-DD]
                              [--revision REV] [--sheets SHEETS] [--config DIR]
harness-design-studio changes <file.yml> --suggest REV
```

The change register of a harness from the command line: the sidecar list [`changes`](META_FORMAT.md#changes), the same register as **Design > Change register…** in the Workbench. It is for a script, for example a nightly export of a team that keeps its harnesses in Git, so that nobody edits `changes:` in the sidecar by hand.

| Option | Meaning |
| --- | --- |
| `file` | The WireViz `.yml` file. Its sidecar `<file>.meta.yaml` holds the register. |
| `--json` | List the register as JSON: `harness`, `pattern` (the version pattern), `next_version` and `changes`, one object per row with `version`, `date`, `by`, `text`, `revision` and `sheets` (`null` for a field not given). |
| `--add [VERSION]` | Add one row at the end of the register. Without `VERSION` the row gets the next version of the pattern `plan.json` `change_version` (`SV{n:03}` without it), as **Add change** does. A `VERSION` must be newer than every version of the register (see below). |
| `--text TEXT` | With `--add`: what changed, in words the cable maker understands. Necessary. |
| `--by NAME` | With `--add`: who made the change. |
| `--date YYYY-MM-DD` | With `--add`: the day of the change. There is no default: a day is written only when you give it. |
| `--revision REV` | With `--add`: the WireViz revision (a key of `metadata.revisions`) the change belongs to. Default: the latest revision of the harness, as **Add change** offers it; `--revision ""` writes none. |
| `--sheets SHEETS` | With `--add`: the sheets the change touches, for example `all`. |
| `--suggest REV` | Print the text that **Suggest from Git…** proposes: what was added, removed and changed in the harness since the Git tag, branch or commit `REV` (`Since v1.2: added wire W3:1; changed pin J1:2 (level).`). It writes nothing. |
| `--config DIR` | The config folder of `plan.json` `change_version`. Default: the folder `config` next to the harness when it exists; `--config none` for none. |

Without `--add` and `--suggest` the command lists the rows, the oldest first, with the latest and the next version, and ends with the line that names the pattern of a new version and where it comes from, as the window does:

```
W201.yml: change register, 2 rows (latest SV002, next version SV003)
SV001  2026-12-15  EXAMPLE AIT lead  First issue for the flatsat (EXAMPLE)  [revision A; sheets all]
SV002  2026-12-19  EXAMPLE AIT lead  Remote sense line joined to +SA at the solder joint S1 (EXAMPLE)  [revision A]
New versions: SV{n:03} (config/plan.json; plan.json of config/kinds/Bench/ holds none).
```

A day, a name or a text that is not given reads *to fill in*, as on the sheet *Change_Register* of the plan. A harness kind with its own `plan.json` (`config/kinds/<kind>/`) takes the base `change_version` when its file does not hold one; the last line says which file gives the pattern.

`--add` checks the row as the sidecar is read (each version once, letters compared without case, a day in the form `2026-12-31`) and then writes only the sidecar: the old sidecar is kept as `<file>.meta.yaml.bak`, and the `.yml` stays byte for byte as it is. It prints the row it wrote and the file, for example:

```
added SV003  2026-12-20  A. Person  Since v1: changed cable W1 (length).  [revision A]
wrote W201.meta.yaml (the old file kept as .bak; W201.yml unchanged)
```

A version that is in the register already (`sv002` is `SV002`), a version whose number is not above the highest one of the register, an empty text or a wrong day writes nothing; the message names the option (`--date: give a day in the form 2026-12-31.`) or the version to take (`VERSION: SV002 is in the change register of W201.yml already (row 2); give another version, or leave it out for the next one, SV004.`; typed as `sv002`, it reads `already as SV002 (row 2)`; `VERSION: SV000 is not newer than SV003, the highest version of the register: the cable maker would read it as the same or an older version. The next version is SV004. Give a newer version, or leave VERSION out.`). The Sub-Version on the labels and the plan would otherwise not move forward while the harness changed. A `VERSION` in another form than the pattern (`SV-3` where the pattern is `SV{n:03}`) is written as given, with a note on the standard error stream: `note: SV-3 does not follow the pattern SV{n:03}; it is kept as typed.` A row whose revision is not a revision of the harness, or whose sheets name a sheet that its plan does not have, is written with a note on the standard error stream, as the export warns about it: `note: SV003: revision B is not a revision of the harness (A); the export warns about it too.` When a Workbench has the harness open, the command says so on the standard error stream: the Workbench keeps the new row when it saves; it asks first only when its change register was edited there too.

`--suggest` and `--add` go one after the other, so that the text is read before it is kept:

```
harness-design-studio changes W201.yml --suggest v1
harness-design-studio changes W201.yml --add --text "Since v1: changed cable W1 (length)." --by "A. Person"
```

When nothing but the places of the blocks and the register changed since `REV`, `--suggest` prints nothing on the standard output and a note on the standard error stream. In a folder that is not in a Git repository it says so, as the window does: `This folder is not in a Git repository, so there is no earlier version to compare with. Give the text with --add --text TEXT.` (code `1`). To change or remove a row, use **Design > Change register…**, where each step can be undone.

The code is `0` when the list or the text is printed or the row is written, `1` when the harness or its sidecar cannot be read, the row is refused, the folder is not in Git or the Git revision cannot be read, and `2` for wrong use (`--text`, `--by`, `--date`, `--revision` or `--sheets` without `--add`, `--add` without a text, `--json` with `--add` or `--suggest`, `--add` with `--suggest`).

## harness-design-studio schema

```
harness-design-studio schema [--out OUT]
```

Writes the JSON Schemas (draft 2020-12) of the sidecar, of each config file, of the block diagram `system.blocks.yaml` and of the JSON of the interfaces between devices, and a settings file for VS Code. Then an editor can check a file while you type it. The command works offline: it downloads nothing.

| Option | Meaning |
| --- | --- |
| `--out OUT` | The folder for the files. Default: `schemas`. The command makes it if it does not exist. |

The command writes these files and prints `wrote <path>` for each:

| File | Schema of |
| --- | --- |
| `hds-meta.schema.json` | The sidecar `<harness>.meta.yaml`. |
| `hds-config-<name>.schema.json` | The config file `<name>.json`, for each of `derating`, `emc`, `segregation`, `parts`, `plan`, `naming`, `colours` and `workmanship`, the optional `library.json` of the connector library, the optional `types.json` of [your own types](BLOCKS_FORMAT.md#your-own-types) and the optional `proposal.json` of the goals of the team (`blocks propose`). |
| `hds-blocks.schema.json` | The block diagram `system.blocks.yaml` of a project. See [Block diagram format](BLOCKS_FORMAT.md). |
| `hds-interfaces.schema.json` | The JSON of the interfaces between devices (`wires --project DIR --format json`). It is not a file that you edit, so `vscode-settings.json` does not name it. |
| `vscode-settings.json` | A part of a VS Code `settings.json`: `yaml.schemas` gives the sidecar schema to each `*.meta.yaml` file and the block diagram schema to each `system.blocks.yaml` file, and `json.schemas` gives each config schema to `config/<name>.json` and to `config/kinds/*/<name>.json`. `library.json` and `types.json` are not files of a harness kind, so they get only `config/<name>.json`. |

The schemas come from the code that reads the files, so they agree with it. An unknown key is an error in each schema. The schema cannot check all rules of a value, for example that the factors of `bundle_factor_by_count` do not rise. The tools check these.

To use the schemas in VS Code:

1. Open the project folder in VS Code.
2. In that folder, type `harness-design-studio schema`.
3. Copy the keys of `schemas/vscode-settings.json` into `.vscode/settings.json` of the project folder. The paths are relative to the folder where you typed the command.
4. For the sidecar, install a YAML extension that reads `yaml.schemas`. The `$schema` text in each schema only names the draft: VS Code does not download it.

When your config folder has another name than `config`, change the `fileMatch` patterns.

## harness-design-studio library

```
harness-design-studio library list [search] [--search TEXT] (--dir DIR | --config DIR)
harness-design-studio library add entry file (--dir DIR | --config DIR)
harness-design-studio library update file (connector... | --all) (--dir DIR | --config DIR) [--force | --merge]
harness-design-studio library update --project DIR entry (--dir DIR | --config DIR) [--dry-run] [--force]
harness-design-studio library used [entry] [--project DIR] (--dir DIR | --config DIR) [--json]
harness-design-studio library save file item (--dir DIR | --config DIR) [--name NAME] [--replace]
harness-design-studio library devices (--dir DIR | --config DIR)
harness-design-studio library add-device file device [--connector ID]... [--all] (--dir DIR | --config DIR)
harness-design-studio library import-device table --name NAME [--connector ID] [--replace] (--dir DIR | --config DIR)
harness-design-studio library import-kicad netlist --name NAME [--connector REF]... [--all] [--replace] [--dir DIR] [--config DIR]
harness-design-studio library import-kicad netlist --list [--config DIR]
harness-design-studio library import-templates templates [--replace] [--by-position] (--dir DIR | --config DIR)
```

Uses a connector library. A library holds connectors and cables. The `action` is `list`, `add`, `update`, `used`, `save`, `devices`, `add-device`, `import-device`, `import-kicad` or `import-templates`.

| Option | Meaning |
| --- | --- |
| `action` | `list`: list the devices, connectors and cables. `add`: add the connector or the cable of an entry to a harness. `update`: take the library version of a connector that came from the library (see [Library drift](#library-drift)). `used`: list the harnesses of a project that use a library entry (see [Where an entry is used](#where-an-entry-is-used)). `save`: save a connector or a cable of a harness to the library. `devices`: list the devices. `add-device`: add the connectors of a device to a harness. `import-device`: make a device from a table. `import-kicad`: make a device from a KiCad netlist. `import-templates`: write the part templates of the tool format to the library. See [Devices](#devices), [A device from a KiCad netlist](#a-device-from-a-kicad-netlist) and [The part templates of the tool format](#the-part-templates-of-the-tool-format). |
| `search` | `list` only: list only the items that contain each word of `search` in the entry name, a part number (WireViz `pn` or `mpn`, sidecar `part_id`), the type, the subtype, the sidecar `manufacturer`, an interface name, a pin or a pin label; for a cable, in the name, a part number (also the `part_id` of each wire), the type, the gauge or the `manufacturer`. Case does not matter. |
| `--search TEXT` | `list` only: the same as `search`. Give `search` or `--search`, not both (code `2`). |
| `entry` | `add` only: the entry name, see below. |
| `file` | The WireViz `.yml` file of the harness. `add`, `update` and `add-device` change it; `save` reads it (and records the new `library_hash` of a connector saved under its own entry name). |
| `connector` | `update` only: the connectors of the harness (one or more). The sidecar field `library` of each names its entry. Or give `--all`. |
| `--force` | `update` only: take the library version also when the connector was changed in this harness since the add (see [Library drift](#library-drift)). |
| `--merge` | `update` of a file only: take only the lines that changed in the library since the add and keep the lines that were changed in this harness, also where both sides changed (see [Library drift](#library-drift)). It needs the sidecar field `library_sections`, which an add or update since 6.38 writes. Give `--force` or `--merge`, not both (code `2`). |
| `--project DIR` | `update`: update the entry (given in place of `file`) in each harness of the project folder `DIR` that uses it. `used`: the project folder (default: the current folder). See [Where an entry is used](#where-an-entry-is-used). |
| `--dry-run` | `update --project` only: print what the update would change and write nothing. |
| `--json` | `used` only: print JSON (`folder`, `uses` with `harness`, `file`, `connector`, `entry`, `state`, `differences`, and `unreadable`). |
| `device` | `add-device` only: the device name, the entry file name without `.yml`. |
| `--connector ID` | `add-device`: add the connector `ID` of the device. `import-kicad`: import the connector part `REF` (its reference designator, for example `J101`). Give it one time for each connector. Without it, `add-device` adds each connector that `exclude` of `library.json` does not exclude, and `import-kicad` imports the parts that start ticked. |
| `--all` | `update`: update each connector of the harness whose sidecar names a library entry, instead of the connectors given. `add-device`: add each connector of the device, also the excluded ones. `import-kicad`: import each connector part of the netlist. Give `--connector` or `--all`, not both (code `2`). |
| `--list` | `import-kicad` only: list the connector parts of the netlist and write nothing. |
| `table` | `import-device` only: the device table, a `.csv` file in UTF-8 or an `.ods` file. |
| `netlist` | `import-kicad` only: the KiCad netlist, a `.net` file (S-expression, KiCad 5 to 9). |
| `templates` | `import-templates` only: a templates file of the tool format (`.yaml`), or its templates folder (each `.yaml` and `.yml` file in it). |
| `item` | `save` only: the connector or the cable of the harness to save, for example `J1` or `W1`. |
| `--dir DIR` | The library folder. `import-kicad` also accepts `--library DIR`. |
| `--config DIR` | The config folder. Its file `library.json` gives the library folder. See [library.json](META_FORMAT.md#libraryjson). Give `--dir` or `--config`, not both. If `library.json` gives no folder, the code is `2`. The tool has no default library folder. `import-kicad` accepts `--dir` and `--config` together: then the folder comes from `--dir`, and `exclude` and `kicad` come from `library.json`. |
| `--name NAME` | `save`: the entry name. Default: the connector or cable name. `import-device` and `import-kicad`: the device name; you must give it (not with `--list`). Use letters, digits, `_`, `+`, `-` and dots inside the name. A name that Windows keeps for a device (CON, PRN, AUX, NUL, COM1 to COM9, LPT1 to LPT9) is refused for a new entry, on every computer. |
| `--connector ID` | `import-device` only: the connector of a table without the column `connector` (a team's pin table of one connector, one sheet per connector). |
| `--replace` | `save`, `import-device`, `import-kicad` and `import-templates`: replace the entry of that name (`import-templates`: also a picture of the same name). Without it, a name that the library has already gives code `1`. |
| `--by-position` | `import-templates` only: read a `pinlevel` or `pinfunction` list with more or fewer values than pins in the order of the pins, as the tool reads it. Without it, such a list is not written (a note). |

### The library folder

A library is a folder of files. Each entry file is a pure WireViz `.yml` file: standard upstream WireViz reads and draws it. It has only these keys:

- `connectors`: one or more connectors with their WireViz attributes (`type`, `subtype`, `pins`, `pinlabels` and the others).
- `cables`: one or more cables with their WireViz attributes (`wirecount`, `colors`, `gauge`, `type`, `pn`, `mpn` and the others). An entry file has connectors, cables or both.
- `connections`: one connection set with only the connector, for each connector, and one connection set with only the cable and one wire (`- - W1: [1]`), for each wire of a cable. With them, WireViz draws the connectors and the cables. A file without `connections` is also an entry file.

The pin data is in the sidecar `<name>.meta.yaml` next to the entry file. It has the format of each sidecar. See [Sidecar and config format](META_FORMAT.md). An example entry file (EXAMPLE data):

```
connectors:
  J1:
    type: D-sub (EXAMPLE)
    subtype: female
    pins: [1, 2, 3, 4]
    pinlabels: [PWR, RTN, CAN_H, CAN_L]
connections:
- [J1]
```

An example cable entry file (EXAMPLE data). Its sidecar can give the `part_id` and the `twisted_group` of each wire:

```
cables:
  W1:
    type: Twisted pair (EXAMPLE)
    wirecount: 2
    colors: [WH, BU]
    gauge: 0.25 mm2
    pn: CBL-EX-01
connections:
- - W1: [1]
- - W1: [2]
```

- The entry name is the file name without `.yml`, for example `dsub9_female`. When a file has more than one connector or cable, each one is an entry `<name>:<item>`, for example `terminal_pair:X1`.
- `list` prints one line for each item. The line starts with the kind (`device`, `connector` or `cable`) and the name. For a connector it gives the type and subtype, the count of pins, `pin data` when the sidecar has pin data, `interface` with the interface names, and `part` with the part numbers. For a cable it gives the type, the count of wires, the gauge and the part numbers. A file with more than one connector is also listed as a device, before its connectors. Examples: `connector dsub9_female: D-sub (EXAMPLE), female; 9 pins, pin data; part EX-CONN-09`, `device    terminal_pair: 2 connectors` and `cable     tp025: Twisted pair (EXAMPLE); 2 wires; gauge 0.25 mm2; part CBL-EX-01`. A file that cannot be read is listed on the standard error stream with the reason, and the code is `1`.
- `add` gives the connector the next free name with the letters of its name in the library: the entry connector `J1` becomes `J3` in a harness that has `J1` and `J2`. A connector name without letters gets `J`. A connector of a device (an entry `PCDU:J4` of a file with more items, or a connector whose sidecar gives the box side, `box_type` or `box_gender`) is added as `add-device` adds it: the name `PCDU_J4` and the sidecar `mates_device` and `mates_connector`; a taken name gives code `1`, and nothing is added. The Workbench (**Insert > Add connector**, From library) does the same and says what the connector plugs into. A `mates_connector` counts as a connector of the same harness only when `mates_device` and `mates_harness` are empty. The command copies the WireViz attributes, the pin data and the part fields of the sidecar, and writes the entry name into the sidecar field `library` of the new connector. WireViz must accept the result. Then the command writes the `.yml` file and the sidecar (with one `.bak` backup), and prints `added <name> from the library entry <entry>`. The new connector has no wire.
- `add` of a cable entry gives the cable the next free name `W<n>` (`W4` in a harness that has `W1` to `W3`). It copies the WireViz attributes of the cable and the `part_id` and `twisted_group` of its wires from the sidecar. It prints `added the cable <name> from the library entry <entry>`. The new cable has no connection. A wire that you connect to it later takes its colour, gauge and part data.
- `save` writes `<name>.yml` and, when there is data, `<name>.meta.yaml`. It makes the folder when it does not exist. It copies the WireViz attributes of the connector, the sidecar data of its pins, and these sidecar fields of the part: `part_id`, `manufacturer`, `depth_mm`, `length_to`, `max_mating_cycles` and `rows`. The fields of one place in one harness stay in the harness: `mates_device`, `mates_connector`, `label`, `icd_doc`, `icd_version`, `icd_link`, `checked_by`, `checked_on` and `checked_sha256`. The command reads the new file again with WireViz before it stops. The `.yml` file of the harness does not change.
- `save` of a cable writes the cable with one connection set for each wire. It copies the WireViz attributes, but not the attributes of one place in one harness: `length`, `length_unit` and `wirelabels`. From the sidecar it copies only the `part_id` and the `twisted_group` of each wire.
- Pictures (WireViz `image: {src: ...}`): a relative path is a file in the folder of its `.yml` file, as upstream WireViz reads it. The working folder does not matter. `add` and `add-device` read the picture of an entry from the library folder and copy it next to the harness with the same relative path (for example `parts/EX_D2.png`); they print `wrote <picture>`. The `.yml` keeps the path. `save` copies the picture of the connector or the cable into the library folder in the same way. A different picture with the same path at the target gives code `1`, and nothing is written. A picture is never written out of the folder: a path with `..` must find the same picture from the new folder, else the code is `1`.

The Workbench uses the same rule. A library part that you add to a harness keeps the path of its picture; the Preview shows the picture before the save. **Save** and **Save as** copy each picture that the harness uses next to the `.yml` file, and **Export** copies them into the export folder.

In the Workbench, click **Insert > Connector library…** (Ctrl+L). The window does not block the main window. It has the library folder, a search box, the list of entries and a preview of the pins of the selected entry (pin, pin label and pin data). **Add to harness** adds the selected entry in one undo step. **Save selection** saves the selected connector of the harness to the library, with the entry name that you type (default: the connector name). **Update from library** takes the library version of each selected connector in one undo step (see [Library drift](#library-drift)). When a connector was changed in this harness since the add, it first lists what it would overwrite (for several connectors, in one question, connector by connector) and asks: **Take library version** or **Keep my edit** (the default, also Esc; the other selected connectors are still updated). When both the entry and the harness changed, each line of the list says which side changed it, and the question also offers **Take library changes only**: it takes the lines marked *library changed* and keeps the lines changed here or on both sides (one undo step). A connector added before 6.38 has no `library_sections`: then the question says that the list mixes both changes and offers **Show the library entry**, which selects the entry in the window to compare. **Save selection** under the entry name that the connector names records the new hash of the entry in the harness (one undo step). The window takes the folder from `library.json` of the config folder (**Design > Config and parts…**), when there is one. **Add connector** (Ctrl+K) lists the connectors of the same folder in its first field, **From library**, and adds the picked one in the same way; its button **Library…** opens this window.

Examples:

```
harness-design-studio library save power_lead.yml J1 --dir library --name power_connector
harness-design-studio library list --dir library
harness-design-studio library list CAN --config config
harness-design-studio library list --search CBL-EX-01 --dir library
harness-design-studio library save power_lead.yml W1 --dir library --name red_wire
harness-design-studio library add power_connector harness.yml --dir library
```

### Library drift

A connector that `add`, `add-device` or the Workbench adds from the library keeps the name of its entry in the sidecar field `library` (see [connectors](META_FORMAT.md#connectors)). The rule `library-drift` of `harness-design-studio drc` compares the connector with the entry in the library folder of `library.json` and gives one warning for each connector that differs, with which side changed and what differs, for example `J1 differs from its library entry dsub9_female (the library entry changed since the add; the connector was not edited here): pin label of pin 1: PWR in the harness, PWR_28V in the library`. The side comes from the sidecar field `library_hash` that the add records; without it the warning says that it cannot tell. What it compares is in [Library drift](META_FORMAT.md#library-drift).

- `update` takes the library version of the connector: the WireViz attributes and pins of the entry, its pin labels, the part fields of the sidecar, and the interface fields and pin data that the entry gives. The name, the wires, the mates, the label and the check record of the connector stay, and so do the pin labels and the pin data that the entry does not give. It prints `updated J1 from the library entry dsub9_female:`, one line for each difference that it took, then `wrote <path>` for the `.yml` file and the sidecar (with one `.bak` backup).
- `update FILE J1 J2 …` takes several connectors, and `update FILE --all` each connector whose sidecar names an entry, with the files written once. It is all or nothing: when one connector cannot be updated, nothing is written.
- A connector that was changed in this harness since the add (the warning says *changed in this harness* or both sides) is not changed without `--force`: the update would undo that change. Only what the entry gives counts as a change: the harness's own pin labels and pin data where the entry gives none do not. The command prints the list of what it would overwrite and `Give --force to take the library version anyway; nothing was changed.` to the error output, gives code `1` and writes nothing. With `--force` it takes the library version. The update records the hash of the entry in `library_hash`, and the hash of each section of it in `library_sections`.
- With `library_sections` in the sidecar (an add or update since 6.38), each line ends with the side that changed it: `(library changed)`, `(changed here)` or, when both sides changed its section, the section by name (`(pin 3 changed on both sides)`, `(the part changed on both sides)`). `--merge` takes the lines marked `library changed` and keeps the others: it prints `updated J1 from the library entry D38:` with the lines it took, then `kept the lines of J1 that were changed here:` with the lines it kept, and writes the harness. A connector without `library_sections` gives code `1` with `--merge`: take the whole version with `--force`, or keep the edit; the next update records the sections.
- `save FILE J1 --name ENTRY --replace` under the entry name that the connector's sidecar `library` names (to correct the library from the harness) also records the hash of the saved entry in the harness sidecar and prints `wrote <path>` for it, so the warning goes.
- A connector that matches its entry is not changed: the command prints `J1 matches the library entry dsub9_female; nothing to update` and writes nothing.
- A connector without the field `library`, an entry that the library does not have, a pin with a wire that the entry does not have, or a result that WireViz refuses gives code `1`, and nothing is written.

Example:

```
harness-design-studio library update harness.yml J1 --config config
```

### Where an entry is used

When the library keeper corrects an entry, for example a part number after an ICD change, `used` lists each harness of the project folder that uses it, and `update --project` updates them all at once. The list comes from the files: the `.yml` files of the project folder (not of its subfolders) whose sidecar field `library` names the entry.

- `used ENTRY --project DIR` prints `OBC:J1: Used in 3 harnesses (1 changed here) of flatsat` (the name of the folder, also for `.`), then one line for each connector with its state (and under it, one line for each difference, as `update --dry-run` gives it): `same`, `library changed`, `changed here`, `both` (the library changed and the connector was changed here), `differs` (the sidecar has no `library_hash` to tell which side changed) or `not in the library`. Without `ENTRY` it lists each entry that a harness uses. A harness that cannot be read is named on the error output, and the code is `1`.
- `update --project DIR ENTRY` takes the library version of the entry in each harness that uses it, as `update` does for one harness, and writes each harness once (with one `.bak` backup). It prints `W101: updated from the library entry OBC:J1:` with each difference, then `wrote <path>`; a harness that matches prints `nothing to update`.
- A harness with a connector that was changed in that harness since the add (`changed here` or `both`), or that differs with no `library_hash` to tell which side changed (`differs`), is left as it was without `--force`: the update would undo that change, or could. The command names it (`W102: left as it was: OBC_J1 was changed in this harness since the add; ...`), still writes the other harnesses, and gives code `1`. A harness that cannot take the update is left in the same way with its reason.
- `--dry-run` prints what each harness would get (`would update`, or `would keep` and why) and writes nothing.
- With `--project`, give the entry only: connectors or `--all` give code `2`. An entry that the library does not have, or a project folder that does not exist, gives code `1`.

In the Workbench, **Insert > Connector library…** shows under a selected connector entry the harnesses of the folder of the open harness that use it, with their state (*Used in 2 harnesses of flatsat (1 changed here): W101 OBC_J1 (library changed); ...*). **Update harnesses of the project…** lists the harnesses that differ, with a tick each: a harness changed here (or `differs`) starts unticked and says why; the open harness with unsaved edits cannot be ticked (save or undo first). **Update ticked harnesses** writes each ticked harness once with its `.bak`; the open harness is updated in one step of **Undo** and saved.

Example:

```
harness-design-studio library used OBC:J1 --project flatsat --config flatsat/config
harness-design-studio library update --project flatsat OBC:J1 --config flatsat/config --dry-run
```

### Devices

A device is an entry file of the library with all the connectors of one unit, for example the board computer `OBC`. Each entry file is a device: the device name is the file name without `.yml`. A device is a group of WireViz connectors. It is not a model of the unit. The sidecar of the entry file holds the interface name of each connector (`interface`; a list of names for a connector that carries several interfaces, such as `[28 V power OBC, 28 V power TRX]`; in the device window type them separated by commas), the type and gender of the device's own connector (`box_type`, `box_gender`, in your team's words; an add copies them and the plan shows them on the `CON_` sheet) and the pin data (`function`, `direction`, `level`, `description`). See [connectors](META_FORMAT.md#connectors) and [pins](META_FORMAT.md#pins).

- `devices` prints one line for each device (`OBC: 3 connectors`), then one line for each connector: the type, the count of pins and the interface. A connector that `exclude` of `library.json` excludes has `(excluded)`. An entry file with no connector and no cable is a device with no ports yet (`PCDU: no connector yet`): the System tab leaves it so when the last port of a block is removed, so that the block keeps its device.
- `add-device` gives each connector the name `<DEVICE>_<CONNECTOR>`, for example `OBC_J101`. It sets `mates_device`, `mates_connector` and `library` in the sidecar (`OBC`, `J101` and `OBC:J101`) and copies the WireViz attributes, the interface and the pin data. If a name is taken in the harness, the device has no connector of that name, or the device has no connector at all yet, the command changes nothing and gives code `1`. It prints `added OBC_J101, OBC_J102 from the device OBC`, then `left out (exclude of library.json): J1` when it left out excluded connectors, then `wrote <path>` for the `.yml` file and the sidecar (with one `.bak` backup). The new connectors have no wire.
- `import-device` reads a device table and writes `<NAME>.yml` and `<NAME>.meta.yaml` into the library folder. The command reads the new file again with WireViz before it stops.
- `import-kicad` reads the connector parts of a KiCad netlist and writes them as a device in the same way. See [A device from a KiCad netlist](#a-device-from-a-kicad-netlist).

The `exclude` list of `library.json` gives the connectors that a person does not add by default, for example a test connector. Each item is a connector name or a pattern with `*`, `?` and `[...]`, for example `J9*`. Case is important. There is no default list. See [library.json](META_FORMAT.md#libraryjson). A connector that you give with `--connector` is added also when it is excluded.

The device table is a `.csv` file in UTF-8, or an `.ods` file (OpenDocument spreadsheet, for example from LibreOffice Calc), with a header row and one row for each pin. Of an `.ods` file, the command reads only the first sheet. The row numbers in a message are the row numbers of the sheet. The columns are `connector`, `interface`, `type`, `pin`, `function`, `direction`, `level` and `description`, and since 6.27 also `subtype`, `pn`, `manufacturer`, `mpn`, `box_type`, `box_gender`, `part_id`, `icd_doc`, `icd_version`, `icd_link`, `depth_mm`, `length_to`, `max_mating_cycles`, `rows` (the connector) and `signal`, `colour`, `role`, `current_a`, `contact_part`, `notes` (the pin), in any order. `connector` and `pin` are necessary; the others are optional. Case and spaces at the ends of a cell do not matter.

- `connector` and the connector columns (`interface` to `rows`) can be on each row of a connector or only on its first row. An empty `connector` cell means the connector of the row before.
- `type`, `subtype`, `pn`, `manufacturer` and `mpn` become the WireViz attributes of the connector (the harness side that plugs in), `signal` the WireViz pin label and `colour` the WireViz pin colour (a code such as `RD`). `interface`, the box side (`box_type`, `box_gender`), the part (`part_id`, `depth_mm`, `length_to`, `max_mating_cycles`, `rows`), the ICD (`icd_doc`, `icd_version`, `icd_link`) and the other pin columns go into the sidecar, with the checks of [the sidecar](META_FORMAT.md): `depth_mm` and `current_a` are numbers, `max_mating_cycles` a whole number, `length_to` `front` or `rear`, `rows` the pin rows such as `1:5 / 6:9`.
- `direction` is empty, one of `in`, `out`, `bidir` and `passive`, or a direction word of your team. The built-in words are `IN`, `OUT`, `BIDIR`, `IN-OUT`, `IN/OUT`, `I/O`, `IO`, `PASSIVE` (the direction), `PWR` (role `power`), `PWR-IN` (direction `in`, role `power`), `PWR-OUT` (direction `out`, role `power`), `PWR-RET` (role `return`), `GND` (role `ground`), `SGND` (role `signal_ground`), `SHIELD` (role `shield`) and `-` (nothing); case and the spaces at the ends do not matter. They are defaults: with `--config DIR`, `direction_words` of its reviewed `naming.json` adds words or gives a built-in word another meaning (see [naming.json](META_FORMAT.md#namingjson)). A role of the `role` column of the row comes before the role of the word. A word that is not a plain direction is kept in the pin `notes` as `direction word: PWR-IN`, so that what your team wrote is not lost. The command prints one line per such word with what it became, for example `direction word PWR-IN -> direction in, role power: 2 pins`. A word that the table does not hold gives code `1` and names the words that it holds.
- A heading of your team's pin table is read as its column: `Pinout`, `Pin no` and `Pin number` are `pin`, `Signal name` is `signal` (case, spaces, `_` and a `.` or `:` at the end do not matter), and `pin_columns` of the reviewed `naming.json` (with `--config DIR`) adds headings. So a pin table copied from your team's connector sheet (`Pinout, Function, Direction, Level, Description`) reads as it is, with `--connector ID` for the connector.
- The command checks all rows before it writes. An unknown column, a column twice, a row without a pin, a pin twice in one connector, two different values of one connector column of one connector, a direction word that the table does not hold or a pin value that the sidecar refuses gives code `1`. A connector value that the sidecar refuses (a depth that is not a number) gives code `1` with the connector. The message gives the row, for example `obc.csv, row 5: connector J101 has the pin 2 on row 4 already.` Then the command writes nothing.
- An `.ods` file is read as described in [Reading an .ods table](#reading-an-ods-table).

An example table (EXAMPLE data):

```
connector,interface,type,pin,signal,function,direction,level,description
J101,UART1 (EXAMPLE),D-sub 9 female (EXAMPLE),1,UART1_TX,Transmit data,out,3V3,(EXAMPLE)
J101,UART1 (EXAMPLE),D-sub 9 female (EXAMPLE),2,UART1_RX,Receive data,in,3V3,(EXAMPLE)
J102,CAN (EXAMPLE),D-sub 9 male (EXAMPLE),2,CAN_L,CAN bus low,bidir,,
,,,7,CAN_H,CAN bus high,bidir,,
```

Put the signal names under `signal`: they become the pin labels, and the plan, Check, Rename signal and Pins of a link read the pin labels as the signals. `function` is a text about the pin, kept in the sidecar. A table with `function` and no `signal` column (a pin table of the old example) is read, and the command adds the note `note: no signal column: the pins get no signal names (pin labels); ...`.

Examples:

```
harness-design-studio library import-device obc.csv --name OBC --dir library
harness-design-studio library devices --config config
harness-design-studio library add-device harness.yml OBC --config config
harness-design-studio library add-device harness.yml OBC --connector J101 --dir library
```

### A device from a KiCad netlist

`import-kicad` makes a device from the netlist of a board. The netlist must be the KiCad netlist (S-expression), version `E` (KiCad 6 to 9) or `D` (KiCad 5). To make it, in the KiCad schematic editor click **File > Export > Netlist**, select the format **KiCad** and click **Export Netlist**. Or type `kicad-cli sch export netlist -o BOARD.net BOARD.kicad_sch`. Another file (a `.kicad_sch` schematic, an XML netlist, the netlist of another tool) gives code `1` and a message that tells how to export the netlist. A file larger than 50 MB, or with lists nested deeper than 64, gives code `1`. The command reads only the local file.

A netlist has all the parts of the board. The command reads only the connector parts: the parts whose reference designator matches `references` of `kicad` in `library.json` (default `J*`, `P*` and `X*`). Resistors, ICs and the other parts are not read. Which connectors go off the board is your decision: you tick them. The settings only pre-set the ticks. A connector part starts ticked when:

- `exclude` of `library.json` does not name its reference designator (for example the interdeck connectors `J1` and `J2`),
- `exclude_footprints` of `kicad` does not match its footprint,
- it has a pin (a mounting hole `P101` without a pin starts unticked with the reason `no pin`: a device connector needs at least one pin), and
- when `select_field` of `kicad` is set: the part has this symbol field, and its text is not empty and not `no`, `false` or `0` (case does not matter).

`--list` prints the title of the board and the count of connector parts, then one line for each part: the reference designator, `ticked yes` or `ticked no` with the reason, the value, the footprint and the count of pins. It writes nothing. Without `--connector` and `--all`, the command imports the parts that start ticked. It prints `imported J101, J102 from BOARD.net as the device OBC`, then `left out: J1, J2` and `wrote <path>` for each file.

The command makes one connector of the device for each part, with the name of its reference designator:

| Device data | From the netlist |
| --- | --- |
| WireViz `type` | The value of the part. With `type_field` of `kicad`: `Footprint` (the footprint) or the text of that symbol field. |
| WireViz `pn` | The text of the symbol field `pn_field` of `kicad`. None without it. |
| `interface` (sidecar) | The text of the symbol field `interface_field` of `kicad`. None without it. |
| Pins | Each pin of the symbol, in the order of the pin numbers (1, 2, 10, A1). A pin of the netlist that the symbol does not have is added. |
| `function` | The net name without its sheet path: `/Power/VBAT` gives `VBAT`. When two nets of the board would give the same name, both keep the path: `/Power/VBAT` and `/Payload/VBAT` give `Power/VBAT` and `Payload/VBAT`. Empty for a pin with no net and for a net name that KiCad made (`Net-(...)`, `unconnected-(...)`). |
| `direction` | From the pin type: `input` gives `in`, `output` gives `out`, `bidirectional` (`BiDi` in KiCad 5) gives `bidir`. Each other type (`passive`, `power_in`, `tri_state`, ...) gives an empty direction. |
| `level` | Always empty: a netlist has no signal level. Fill it in. |
| `description` | The pin name when it is not the pin number. For a pin with no net or an `unconnected-(...)` net, also `not connected on the board`. |

The command checks all parts before it writes. An unknown `--connector`, a reference designator twice in the netlist (annotate the schematic), a pin in two nets or a name that is taken gives code `1`, and the command writes nothing.

Examples, in a copy of the [flatsat example](EXAMPLES.md#the-flatsat-project) (its netlist `inputs/OBC-board.net` has the connector parts `J1` to `J6` and `J9`; its library has an entry `OBC` already, so each new device takes another name):

```
harness-design-studio library import-kicad inputs/OBC-board.net --list --config config
harness-design-studio library import-kicad inputs/OBC-board.net --name OBC-BOARD --config config
harness-design-studio library import-kicad inputs/OBC-board.net --name OBC-SERIAL --dir library --connector J1 --connector J4
```

### The part templates of the tool format

`import-templates` writes the part templates of a team's own WireViz tool to the library. The format is in [The tool format](#the-tool-format). A templates file is a list of parts with an anchor each, under a section:

```yaml
connectors:
  - &example_d9_female
    type: EXAMPLE D-sub 9 female
    pincount: 9
    pinlevel: [GND, NC, NC, RS422, RS422, NC, NC, RS422, RS422]
    pinfunction: [Ground, '-', '-', Receive, Receive, '-', '-', Transmit, Transmit]
    image: {src: resources/EX-D9F.png, height: 100}
cables:
  - &example_twisted_pair
    type: EXAMPLE twisted pair
    wirecount: 2
    colors: [WH, BK]
```

- Each template becomes one entry. The entry name is the anchor name (`example_d9_female`). A character that cannot be in a file name becomes `_`.
- A part of `connectors`, `devices`, `splices` or `ferrules` becomes a connector entry: its WireViz keys in `<name>.yml`, its `pinlevel` and `pinfunction` as the pin `level` and `function` in `<name>.meta.yaml`. A device of the tool is one connector: its entry is also a device of one connector (`library devices`).
- A part of `cables` becomes a cable entry. The library does not keep `length` and `wirelabels`: they belong to one harness. A cable without `wirecount` and `colors` is not imported (a note).
- The picture of a part (`image: {src: ...}`, a path in the templates folder) is copied into the library folder with the same relative path (`resources/EX-D9F.png`), so that WireViz finds it. A path that leaves the folder, or a picture that is not there, is not copied, and the entry has no image (a note).
- Templates of another section, and templates that WireViz cannot read, are not imported (a note).
- The command checks all templates before it writes. An entry or a different picture of the same name that the library has already gives code `1`, and nothing is written. Give `--replace` to replace them.

The command prints `note: ...` for each note and `wrote <path>` for each file.

Example (EXAMPLE data):

```
harness-design-studio library import-templates templates --dir library
```

## harness-design-studio parts

```
harness-design-studio parts replace OLD NEW --project DIR [--manufacturer M] [--pn PN] [--dry-run]
harness-design-studio parts used PATTERN --project DIR [--format text|json]
```

The BOM step of a project: `parts used` lists where a part is used (see [Where a part is used](#where-a-part-is-used) below); `parts replace` replaces a part number in every harness of a folder, for example a generic part of the materials list (see [import-parts](#harness-design-studio-import-parts)) by the part that the buy chose. It lists the changes per harness first.

| Option | Meaning |
| --- | --- |
| `action` | `replace` (below) or `used` ([Where a part is used](#where-a-part-is-used)). |
| `OLD` | The part to replace, as the [parts list](#the-parts-list-of-a-project) names it: a WireViz `mpn`, a WireViz `pn` (a part ID) or a sidecar `part_id`. |
| `NEW` | The actual part: a part ID of the reviewed `parts.json` of the harness, or else the manufacturer part number. |
| `--project DIR` | The folder of the harnesses (its `.yml` files, not its subfolders). This option is necessary. |
| `--manufacturer M` | The manufacturer to write into the WireViz `manufacturer`. |
| `--pn PN` | The own part number to write into the WireViz `pn`. |
| `--dry-run` | List the changes per harness and write nothing. |

What changes, in each harness of the folder:

- Each connector and cable whose WireViz `mpn` or `pn` is `OLD` (also one element of the list of a bundle), each connector whose sidecar `part_id` is `OLD` and each wire whose sidecar `part_id` is `OLD`.
- When `NEW` is a part ID of `parts.json`: the WireViz `pn` becomes `NEW`, `mpn` and `manufacturer` those of the part (only what the part gives), and the sidecar `part_id` becomes `NEW`. In a bundle whose `pn` or `mpn` is a list, the wires that named `OLD` get them as their elements of the `pn`, `mpn` and `manufacturer` lists (`mpn: [EX-W22, '']`); the other wires keep theirs, so the BOM row and the parts list of the project name the bought part.
- Else `NEW` is written as the WireViz `mpn`. A `pn` or `part_id` that was `OLD` is removed, because it named the old part. `manufacturer` and `pn` change only when you give `--manufacturer` or `--pn`.
- When `OLD` is the WireViz `mpn` of an item, a `pn` and a sidecar `part_id` that are the part ID of a `parts.json` record with the part number `OLD` named the old part too. They change as a `pn` or `part_id` that was `OLD`: removed, or `--pn` written in place of the `pn`, or `NEW` when it is a part ID. The same holds for the sidecar `part_id` of a wire whose `mpn` (of its one-wire cable, its element of a bundle's list, or of its cable) was `OLD`. So in the flatsat example `parts replace EX-W075 EX-W075-NEW --manufacturer ACME-INV --project .` lists `cable W1: pn FS-W075, FS-W075, FS-W075 -> (removed)` and `wire W1:1: sidecar part_id FS-W075 -> (removed)`: the BOM and the Production sheet do not name the old part FS-W075 next to the new number. An element of a bundle's list that names another part keeps its value. The rule `part-unapproved` warns when a `part_id` and the `mpn` of an item still name two parts. A typed `NEW` that is in no record of `parts.json` (no part ID, no part number) is named in a note (`note: INV-DS09S-X is in no record of the parts list (parts.json) of W101, W102, W103: the rule Approved part numbers (part-number-unapproved) warns until ...`): `part-number-unapproved` judges an item named only by its `mpn` against the records of `parts.json` (HF9-04). It blocks no release unless `plan.json` `release_blockers` lists it.
- A wire holds a part number in WireViz only through its cable. So, when `NEW` is not a part of `parts.json`, a wire whose sidecar `part_id` is `OLD` gets `NEW` as the `mpn` of its one-wire cable, or as its element of the `mpn` list of a bundle, and its `part_id` is removed; the change list shows the `mpn` line of each cable (`cable W12: mpn (not given) -> EX-W24-RD`). A wire of a cable with several wires (one `mpn` for the whole cable), or whose cable or bundle element already names another part, is left as it was, with the reason on a line `left: wire W3:1: part_id OLD kept: ...`: no part is dropped. Give `NEW` a part ID in `parts.json` (then each wire gets it as its sidecar `part_id`), or make the cable a bundle.

The command prints whether `NEW` is a part of `parts.json`, then for each harness that changes one line per change, for example `connector J1: mpn (not given) -> EX-MD09S` and `connector J1: sidecar part_id FS-GEN-MD09-F -> FS-MD09-F`, then a summary (`FS-GEN-MD09-F -> FS-MD09-F: 3 items in 2 harnesses`; it counts only the items that are written, a wire with its cable, and adds `; 1 item left` or `; N items left` for the items left as they were). Without `--dry-run` it writes each harness that changes once: the `.yml` and its sidecar as one step, each old file kept as `.bak`, and prints `wrote W101.yml (the old file kept as .bak)`. A harness whose file or folder cannot be written is not touched and is named on the standard error stream with the reason; the other harnesses are still written. The Workbench does the same in **Design > Parts of the project…**, with one undo step for the open harness.

The code is `0` when every harness that uses the part was written (or with `--dry-run` listed), `1` when a harness cannot be read or written or an item keeps the old part (a `left:` line), and `2` for wrong use (a folder that does not exist, an empty part number, `NEW` the same as `OLD`).

### Where a part is used

```
harness-design-studio parts used PATTERN --project DIR [--format text|json]
```

For a nonconformance on a connector batch, a shortage or an obsolete part: every item of every harness of the folder that holds the part, one row per harness and item (roadmap R182). The Workbench shows the same rows in **Edit > Go to…** (Ctrl+P) once a word is typed (`Part EX-DS09S-BS · W101 (Flatsat) OBC_J1 (connector) · also FS-DS09-F`); Enter opens the harness with the item selected.

| Option | Meaning |
| --- | --- |
| `PATTERN` | The part number: a WireViz `mpn`, `pn` (a part ID) or `spn`, or a sidecar `part_id`. Case is ignored, `*` stands for any text and `?` for one character (`'D38999/26*'`, `'EX-DS09?-BS'`); `[` is a letter. Without `*` or `?` the whole number must match. A description is never matched. |
| `--project DIR` | The folder of the harnesses (its `.yml` files, not its subfolders). This option is necessary. |
| `--format text\|json` | `text` (the default): tab-separated rows with a heading row; `json`: `{"part": PATTERN, "uses": [...]}` with one object per row (the keys of the columns, `null` for an empty cell). |

The rows come from WireViz's BOM of each harness (the rows of its BOM, never made a second way), one per item that a BOM row names: a connector, a cable, the wires of a bundle (the row names the bundle; its colours of one part are one row), an accessory of a connector or a cable, or a harness part (`additional_bom_items`). A BOM row that names no item (a connector drawn without its name) is listed with the harness alone, as `(not named in the drawing)`. The sidecar parts count too: a connector's `part_id` (a joint's sleeve part) is a number of its row, and a wire or an accessory whose sidecar `part_id` its BOM row does not name is a row of its own (`C1:2 (wire)`). So a part typed into a harness as a bare `mpn`, not picked from the library, is found as surely as one picked by its part ID.

The columns are *Part* (the `mpn`, else the `pn`, else the `part_id`, else the description), *Harness*, *Kind* (`harness.kind`), *Item* (`OBC_J1`, `C1`, `C1:2`), *What* (`connector`, `cable`, `wires of the bundle`, `wire`, `accessory`, `harness part`, `not named in the drawing`), *MPN*, *PN*, *SPN*, *Part ID*, *Manufacturer* and *Description*. There is no quantity column (a decision of R182): a row is one item, so a recall counts items, not pieces; the quantities are in the parts list (`wires --project DIR --parts`, column *Qty*). The summary on the standard error stream counts the items and names the harnesses (`EX-DS09S-BS: 6 items in 3 harnesses (W101, W102, W103).`). When no item holds the part, it names the part numbers of the folder that contain the text, with a pattern to try that matches each of them (the one number, `TEXT*` when each starts with the text, else `*TEXT*`: `DS09: no item holds exactly this part number; 4 numbers contain it (EX-DS09P-BS, EX-DS09S-BS, FS-DS09-F, FS-DS09-M): try '*DS09*' ...`), and the standard output stays empty. For a pattern it says `no part number matches this pattern`. Only part numbers are searched, never the description or the manufacturer, and the line says so: **Edit > Go to…** also finds a part by its description (`heat-shrink`). The command only lists parts: it does not judge them (no approved or obsolete verdict); the rule Approved parts does that. It reads only.

The code is `0` when an item holds the part, `1` when none does or a harness cannot be read, and `2` for wrong use (a folder that does not exist, an empty part number).

## harness-design-studio import-tool

```
harness-design-studio import-tool file [--templates FILE]... [--without-templates] [--by-position] [--length-unit m|mm] [--dry-run] [--replace-sidecar] -o OUT.yml
harness-design-studio import-tool file... | FOLDER [options as above] -o OUT_FOLDER
```

Imports a harness file of the tool format (see below) as a pure WireViz `.yml` file with its sidecar `OUT.meta.yaml`. Upstream WireViz reads and draws the result; `drc`, `plan` and the Workbench read it as each other harness. The command works offline and writes only `OUT.yml`, `OUT.meta.yaml` (a `.bak` of an old one) and the pictures of the parts next to `OUT.yml`. Over a harness that is there, it keeps the HDS data of its sidecar (see [A new revision over a harness](#a-new-revision-over-a-harness)).

| Option | Meaning |
| --- | --- |
| `file` | The harness file of the tool (`.yaml`). Give several files, or a folder, to import them all at once (see [Many files at once](#many-files-at-once)). |
| `--templates FILE` | A templates file of the tool, or its templates folder (each `.yaml` and `.yml` file in it, in the order of the names). Give it one time for each file or folder. The command puts their text in front of `file`, as the tool does, so that `<<: *name` finds its part. Without `--templates`, the command looks for the templates files in the folder of `file`, in its `templates` folder and in the `templates` folder next to it, uses them when they hold all the templates that `file` needs, and prints `templates file found: <path>` for each. When two of those files define a template that `file` needs differently (an old and a new revision side by side), the command picks none: it stops with code `1` and names the files and the templates; give the right one with `--templates`. Two files with the same text are fine. |
| `--without-templates` | Import a part whose template is not found with only the pins and wires that the harness uses, and no type or part number. The part gets a WireViz note `Template <name> not found` (on the drawing), and the first note of the command says so. A part that no wire uses is left out (a note). |
| `-o OUT.yml`, `--output OUT.yml` | The WireViz file to write. It must end with `.yml` or `.yaml` and must not be an input file (code `2`). With several files or a folder, or when `-o` is a folder that is there, `-o` is the output folder (made if it is not there); a name that ends with `.yml` gives code `2`. |
| `--by-position` | Read a `pinlevel` or `pinfunction` list with more or fewer values than pins in the order of the pins, as the tool reads it. Without it, such a list is not written (a note), because its values may not belong to the pins they would land on. |
| `--dry-run` | Print the notes and, over a harness that is there, the change list; write nothing. The exit code is the same as without it. |
| `--replace-sidecar` | Over a harness that is there, write a new sidecar with only the keys of the import, the old way (the old sidecar stays as `.bak`). Without it, the HDS data of the old sidecar is kept. |
| `--length-unit m`, `--length-unit mm` | The unit of the cable lengths without a unit (`length: 100.0`). The unit is written into the `.yml` (`length: 100` with `length_unit: mm`), with a note for each cable. Without it, such a length is not written into the `.yml` (WireViz would read it in metres): a note names the value, the rule `length-missing` reports the cable at each Check until the length is typed with its unit, the last line says how many lengths were not written, and the exit code is `3` (the files are written all the same), so that a script sees it. The command does not guess the unit: a length in mm read as m orders 1000 times the wire. A length with its unit, and a length of 0, do not change. |

The command prints `note: ...` for each note, then `wrote <path>` for each file. Read the notes: they tell what the import did not take over, and what you must check. In a note, a name with a comma is in quotes (`"Single wire, PTFE, red"` is one cable).

The other commands (`render`, `drc`, `plan`, `export`, ...) do not read a file of the tool format. They say so, name the part templates that are not in the file, and print the `import-tool` command for it.

Examples (EXAMPLE data):

```
harness-design-studio import-tool EXAMPLE_harness.yaml --templates templates -o example.yml
harness-design-studio drc example.yml
harness-design-studio import-tool harnesses --length-unit mm -o imported
```

### A new revision over a harness

When `OUT.yml` is there already (you imported the harness before and kept working on it in HDS), the import keeps its HDS data. The import makes only the pin `level` (from `pinlevel`) and `function` (from `pinfunction`) of the sidecar. Every other key of the old sidecar stays: `harness.implements`, `harness.reqs`, `harness.label`, `harness.kind`, each key of a connector (`mates_device`, `mates_harness`, `checked_by`, `checked_on`, `checked_sha256`, `library`, `library_hash`, `reqs`, ...), the other keys of a pin (`notes`, `role`, ...), the wires, the waivers and the layout.

- A key whose connector, pin, cable or wire the new file does not have is **dropped** and listed. A `rows` that names a pin the connector no longer has is dropped too.
- When the new file gives a level (or a function) for a pin of a connector, the levels (or functions) of that connector come from the new file: a changed value is **replaced**, and the value of a pin that the new file gives none for is dropped. A connector for which the new file gives no level keeps its levels.
- A check record of a connector that changed stays; `drc` then says that the connector changed since it was checked.

Before it writes, the command prints the change list: a summary line, then the dropped and replaced keys (first, so that you do not miss them), the harness changes (`hds.diff`: connectors, pins, cables, wires and connections added, removed or changed) and the kept keys:

```
Import over W101.yml: harness 0 added, 0 removed, 1 changed; sidecar 10 kept, 1 replaced, 3 dropped.
dropped  connectors.Socket red [EX-PWR] (mates_device: PSU, label: P-RED): the new file has no connector Socket red [EX-PWR]
replaced pins.uD9F [EX1; DEV-A].4.level: RS422 -> LVDS
changed  pin uD9F [EX1; DEV-A]:9
           label: "TX_N" -> "TX_M"
kept     harness.implements: [IF-1]
kept     connectors.D9M [EX2; DEV-B].mates_device: DEV-B
```

A cable length that the new file does not give with a unit (and so is not written) shows as `length: "100 mm" -> none (the tool file gives no length with a unit)`, and the summary line counts the lengths of the harness that go: a length typed in HDS is lost by the import (give `--length-unit`).

`--dry-run` prints the list and writes nothing. `--replace-sidecar` writes a new sidecar instead. When the old harness or its sidecar cannot be read, the command stops with code `1` and changes nothing: correct the file, or give `--replace-sidecar`. With many files, each file over a `.yml` that is there gets the same, and its change list is printed under its name.

### Many files at once

With several files, or a folder, `import-tool` writes each harness file as `<name>.yml` (and its `.meta.yaml` and pictures) into the folder `-o`. A folder gives its `.yaml` and `.yml` files (not those in subfolders), but not its sidecars, hidden files, templates files of the tool (files that define anchors and have no `connections`) or the `.yml` files that the import wrote. A file you name is always taken.

Each file finds its own templates files (as above), unless you give `--templates`: then they are used for every file. The other options are for every file.

A file that fails does not stop the others. The command prints the name of each file, under it its notes (`note: ...`), the files written (`wrote <path>`) or why it was not imported (`problem: ...`), and then a summary:

```
summary: 2 of 3 files imported into imported
FILE                              NOTES  BARE LENGTHS  PROBLEM
EXAMPLE_HTV32-inside.yaml         2      0             -
EXAMPLE_SAT_RW-D01-P02-H101.yaml  5      2             -
EXAMPLE_TH1-VRW_StandAlone.yaml   -      -             EXAMPLE_TH1-VRW_StandAlone.yaml, line 14: the part template *microd25mpigtail is not found ...
Lengths without a unit in 1 of the files, not written (WireViz would read them in metres; the notes above name the values); Check reports them (length-missing) until the length is typed with its unit. Or import again with --length-unit m or --length-unit mm to write them with the unit.
```

Without `--length-unit`, the column `BARE LENGTHS` gives the number of cable lengths without a unit of each file, and the last line says how many files have them. Two files with the same name, or an output file that would replace an input file, are problems of that file. An old `.yml` in the folder is replaced; the old file stays as `<file>.bak`. The code is `0` when every file was imported, `1` when one was not, and `1` when the folder holds no harness file; `3` when every file was imported but lengths without a unit were not written (no `--length-unit`). The Workbench asks for the unit before it writes, and with several files it also offers **Choose per file…**, which asks for each file.

### The tool format

The tool format is WireViz YAML with two more keys on a connector: `pinlevel` and `pinfunction`. Each is a list with one value for each pin, in the order of the pins (as `pinlabels`). A part can come from a template: `<<: *name` merges the part `&name` of a templates file of the tool into the part. The tool keeps its templates in one file or a folder (`connectors.yaml`, `cables.yaml`, `devices.yaml`, `splices.yaml`, `ferrules.yaml`, ...) and puts their text in front of the harness file, as `wireviz --prepend` does. The pictures of the parts are in that folder too (`image: {src: resources/x.png}`).

```
connectors:
  uD9F [EX1; DEV-A]:
    <<: *example_d9_female
    pinlabels: [GND, NC, NC, RX_P, RX_N, NC, NC, TX_P, TX_N]
    pinlevel: [GND, NC, '/', RS422, RS422, '-', '', RS422, RS422]
```

What the import does:

| In the tool file | In the result |
| --- | --- |
| `<<: *name` | The part of the templates file, merged as YAML merges it. Without the templates file the anchor is not found: code `1` and a message that names the anchor and asks for `--templates` (or `--without-templates`). The import never guesses a part. |
| `pinlevel`, `pinfunction` | The sidecar pin keys `level` and `function` (see [META_FORMAT.md](META_FORMAT.md)), by position, as the tool reads them. A list with more or fewer values than pins is not written (a note), unless you give `--by-position`: then it is read in the order of the pins, with a note. |
| `''`, `-`, `--`, `/`, `NC`, `N/C`, `N.C.` in `pinlevel` or `pinfunction` | Not data: not written. A note lists the pins. You decide what to write there. |
| `pinlabels` | Kept (WireViz). |
| A key that WireViz does not know | Not written; a note names it. |
| `devices`, `splices`, `ferrules` sections | WireViz connectors. |
| A name that WireViz takes (spaces, brackets, commas) | Kept. |
| A name with `:`, `.`, `<`, `>`, `&`, spaces at the ends, a leading `__`, or an arrow (`-->`) | A new name with `_` (for example `BOX:1` becomes `BOX_1`); the connections follow; a note gives the old and the new name. WireViz, Graphviz or the sidecar cannot hold such a name. |
| `image: {src: ...}` | Kept. The picture is copied next to `OUT.yml` with the same relative path. It is found next to the harness file or in the folder of a templates file. A path that leaves the folder, or a picture that is not there, is not written (a note). A different picture of the same name next to `OUT.yml` gives code `1`. |
| A text with an HTML link (`<a href=...>`, for example in `mpn`) | Kept as text; a note says that it holds a link. Harness Design Studio never opens it. |
| `metadata.company` with HTML (a picture tag of a logo) | WireViz writes this field into the title block of its HTML page as it is. The logo stays as a local picture: a new `<img>` tag with only its path, `width`, `height` and `alt`. A path inside the folder of the harness stays; a path out of it (`../templates/logo/x.png`) becomes `logo/x.png`. The import finds the picture next to the harness or the templates, and the save copies it next to the `.yml` (a note). A logo that is not found keeps its path, and a note says where to put the picture. A link (`http:`, `data:`, ...) or a file that is no picture is not kept: hds opens no link. Other HTML loses its tags; only its text stays. The logo is your own local file: hds never uploads it. A save to another folder and an HTML page in another output folder copy the logo too. The cover of the harness plan shows only the text of the field. The other `metadata` keys (`title`, `pn`, `authors`, `revisions`, `template`) stay. |
| Cable `length: 0` (or `0.0`) | The empty value of the tool: not written (a note). |
| Cable `length` without a unit (`100.0`) | Not written (WireViz would read it in metres); a note names the value, and `length-missing` reports the cable at each Check. With `--length-unit` (the Workbench asks), the length is written with the unit into the `.yml`, with a note. |
| Cable `gauge` without a unit (`24`) | Not written. A note says to give it with its unit, for example `24 AWG` or `24 mm2`. |

Limits: 5 MB for each harness or templates file, 20 MB for each picture. The command reads YAML with the safe loader only. A key that one mapping of one file holds twice gives code `1` with the file and the line.

## harness-design-studio blocks

```
harness-design-studio blocks check [DIR] [--config DIR] [--json]
harness-design-studio blocks list [DIR] [--export FILE] [--json] [--boundary NAME]
harness-design-studio blocks export [DIR] [--svg] [--png] [--pdf] [--paper A3|A4] [-o OUT] [--subsystem NAME] [--mark-changes REV] [--highlight WHAT [--model MODEL]]
harness-design-studio blocks verify [DIR] [--model MODEL] [--json] [--tie [--dry-run]]
harness-design-studio blocks diff [DIR] --since REV [--export FILE]
harness-design-studio blocks rename OLD NEW [DIR] [--config DIR] [--only-here] [--dry-run]
harness-design-studio blocks import-list FILE [DIR] [--config DIR] [--remove] [--carry-renames] [--dry-run]
harness-design-studio blocks new-harness IF ... [DIR] [--model MODEL] [--config DIR] [--dry-run]
harness-design-studio blocks new-harness --not-built [DIR] [--model MODEL] [--config DIR] [--dry-run]
harness-design-studio blocks propose [DIR] [--goals G,...] [--max-plugs N] [--model MODEL] [--per-model] [--port LINK:BLOCK=CONNECTOR] [--together A,B] [--alone LINK] [--kind LINK=KIND] [--first-name NAME] [--save-goals] [--config DIR] [--json] [--create]
```

Checks, lists, draws, verifies and compares the block diagram of a project: the file `system.blocks.yaml` in the project folder `DIR` (the folder of the harnesses; default: the current folder). The block diagram holds the blocks of the system (flight units, EGSE, GSE and facility items), the subsystems and the interfaces between the blocks ("OBC to payload, RS422 data nominal"). It holds no connectors, pins or wires, and the command writes nothing into a harness `.yml`; only `rename`, `verify --tie` and `import-list --carry-renames` change sidecars, after their list, and `new-harness` writes new harness files, never over a file. The format of the file is in [Block diagram format](BLOCKS_FORMAT.md).

The `action` is `check`, `list`, `export`, `verify`, `diff`, `rename`, `import-list`, `new-harness` or `propose`. The systems engineer draws the diagram on the System tab of the Workbench (**File > Block diagram…**, see [Getting started](GETTING_STARTED.md#part-c-the-block-diagram-for-systems-engineers)) or writes the file by hand.

| Option | Meaning |
| --- | --- |
| `action` | `check`: check the block diagram. `list`: list the blocks and the interfaces. `export`: draw the block diagram as SVG and PNG (or a PDF page). `verify`: compare the harnesses of the folder with the planned interfaces. `diff`: list what changed in the diagram since a Git revision. `rename`: give a block or a subsystem a new name, in the diagram and in the sidecars that name it. `import-list`: read back a list of `list --export` that was changed in a spreadsheet. `new-harness`: make a new harness file for each of several interfaces. `propose`: propose which links go together into one harness, for the goals you rank (see [Propose harnesses](#propose-harnesses)). |
| `IF ...` | `new-harness` only: the interface ids (`IF-1 IF-2`). The last word is the project folder `DIR` when it is a folder. Not with `--not-built`. |
| `--not-built` | `new-harness` only: every interface that no harness of its kind builds yet (with `--model`, every interface that the model needs). |
| `old`, `new` | `rename` only (`OLD`, `NEW`): the name of the block or subsystem now, and its new name. |
| `DIR` | The project folder that holds `system.blocks.yaml`. Default: the current folder. A folder without the file gives code `1`. |
| `--config DIR` | The config folder whose `types.json` gives the block types, models and interface types of the project ([Your own types](BLOCKS_FORMAT.md#your-own-types)); for `check` also the folder whose `library.json` gives the connector library and whose `requirements.csv` lists the known requirement IDs. Default: the folder `config` in the project folder. The `library` of each block must name a device of that library. Without a library folder, the library links are *not checked* (the summary says so). An ID in `reqs` of a block or an interface that `requirements.csv` does not list is the warning `req-unknown`; without the file, the requirement IDs are *not checked*. |
| `--json` | `check`: the result as JSON (`file`, `errors`, `warnings`, `library`, `requirements`, `problems`). `list`: the list as JSON on the standard output (see [The list as JSON](BLOCKS_FORMAT.md#the-list-as-json)). `verify`: the result as JSON (see [Harnesses against the diagram](BLOCKS_FORMAT.md#harnesses-against-the-diagram)). |
| `--tie` | `verify` only: after the result, list the harnesses that are tied to their interfaces by interface name only and write the ids into their sidecars (`harness.implements`), so the tie no longer depends on names ([Tie by id](BLOCKS_FORMAT.md#harnesses-against-the-diagram)). Each sidecar keeps a `.bak` and its comments. A harness that the names do not tie without doubt is listed with the reason and left. Prints `tie by id:` with one line per sidecar, then `tied N harnesses by id`. Not with `--json`. |
| `--model MODEL` | `new-harness`: the kind of the new harnesses (a model or a harness kind of the project); without it, each interface gets the first model it needs that no harness builds yet, and a link to an EGSE, GSE or facility block the first kind of the project. `verify`: show the state for one model (`FM`, `EM`, `QM`, `Flatsat` or a model of `config/types.json`); an interface to an EGSE, GSE or facility block counts for every model. `export --highlight not-built`: the links not built yet for that model (as **Show** with that model on the System tab); a model that no block of the diagram is planned for gives code `2` with the models of the diagram, and so does any other `export`. Default: every model. |
| `--export FILE` | `list`: write the list to a file. The suffix chooses the format: `.txt` (the text of the standard output), `.csv`, `.ods` (the sheet *Interfaces*, and the sheets *Block fields*, *Interface fields* and *Field sums* when the diagram has [own fields](BLOCKS_FORMAT.md#your-own-fields), then one sheet *Boundary NAME* per subsystem that a link crosses, see [Interfaces across a subsystem boundary](BLOCKS_FORMAT.md#interfaces-across-a-subsystem-boundary); each sheet with a name of its own, `Boundary Power-Data (2)` when an earlier subsystem gave that name in any case of letters; for their column *Built by* the command reads the harnesses of `DIR`, and when one cannot be read it prints a notice and a link that the others leave open reads `not known (W103.yml cannot be read)`) or `.json`. The CSV and the sheet *Interfaces* get one more column per own field of the interfaces. With `--boundary NAME`, the file holds the links across that boundary only (`.ods`: the one sheet *Boundary NAME*). Not with `--json`. `diff`: also write the changes to `.ods` (one sheet *Block diagram changes*) or `.txt` (the text of the standard output); another suffix gives code `2`. |
| `--boundary NAME` | `list` only, for an ICD between teams: list only the links that cross the boundary of the subsystem `NAME` (one block inside it, at any depth, so a block of a subsystem inside `NAME` counts as inside, and one block outside), one row each: the link, its name and type, the block inside and where it is, the block outside and where it is (its subsystems, or `top level`), the block the line is drawn from (`Link drawn from`), the lines of its type, its requirement IDs, who builds it per model (`Flatsat W103; EM not built yet`, from the harnesses of `DIR` as `verify` ties them; `not known` while the diagram has an error; while a harness cannot be read, only a model that the others leave open reads `not known (W103.yml cannot be read)`) and its notes, then its own fields. The first line counts them: `Boundary of Payload (in Flatsat table): 2 of 16 links cross it; inside: CAMERA`; a subsystem that no link crosses says so. The case of letters of `NAME` does not matter, unless two subsystems differ only in case: then give the exact name (`--boundary POWER` gives code `2`: `Power and power differ only in case: give the exact name`); a name that is no subsystem gives code `2` with the subsystems. With `--json` the list as JSON (see [Interfaces across a subsystem boundary](BLOCKS_FORMAT.md#interfaces-across-a-subsystem-boundary)); with `--export FILE` a `.txt`, `.csv`, `.ods` or `.json` file. Nothing is stored in `system.blocks.yaml`. |
| `--since REV` | `diff` only, and needed there: the Git revision (a tag such as `v2`, a branch or a commit) to compare the diagram with. |
| `--svg` | `export` only: write `system.blocks.svg`. |
| `--png` | `export` only: write `system.blocks.png`. Without `--svg`, `--png` and `--pdf`, the command writes the SVG and the PNG. |
| `--pdf` | `export` only: write `system.blocks.pdf`, one landscape page for a review board. At the top is a title line: the project (the folder name), the file (and the subsystem), the Git revision of the file (`Git 1a2b3c4d5e`, with `+ changes not committed` when the file differs from it, or `not in Git`), the date and the folded subsystems (`folded: AOCS`). Under it is the same drawing as the PNG, fitted to the sheet and printed at 300 dpi; it is a picture, not vector text, with an invisible text layer of the title line and the labels at their places, so that the names can be searched and copied (HF7-28). The command says how high the smallest text prints (`smallest text 2.9 mm`): when it is too small to read, take A3 or export one subsystem (`--subsystem`). With `--svg` or `--png`, those are written too. |
| `--paper A3\|A4` | `export --pdf` only: the sheet of the PDF, landscape. Default: `A3`. Without `--pdf` it gives code `2`. |
| `-o OUT`, `--output OUT` | `export` only: the output folder; the files in it are named `system.blocks.svg`, `.png` and `.pdf` (with `--subsystem`, `--highlight` or `--mark-changes` the names say so, see those options). Default: the project folder. A name that ends with `.svg`, `.png` or `.pdf` and is no folder yet gives code `2` and names the option that writes that file (`--pdf -o FOLDER`); nothing is written. |
| `--mark-changes REV` | `export` only, for a review board: mark on the SVG, PNG and PDF what was added or changed since the Git revision `REV` (a tag such as `v2`, a branch or a commit), as `diff --since` finds it. Each added or changed block and subsystem gets a dashed blue outline, each added or changed link a pale blue band under its line, and a line under the title says what the outlines are, how many the picture shows, what was renamed (`renamed: TRX -> TRX-A`, outlined under the new name) and what was removed (`removed: IF-9 (OBC - STR)`; a removed item cannot be drawn). The title line of a PDF ends with `changes since REV marked`. The files are named `system.blocks.changes-since-REV.svg`, `.png` and `.pdf` (`system.blocks.changes-since-v2.svg`, as the Workbench offers it), so the plain picture `system.blocks.svg`, `.png` or `.pdf` is never replaced. Off by default: without it nothing is marked. The command prints `marking the changes since REV: …` first, after `REV has no block diagram in this folder: every item is new.` when the folder had no `system.blocks.yaml` at `REV` (the legend says the same). When Git, the folder or the revision cannot give the old diagram, nothing is written and the code is `1`. See [Changes since a revision](BLOCKS_FORMAT.md#changes-since-a-revision). |
| `--highlight WHAT` | `export` only, for a review board: draw what the **Highlight** menu of the System tab would leave out faint, as the canvas draws it, so that the picture shows one part of the system (the power tree, the data links, what is not built yet). `WHAT` is an interface type of the project (its key or its name: `power`; several with commas: `power,data`; `type:KEY` for a team type whose key is one of the words below), `not-built` (the links with no harness yet, every model or `--model`), `field-empty` (blocks and links with an own field left empty), `redundant` (the links of the redundant pairs), `req:ID` (the blocks and links that name the requirement ID), `changed:REV` (what was added or changed since the Git revision REV, outlined, as **Highlight > Changed since…**; the removed items are named in the row of the marks, and faint reads `unchanged since REV`; not with `--mark-changes`) or `kind:KIND` (the links that the harnesses of a harness kind build, tied by `harness.implements` or by name as `blocks verify` ties them, and the blocks at their ends, as **Highlight > Harness kind**: `kind:Bench` shows the bench set-up alone; `KIND` is a kind of the project, its key or its name, or the kind of a harness of the folder; a kind that builds no link says so in the row: `harness kind TVAC, 0 of 16 links (no harness of this kind builds a link)`) or `boundary:NAME` (the links across the boundary of the subsystem `NAME`, the blocks at their ends and its frame, as **Highlight > Across the boundary of…** and `list --boundary NAME`: `boundary:Payload` writes `system.blocks.highlight-boundary-Payload.svg`; a subsystem that no link crosses says so in the row: `across the boundary of Payload, 0 of 16 links (no link crosses it)`; a name that is no subsystem gives code `2` with the subsystems). A row under the title names the highlight with its counts and says what faint means (`Highlight: power, 8 of 16 links · faint: not in the highlight (nothing is removed)`); the title line of a PDF ends with `highlight: power`; the file names say which highlight they show (`system.blocks.highlight-power.svg`, `system.blocks.highlight-not-built-FM.pdf`, `system.blocks.highlight-kind-Bench.svg`, `system.blocks.Avionics.highlight-data.png` with `--subsystem`), so the plain picture is not replaced. With `--subsystem` the row counts what is on the page, then the whole diagram (`power, 2 of 4 links on this page (8 of 16 in the diagram)`); a lit link inside a folded subsystem is named (`1 inside folded AOCS (on its subsystem picture)`). The PDF title line of `not-built` and `kind:KIND` adds `+ changes not committed` when a harness file of the folder differs from the Git revision. The command prints the same line first; when nothing is in the highlight it says so (every item is faint) and still writes the picture. A `WHAT` that the project does not have gives code `2` with the choices; for `not-built` and `kind:KIND`, a harness that cannot be read writes nothing and gives code `1`. Off by default; nothing is stored in `system.blocks.yaml`. It goes with `--mark-changes`. See [A picture of a highlight](BLOCKS_FORMAT.md#a-picture-of-a-highlight). |
| `--only-here` | `rename` only: rename in `system.blocks.yaml` only; the sidecars keep the old name (their harnesses then show as `not-in-diagram` in `verify`). |
| `--dry-run` | `rename`, `verify --tie`, `import-list` and `new-harness`: print what would change and write nothing. |
| `--goals G,...` | `propose` only: the goals, the first counting most, with commas between them: `fewest` (fewest harnesses), `apart` (power and signals apart, by `config/segregation.json`), `plugs` (at most `--max-plugs` plugs per harness), `one-type` (one link type per harness), `subsystem` (inside one subsystem). Default: the goals of the team in `config/proposal.json` (see below), else none (one harness per link, and per box connector that links share); `--goals ''` for none. |
| `--max-plugs N` | `propose` only: the most box connectors a harness may plug into, for the goal `plugs`. There is no default: the goal `plugs` without it gives code `2`. |
| `--per-model` | `propose` only: group the links of each model on their own. Default: the same harnesses for every model. |
| `--port LINK:BLOCK=CONNECTOR` | `propose` only: the box connector of a link at a block where HDS cannot tell it (`--port IF-1:PCDU=J2`); nothing after `=` for a connector to fill in. May be repeated. |
| `--together A,B` | `propose` only: keep the links `A` and `B` in one harness. May be repeated. |
| `--alone LINK` | `propose` only: keep a link in a harness of its own. May be repeated. |
| `--kind LINK=KIND` | `propose` only: the kind of the harness of a link to a block without models (an EGSE link, `--kind IF-11=TVAC`). May be repeated. |
| `--save-goals` | `propose` only: save the goals in their order and `--max-plugs` in `config/proposal.json` (the config folder of `--config`), as the goals of the team: this command without `--goals` and **Propose harnesses…** start from them. The old file stays as `config/proposal.json.bak`. |
| `--first-name NAME` | `propose` only: the name of the first proposed harness, such as `W101`; the others take the next numbers of its series, the ticked ones first, and a name of a file of the folder is skipped. A name with no number at its end, or one that a file of the folder has, gives code `2`. Default: the next free names of the series of each kind. |
| `--create` | `propose` only: write the proposed harnesses, each as `new-harness` writes one (never over a file). Without it, `propose` writes nothing. |
| `FILE` | `import-list` only: the `.ods` or `.csv` list, in the layout of `list --export`. |
| `--remove` | `import-list` only: remove the blocks and interfaces that the file does not list. Without it, they stay: an old copy of the list takes nothing away. |
| `--carry-renames` | `import-list` only: a block that the list renames and harness sidecars name (`mates_device`) is renamed, and those sidecars get the new name too, as `rename` does; the list names each sidecar value that changes, and the old sidecars are kept as `.bak` (the command line has no Undo). Without it, the list says `rename offered`, the old block stays and the code is `3`. |
| `--subsystem NAME` | `export` only: draw one subsystem with its partners instead of the whole diagram, as `system.blocks.NAME.svg` and `.png` (or `.pdf` with `--pdf`; in `NAME`, each character that is not a letter, a digit, `-` or `_` becomes `_`). The picture holds the subsystem with all it holds and, outside its frame, each block that has an interface with it, pale and with the name of its own subsystem; an interface between two of those blocks is left out. See [One subsystem with its partners](BLOCKS_FORMAT.md#one-subsystem-with-its-partners). A name that is not a subsystem of the diagram gives code `2`. |

`verify` gives code `1` while the diagram has an error, when a harness of the folder cannot be read, and when a harness that names the interfaces it implements (`harness.implements`) has a problem with one of them (an error finding: the interface is not in the diagram, the harness does not mate both blocks, its kind is not a model of both, or two harnesses of one kind implement it). An open interface (no harness yet) and the warnings give `0`; so does a folder with the diagram and no harness yet (the planning phase: every interface is open, `16 planned interfaces, 0 harnesses; 0 done and 16 open`). See [Harnesses against the diagram](BLOCKS_FORMAT.md#harnesses-against-the-diagram).

`check` gives code `1` while the diagram has an error, and `0` with warnings only. It prints one line for each problem, errors first, then a summary:

```
ERROR unknown-block IF-7: to: it names no block of the diagram.
WARNING no-models Star tracker: give the models of the device (FM, EM, QM, Flatsat); until then, no harness need per model is known.
system.blocks.yaml: 9 blocks, 4 subsystems, 10 interfaces; 1 error, 1 warning; library links checked
```

When a block or an interface names requirement IDs (`reqs`), the summary ends with `; requirement IDs checked`, or `; requirement IDs not checked (there is no config/requirements.csv)`.

The problems are in [The check](BLOCKS_FORMAT.md#the-check). `export` draws nothing while the diagram has an error: it lists the errors and gives code `1`. A file that cannot be read (bad YAML, an unknown key, a value of the wrong kind) gives code `1` and one message with the file, the line and the column.

`list` writes one row for each interface: `ID`, `From`, `From type`, `From subsystem`, `To`, `To type`, `To subsystem`, `Interface`, `Interface type`, `Harness per model`, `Requirements` (the requirement IDs of the interface) and `Notes`. *Harness per model* says which harnesses the interface needs: one for each model that both flight blocks have (for example `FM, EM`), or `one, of any kind` when one end is an EGSE, GSE or facility block. A block with no interface has a row with only its `From` cells and its own requirement IDs.

`verify` reads every `.yml` file of the folder (as `wires --project`) and compares the harnesses with the planned interfaces: a harness implements a planned interface when its end connectors mate the two blocks (`mates_device`) and name the interface (`interface`, compared without case, spaces, `-` and `_`). For each planned interface it prints the state per model, with the box connectors at both ends of a built link (`not given` when the sidecar has no `mates_connector`), then the findings and a summary:

```
IF-1  OBC - Payload: RS422 data nominal (data): FM: W101.yml (OBC J2 - Payload J1); EM: open
IF-12  Bench power supply - Chamber feedthrough: Bench power (power): any: open
WARNING not-planned OBC - PCDU: W001.yml has interface CAN bus between these blocks, which the block diagram does not plan: add the interface to the diagram, or correct the harness.
system.blocks.yaml: 16 planned interfaces, 4 harnesses; 1 done and 26 open; 1 findings
```

An open interface is work to do, not a fault: `verify` gives code `0` with open interfaces and findings, and `1` when the diagram has an error (it compares nothing then), or when a harness cannot be read. A folder with no `.yml` file yet lists every interface as open and gives `0` (before 6.44 it gave `1`). It writes nothing. The findings are in [Harnesses against the diagram](BLOCKS_FORMAT.md#harnesses-against-the-diagram).

`diff` reads `system.blocks.yaml` of the folder now and as it was at the Git revision `REV` (with the local `git show`, as `diff --rev`), and lists the title, the subsystems, the blocks and the interfaces that were added, removed or changed, field by field. A block or a subsystem is the same item when it has the same name, an interface when it has the same `id`; a block renamed with nothing else changed, whose interfaces now end on the new name, is one change `renamed: TRX -> TRX-A`, and an interface with only a new `id` is `renamed: IF-9 -> IF-17` (when two items would fit, they stay removed and added; see [Changes since a revision](BLOCKS_FORMAT.md)). The places on the canvas (`x`, `y`, `width`, `height`, `route`) are not compared: moving a box is not a change of the plan. A revision without the file has every item added, a folder without the file now every item removed; the output says so.

```
Block diagram changes in harnesses since v1
(canvas places and line routes are not compared)
Subsystems: 0 added, 0 removed, 0 changed
Blocks: 1 added, 0 removed, 1 changed
  added: Heater: type flight; models FM; subsystem Thermal
  changed: OBC
      models: FM, EM, Flatsat -> FM, EM, QM, Flatsat
Interfaces: 1 added, 0 removed, 1 changed
  changed: IF-2 (OBC - PCDU: RS422 data redundant)
      to: Payload -> PCDU
  added: IF-17 (PCDU - Heater: Heater power): from PCDU; to Heater; name Heater power; type power
```

`diff` gives code `0` when nothing changed, `1` for changes and `2` for wrong use, a revision that Git cannot give (or no Git, or a folder outside a repository), a diagram of either side that cannot be read, or no diagram now nor at the revision (as `harness-design-studio diff`). It writes nothing but the `--export` file. See [Changes since a revision](BLOCKS_FORMAT.md#changes-since-a-revision).

`rename` gives a block or a subsystem a new name (its interfaces and what it holds follow) and, with it, each `mates_device` that names it in the sidecars of the folder, so that the harnesses still implement their links, and its key in `devices` of `config/naming.json` (a JSON edit of that key only). It prints every value it changes first, one line each, then writes `system.blocks.yaml` and the sidecars, each with its `.bak` copy, all or nothing: when one file cannot be written (a write-protected file, a full disk), none is changed. It prints `wrote FILE (the old file is in FILE.bak)` for each file. Only those values change: the comments and the layout of a sidecar stay, and the harness `.yml` files never change. Only the sidecars of `DIR` itself are read, not subfolders; a sidecar that cannot be read is listed and left as it is. A name that the diagram has already, or no block or subsystem of the name `OLD`, gives code `1` and writes nothing.

```
harness-design-studio blocks rename OBC OBC-A
system.blocks.yaml: block OBC -> OBC-A
W001.meta.yaml: J1 mates_device OBC -> OBC-A
W004.meta.yaml: J2 mates_device OBC -> OBC-A
```

In the Workbench, type the new name in **Name** on the System tab: a window lists the same values, with **Change them too** and **Only here**. See [Rename a block, a connector or a harness](BLOCKS_FORMAT.md#rename-a-block-a-connector-or-a-harness).

`import-list` reads back a list that `list --export` (or **Export list…**) wrote and that was changed in a spreadsheet: the `.csv`, or the sheets *Interfaces*, *Block fields* and *Interface fields* of the `.ods`. Only that layout is read. It prints the changes first (as `diff` lists them, renamed blocks first, then the blocks and interfaces that the file does not list and that stay, then each row or cell that was not read, with its sheet and row), then writes `system.blocks.yaml` (the old file stays in `system.blocks.yaml.bak`). A new block name adds a block of the type of its row in its subsystem (a new subsystem is added too); a changed cell changes the type or subsystem of a block or the ends, name, type, requirement IDs, notes or own fields of an interface; a row without an `ID` adds an interface. A block is renamed only through rows that keep their `ID`, and not when sidecars name it (`mates_device`): `rename` does that. Unknown block types, interface types and field columns are reported, not added; *Harness per model* is worked out and not read. The rules are in [Import a changed list](BLOCKS_FORMAT.md#import-a-changed-list).

```
harness-design-studio blocks import-list inputs/blocks-list.csv
Import of blocks-list.csv into the block diagram: 3 added
added: RW2: type wheel; subsystem AOCS
added: IF-17 (PCDU - RW2: 28 V power wheel 2): from PCDU; to RW2; name 28 V power wheel 2; type power; reqs REQ-FS-010
added: IF-18 (ADCS - RW2: RS422 wheel 2 data): from ADCS; to RW2; name RS422 wheel 2 data; type data
models to fill in on the System tab: RW2
stays, not in the file (26): RW1, TRX, OBC, CAMERA, SAS, BOB, BATSIM, RF-TESTER and 18 more
```

`import-list` gives code `0`, `3` when a row or a cell of the file was not read (the rest is written), and `2` for a file that is not a list of that layout (also a `.csv` that is not UTF-8: save it as "CSV UTF-8"). There is one `.bak` level: when an import replaces the `.bak` of the change before, the line says so (`the .bak of the change before was replaced`). Give `--dry-run` first to read the changes without writing.

`new-harness` makes a new harness for each interface, each in its own file, the way **New harness…** of the System tab makes one: only its end connectors (the connectors of the library device of each block whose `interface` is the name of the interface, else one connector named after the block, to fill in, with one pin for each line of the link type, named after its line (`lines` in `config/types.json`; the lines of several links at one block add up, link after link; one unnamed pin when the type lists none; the connectors of a library device keep the pin names of the library); each mates the block: `mates_device` is the block name and the connector is `<block>_<connector>`, also for a block whose library device has another name), `harness.kind` and `harness.implements` in the sidecar, and no wire, cable or pin assignment. The connectors at the block where the link starts get `plan_side: near`, those at the block where it ends `plan_side: far`, so the plan, the connection overview and the Harness tab show the start on the left and the end on the right before the first wire. A file name is the next free name of the numbered series of the harnesses of the same kind in the folder (`W108`, `W109` after `W101` to `W107`; the series of all harnesses when none has the kind; `harness-1`, `harness-2` when no harness name ends in a number). An interface that a harness of the kind builds already is left out, and the line names that harness, so that no link gets a second harness by mistake. No file is ever overwritten: a name that a `.yml` or a `.meta.yaml` of the folder has is skipped. Every harness is made before the first file is written, so a problem writes nothing.

```
harness-design-studio blocks new-harness --not-built --model EM
IF-1 OBC - Payload (RS422 data nominal): left out, built by W004
wrote ./W008.yml (IF-2, kind EM)
wrote ./W009.yml (IF-3, kind EM)
```

`new-harness` gives code `0` (also when every link is built: `nothing to make`), `1` while the diagram has an error, and `2` for both or neither of `IF ...` and `--not-built`, an id that the diagram does not have, or a model that the project does not have. In the Workbench: **Diagram > New harnesses…** (see [Connect the dots](BLOCKS_FORMAT.md#connect-the-dots-status-and-new-harnesses)).

### Propose harnesses

`propose` proposes which of the links not built yet go together into one harness. You tick the goals that matter for your project and put them in order with `--goals`: an earlier goal counts more than all later goals together, so `--goals apart,fewest` never mixes power and signals to save a harness, and `--goals fewest,apart` does. There are no weights to tune. The goals are:

| Goal | Means |
|---|---|
| `fewest` | Fewest harnesses. |
| `apart` | Power and signals apart: no harness holds links of two categories that `config/segregation.json` keeps apart. The category of a link is the `category` of its interface type (`types category`), else the pin roles of its box connectors. Without a reviewed file the goal is `not checked` and the proposal says so. |
| `plugs` | At most `--max-plugs N` plugs (box connectors) per harness. HDS has no default for `N`. |
| `one-type` | One link type per harness (all CAN, all RS422). |
| `subsystem` | Inside one subsystem: no harness has links of two subsystems. |

Some rules hold whatever the goals are, and the proposal says when one of them puts links together: links that pass the same box connector of a device go into one harness (one plug per box connector, for the link types that `alone_on_box` of the types does not let share one); a harness is for one kind (model); the two links of a redundant pair never share a harness (unless the library puts both on one box connector, or on box connectors that other links chain together: then one plug per box connector wins, and the row names the connector and is not ticked, so that it is built only when you tick it after fixing the library or the ICD); a harness is one piece (its links share blocks); links that a harness builds already are left as they are and listed as built.

HDS knows the box connector of a link at a block when exactly one connector of the library device of the block has the name of the link in its `interface`. Otherwise it does not guess: the link is listed under *To choose* with the connectors of the device, each with what the library names it for (`J5: CAN bus`, `J4: 28 V power camera (named for IF-5)`, `J2: 28 V power OBC, 28 V power TRX (named for IF-1, IF-2)`), and until you choose one with `--port`, its end is a connector to fill in, one per link, which counts as one plug each. A connector that several links share (PCDU J2 that feeds the OBC and the TRX) is found by name when its `interface` lists the names of all of them (`[28 V power OBC, 28 V power TRX]`); otherwise it is chosen per link.

**The goals of the team.** A team ranks once: `config/proposal.json` holds the goals in their order and the most plugs, such as `{"goals": ["apart", "one-type", "plugs", "fewest"], "max_plugs": 4}` (the flatsat example's file). Like the other config files, it may also hold `_sources`, an object of key to text that says where a value comes from (`{"goals": "team meeting 2026-11"}`): HDS reads it, keeps it when the goals are saved, and does not use it. In the panel, **Source of the team goals** writes it for the goals and the most plugs with **Save for team** (empty: the sources of the file stay). `propose` without `--goals` takes them and says so first (`The goals of config/proposal.json (the team's order); --goals for others.`), and **Propose harnesses…** starts with them ticked. `--save-goals` (or **Save for team** in the panel) writes the file. A team standard takes it along. A file that cannot be read gives code `1` with the reason when the goals would come from it; with `--goals` it is not needed, so it gives a warning and the proposal (and `--save-goals --goals …` replaces it). The panel then starts with no goal ticked, says why, and keeps **Save for team** off until the file is corrected or deleted. `--save-goals` writes only when every other option is right, and says what it replaced; **Save for team** asks before other goals replace those of the team (No is the default), and the line under the goals says when the goals ticked are not those of the team. `hds schema` writes `hds-config-proposal.schema.json` for an editor. A folder without the file works as before: no goal is ticked.

In a folder `flatsat` with only the block diagram, `config/` and `library/` of the flatsat example (no harness built yet):

```
harness-design-studio blocks propose flatsat --goals fewest,apart --model Flatsat
Fewest harnesses first, then power and signals apart (the same harnesses for every model).
harness-1  Flatsat  IF-1, IF-2, IF-3, IF-4, IF-5, IF-6, IF-7, IF-8, IF-9, IF-10
    plugs (18): PCDU J2, OBC J1, TRX J1, PCDU J3, ADCS J1, RW1 J1, PCDU J4, CAMERA J1, ...
    together: IF-1 and IF-2 both pass PCDU J2 (one plug per box connector)
    ...
    note: mixes power (IF-1, IF-2, IF-3) and signal (IF-6, IF-7, IF-8)
...
Score: 1 harness; Power and signals apart: not met (1 harness mixes categories that the project keeps apart; 25 pairs of links of categories kept apart)
    Power and signals apart: meeting it costs 1 more harness, and Fewest harnesses comes first.
```

A link to test equipment (a block without models) gets the kind of the bench harnesses of the folder, else the project's own harness kind that is no model (such as `Bench`); with neither, its harness is not ticked until you give `--kind`. The score says for each goal after the first whether it is met (*met as far as known* while box connectors are to choose), *not checked* with the reason when the project cannot judge it (no reviewed `config/segregation.json`), and when it is not met, how many harnesses break it and how far: the plugs over the limit for *At most N plugs*, the link types more than one per harness for *One link type per harness*, and the pairs of links in one harness whose categories the project keeps apart for *Power and signals apart* (so a harness 12 plugs over the limit does not read the same as one that is 1 over; `--json` gives this number as `breach` next to `value`, the number of harnesses), what meeting it would cost (the proposal worked out with that goal first) or why it cannot be met (a box connector that three devices share cannot have 2 plugs). With the box connectors of the PCDU chosen and `--goals apart,one-type,plugs,fewest --max-plugs 4`, the flatsat example gets its seven harnesses W101 to W107.

`--create` writes each proposed harness the way `new-harness` writes one: its end connectors (a connector to fill in where the box connector is not known), `harness.kind` and `harness.implements`, and no wire (CLAUDE.md rule 1). The names are the next free names of the series of the kind; no file is overwritten. `--json` gives the proposal as JSON (`goals`, `max_plugs`, `same_for_models`, `model`, `harnesses`, `to_choose`, `built`, `left_out`, `score`, `notes`). `propose` gives code `0`, `1` while the diagram has an error, and `2` for an unknown goal, `plugs` without `--max-plugs`, an unknown model or link, a model no block is planned for, a `--port` with a connector the library device does not have or a block the link does not go to, a `--kind` for a link between blocks with models or a kind the project does not have, or a `--together` of two links that need harnesses of different kinds. To keep a proposal for the review, write its text to a file (`blocks propose flatsat --goals apart,fewest > proposal.txt`); **Export…** of the Workbench writes the same text after three lines that name the folder, the program and the day, and the harnesses created from it. In the Workbench: **Diagram > Propose harnesses…**, a panel beside the canvas (see [Propose harnesses](BLOCKS_FORMAT.md#propose-harnesses)).

The drawing uses the places of the blocks and subsystems in the file when every block and subsystem has one. Otherwise the command places them: each subsystem is a frame around what it holds, in rows. Each block type has its colour, and each interface type its colour and line pattern; a legend below the drawing names them. Several interfaces between two blocks are drawn side by side, each with its name. The same file always gives the same SVG and PNG bytes. The command uses the Inter font that ships with the program, so the drawing does not depend on the fonts of the computer and draws umlauts, `µ`, Greek and Cyrillic letters as they are.

After an `export` of the whole diagram, the command prints a notice for each line that passes behind a block because no way around was found (`notice: IF-1 passes behind E at 475, 205: it reads as a link to E. No way around was found; move a block (blocks that touch leave none) or a bend point.`), and for two lines through bend points of the file that share a track (`notice: IF-1 and IF-2 share a line at …: they read as one link. Move a block or a bend point.`). The notices do not change the code. `check` warns `blocks-touch` for blocks that touch and `blocks-one-place` for two blocks on the very same place (see [The check](BLOCKS_FORMAT.md#the-check)).

## harness-design-studio rename-connector

```
harness-design-studio rename-connector HARNESS OLD NEW [--only-here] [--dry-run]
```

Gives the connector `OLD` of the harness `HARNESS` (a `.yml` file) the name `NEW`, in the `.yml` and in its sidecar (its pins, layout and waivers follow), and with it each `mates_connector: OLD` of the other sidecars of the same folder that names this harness in `mates_harness` (the other half of an inline pair). It prints every value it changes first, one line each, then writes the files, each with its `.bak` copy. The partner sidecars change only in those values (comments and layout stay); their `.yml` files never change.

| Option | Meaning |
| --- | --- |
| `harness` | `HARNESS`: the harness `.yml` file. |
| `old`, `new` | `OLD`, `NEW`: the name of the connector now, and its new name. A connector that the harness does not have gives code `2`; a name that the harness has already gives code `1`, also one that differs from a name of the harness only in case (`sas_out` beside `SAS_OUT`; the message names the one that is there). A new name that only changes the case of `OLD` (`SJ1` to `sj1`) is fine. |
| `--only-here` | Rename in this harness only; the other sidecars keep the old name (`drc --project` then reports the pair as `inline-pair`). |
| `--dry-run` | Print what would change and write nothing. |

```
harness-design-studio rename-connector W010.yml P5 P6
W010.yml: connector P5 -> P6
W011.meta.yaml: J5 mates_connector P5 -> P6
```

In the Workbench, type the new name in **Name** in the Inspector: when another sidecar names the connector, a window lists it, with **Change them too** and **Only here**; the other sidecar follows when you save the harness. See [Rename a block, a connector or a harness](BLOCKS_FORMAT.md#rename-a-block-a-connector-or-a-harness).

## harness-design-studio rename-signal

```
harness-design-studio rename-signal OLD NEW --project DIR [--dry-run]
```

Renames a signal in every harness of a folder, for example after an ICD revision renames `VBAT` to `+28V_BAT`. In HDS a signal is the pin label of a connector pin (WireViz `pinlabels`) and the wire label (WireViz `wirelabels`) where one is written. Renamed by hand, harness by harness, one harness of a chain is easily missed; the chain then has two names, and [the signal search](#a-signal-in-every-harness), the mate sheets and the bench see two signals. The command lists every place first.

| Option | Meaning |
| --- | --- |
| `old`, `new` | `OLD`: the signal now, the whole label, case and all. Only a pin label or wire label that is exactly `OLD` changes; there is no pattern rename (`VBAT*`). `NEW`: its new name. |
| `--project DIR` | The folder of the harnesses (its `.yml` files, not its subfolders). This option is necessary. |
| `--dry-run` | List the places and write nothing. |

The list has, in this order:

- For each harness that holds `OLD`, one line per label that changes, for example `connector BATSIM_OUT pin 1: pin label +BAT -> +28V_BAT` or `cable W1 wire 2: wire label +BAT -> +28V_BAT`. A harness whose label words cannot be changed in place is marked `(written again in the HDS layout: ...)` (see below).
- `already a signal of other harnesses (they become one signal with these places)`: each label of a harness that does not hold `OLD` and already names `NEW` (case ignored). The rename goes ahead, since joining a chain under one name is what it is for (W101 `VBAT`, W102 `+28V_BAT`), but check each place: renaming `+28V_OBC` to `+28V_ADCS` would make the OBC feed and the ADCS feed of W102 one signal for the signal search, the mate sheets and the bench. The summary names these harnesses too.
- `other case beside the old name, not changed`: a label that differs from `OLD` only in case (`Vbat` beside `VBAT`) in a harness that is renamed. A search-and-replace would take it; the rename leaves it, and it stays a signal of its own. To make it the same signal, change that label in the Inspector.
- `other case in other harnesses, not changed`: such a label in a harness that does not hold `OLD`. Rename it by itself if it is the same signal.
- `named elsewhere, not changed`: what else names the signal. A config file of the project (`config/` and its kind folders): `emc.json` `shielded_signals` and `naming.json` `signal_map` that name `OLD`, and a pattern of `colours.json` `signal_colours`, `naming.json` `role_map` or `plan.json` `label_not_connected` that matches one name and not the other (`config/naming.json role_map pattern V* matches VBAT, not +28V_BAT: check it there`). A line of an interface type of `types.json` (`lines`) that the wires named `OLD` carry and those named `NEW` do not, matched as the link check matches it (`config/types.json interface type can lines name CAN_H: change it there too, or the links of that type warn link-line-missing`). A library entry that gives a renamed pin the label `OLD` (the rule library-drift warns for that connector until the entry has the new name). A sidecar pin `function` that is `OLD`. A label `OLD` of a template outside `connectors` and `cables` (an anchored `templates:` entry) that no connector or cable takes (`W105: templates pin label VBAT (line 5): change it there too`). These are not changed: a config file and the library are often a team standard, so change them there.
- A summary, for example `+BAT -> +28V_BAT: 4 labels in 2 harnesses`, with `; +28V_BAT is already a signal of W204`, `; 1 case twin not changed` and `; 1 harness cannot be read` when there are.

Nothing is renamed, and the code is `1`, when:

- `OLD` is the label of no pin and no wire of the folder;
- `NEW` is already a signal (case ignored, as the signal search finds it) of a harness that holds `OLD`: a rename would join two signals of one harness into one. The message names each place. If they are one signal, change those labels in the Inspector; else choose another name. `NEW` in a harness that does not hold `OLD` is listed (see above) and does not stop the rename;
- WireViz would refuse the new name (`s` as a wire label of a shielded cable);
- `NEW` holds `&`, `<` or `>` that Graphviz cannot draw (`RTN & GND`; the code is `2`, as for a name that cannot be used): write `and` for `&`, or `&amp;`, which draws as `&`;
- a harness that changes cannot be written. All harnesses are written or none.

Without `--dry-run`, every harness that changes is written as one step: its `.yml` only (the sidecar stays as it is), each old file kept as `.bak`, and the command prints `wrote W202.yml (the old file kept as .bak)`. Each harness is read again first; when one changed since the list, or a disk error stops a file, no file changes. Only the label words change in the file text: anchors, connection ranges such as `[1-3]`, flow style, quotes and comments stay as they are, so that `git diff` shows the labels alone. A label written once in an anchored template changes once, for each connector that takes it. A new name that YAML would read as something else (`NO`, `010`) is written in quotes. Where a word cannot be changed in place (a label written as a block text), the harness is written again in the HDS layout and the list says so; a word of that file that YAML reads as something else then stays as the file wrote it, in quotes (see the rule `yaml-reads-as`). A harness that cannot be read is named on the standard error stream and is not renamed; the others are, and the code is `1`.

```
harness-design-studio rename-signal +BAT +28V_BAT --project flatsat --dry-run
W202: would change:
  connector BATSIM_OUT pin 1: pin label +BAT -> +28V_BAT
  connector BOB_J1 pin 1: pin label +BAT -> +28V_BAT
W203: would change:
  connector BOB_J2 pin 1: pin label +BAT -> +28V_BAT
  connector PCDU_J8 pin 1: pin label +BAT -> +28V_BAT
named elsewhere, not changed:
  library entry BATSIM gives pin 1 the label +BAT: the rule library-drift warns for W202 BATSIM_OUT until the entry has the new name; change it there too
  ...
+BAT -> +28V_BAT: 4 labels in 2 harnesses
--dry-run: nothing written
```

The code is `0` when every harness was written (or with `--dry-run` listed), `1` as above, and `2` for wrong use (a folder that does not exist, an empty name, a name with a line break, `NEW` the same as `OLD`).

In the Workbench, **Edit > Rename signal…** does the same for the project of the open harness (or of the System tab). The selected pin or wire gives the old name (a row of **Edit > Go to…** for a signal selects its wire). **List places** (or Enter in a field) shows the list, with the renamed harnesses whose plan holds test results (`With a filled-in plan: W104. Their tests of this signal become renamed (same pins), not tests to repeat.`, see [the retest list](#the-tests-to-repeat-after-a-change)); **Rename** is greyed until the list is of the names typed and the rename can go ahead. Rename reads the project again and writes nothing when the list would differ. The open harness changes in the Workbench in one undo step (saved when it was saved before). Ctrl+Z then takes back the open harness only: the other harnesses are written, each with its `.bak`. The outcome line and the undo step say so (`Undone: Rename signal GND to SIG_GND in W104 only (W105, W106, W204, W205, … still have SIG_GND)`); to take the whole rename back, rename the new name to the old one. When the open harness is left unsaved, the question at Close names the rename, since Discard would leave the old name in that harness alone.

## harness-design-studio types

```
harness-design-studio types list [DIR] [--config DIR] [--json]
harness-design-studio types add SECTION KEY [DIR] [--name TEXT] [--models] [--not-crimped] [--icon PICTURE] [--colours CODES] [--source TEXT] [--alone-on-box] [--config DIR] [--dry-run]
harness-design-studio types picture KEY PICTURE [DIR] [--config DIR] [--dry-run]
harness-design-studio types rename SECTION OLD NEW [DIR] [--config DIR] [--dry-run]
harness-design-studio types remove SECTION KEY [DIR] [--replace-with NAME] [--config DIR] [--dry-run]
harness-design-studio types lines KEY LINES [DIR] [--config DIR] [--dry-run]
harness-design-studio types shield KEY overall|pairs|none [DIR] [--config DIR] [--dry-run]
harness-design-studio types category KEY CATEGORY|none [DIR] [--config DIR] [--dry-run]
harness-design-studio types code KEY COLOURS [DIR] [--source TEXT] [--config DIR] [--dry-run]
harness-design-studio types joint-prefix PREFIX [DIR] [--config DIR] [--dry-run]
harness-design-studio types splice-prefix PREFIX [DIR] [--config DIR] [--dry-run]
harness-design-studio types kind-alone KIND yes|no [DIR] [--config DIR] [--dry-run]
harness-design-studio types field SECTION KEY NAME [DIR] [--unit UNIT] [--number | --text] [--sum | --no-sum] [--all-types] [--config DIR] [--dry-run]
harness-design-studio types field-rename SECTION KEY OLD NEW [DIR] [--all-types] [--config DIR] [--dry-run]
harness-design-studio types field-remove SECTION KEY NAME [DIR] [--drop-values] [--config DIR] [--dry-run]
```

Lists, adds, renames and removes the block types, models, interface types, harness kinds, pin terminations and pigtail colour codes of a project. The shipped names (`flight`, `egse`, `gse`, `facility`; `FM`, `EM`, `QM`, `Flatsat`; `data`, `power`, `discrete`, `analog`, `rf`, `other`; `TVAC`; `crimp`, `solder`; `MIL-STD-681`, `MIL-DTL-83513/3`) are defaults: the project adds its own in `config/types.json` (see [Your own types](BLOCKS_FORMAT.md#your-own-types)). A rename or a removal goes through every file of the project folder that uses the name: `config/types.json`, `system.blocks.yaml`, the `harness.kind`, the pin `termination` and the connector `pigtail` values of each sidecar, the kind folder `config/kinds/<KIND>/` and, for a pin termination, its reference in `config/workmanship.json` (and in the `workmanship.json` of each kind folder; its `_sources` line follows it; on a merge the reference of the other name stays and the line says what was dropped). The command prints what it changes, one line each. `types add` and `types rename` refuse a new name that equals another one of the section apart from case (`fm` beside `FM`; models and harness kinds count as one list), since names are compared exactly; the Types window refuses it too. A `types.json` that holds such a pair already still opens.

| Option | Meaning |
| --- | --- |
| `action` | `list`: the shipped names and those of `config/types.json`, with the picture of each block type and the pictures of the tool. `add`: a new name. `picture`: give the block type `KEY` the picture `PICTURE` (see [Pictures of block types](BLOCKS_FORMAT.md#pictures-of-block-types)). `rename`: a new name for an old one, everywhere (onto a name that is already there, the two become one). `remove`: take a name out (a shipped one is hidden). `lines`: set the lines that every link of the interface type `KEY` must carry (see [Lines a link must carry](BLOCKS_FORMAT.md#lines-a-link-must-carry)). `shield`: set the shield that every link of the interface type `KEY` must have: `overall` (each cable of its wires has a shield), `pairs` (each twisted group of its wires runs in a shielded cable) or `none` (not checked; the key is taken out); the rule `interface-shield-missing` of each harness that builds such a link warns when it is missing (see [A shield a link must have](BLOCKS_FORMAT.md#a-shield-a-link-must-have)); `list` prints `; shield overall` after the type. `category`: set the category of the links of the interface type `KEY`, as `config/segregation.json` `category_pairs_to_separate` names it (`power`, `signal`), or `none` (not said; the key is taken out): **Propose harnesses…** and `blocks propose` keep the categories apart by it (see [Propose harnesses](BLOCKS_FORMAT.md#propose-harnesses)); `list` prints `; category power` after the type. An interface type that the project does not have gives code `2`. `field`: add the own field `NAME` to the block type or interface type `KEY`, or change its unit, kind or sum (see [Your own fields](BLOCKS_FORMAT.md#your-own-fields)). `field-rename`: a new name for a field; the values in `system.blocks.yaml` follow. `field-remove`: take a field out. `code`: set the colours of the pigtail colour code `KEY`, pin 1 first (a new name adds the code; see [Pigtail colour codes](META_FORMAT.md#pigtail-colour-codes)). `joint-prefix`: set the first letters of the name of a new solder joint (`SJ` names the next joints `SJ1`, `SJ2`, …; `S` is the shipped one); the joints of the harnesses keep their names. `list` prints it as `Joint name prefix: SJ`. `splice-prefix`: the same for a new splice (**Insert > Add splice**, **Split wire at a splice**: `SP` names the next splices `SP1`, `SP2`, …); `list` prints `Splice name prefix: SP`. `kind-alone`: say whether the harnesses of the kind `KIND` take a box connector alone (`yes`: two of them on one box connector give the warning `box-connector-shared`; `no`: they are not counted); the default is `yes` for a model and `no` for another kind, and only a value that differs from it is written (`alone_on_box`, see [Your own types](BLOCKS_FORMAT.md#your-own-types)); `list` prints `; takes a box connector alone` after each such kind. A kind that the project does not have gives code `2` with the kinds it has. A prefix that differs only in case from the prefix before or from the other prefix (`sj` over `SJ`) is set, with a warning on the error output (code `0`): a new joint or splice takes a number that is free in either case, so `sj` beside `SJ1` and `SJ2` gives `sj3`, but labels read in capitals show `sj3` and `SJ3` alike. |
| `PREFIX` (`joint-prefix`, `splice-prefix`) | A letter first, then letters, digits, `_`, `+` or `-`, and no digit at the end (`SJ1` would make `SJ12` read as joint 12): anything else gives code `2`. |
| `SECTION` | `block_types`, `models`, `interface_types`, `harness_kinds`, `terminations` or `colour_codes`. |
| `KEY`, `OLD`, `NEW` | The name as the files write it (`type: lab`, `models: [PFM]`, `harness.kind: Vibration`, `termination: IDC`). |
| `DIR` | The project folder: the harnesses and `system.blocks.yaml`. Default: the current folder. |
| `--config DIR` | The config folder with `types.json` and `kinds/`. Default: the folder `config` in the project folder. |
| `--json` | `list`: the names as JSON (each with `key`, `name`, `shipped`, `hidden`; block types with `models`, `icon` and `fields`, harness kinds with `alone_on_box`, interface types with `fields`, `lines`, `shield` and `category` (`null` for none), terminations with `crimped`, pigtail colour codes with `colours` and `source`), `joint_prefix`, `splice_prefix`, `own`, the content of `config/types.json`, and `pictures`, the pictures of the tool. |
| `--name TEXT` | `add`: the text a person reads (default: the key). |
| `--models` | `add` of a block type: its blocks have models (one harness per common model, as a flight unit). Without it, the type serves every model. |
| `--colours CODES`, `COLOURS` | `add` of a pigtail colour code (needed there, refused for another section), and `code`: the WireViz colour code of each pin, pin 1 first, with spaces or commas between them: `'BK BN RD WHBK'` (`WHBK` is white with a black stripe). A colour that WireViz does not know is refused (code `2`) with its pin. |
| `--source TEXT` | `add` of a pigtail colour code, and `code`: where the code comes from (a standard, a data sheet). |
| `--alone-on-box` | `add` of a harness kind: its harnesses take a box connector alone (as `kind-alone KIND yes`). |
| `--not-crimped` | `add` of a pin termination: it needs no crimp tool (as `solder`); the harness plan leaves its crimp tool empty. Without it, a termination is crimped. |
| `--icon PICTURE`, `PICTURE` | The picture of a block type: a picture of the tool (`reaction_wheel`, `test_rack` …; `types list` shows them), the file name of an SVG picture in `config/icons/` (`pcdu.svg`), or the path of an SVG file, which is checked and copied into `config/icons/` (a different file of the same name there is never replaced). `none` takes the picture away (`picture` only). |
| `LINES` (`lines`) | The line names with commas between them, as your team names them: `'TX+, TX-, RX+, RX-, GND'`. `''` takes the lines away (the type is then not checked). A name twice (case left out) is refused (code `2`). |
| `NAME` (`field`, `field-remove`) | The name of the own field, as `system.blocks.yaml` writes it under `fields:` (`Part number`, `Power`). `field`, `field-rename` and `field-remove` take only `block_types` and `interface_types` as `SECTION`. |
| `--unit UNIT` | `field`: the unit of the value (`W`, `kg`, `Mbit/s`); `''` takes it away. |
| `--number`, `--text` | `field`: the field holds a number, or a text (the default for a new field). |
| `--sum`, `--no-sum` | `field`: a number field that the outputs add up (`--sum` makes it a number field), or no longer: that of a block type per subsystem, that of an interface type over the links of each block (`blocks list`: *Link sums*, JSON `link_sums`). |
| `--all-types` | `field`, `field-rename`: change or rename the field of that name of every other type of `SECTION` too. Without it only the type `KEY` changes, and the command names the other types that have a field of that name (they keep theirs). |
| `--drop-values` | `field-remove`: the values of the field in `system.blocks.yaml` go too. A field that holds values is not removed without it (code `1`, with the blocks or interfaces that hold one). |
| `--replace-with NAME` | `remove`: the name that takes the place of the removed one in every file. A name that a file still uses is not removed without it (code `1`, with the files that use it). |
| `--dry-run` | Print what would change and write nothing. |

```
harness-design-studio types rename models FM PFM
config/types.json: written
system.blocks.yaml: 3 items changed
W001.meta.yaml: harness.kind FM -> PFM
config/kinds/FM/ -> config/kinds/PFM/
```

`field` converts no value: a change of the unit or the kind prints each value whose meaning changes, kept as typed (`Unit of Power (pcdu): W -> kW. 1 block holds a value, kept as typed: PCDU 6.5`).

The harness `.yml` files never change: WireViz holds none of these names. Each file is written with its `.bak` copy. Another project folder that uses the same config folder keeps the old name; the command says so. In the Workbench: **Design > Types of the project…**, the same entry is in the **Diagram** menu while the System tab shows.

## harness-design-studio standard

```
harness-design-studio standard list [--standards DIR] [--json]
harness-design-studio standard save NAME [--config DIR] [--version TEXT] [--description TEXT] [--replace] [--standards DIR] [--dry-run]
harness-design-studio standard apply NAME [--config DIR] [--replace] [--standards DIR] [--dry-run]
```

Saves the config folder of a project as a team standard, lists the standards, and applies one to a config folder, so that a team or a company starts each project from its own settings. A standard is a folder `<standards folder>/<NAME>/` with the team-wide files of a config folder, as they are: the config files (`derating.json` to `colours.json`), `types.json` (the own block types, models, interface types, harness kinds and pin terminations), `proposal.json` (the ranked goals of Propose harnesses), the pictures of the block types in `icons/`, `library.json`, the kind folders `kinds/<KIND>/` and the connector library when `library.json` names a folder inside the config folder. `requirements.csv` is left out: the requirements belong to one project. A file `standard.json` names the standard (`format`, `name`, `version`, `description`, `saved_on`, `saved_with`).

| Option | Meaning |
| --- | --- |
| `action` | `list`: the standards of the standards folder. `save`: save the config folder as the standard `NAME`. `apply`: copy the standard `NAME` into the config folder. |
| `NAME` | The name of the standard: also its folder name, so it has none of `/ \ : * ? " < > |`. |
| `--standards DIR` | The standards folder: a folder on a shared drive or a Git working copy of the team. Default: the environment variable `HDS_STANDARDS`, else the folder `standards` of the user's settings folder (`~/.config/harness-design-studio` on Linux, `%APPDATA%\harness-design-studio` on Windows). |
| `--config DIR` | The config folder of the project. Default: `config` in the current folder. `apply` makes it when it does not exist (a new project). |
| `--version TEXT` | `save`: a version text of the standard, such as `2` or `2026-12`. |
| `--description TEXT` | `save`: what the standard is for. |
| `--replace` | `save`: replace a standard of the same name (without it, code `1`). `apply`: also replace the files of the config folder that differ from the standard; each keeps its `.bak`. |
| `--json` | `list`: the standards as JSON (`folder`, and `standards` with `name`, `version`, `description`, `saved_on`, `saved_with`). |
| `--dry-run` | Print what would be written and write nothing. |

`save` checks the config folder first and saves nothing when a file does not read (code `1`). `apply` adds each file of the standard that the config folder lacks. A file that the folder has and that differs stays as it is, because the project may have changed it on purpose: the command prints `kept` for it (`differs`, `differs (the project's own file)` for a file it kept before, or `changed in this project since the standard was applied`), and `--replace` takes the standard's file. When the standard's `types.json` differs and lacks names that the project still uses (a harness kind of a sidecar, a pin termination, a block type of the diagram), `apply` names them, one line per kind of name with where each is used (`types.json: the standard's file has no termination ferrule (5 pins in 2 sidecars), still used; replacing the file makes them unknown to Check (rename them first in Design > Types)`), before the replace and at it. When the standard's `library.json` names a library outside the config folder that is not there, `apply` prints a note that names the folder. The config folder then gets its own `standard.json`, with the name and version of the standard and the hash of each file it took; the next `apply` uses it to tell which files the project changed since. The command checks the config folder after it wrote it.

**A team with two versions of HDS.** A later version may save more files in a standard (6.41 added `proposal.json`). `save --replace` keeps each file of the old standard that this version does not know and prints `kept from the old standard (this version of HDS does not know the file; a newer one may have saved it)` for it; it names each known file that the new save leaves out (`removed (not in the config folder)`), and prints a note when the old standard was saved with a newer HDS. `apply` prints `not taken (… update HDS on this PC to take it)` for such a file, and a note when the standard was saved before standards held the team goals (`saved with HDS 6.40.1, which does not save the team goals of Propose harnesses (proposal.json)`). Update every seat before anyone saves or applies a team standard.

```
harness-design-studio standard save "ACME flight" --config config --version 2
ACME flight/derating.json
ACME flight/types.json
ACME flight/standard.json
harness-design-studio standard apply "ACME flight" --config ../new-project/config
derating.json: new
types.json: new
standard.json: records the standard ACME flight
```

In the Workbench: **Design > Team standards…**. Nothing is fetched from a network: a shared standards folder is a folder that the computer already reaches.

## harness-design-studio gui

```
harness-design-studio gui [file]
```

Opens the Workbench. The Workbench starts with an empty harness. If you give `file` (a WireViz `.yml` file, or the block diagram `system.blocks.yaml` of a project, which opens on the System tab), it opens that file. `harness-design-studio-gui [file]` (short: `hds-gui`) does the same.

The Workbench needs the Qt binding (`pip install ".[gui]"`). Without it, the command prints a message and gives code `2`. See [Getting started](GETTING_STARTED.md).
