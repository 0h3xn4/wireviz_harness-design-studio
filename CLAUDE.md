# CLAUDE.md

This repository is WireViz with Harness Design Studio on top of it. Obey these rules for all work.
Do not bypass `src/wireviz`.

Names (those of 5.3.0, from 6.1.0): the product is *Harness Design Studio*, the commands are
`harness-design-studio` and `harness-design-studio-gui` (short aliases `hds`, `hds-gui`), the
distribution is `harness-design-studio`, the Python package stays `hds`. The release files are
`harness-design-studio-X-linux-x86_64.tar.gz`, `harness-design-studio_X_amd64.deb`,
`harness-design-studio-X-windows-x86_64-setup.exe` and `.zip`, the wheel, the sdist and
`harness-design-studio-X-release-bundle.tar` (SBOMs, offline audit, installer script,
configuration file, usability kit), `harness-design-studio-X-source-linux.tar` and
`harness-design-studio-X-source-windows.tar` (the source code of the bundled parts,
`tools/source_archives.py`). The four tutorial videos (`HDS-1-...` to `HDS-4-....mp4`, each with a
`.vtt`) are in `docs/videos/` (Burki, 2026-12-29) and are release files of 6.43.1: a release attaches them
only when the release workflow runs with the input `videos` ticked, from the branch `tutorial-videos`
(keep both copies the same). The documentation as PDF is in the installer packages: the `.deb` in
`/usr/share/doc/harness-design-studio/`, the `.tar.gz`, the `.zip` and the Windows setup in
`docs/` of the program folder. It is not a separate release file, and the wheel and the sdist do
not hold it.

## Rules

1. **WireViz is the core engine for harnesses.** `hds` imports `wireviz` and calls
   `wireviz.parse()` directly. Do not make a second harness generator, a second data model for
   connectors, cables or wires, or a second renderer for the harness SVG, PNG, HTML or BOM.
   **Two exceptions.** First, the system block diagram: `hds` has its own block diagram model
   (`src/hds/blocks/`, one file `system.blocks.yaml` per project): blocks, subsystems and
   typed interfaces between blocks, with no connectors, pins or wires. The Workbench edits and
   draws it and exports it as SVG and PNG. A harness refers to it only through its sidecar. A
   block diagram never writes wires or pins into a harness. Second, the connection overview
   of a harness (`src/hds/overview.py`, `src/hds/overview_pdf.py`, roadmap R102): per harness,
   one box per connector with its label (`MPN [Harness:Device:Connector]`, R100) and item
   number, the joints and splices as circles, the wires between the same two ends grouped by role
   class (power, return, signal, shield) into one line with a count and the signal names
   ("7 x VBUS"), coloured by role class, and the pin face of
   each connector (`src/hds/pin_face.py`, R101). It reads the harness through `adapter.py`
   and writes nothing into it; it never draws single wires, pins-to-wire routing, the BOM or
   the WireViz drawing. It is drawn in the Workbench and exported as PDF only.
   `export --pdf` puts the WireViz picture and BOM rows on a print sheet with an HDS title
   frame (`src/hds/harness_pdf.py`); it draws nothing of the harness.
2. **Do not change `src/wireviz`.** It is upstream code. Read it; do not edit it.
   `tests/test_wireviz_core.py` holds the hash of each upstream file and fails on a change.
   Keep the upstream examples (`src/wireviz/build_examples.py`) working.
3. **Keep WireViz YAML pure.** Each `.yml` file that `hds` writes or tests must parse and render
   with standard upstream `wireviz`. Do not write other keys into a `.yml` file.
4. **Put extra data in sidecar files.** Data that WireViz does not hold goes into the optional
   `<harness>.meta.yaml` file (`src/hds/meta/`) and the optional `config/` folder
   (`src/hds/config/`). Keep these files small and strict.
5. **Do not invent engineering values.** Do not hardcode ECSS limits, derating values, strip
   lengths, connector depths or approved parts. When a value is missing, the rules show
   `not checked` and the `.ods` plan shows `to fill in`.
6. **Work offline only.** Do not import network modules. Do not fetch remote data. Do not call
   live APIs. Do not open URLs; copy a link to the clipboard. The local Graphviz `dot` call of
   WireViz (`subprocess`) is permitted. `tests/test_offline.py` checks this.
7. **Keep the user interface small and direct.** Always start with an empty workspace. Do not
   add user roles, Quick/Full switches, multi-step wizards, side rails, format migration
   frameworks, release journals or background problem chips.
8. **Platforms and licence.** Support Ubuntu 24.04 or later and Windows 10/11 (64-bit) only.
   Do not support macOS. Keep the repository compliant with GPL-3.0.

