# The requirements of 5.3.0 on the WireViz core

This page maps the 187 requirements of Harness Design Studio 5.3.0 onto the new tool (WireViz core, `src/hds`). The full table is [`requirements_5.3_map.csv`](requirements_5.3_map.csv): the requirement, its status, the evidence (files and tests of this repository) and a note. `tests/test_requirements_map.py` checks that each evidence file and test exists. The 8 architecture rules of the repository win on a conflict.

## Counts

| Status | Count | Meaning |
| --- | --- | --- |
| `met` | 110 | The new tool satisfies it. Tests or files show it. |
| `met-wireviz-way` | 40 | The intent is satisfied: the WireViz YAML is the model, the sidecar holds the extra data. |
| `gap-fits` | 0 | Not satisfied yet. It can be built within the 8 rules. |
| `not-on-core` | 24 | It cannot be met without breaking a rule. |
| `not-applicable` | 13 | It refers to old-program internals with no counterpart. |
| Total | 187 | |

Size: S small, M medium, L large. The size of a package is the sum of its items.

## Proposed work packages (gap-fits)

### WP-A File safety and robustness (size M)

Requirements: INTEGRITY-01 (S), ATOMIC-01 (S), LOCK-01 (S), LOC-01 (S), SOAK-01 (S), M7-02 (S), FUZZ-01 (S), JOURNAL-01 (M).

Check that each sidecar key names an object of the .yml. Save through a temporary file and keep one backup. Detect a second open and a change on disk. Give the line and column of each file error. Add soak and fuzz tests. Add an autosave copy that the Workbench offers when you open the file.

**Done in 6.2.0** (all eight requirements are met; see the R-FILE rows of `docs/traceability.csv`).

### WP-B Output provenance (size M)

**Done in 6.2.0** (all four requirements are met).

Requirements: OUT-01 (S), PROV-01 (S), OUT-02 (S), OUT-04 (M).

Write the versions and the input hashes into the plan and the rule report. Write a provenance file at export. Add golden outputs for three fixtures. Add `export --check` for stale outputs.

### WP-C Harness plan extensions (size L)

Requirements: OUT-06 (M), OUT-07 (S), OUT-10 (S), OUT-11 (S), OUT-13 (S), OUT-14 (S), OUT-15 (S), OUT-16 (M), WIRE-06 (S), PIN-03 (S), LABEL-01 (S), LABEL-02 (S).

Add the sheets Start here, Cut list, Labels and Review to the .ods plan. Show strip lengths, contact parts, crimp tools and open ends. Add a Done column, length notes and page breaks. Extend the verifier for each change.

**Done in 6.3.0** (ten of the twelve requirements are met; see the R-PLAN rows of `docs/traceability.csv`). Two rows stay `gap-fits`: REQ-OUT-16 has the Review sheet but no release entry and no checklist ticks (rule 7); REQ-LABEL-01 has the connector label and the Labels sheet but no label of the harness itself.

**Done in 6.6.0**: REQ-LABEL-01 is met: the strict sidecar field `harness.label` is printed in the first row of the Labels sheet and checked by the verifier (the Workbench edit is left for later; the sidecar file holds it). REQ-OUT-16 stays `gap-fits` (rule 7).

**Done in 6.7.0**: the Inspector shows the field **Harness label** when nothing is selected. Each change is one undo step, and an empty field removes `harness.label` from the sidecar file.

**Closed after 6.9.0**: REQ-OUT-16 is `not-on-core` (rule 7). Its release entry and checklist ticks are a release journal, like REQ-CC-11 and REQ-GUI-31. The Review sheet keeps the findings, the open values and the sources.

### WP-D Design rule extensions (size L)

Requirements: CHECK-01 (S), DRC-02 (S), DRC-05 (M), WIRE-04 (S), WIRE-09 (S), WIRE-10 (S), NUM-01 (M), STD-01 (S), STD-04 (M), OUT-17 (S), LIB-08 (S).

Add a 'how to fix' text to each rule. Add the mate rules link-signal-mismatch, link-unpaired and link-power-return, and the rules pin-shared, voltage-drop and net current balance. Add depth and shield-place checks. Add the sidecar fields emc_class and the connector check record. Control the requirement IDs of the rules.

