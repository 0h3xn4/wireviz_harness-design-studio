# Handoff

This page tells the next person (or session) where the work stands. Read `CLAUDE.md` first: its
8 rules win over everything here.

## 1. Goal of the work

Harness Design Studio (`hds`) is a thin layer on top of upstream WireViz (`src/wireviz`, read
only). The owner asked for these things, in this order of priority:

1. **Complete installers.** Each installer (`.deb`, Linux `.tar.gz`, Windows setup `.exe`,
   Windows `.zip`) must work out of the box: no Python, no PySide6, no Graphviz on the computer.
   The wheel and the sdist stay for pip users (they install Graphviz themselves).
2. **The requirements of 5.3.0.** The new tool must satisfy the 187 requirements of the old
   standalone tool 5.3.0, where they fit the 8 rules. The map is
   `docs/requirements_5.3_map.csv`; the summary and the work packages (WP-A to WP-M) are in
   `docs/REQUIREMENTS_5.3.md`.
3. **The look, icon, PDF documentation and names of 5.3.0** (done in 6.1.0).
4. **Release after each wave of work packages,** and do a detailed end-to-end (E2E) test of the
   published files after each release.

Standing permissions from the owner: work alone; pull, commit, push, merge and release without
asking; do not wait for feedback on releases; cancel CI runs of commits that are no longer the
head of an open pull request.

Standing limits from the owner: no `gh` CLI (use `curl` on the GitHub REST API with
`$GH_TOKEN`); never open a browser; no signing (no cosign); no AI model names in files, commits
or PR text (only in the commit trailers); no personal data, no person or company names
(fictitious data is marked EXAMPLE); never commit `harness_plan_template.ods`; never read the
paths listed in section 6; write in a simple ASD-STE100-like style.

## 2. What is done

### Releases (all published on GitHub, all E2E-tested)

| Version | Content |
| --- | --- |
| 6.0.0, 6.0.1 | hds on the WireViz core (phases 1 to 6). |
| 6.1.0 | 5.3.0 names, look, icon, PDF documentation, requirements map. |
| 6.2.0 | **Complete packages** (Python, Qt and Graphviz inside; PyInstaller); wave 1: WP-A file safety, WP-B provenance, WP-J harness diff, WP-M traceability and examples. 70 of 187 requirements met. |
| 6.2.1 | Two fixes from the 6.2.0 E2E: a save keeps the comment lines at the top of the `.yml` and the sidecar; `render` reads the file strictly (a key written twice is an error). release-check installs Graphviz for the wheel step. |

E2E of 6.2.0 and 6.2.1 (published files):

- `.deb`: `sudo dpkg -i` with no dependency errors; `tools/release_check.py --frozen` 134/134
  with an empty PATH (offscreen and on an X server); the Workbench starts from the menu command
  with an empty environment; `apt remove` leaves nothing (only the normal dpkg note that `/opt`
  is not empty).
- `.tar.gz`: 134/134; `install.sh` and `uninstall.sh` leave nothing.
- wheel: 155/155 (with the Workbench and the network audit).
- Windows setup and zip: the `release-check.yml` workflow passed on windows-2022 and
  windows-2025 (also for 6.2.1, run 48073280243, all jobs green).
- Release bundle: 11 PDFs with the right content.

### Wave 2 (towards 6.3.0)

- **WP-E connector row layout: done, not merged yet.** Branch `feat/wp-e-rows` (head
  `afad0d92b`, master merged in). PIN-05, PIN-06, PIN-07 and OUT-12 are met: optional sidecar
  field `rows` (text form of 5.3.0, for example `"1:3 / 4:6"`), strict check, the rule
  power-return-adjacent uses the face geometry, a "Pin row" column in the plan, "From pin row" /
  "To pin row" in the wire list export. Checks: ruff, mypy (Linux and Windows), 1062 tests
  passed. With WP-E: met 49, met-wireviz-way 25, gap-fits 58, not-on-core 42,
  not-applicable 13 (74 of 187 met).
- **WP-C (harness plan extensions) and WP-D (design rule extensions): lost.** Both agents
  stopped on a usage limit before they pushed, and the session then moved to a new container.
  Nothing of them is on GitHub. Start them again from master.

## 3. Important decisions

- **WireViz wins.** Answers of the owner: WireViz core wins over 5.3.0 behaviour; take the 5.3.0
  look only (not its structure); keep the ban list of rule 7; 6.x version numbers with the `hds`
  alias.
- **Frozen packages (`tools/freeze.py`, `packaging/frozen_entry.py`).** PyInstaller onedir
  `harness-design-studio`. Linux: one program; the other command names are symlinks and the
  program picks the command from the name it was started with (`-gui` → Workbench,
  `wireviz` → WireViz CLI, else the hds CLI). Windows: `harness-design-studio.exe` (console) and
  `harness-design-studio-gui.exe` (windowed, with the icon) and `bin\*.cmd` shims
  (`wireviz.cmd` sets `HDS_FROZEN_COMMAND=wireviz`).
- **Graphviz in the package.** Linux: `/usr/bin/dot` and the plugins core, dot_layout,
  neato_layout and pango with their library closure, except the base libraries of every Ubuntu
  desktop (`SYSTEM_LIB` in `tools/freeze.py`); a shell wrapper `graphviz/bin/dot` (built-ins
  only) sets `LD_LIBRARY_PATH` and `GVBINDIR`. Windows: a copy of the `bin` folder of the
  installed Graphviz.