## Layout

- `src/wireviz/`: upstream WireViz (read only).
- `src/hds/adapter.py`: the only entry to a harness. It calls `wireviz.parse()` and adds the
  sidecar and the config in one read-only view.
- `src/hds/yaml_writer/`: edits a harness as a pure WireViz dict and writes `.yml` and
  `.meta.yaml`.
- `src/hds/blocks/`, `src/hds/block_outputs/`: the block diagram of a project (the first rule
  1 exception) and its drawing (SVG, PNG, PDF) and list. They read no harness.
- `src/hds/overview.py`, `src/hds/overview_pdf.py`, `src/hds/gui/overview_view.py`: the
  connection overview of a harness (the second rule 1 exception): its model and places, its PDF
  (with the PDF writer of `block_outputs`) and its view on the Harness tab.
- `src/hds/block_edit/`, `src/hds/gui/block_editor.py` (built in layers, see
  `src/hds/gui/block_editor_base.py`), `src/hds/gui/block_canvas.py` (built in layers, see
  `src/hds/gui/block_canvas_base.py`): the block
  diagram editor of the System tab (no window of its own; every change is saved at once). `src/hds/block_verify.py` (`blocks verify`): the
  harnesses of the folder against the planned interfaces, read through `adapter.py`; it writes
  nothing.
- `src/hds/drc/`, `src/hds/ods/`, `src/hds/cli/`, `src/hds/gui/`: the rules, the harness plan,
  the command line and the Qt Workbench. All of them read through `adapter.py`.
- `src/hds/manual.py`, `src/hds/gui/manual_window.py`: Help > User manual (F1). Its pages in
  `src/hds/help/` are copies of the user pages of `docs/` (a generated page, see below).

## Commands

- Python 3.11 or later, for development and for the program itself (3.10 is end of life).
- A bare Ubuntu image (a container) first needs `sudo apt-get update` and
  `sudo apt-get install graphviz libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3`;
  without them the GUI tests fail to collect (`ImportError: libEGL.so.1`).
- Install: `pip install -e ".[gui,dev]"` (Graphviz `dot` must be on the PATH). Do not install
  the PyPI `wireviz` into the same environment: it replaces `src/wireviz`.
- Lint and types: `ruff check src/hds tests tools packaging`, `ruff format --check src/hds tests
  tools`, `mypy src/hds` and `mypy --platform win32 src/hds`. Licences of the files: `reuse lint`
  (`pip install reuse`; a file without SPDX lines gets them in `REUSE.toml`).
- Tests: `QT_QPA_PLATFORM=offscreen pytest -n auto`.
- The archived standalone tool (HDS 5.3) is on branch `archive/standalone-hds-5.3`. Read files
  from it with `git show archive/standalone-hds-5.3:<path>`. Do not restore it.

## Autonomous workflow

Repository: `0h3xn4/wireviz_harness-design-studio`. Default branch: `master`.

- Work until the task is complete. Do not stop to ask about routine work: commits, pulls,
  rebases, pushes, PRs, CI fixes, merges, version bumps, tags and releases. Choose the most
  reasonable option, record it in the PR description, and continue.
- Git flow:
  - Branch from an up-to-date `master` (`git fetch origin master`, then
    `git switch -c <branch> origin/master`).
  - Make small commits with conventional messages (`feat: ...`, `fix: ...`, `perf: ...`,
    `docs: ...`, `chore: ...`, `test: ...`, `ci: ...`, `style: ...`; `!` or a
    `BREAKING CHANGE:` footer for a breaking change). Sign each commit (`git commit -s`).
  - Run `git pull --rebase origin master` and resolve conflicts yourself.
  - Run the checks and fix failures:
    - Install: `pip install -e ".[gui,dev]"` (Graphviz `dot` on the PATH).
    - Lint and types: `ruff check src/hds tests tools packaging`,
      `ruff format --check src/hds tests tools`, `mypy src/hds`, `mypy --platform win32 src/hds`.
    - Tests: `QT_QPA_PLATFORM=offscreen pytest -n auto`.
    - Build check: `python tools/build_installer.py --selftest`.
  - Push with `git push -u origin <branch>`.
