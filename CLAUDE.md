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