**Done in 6.3.0** (CHECK-01, DRC-02, WIRE-04, WIRE-10, NUM-01, STD-01 and OUT-17 are met; DRC-05 and LIB-08 are met the WireViz way: pin mates and the sidecar connector record. Open: WIRE-09 needs the depth taken off the cut length, and STD-04 the EMC class on the labels; both belong to WP-C. See the R-DRC rows of `docs/traceability.csv`).

**Done in 6.6.0**: WIRE-09 and STD-04 are met. The Cut list has the column *Cut length (rear to rear)*: the length less `depth_mm` at each face end, with exact decimals, and a note line. The Labels sheet has the column *EMC class* only when a wire has a class.

### WP-E Connector row layout (size M)

Requirements: PIN-05 (M), PIN-06 (M), PIN-07 (S), OUT-12 (S).

Add an optional sidecar field `rows` for a connector. Check it. Let power-return-adjacent use the face. Show a Pin row column in the plan and the wire list.

**Done in 6.3.0** (all four requirements are met; see the R-ROWS rows of `docs/traceability.csv`).

### WP-F Workbench editing (size L)

Requirements: GUI-01 (S), GUI-03 (S), GUI-04 (M), GUI-05 (S), GUI-11 (M), GUI-19 (S), GUI-29 (S), HARN-02 (S), WIRE-05 (S), WIRE-07 (S), DRC-04 (S), VCS-01 (S).

Add find, read-only open, Open example, a recent-files list and a canvas filter. Add a part picker, delete pin, cable and shield editing, and 'Connect by signal names'. Add Show in the Check window, the (auto) pin role and the last Git author.

**Done in 6.5.0** (eleven of the twelve requirements are met; see the R-GUI-03 to R-GUI-10 rows of `docs/traceability.csv`). REQ-GUI-19 stays `gap-fits`: the codebase takes only the pin direction from a signal name, and the Inspector shows it as (auto) and writes it only when the person chooses it. A pin role taken from a name would be an invented value (rule 5).

**Done after 6.9.0**: REQ-GUI-19 is met. The optional strict key `role_map` of `config/naming.json` maps signal-name patterns to pin roles. The tool ships no mapping (rule 5). For a pin with no stated role, the Inspector and the Role column of the pin table show the role of the reviewed map as `return (auto)` (since HF10-09: `return? (proposed, not stated)`). It is not written, and the rules read only a stated role. See the R-CFG-07 and R-CFG-08 rows of `docs/traceability.csv`.

### WP-G Workbench foundation (size L)

Requirements: UX-01 (M), UX-04 (M), I18N-01 (M), M7-01 (S), GUI-23 (S), GUI-26 (S), PERF-01 (M), M7-05 (S).

Add one colour token module with light and dark themes and contrast tests. Move the UI strings into one module. Add accessible names. Test the layout at 175 and 200 % and on the real xcb and windows platforms. Add a performance test and a small usability kit.

**Done in 6.6.0** (GUI-26, PERF-01 and M7-05): the CI job `gui-platform` runs `tests/gui` on xcb (Xvfb) and on windows; `tools/usability_kit.py` gives the SUS score and the success rate and writes the task sheets (M7-05 met); `tools/make_large_harness.py` and `tests/test_performance.py` (marker `slow`, CI job `performance`) time 20,000 wires. REQ-PERF-01 stays `gap-fits`: one Workbench edit of 20,000 wires takes about 15 s, because each edit rebuilds the whole canvas (see the note of the row).

**Done in 6.7.0**: REQ-PERF-01 is met. An edit updates only the changed items of the canvas and the changed rows of the Wires table, an undo step keeps a compressed snapshot of the document, and the canvas hides the pin rows below 30 % zoom. At 20,000 wires one edit, undo or redo takes 0.4 to 0.9 s (before: 9 to 10 s), a selection change 0.15 s (before: 1.1 s), and the Workbench opens in about 8 s (before: 11.6 s). `tests/gui/test_canvas_sync.py` compares the incremental canvas and table with a full build after each edit, undo and redo.

**Done in 6.6.0** for UX-01, UX-04, I18N-01, M7-01 and GUI-23: the canvas category colours stay apart by CIEDE2000 >= 20 for colour-blind people, light and dark follow the system scheme, every text is in `src/hds/gui/strings.py`, every control has an accessible name (`src/hds/gui/a11y.py`), the canvas describes its content, and the dialogs and the main window are tested at 100 to 200 %.