- CI checks on a pull request: workflow `ci` (jobs `test (ubuntu-24.04)`, `test (ubuntu-26.04)`,
  `test (windows-2022)`, `test (windows-2025)`, `gui (ubuntu-24.04, xcb)`,
  `gui (ubuntu-26.04, xcb)`, `gui (windows-2022, windows)`, `performance`,
  `test (ubuntu-24.04, system Python 3.12)`, `wheel (ubuntu-24.04, Python 3.11)`)
  and workflow `offline-audit` (jobs `linux`, `windows`); a full run takes about 20 minutes. The
  job `generated` runs only on a release PR. The `package (ubuntu-24.04)` and
  `package (windows-2022)` jobs take about 25 minutes. They run on each push to `master`, on a
  release PR (branch `chore/release-*`) and on a PR with the label `package`; on other PRs
  they show as skipped. Add the label `package` to a PR that changes the packaging
  (`tools/build_installer.py`, `tools/freeze.py`, `packaging/`, the release workflows):
  `gh api repos/0h3xn4/wireviz_harness-design-studio/issues/<n>/labels -X POST -f "labels[]=package"`.
- `gh pr` and `gh issue` do not work here: the GitHub proxy blocks GraphQL. Use the built-in
  GitHub tools or REST through `gh api`. Write each call with the path first and the method
  after it:
  - Open a PR: `gh api repos/0h3xn4/wireviz_harness-design-studio/pulls -f title=... -f head=<branch> -f base=master -f body=...`
  - Checks: `gh api repos/0h3xn4/wireviz_harness-design-studio/commits/<sha>/check-runs`
  - CI logs: `gh api repos/0h3xn4/wireviz_harness-design-studio/actions/runs/<id>/jobs`
  - Merge: `gh api repos/0h3xn4/wireviz_harness-design-studio/pulls/<n>/merge -X PUT -f merge_method=squash -f sha=<head sha>`
- When all checks pass, merge the PR yourself with a squash merge. `master` has no branch
  protection, so check these points yourself before each merge:
  - Read the head SHA of the PR (`.../pulls/<n>` → `head.sha`) and the check runs of exactly
    that commit. Every run is completed with `success`, or `skipped` by a job condition; none
    failed. The checks `test (ubuntu-24.04)`, `test (ubuntu-26.04)`, `test (windows-2022)`,
    `test (windows-2025)`, `gui (ubuntu-24.04, xcb)`, `gui (ubuntu-26.04, xcb)`,
    `gui (windows-2022, windows)`, `performance`, `linux` and `windows` are there and passed. Each run comes from GitHub Actions (`app.id` 15368).
  - Read the head SHA again; it must be the same. Give it to the merge (`-f sha=<head sha>`), so
    that GitHub refuses the merge when the branch moved after the checks.
  - A release PR: the `package (...)` and `generated` jobs ran and passed too.
  Then check out `master` and pull. Do not delete branches: the proxy blocks that, and GitHub
  deletes them after the merge. Never push to `master` directly.
- If CI fails, read the logs, fix the cause, and push. Do this up to 3 times, then stop and
  report.

## Parallel work

- Split a batch of work into work packages that change different files (for example the core,
  the Workbench, the packaging, the docs). Run up to four agents at the same time, each in its
  own git worktree and branch from an up-to-date `master`. A package that needs the code of
  another one starts from that branch and merges `master` in when the other one is merged.
- Each agent carries its PR to the merge: it opens the PR, waits for the checks, fixes CI up to
  3 times and squash-merges it when all checks pass. When `master` moved and the PR conflicts,
  it merges `origin/master` into its branch (no rebase of a pushed branch, no force push). It
  does not release and does not change `CHANGELOG.md` or the version.
- The session that starts the agents plans the packages, gives each one its own block of row
  numbers for `docs/traceability.csv` (for example `R-GUI-30` to `R-GUI-39`), reads each
  report, and makes the release.
- Generated pages: a feature branch does not make `docs/COMPONENTS.md`, the counts table of
  `docs/REQUIREMENTS_5.3.md` or the manual pages in `src/hds/help/` again. The release PR makes them with `python tools/components.py`,
  and its CI job `generated` checks them. `docs/traceability.csv` merges with the union driver
  (`.gitattributes`): on a local merge the rows of both sides stay.
- On a conflict in a generated file (`docs/COMPONENTS.md`, the golden files of `tests/fixtures`),
  make the file again (`python tools/components.py`, `HDS_UPDATE_GOLDEN=1 pytest ...`); do not
  merge it by hand.

## Releases

