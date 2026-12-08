# Changelog

This page lists the changes of Harness Design Studio (`hds`). The changes of WireViz itself are in [`docs/CHANGELOG.md`](docs/CHANGELOG.md), the unchanged upstream file.

`harness-design-studio --version` (short: `hds --version`) shows the version of the tool and of WireViz, for example `harness-design-studio 6.1.0 (WireViz 0.4.1)`.

## 6.1.0

The names, the look and the documentation of Harness Design Studio 5.3.0, on the WireViz core.

- **The names of 5.3.0.** The program is *Harness Design Studio* again. The commands are `harness-design-studio` and `harness-design-studio-gui`; `hds` and `hds-gui` stay as short names of the same commands. Install the wheel with `pip install "harness-design-studio[gui]"`. The Python package keeps the name `hds`.
- **Release files with the names of 5.3.0.** `harness-design-studio-<version>-linux-x86_64.tar.gz`, `harness-design-studio_<version>_amd64.deb`, `harness-design-studio-<version>-windows-x86_64-setup.exe` and `-windows-x86_64.zip`, the wheel and the sdist (`harness_design_studio-<version>…`), `SHA256SUMS` and `harness-design-studio-<version>-release-bundle.tar`. The release bundle holds the SBOMs and the installer script. The release title is *Harness Design Studio <version>*.
- **The Debian package `harness-design-studio`** replaces `wireviz-hds` (6.0.x) and an installed 5.3.0 package of the same name.
- **The Windows installer updates 5.3.0.** It has the id of the 5.3.0 installer, so Windows treats it as an update of that program: it removes the files of 5.3.0 and the two PATH entries that 5.3.0 added. It puts `bin\` on the PATH of the user, so `harness-design-studio` works in a new terminal, and takes it off on uninstall. Remove an installed 6.0.x ("WireViz with Harness Design Studio") in *Settings > Apps* first: it has a different id.
- **The look of 5.3.0.** The Workbench has the colours, fonts (Inter and JetBrains Mono, in the package), icons and logo of 5.3.0. It follows the light or dark scheme of the system. The text and the marks meet the WCAG 2.2 AA contrast in both schemes. There are no roles, side rails or extra pages: the window starts empty, as before.
- **The logo in the menus.** The Debian package adds *Harness Design Studio* to the application menu of Ubuntu, with the logo. The Windows Start menu entry, the setup and the entry in *Settings > Apps* show the logo.
- **The documentation as PDF.** The release bundle holds 11 PDF documents in the layout of 5.3.0: index, installation guide, user manual, command line reference, format specification, design rules, WireViz syntax and tutorial, developer guide, support and security, requirements traceability and release notes. `python tools/build_pdfs.py` makes them from the Markdown files.
- **The requirements of 5.3.0.** [`docs/REQUIREMENTS_5.3.md`](docs/REQUIREMENTS_5.3.md) and its table show how each of the 187 requirements of 5.3.0 maps onto this tool: 48 are met, 84 can be built in later versions, 42 cannot be met on the WireViz core and 13 do not apply. A test checks that each file and test named as evidence exists.

## 6.0.1

Fixes from the end-to-end test of the published 6.0.0 files:

- **Release page.** The release has its notes again: the release workflow copies them from this file. The wheel and the source archive now come from the Linux build. In 6.0.0 they came from the Windows build and had CRLF line ends.
- **YAML syntax errors.** A YAML syntax error in a harness or in its sidecar now gives one line with the file, the line and the column, and exit code 1. In 6.0.0, `hds drc`, `plan`, `export` and `wires` showed a Python traceback.
- **`hds-gui` without Qt.** Without PySide6, `hds-gui` now tells how to install it (`pip install "hds[gui]"`) and stops with exit code 2. In 6.0.0 it showed a traceback, and `hds gui` advised a developer command.
- **No network module.** The harness plan writer no longer loads `urllib`, `http`, `socket` and `ssl` (through `xml.sax.saxutils`). It did not use the network in 6.0.0 either.
- **Clean removal.** `apt remove wireviz-hds` and the Windows uninstaller now also remove the `__pycache__` folders that Python writes. The Debian package compiles its Python files after the install, as other Debian Python packages do.
- **Updates use the new code.** The files of each build have the same fixed time stamp. After an update over 6.0.0, Python could take the old byte code of a file that kept its size (for example `hds --version` still showed 6.0.0). The Debian package and the Windows installer now remove the old byte code before they install.

## 6.0.0

The same content as the release candidate 6.0.0rc1, plus one change of the release process:

- **Release with "Run workflow".** The release workflow can start from the Actions page: "Run workflow" on `master` with the version. It makes the tag `v<version>` only when the version is the one in `src/hds/__init__.py` and the tag does not exist yet. A tag push starts a release as before.

## 6.0.0rc1 (release candidate)

A new architecture: `hds` is now a thin, offline layer over WireViz.

- **One distribution named `hds`.** The wheel, the archives and the Windows installer are named `hds-6.0.0rc1-*`. The Debian package is `wireviz-hds` (file `wireviz-hds_6.0.0rc1_all.deb`) with the version `6.0.0~rc1` in its control file, so the final 6.0.0 replaces it. The wheel holds the two packages `hds` and `wireviz` (WireViz 0.4.1, unchanged).

- **WireViz is the core engine.** The package `hds` (`src/hds`) calls `wireviz.parse()` for each harness, diagram, BOM and HTML page. It has no second data model and no second renderer. The WireViz code in `src/wireviz` is unchanged; a test compares the hash of each upstream file.
- **Pure WireViz YAML.** A harness is a normal WireViz `.yml` file. `hds` writes no custom key into it.
- **Sidecar and config.** The extra data goes into the optional sidecar `<harness>.meta.yaml` (per connector, pin and wire; waivers; layout) and the optional `config/` folder (`derating.json`, `emc.json`, `segregation.json`, `parts.json`). See [`docs/META_FORMAT.md`](docs/META_FORMAT.md).
- **No invented values.** A rule without its values is listed as *not checked*. The harness plan shows *to fill in*. The ECSS-Q-ST-30-11C values are an opt-in profile that a person must review.
- **Design rule check.** 24 rules and 3 analyses that are always listed as not checked, with their requirement IDs of ECSS-Q-ST-30-11C, ECSS-E-ST-20-07C and ESCC 3901. Waivers accept warnings only, each with a written reason. See [`docs/ECSS_RULES.md`](docs/ECSS_RULES.md).
- **Harness plan.** One `.ods` for each harness (Production, BOM, Pinout, Test), with an independent verifier.
- **Command line.** `hds render`, `drc`, `plan`, `export`, `config`, `import-parts`, `wires` and `gui`. See [`docs/CLI.md`](docs/CLI.md).
- **Workbench.** A small Qt window (`hds-gui`) that always starts empty: one toolbar, the tabs Harness, Wires and Preview, and an Inspector.
- **Platforms.** Ubuntu 24.04 or later and Windows 10/11 (64-bit). Python 3.10 or later for `hds`. Licence GPL-3.0-only.

The standalone program of the earlier versions (HDS 5.3 and older, in the folder `HarnessDesignStudio/`) is no longer on this branch. Its code, documents and full change history are on the branch `archive/standalone-hds-5.3`.