- **The `.deb` installs to `/opt/harness-design-studio`** with symlinks in `/usr/bin`. Depends
  only on `libc6 (>= 2.39), libstdc++6, libgcc-s1, libgl1, libegl1, libxcb1`
  (`DEB_DEPENDS`); `tests/test_packaging.py` refuses python3, graphviz or pyside in Depends.
  No maintainer scripts. It replaces the 6.1.0 package.
- **Licences.** Each package has `LICENSES/`: Python, each Python package, Qt/PySide6
  (LGPL-3.0), Graphviz (EPL-1.0), and the Debian copyright file of each bundled Ubuntu library.
- **release_check on Windows.** A `.cmd` shim is a `cmd.exe` process; to stop the Workbench
  check the tool kills the whole tree (`taskkill /T`), else the job hangs.
- **Comments on save.** `HarnessDoc` keeps only the comment lines at the top of each file.
  Comments further down are lost on a save (keeping them needs another YAML library).
- **Requirements map.** `docs/requirements_5.3_map.csv` has CRLF line ends; read and write it as
  bytes. `tests/test_requirements_map.py` checks that each evidence file and test exists.

## 4. Files that matter most

- `CLAUDE.md`: the 8 rules and the names.
- `src/hds/adapter.py` (the only entry to a harness), `src/hds/yaml_writer.py` (edit and save),
  `src/hds/meta.py` (sidecar, strict YAML loader), `src/hds/files.py` (atomic save, lock,
  autosave), `src/hds/cli.py`, `src/hds/drc/`, `src/hds/ods/`, `src/hds/gui/`.
- Packaging: `tools/freeze.py`, `tools/build_installer.py`, `packaging/frozen_entry.py`,
  `packaging/clean-machine-test.sh`, `packaging/licences/`.
- Release and checks: `.github/workflows/ci.yml` (job `package` builds and tests the frozen
  packages), `.github/workflows/release.yml` (run by workflow_dispatch with the version),
  `.github/workflows/release-check.yml` (run with the tag after a release),
  `tools/release_check.py` (`--frozen` for the packages), `tools/release_bundle.py`,
  `tools/build_pdfs.py`.
- Requirements and traceability: `docs/REQUIREMENTS_5.3.md`, `docs/requirements_5.3_map.csv`,
  `docs/traceability.csv`, `docs/TRACEABILITY.md`, `docs/COMPONENTS.md` (made by
  `tools/components.py`).
- `CHANGELOG.md` (one section per release; the release notes come from it) and
  `src/hds/__init__.py` (`__version__`).

## 5. What is left to do

1. **WP-E:** open a PR from `feat/wp-e-rows` to master, wait for CI (the `package` jobs take
   about 20 minutes), merge.
2. **WP-C and WP-D:** start again from master (see the WP-C and WP-D sections of
   `docs/REQUIREMENTS_5.3.md` and their rows in the map). Keep rule 5: values such as strip
   lengths, crimp tools, voltage-drop limits or depths come from the sidecar or `config/`;
   when missing, the plan shows `to fill in` and the rule shows `not checked`.
3. **Release 6.3.0** when WP-C, WP-D and WP-E are merged: add the CHANGELOG section, set
   `__version__`, update the counts in `docs/REQUIREMENTS_5.3.md`, merge, then
   `POST .../actions/workflows/release.yml/dispatches` with
   `{"ref":"master","inputs":{"version":"6.3.0"}}`, then release-check with
   `{"ref":"master","inputs":{"tag":"v6.3.0"}}`, then the full E2E of the published files
   (as in section 2).
4. **The other work packages:** WP-F (Workbench editing), WP-G (Workbench foundation),
   WP-H (config, schema and import), WP-I (connector library), WP-K (offline evidence), and the
   rest of WP-L (BUILD-01, M7-04, SEC-01, START-01, SCF-01). Release after each wave.
5. **Known small points:** the `.deb` removal prints the normal dpkg note that `/opt` is not
   empty; comments below the top of a file are not kept on save.

## 6. How to work here

- Checks: `ruff check src/hds tests tools packaging`, `ruff format --check src/hds tests tools`,
  `mypy src/hds`, `mypy --platform win32 src/hds`,
  `QT_QPA_PLATFORM=offscreen pytest -n auto -q`, `python tools/build_installer.py --selftest`.
- A local package build needs Python 3.12, `pip install -e ".[gui,freeze]"` and Graphviz:
  `python tools/build_installer.py --dist DIR --only deb,tar`.
- Commits: `git commit -s`, trailers `Co-Authored-By` and `Claude-Session` as in the history.
  Merge PRs with a merge commit. A tag push from a session is blocked: release through the
  workflow_dispatch of `release.yml`.
- Never read or edit `AUDIT.md`, and never read these files of the archive branch (also not
  with `git show`):
  - `archive/standalone-hds-5.3:HarnessDesignStudio/CHANGELOG.md`
  - `archive/standalone-hds-5.3:HarnessDesignStudio/THIRD_PARTY_NOTICES.txt`
  - `archive/standalone-hds-5.3:HarnessDesignStudio/docs/` (all of it)
  - `archive/standalone-hds-5.3:HarnessDesignStudio/compliance/SIGNOFF.md`
  - `archive/standalone-hds-5.3:HarnessDesignStudio/compliance/legal/` (all of it)
- Never edit `src/wireviz/`.