- Release tool: none of release-please, semantic-release, changesets or goreleaser. The
  repository has its own release workflow, `.github/workflows/release.yml`, and you must use
  it. It runs on `workflow_dispatch` (input `version`) and on a pushed `v*` tag. It checks that
  the version is the one in `src/hds/__init__.py`, creates the annotated tag `v<version>` on
  the `master` head, builds the PDFs once (job `docs`), builds the packages on Linux and Windows
  (the `.deb`, `.tar.gz`, Windows setup and `.zip` with the PDFs in them, the wheel, the sdist,
  the SBOMs and `SHA256SUMS`), and publishes the GitHub release. The release notes come from the `## <version>` section of `CHANGELOG.md`.
  Do not create a tag or a release by hand (no `POST .../releases`, no `git tag` push): a
  release made that way has no packages.
- Release in batches, not after each merge. Publish a release when a planned batch of work is
  merged (a wave of requirements, or all changes for one round of user feedback), and at the
  latest at the end of a working session. Then check the commits since the latest tag
  (`git log v<latest>..origin/master`). Publish a release if they contain feat, fix, perf or a
  breaking change. Skip the release if they contain only docs, chore, test, ci or style. For
  older commits without a conventional type, decide from their content. A fix for a published
  defect that blocks users is released at once, as a patch release.
- Choose the version with semver from the conventional commits: a breaking change = major
  (minor while the version is 0.x), feat = minor, fix or perf = patch. Tag format: `vX.Y.Z`;
  a pre-release is `vX.Y.ZrcN` (PEP 440, for example `6.3.0rc1`; the workflow marks it as a
  pre-release). Find the latest version with
  `gh api repos/0h3xn4/wireviz_harness-design-studio/releases/latest --jq .tag_name`, not
  from this file.
- Open a release PR named `chore(release): <version>`. In it, set `__version__` in
  `src/hds/__init__.py` (the only version file; `pyproject.toml` reads it) and add a section
  `## <version>` at the top of `CHANGELOG.md` (below the introduction), in the style of the
  sections below it: one summary line, then one bullet per change with a bold lead-in. Type
  `python tools/components.py` to make the generated pages again (`docs/COMPONENTS.md`, the
  counts table of `docs/REQUIREMENTS_5.3.md` and the manual pages in `src/hds/help/`) and commit
  them. Merge it when CI passes.
- The proxy rejects tag pushes. Never run `git push` with a tag. Start the release workflow on
  `master` after the release PR is merged:
  - `gh api repos/0h3xn4/wireviz_harness-design-studio/actions/workflows/release.yml/dispatches -X POST -f ref=master -f inputs[version]=<version>`
- Verify the result:
  - The workflow run: `gh api "repos/0h3xn4/wireviz_harness-design-studio/actions/runs?event=workflow_dispatch&branch=master"`,
    then its jobs (`tag`, `docs`, `build (ubuntu-24.04, linux)`, `build (windows-2022, windows)`,
    `release`) with `.../actions/runs/<id>/jobs`.
  - The release: `gh api repos/0h3xn4/wireviz_harness-design-studio/releases/tags/v<version>` (assets present, body from the
    CHANGELOG).
  - Then run the check of the published files:
    `gh api repos/0h3xn4/wireviz_harness-design-studio/actions/workflows/release-check.yml/dispatches -X POST -f ref=master -f inputs[tag]=v<version>`
    and check that its run succeeds (`.../actions/runs?event=workflow_dispatch`).
  - For a minor or major release, also test the published files locally: download all
    assets and check `SHA256SUMS`; install the `.deb` and run `tools/release_check.py --frozen`
    on it offscreen and under `xvfb-run`; run `tools/offline_audit.py --installed` on it; remove
    it with `apt remove`; install and uninstall the `.tar.gz` with `install.sh` and
    `uninstall.sh` and run `tools/release_check.py --frozen` on it; install the wheel in a new
    venv and run `tools/release_check.py` on it; check the bundle with
    `tools/release_bundle.py check`. For a patch release, the `release-check` workflow is enough.
  - No workflow of this repository runs on the `release` event; `gh api "repos/0h3xn4/wireviz_harness-design-studio/actions/runs?event=release"`
    shows nothing to check.
  - If a workflow fails, read the logs and report the cause. If the cause is a missing secret,
    tell the owner: you cannot add secrets.
- Never delete, move or overwrite a published tag or release. If a release is wrong, fix the
  problem and publish a new patch version.

## General rules for autonomous work

- If the permission system blocks an action, do not get around the block with another command.
  Use a different legitimate approach if one exists. If none exists, finish the rest of the work
  and list the blocked action in your final report.
- Stop and ask only when the requirements contradict each other, a secret is missing, data
  could be lost, or the only fix is a force push or a history rewrite.
- Never force push. Never use `--no-verify`. Never commit secrets.
- Final report: what changed, the PR links, the merge commits, the version and the release
  link, the decisions you made, and anything that was blocked.
