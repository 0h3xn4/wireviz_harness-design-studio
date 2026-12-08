# CLAUDE.md

This repository is WireViz with Harness Design Studio on top of it. Obey these rules for all work.
Do not bypass `src/wireviz`.

Names (those of 5.3.0, from 6.1.0): the product is *Harness Design Studio*, the commands are
`harness-design-studio` and `harness-design-studio-gui` (short aliases `hds`, `hds-gui`), the
distribution is `harness-design-studio`, the Python package stays `hds`. The release files are
`harness-design-studio-X-linux-x86_64.tar.gz`, `harness-design-studio_X_amd64.deb`,
`harness-design-studio-X-windows-x86_64-setup.exe` and `.zip`, the wheel, the sdist and
`harness-design-studio-X-release-bundle.tar` (documentation as PDF, SBOMs, installer script).

## Rules

1. **WireViz is the core engine.** `hds` imports `wireviz` and calls `wireviz.parse()` directly.
   Do not make a second harness generator. Do not make a second data model for connectors,
   cables or wires. Do not make a second renderer for SVG, PNG, HTML or BOM.
2. **Do not change `src/wireviz`.** It is upstream code. Read it; do not edit it.
   `tests/test_wireviz_core.py` holds the hash of each upstream file and fails on a change.
   Keep the upstream examples (`src/wireviz/build_examples.py`) working.
3. **Keep WireViz YAML pure.** Each `.yml` file that `hds` writes or tests must parse and render
   with standard upstream `wireviz`. Do not write other keys into a `.yml` file.
4. **Put extra data in sidecar files.** Data that WireViz does not hold goes into the optional
   `<harness>.meta.yaml` file (`src/hds/meta.py`) and the optional `config/` folder
   (`src/hds/config.py`). Keep these files small and strict.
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
- `src/hds/yaml_writer.py`: edits a harness as a pure WireViz dict and writes `.yml` and
  `.meta.yaml`.
- `src/hds/drc/`, `src/hds/ods/`, `src/hds/cli.py`, `src/hds/gui/`: the rules, the harness plan,
  the command line and the Qt Workbench. All of them read through `adapter.py`.

## Commands

- Install: `pip install -e ".[gui,dev]"` (Graphviz `dot` must be on the PATH).
- Lint and types: `ruff check src/hds tests tools` and `mypy src/hds`.
- Tests: `pytest -n auto` (GUI tests use `QT_QPA_PLATFORM=offscreen`).
- The archived standalone tool (HDS 5.3) is on branch `archive/standalone-hds-5.3`. Read files
  from it with `git show archive/standalone-hds-5.3:<path>`. Do not restore it.

## Autonomous workflow

Repository: `0h3xn4/wireviz_harness-design-studio`. Default branch: `master`.

- Work until the task is complete. Do not stop to ask about routine work: commits, pulls,
  rebases, pushes, PRs, CI fixes, merges. Choose the most reasonable option, record it in the PR
  description, and continue.
- Git flow:
  - Branch from an up-to-date `master` (`git fetch origin master`, then
    `git switch -c <branch> origin/master`).
  - Make small commits with conventional messages (`feat: ...`, `fix: ...`, `docs: ...`,
    `chore: ...`, `test: ...`, `ci: ...`).
  - Run `git pull --rebase origin master` and resolve conflicts yourself.
  - Run the checks and fix failures:
    - Install: `pip install -e ".[gui,dev]"` (Graphviz `dot` on the PATH).
    - Lint and types: `ruff check src/hds tests tools packaging`,
      `ruff format --check src/hds tests tools`, `mypy src/hds`, `mypy --platform win32 src/hds`.
    - Tests: `QT_QPA_PLATFORM=offscreen pytest -n auto`.
    - Build check: `python tools/build_installer.py --selftest`.
  - Push with `git push -u origin <branch>`.
- CI checks on a pull request: workflow `ci` (jobs `test (ubuntu-24.04)`, `test (windows-2022)`,
  `test (windows-2025)`, `package (ubuntu-24.04)`, `package (windows-2022)`; the `package` jobs
  take about 20 minutes) and workflow `offline-audit` (jobs `linux`, `windows`).
- `gh pr` and `gh issue` do not work here: the GitHub proxy blocks GraphQL. Use the built-in
  GitHub tools or REST through `gh api`. Write each call with the path first and the method
  after it:
  - Open a PR: `gh api repos/0h3xn4/wireviz_harness-design-studio/pulls -f title=... -f head=<branch> -f base=master -f body=...`
  - Checks: `gh api repos/0h3xn4/wireviz_harness-design-studio/commits/<sha>/check-runs`
  - CI logs: `gh api repos/0h3xn4/wireviz_harness-design-studio/actions/runs/<id>/jobs`
  - Merge: `gh api repos/0h3xn4/wireviz_harness-design-studio/pulls/<n>/merge -X PUT -f merge_method=squash`
- When all checks pass, merge the PR yourself with a squash merge. Then check out `master` and
  pull. Do not delete branches: the proxy blocks that, and GitHub deletes them after the merge.
- If CI fails, read the logs, fix the cause, and push. Do this up to 3 times, then stop and
  report.
- If the permission system blocks an action, do not get around the block with another command.
  Use a different legitimate approach if one exists. If none exists, finish the rest of the work
  and list the blocked action in your final report.
- Stop and ask only when the requirements contradict each other, a secret is missing, data
  could be lost, or the only fix is a force push or a history rewrite.
- Never force push. Never use `--no-verify`. Never commit secrets.
- Final report: what changed, the PR link, the merge commit, the decisions you made, and
  anything that was blocked.