### WP-H Config, schema and import (size M)

Requirements: REACH-03 (M), SCHEMA-01 (S), IMPORT-02 (M), LIB-02 (S).

Add `config --set` and the same edit in the Config window. Write JSON Schemas of the sidecar and config files. Add a signal map in config for the wire import. Record the source of the parts list.

**Done in 6.4.0** (all four requirements are met: `config --set` / `--unset` and **Set** / **Unset** in the Config window through one planner, `harness-design-studio schema`, `config/naming.json` with `signal_map`, and `_library` / `_imports` in `parts.json`; see the R-CFG rows of `docs/traceability.csv`).

### WP-I Connector library (size M)

**Done in 6.4.0** (`harness-design-studio library`, **Insert > Connector library…**).

Requirements: LIB-03 (M), LIB-06 (S).

Keep connectors (pure WireViz YAML entries and sidecar pin data) in a library folder. Add a non-modal library window with search, preview and Add to harness.

### WP-J Harness diff (size M)

**Done in 6.2.0** (`harness-design-studio diff`).

Requirements: CC-03 (M).

Add `diff OLD.yml NEW.yml`. It compares two parsed harnesses and their sidecars. Use Git revisions as baselines.

### WP-K Offline evidence (size L)

**Done in 6.5.0** (all four requirements are met): `tools/offline_audit.py --installed /usr/bin/harness-design-studio` audits the installed .deb in the package job of CI, in the release and in the release check, each step under strace in a network namespace, with canaries in the design data; the JSON report and its Markdown summary are in the release bundle (`offline-audit/`). `tools/freeze.py` refuses network-capable native files. `tools/offline_audit_windows.py --windows-evidence` adds firewall block rules, the Filtering Platform and process-creation events, the loaded DLLs and the canaries; see [The offline audit](../.github/SECURITY.md#the-offline-audit).

Requirements: OFFLINE-02 (M), OFFLINE-03 (M), OFFLINE-04 (S), OFFLINE-06 (M).

Run the audit on the installed package. Add a strace lane, canaries, a Markdown summary and the release attachment. Refuse network-capable files in the packages. Add firewall and event-log evidence on Windows.

### WP-L Packaging and release (size M)

**PKG-01 done in 6.2.0**: each package holds Python, Qt and Graphviz, and the .tar.gz has install.sh and uninstall.sh.

**Done in 6.4.0** (BUILD-01, M7-04, SEC-01, START-01, SCF-01): the package builds install the exact versions of `packaging/constraints.txt`, and `tools/build_installer.py --selftest` builds the .tar.gz, the .zip and the .deb twice and compares the bytes. The release workflow scans the SBOM of each platform for known vulnerabilities (a scan that cannot run fails). The Linux Workbench names the `sudo apt install` line when a library of the computer is missing. The release bundle holds the software configuration file `harness-design-studio-<version>-configuration.json`.

Requirements: PKG-01 (M), BUILD-01 (S), M7-04 (S), SEC-01 (S), START-01 (S), SCF-01 (S).

Bundle the dependency wheels in the portable archives. Pin all versions and compare two builds. Add install and uninstall scripts to the .tar.gz. Run the vulnerability scan in the release and fail when it cannot run. Check the Qt system libraries before start. Add a configuration file to each release.

### WP-M Traceability and examples (size M)

**Done in 6.2.0** (EX-01 and REACH-01 the WireViz way: an example folder and a checked feature table).

Requirements: ARCH-01 (S), TRACE-01 (S), TRACE-02 (S), MET-01 (S), STD-06 (S), EX-01 (S), EX-02 (S), REACH-01 (S).

Add an import-boundary test, a requirement trace CSV with a test, a component table, a metrics tool and the family-group worksheet. Ship hds examples with tests and an Examples page. Add a feature table that maps each command to a Workbench entry.

## Requirements that break a rule (not-on-core)

Do not build these. The note in the CSV gives the reason for each.

**Rule 1 changed (2026-12-13, roadmap R24):** the owner approved one exception to rule 1, the
system block diagram. `hds` now has its own block diagram model (`src/hds/blocks/`, one file
`system.blocks.yaml` per project): blocks, subsystems and typed interfaces between blocks, with no
connectors, pins or wires, and its own SVG and PNG drawing. A block diagram never writes wires or
pins into a harness. Device-to-device connections at pin level, a second harness model and a
harness generator stay not on core.

A second exception to rule 1 came with roadmap R102 (6.32.0): the connection overview of a harness
(`src/hds/overview.py`, `src/hds/overview_pdf.py`). It reads a harness and writes nothing into
it, and it never draws single wires, the BOM or the WireViz drawing. No row of the map names it.

**Met with the block diagram (roadmap R33, 6.17.0):** with the block diagram editor (R25), the
harnesses tied to its interfaces (R26) and the box connectors at both ends (R30) merged and
tested, six rows left this list. Each one moved only where a test shows it; the CSV names the
tests.

| Requirement | Now | What meets it |
| --- | --- | --- |
| REQ-GUI-13 | `met` | The status drawing and the Properties of an interface name the box connector at each end of each built interface. Labels sit on their line and move with it; they are not dragged by hand. |
| REQ-GUI-16 | `met` | File > Block diagram… on a blank folder: two blocks and a drag in Link mode give a saved interface, with no harness, connector or device list. |
| REQ-GUI-24 | `met` | The type of a block (flight, EGSE, GSE, facility) is set by hand in the Properties. |
| REQ-GUI-25 | `met` | `blocks export` and Export picture draw the same shapes as the window: type colours, line patterns, frames and a legend. |
| REQ-OUT-09 | `met-wireviz-way` | `wires --project` (sheets Connections, Interfaces and Devices, JSON) and `blocks list`, read from the harnesses and their sidecars. |
| REQ-VER-01 | `met` | `verify --against` (an ICD wire list or a KiCad netlist) and `blocks verify` with the rule `interface-tie` (the planned interfaces). |

Two rows stay with a new note. REQ-GUI-20 is partly met: blocks have the colour and name of their
type, but there is no picture of a device kind (that needs a list of kinds in
`system.blocks.yaml`, a file format change that no one asked for yet). REQ-GUI-28 still breaks rule
1: a block diagram never writes a harness, and an interface always has two blocks; a partner that
is not known yet is a block such as *TBD (customer)* of type `gse` or `facility`.

**Met already, the map was stale (roadmap R34, 6.24.0):** six rows had notes from before the
release check (R2, 6.13.0), library drift (R4, 6.13.0) and the harness from a link (R26, 6.16.0)
and still said "no release step" or that they need a second model. Each moved with the tests that show
it; the CSV names them. The release of a harness stays a Git tag, and `drc --release` is the gate
before it.

| Requirement | Now | What meets it |
| --- | --- | --- |
| REQ-CC-04 | `met-wireviz-way` | The baseline is the Git tag of the release: `drc --release --since TAG` and `diff --rev TAG` report what changed in the `.yml` and the sidecar since then, `blocks diff --since TAG` in the block diagram. |
| REQ-CC-06 | `met-wireviz-way` | `drc --release` and `export --release` give code 1 while a config file that the outputs read is a placeholder (`config-placeholder`) or missing; a sidecar waiver with a written reason clears it, and the reason is in the tag. |
| REQ-CC-07 | `met-wireviz-way` | An unapproved part or example data (`unverified`) is the blocker `part-unapproved`; a waiver with a written reason clears it, a waiver without a reason is refused. |
| REQ-CC-10 | `met-wireviz-way` | An open wire end is the blocker `wire-end-open`, named per end; only a waiver of that end with its own reason clears it (a part waiver does not). |
| REQ-GUI-12 | `met-wireviz-way` | Only *New harness…* (Ctrl+Shift+H) on selected interfaces makes a harness, after a window lists the end connectors it adds; Cancel changes nothing. It adds no wires (rule 1) and nothing is locked (owner decision, 2026-12-15). |
| REQ-LIB-09 | `met-wireviz-way` | Per connector: `library-drift` compares the ICD fields (`icd_doc`, `icd_version`, ...) and the pin data such as `level` with the library entry, and `library update` takes them. |

Two rows were assessed and stay, partly met, with a new note. REQ-IO-02: `system.blocks.yaml` is
the optional, sparse link file of a project (read by `blocks check`, `verify`, `diff` and the rule
`interface-tie`), but its links are interfaces between blocks, not pin pairs; pin-to-pin links
between devices stay in the harnesses (rule 1). REQ-LIB-07: each connector follows its library
entry (`library-drift`, `library update`); the device states of 5.3 (*changed here* versus
*library changed*) need a record of each device as it was added, a second device model.

**Met with the pictures of block types (roadmap R36, 6.24.0):** REQ-GUI-20 left this list. A
block type of `config/types.json` carries a picture (`icon`: one of the 23 pictures of the tool, or
an SVG picture of the team in `config/icons/`), and each block shows it in front of its name in the
colour of its type, on the System tab and in every exported picture. The kind is the block type,
so `system.blocks.yaml` did not change.

**Met with the loose end of a link (roadmap R37, 6.24.0):** REQ-GUI-28 left this list. A link let
go on empty ground of the System tab adds a new plain block there with the planned link to it, as
one undo step; the new block is selected with the cursor in its Name. An interface still has two
blocks, and a block diagram never writes a harness.

**Met with partner names in Connect by signal names (roadmap R40, 6.24.0):** REQ-PIN-09 left this
list. After the same names and the two ends of one line, the pins still free are compared with
the name of the far device (`mates_device` of the other connector) taken off: `PL_TX` pairs with
`TX`. The Match column says *partner name*; the person adds the wires.

**Met with the tab keys (roadmap R35, 6.24.0):** REQ-REACH-02 is `met` without roles or Quick
mode: each tab is in the View menu (**System**, **Harness**, **Wires**, **Pin matrix**,
**Preview**) with `Ctrl+1` to `Ctrl+5` and in **Help > Find command…** (`Ctrl+Shift+P`), and each
entry puts the keyboard focus into its tab. View holds them; there is no Go menu of its own.

**Met with redundant copies of a block (roadmap R38, 6.25.0):** REQ-EDIT-03 left this list.
**Add copies…** of a block on the System tab adds 1 to 9 redundant units, named `{name}-R`, then
`{name}-{n}` (`OBC-R`, `OBC-3`; any pattern), each a plain block of the same type, models,
subsystem and library device with the links that the person keeps ticked, as one undo step. The
number is read from the blocks; nothing marks a chain, and each harness is still made the usual
way, one per link.

**Met with Insert subsystem… (roadmap R39, 6.25.0):** REQ-LIB-05 left this list. The subsystem
library is any `system.blocks.yaml` in a shared folder: **Insert subsystem…** on the System tab
copies one of its subsystems (nested frames, blocks, the links between them) into the diagram as
one undo step, after a window lists every name it renames (never merged), the links it leaves
out and the requirement IDs it does not copy. The file is only read; there is no second library
format, and the harnesses are made the usual way, one per link.

**Met with the side of a library drift (roadmap R47, 6.28.0):** REQ-LIB-07 left this list and
is `met-wireviz-way`. A connector added from the library records its entry and a short hash of it
in the sidecar (`library`, `library_hash`). The warning `library-drift` says whether the library
changed, the connector was changed here, or both, and `library update` asks first (`--force`)
before it overwrites a change made here. Library devices stay groups of connectors, not a second
device model (rule 1), and there are no release locks (rule 7).

### Rule 1: WireViz is the only model, generator and renderer (10)

| Requirement | What it asks | Why it breaks the rule |
| --- | --- | --- |
| REQ-IO-02 | Connections stored in logical/links.json with pin roles, sparse; read by validate/check/drc. | partly met: `system.blocks.yaml` is the optional link file, but its links are interfaces between blocks; pin-to-pin links between devices would be a second connection model beside the WireViz harness. Pin roles are a sidecar field (pins.<c>.<p>.role). |
| REQ-GEN-01 | Regeneration of an unchanged project is byte-identical and gives an empty plan. | no second harness generator; the WireViz YAML is written by a person. |
| REQ-GEN-02 | Generated harnesses keep stable IDs; released items and locked wires/pins never change. | needs the generator. |
| REQ-GEN-04 | Generate makes the overall shield of every interface whose type shields overall. | needs interface types and the generator. |
| REQ-PERF-02 | Generating 2,000 interfaces and 20,000 wires takes under 10 s. | needs the generator. |
| REQ-GUI-02 | Generate shows a preview, applies as one undo step, shows status, the check and Explain. | needs the generator. |
| REQ-HARN-05 | A connection may hold junctions and parallel pairs; the harness made from it gets splices. | connections and harness creation from them. |
| REQ-GUI-32 | Settings for far-device signal names and the signal map in the editor. | far-device names steer the port allocation of the generator. The signal map is REQ-IMPORT-02. |
| REQ-PIN-04 | Ports on a fixed pinout: Generate gives each interface one complete port. | port allocation by the generator. |
| REQ-PIN-08 | With far_device_names, an interface gets the port named after its far device. | port allocation by the generator. |

### Rule 7: no roles, wizards, rails, release journals or background chips (12)

| Requirement | What it asks | Why it breaks the rule |
| --- | --- | --- |
| REQ-MIGRATE-06 | Change journal journal.jsonl merges across Git branches; merge-fix. | a change journal is a release journal. Git history holds the change record of the .yml and .meta.yaml files. |
| REQ-CC-01 | Releasing needs a name and comment, is blocked by errors and gaps, writes a baseline and change log entry. | no release journals. A release of a harness is a Git tag of its .yml and .meta.yaml; `drc --release` is the gate before the tag (REQ-CC-06, CC-07, CC-10). |
| REQ-CC-05 | Title blocks, change log table and revision report come from the data; editor offers review/release. | release and change log. Title blocks exist the WireViz way (metadata and the din-6771 HTML template). |
| REQ-CC-08 | Author, checker and releaser can be required to be three different people. | user roles and release journals. |
| REQ-CC-11 | A release records the ticked points of the review checklist. | release journal. |
| REQ-GUI-07 | Next step page and the lean Simple/Systems engineer window. | next-step wizard, roles and Quick/Full layouts. |
| REQ-GUI-14 | Two roles, Systems engineer and Electrical/AIT engineer, with their own layouts. | user roles. |
| REQ-GUI-15 | First start asks 'Who are you working as?'. | user roles. |
| REQ-GUI-17 | The Next step page shows the first open problem with Show, Waive and Approve. | next-step page and background problem cards. |
| REQ-GUI-18 | The Systems engineer role hides engineering menu entries; role tour. | user roles. |
| REQ-GUI-31 | A Review page per harness with checklist ticks, findings, open values and sources. | a review page with release ticks is a release journal and a further area. Findings are in the Check window; see REQ-OUT-16 for a Review sheet. |
| REQ-OUT-16 | A Review sheet: release entry, checklist, findings, open values and sources. | the release entry and the checklist ticks are a release journal. The Review sheet of the plan has the findings, the open values and the sources. |

### Rules 1 and 7 (2)

| Requirement | What it asks | Why it breaks the rule |
| --- | --- | --- |
| REQ-CC-02 | Released harnesses, their interfaces and pins cannot be edited; a new revision unlocks. | the owner decided on no edit mode and no lock (2026-12-15); it also needs the release record (rule 7), and interfaces need rule 1. `drc --release --since TAG` shows what changed. |
| REQ-CC-09 | Box pins reached by a released harness are frozen. | the owner decided on no lock (2026-12-15); also rule 7 (release) and rule 1 (box pins of devices). `wires --project` flags a box pin that two harnesses reach. |

## Not applicable

These refer to the old project formats 1 to 5, the HTML prototype, plug-ins and the unit/device wording: REQ-OFFLINE-05, REQ-MIGRATE-01, REQ-MIGRATE-02, REQ-MIGRATE-03, REQ-MIGRATE-04, REQ-MIGRATE-05, REQ-MIGRATE-07, REQ-MIGRATE-08, REQ-MIGRATE-09, REQ-MIGRATE-10, REQ-UX-02, REQ-UX-03, REQ-GUI-10.

## Method

- The evidence of each `met` and `met-wireviz-way` row names files and test functions. A script checked that each file and each test function exists in the repository.
- A row is `met` only when the main content of the requirement exists. When a part is missing, the row is `gap-fits` and the note says what exists.
- Release, baseline and lock parts of a requirement are not on core (rule 7). Device, interface, link and Generate parts are not on core (rule 1).
