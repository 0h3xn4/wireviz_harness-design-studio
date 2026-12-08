# Harness Design Studio on WireViz

Harness Design Studio is a thin, offline layer over [WireViz](https://github.com/wireviz/WireViz). It helps you design and check a wiring harness.

- WireViz is the core engine. Harness Design Studio calls `wireviz.parse()` for each harness, diagram, BOM and HTML page.
- Your harness stays a pure WireViz `.yml` file. Standard `wireviz` can read and render it.
- Harness Design Studio adds a design rule check (DRC) for ECSS-Q-ST-30-11C, ECSS-E-ST-20-07C and ESCC 3901.
- Harness Design Studio writes a harness plan (`.ods`) with open items, production, cut list, BOM, pinout, labels, test and review sheets.
- Harness Design Studio has a small Qt Workbench (`harness-design-studio-gui`) and a command line (`harness-design-studio`). The short names `hds` and `hds-gui` start the same programs.

> **Important.** Harness Design Studio never invents engineering values. It holds no derating values, no ampacity tables, no strip lengths and no approved parts. When a value is missing, the rule check shows *not checked* and the harness plan shows *to fill in*. Qualified engineers must check each design before it is built.

## Install a release package

Download the package for your computer from the release page. Each package is complete: it holds Python, Qt and Graphviz, and needs nothing else on the computer.

| Computer | Package | How to install |
| --- | --- | --- |
| Ubuntu 24.04 or later | `harness-design-studio_X_amd64.deb` | `sudo apt install ./harness-design-studio_X_amd64.deb` (or `sudo dpkg -i`). It adds a menu entry. |
| Ubuntu 24.04 or later | `harness-design-studio-X-linux-x86_64.tar.gz` | Unpack it, then type `./install.sh` (for your user, no administrator rights). |
| Windows 10 or 11 | `harness-design-studio-X-windows-x86_64-setup.exe` | Start it and follow the steps. It adds a Start menu entry. |
| Windows 10 or 11 | `harness-design-studio-X-windows-x86_64.zip` | Unpack it, then start `harness-design-studio-gui.exe`. |

If `dpkg -i` of an older package (6.1.0 or before) stopped with "dependency problems", type `sudo apt --fix-broken install`, then install the new package.

On Ubuntu, the Workbench needs the OpenGL and X11 libraries of the computer (`libgl1`, `libegl1`, `libxcb1`). Each Ubuntu desktop has them, and the `.deb` installs them. If one is missing, the Workbench does not start: it names the missing library and the line to type, for example `sudo apt install libegl1`. The command line works without them.

Check the files with `sha256sum -c SHA256SUMS`. The release bundle (`harness-design-studio-X-release-bundle.tar`) also holds the software configuration file `harness-design-studio-X-configuration.json`. It names the versions of Harness Design Studio, WireViz, Python, Graphviz and each Python package of the build, the pinned versions, the commit, and the SHA-256 of each release file.

The packages are built from pinned versions (`packaging/constraints.txt`). Two builds from the same commit with the same `SOURCE_DATE_EPOCH` give the same `.tar.gz`, `.zip` and `.deb` (`python tools/build_installer.py --selftest` checks this). Before each release, the release workflow scans the SBOM for known vulnerabilities (`tools/check_vulnerabilities.py`). A known vulnerability, or a scan that cannot run, stops the release.

## Install

To install from the source, you need one of these computers:

- Ubuntu 24.04 or later, 64-bit.
- Windows 10 or 11, 64-bit.

You also need Python 3.10 or later and Graphviz (the `dot` program). macOS is not supported.

On Ubuntu, open a terminal in a clone of this repository:

```
sudo apt install graphviz python3-venv
python3 -m venv .venv
. .venv/bin/activate
pip install ".[gui]"
```

On Windows:

1. Install Python 3.10 or later (64-bit).
2. Install Graphviz (for example `winget install graphviz`). Make sure that its `bin` folder is on the `PATH`.
3. Open a terminal in a clone of this repository:

```
py -m venv .venv
.venv\Scripts\activate
pip install ".[gui]"
```

Make sure that the install is correct:

```
dot -V
harness-design-studio --version
```

Without `[gui]`, you get the command line only.

## Start

Start the Workbench with one of these commands:

```
harness-design-studio-gui
harness-design-studio gui
```

The Workbench always starts with an empty harness. To open a file, give its name: `harness-design-studio gui bench.yml`.

Command line examples:

```
harness-design-studio render bench.yml                            # diagram (SVG, PNG), HTML page and BOM from WireViz
harness-design-studio drc bench.yml --config config               # check the design rules
harness-design-studio plan bench.yml                              # write the harness plan bench.ods
harness-design-studio export bench.yml -o out --config config     # all outputs in one go
harness-design-studio config config --apply-profile ecss-q-st-30-11c  # opt-in ECSS profile, to review
harness-design-studio wires bench.yml --export wires.csv          # the wire list as CSV
harness-design-studio diff --rev HEAD bench.yml                   # what changed since the last commit
harness-design-studio library save bench.yml J1 --dir library    # keep a connector in a library
```

## Where the extra data goes

WireViz does not hold all the data of a flight harness. Harness Design Studio keeps the extra data in two optional places. It never writes custom keys into the `.yml` file.

| File | What it holds |
| --- | --- |
| `<harness>.meta.yaml` (next to `<harness>.yml`) | Data per connector, pin and wire: mating device, ICD, current, level, direction, role, part IDs, shield ends, twisted groups. Also the waivers (each with a written reason) and the layout of the Workbench. |
| `config/` folder | Team values that the rules need: `derating.json`, `emc.json`, `segregation.json`, `parts.json`, `plan.json`. A file with `"placeholder": true` is not reviewed yet, and the rules do not use it. |

## Documents

| You want to | Read |
| --- | --- |
| Make your first harness | [Getting started](docs/GETTING_STARTED.md) |
| Use the command line | [Command line reference](docs/CLI.md) |
| Write a sidecar or a config file | [Sidecar and config format](docs/META_FORMAT.md) |
| Know what each rule checks | [ECSS rules](docs/ECSS_RULES.md) |
| Find all documents | [Documentation index](docs/INDEX.md) |
| Know how Harness Design Studio relates to WireViz | [WireViz in this repository](docs/WIREVIZ_IN_THIS_REPOSITORY.md) |
| See what changed | [Changelog](CHANGELOG.md) |
| Work on the code | [Contributing](CONTRIBUTING.md) |

The older standalone program (HDS 5.3) is no longer on this branch. Its code and history are on the branch `archive/standalone-hds-5.3`.

## Legal notes

- **Licence.** This repository is licensed under the GNU General Public Licence, version 3 only (GPL-3.0-only). The full text is in [`LICENSE`](LICENSE).
- **No warranty.** The software is provided as is, without warranty of any kind. See sections 15 and 16 of the GPL-3.0. Check all results before you use them.
- **Intended use.** Harness Design Studio supports harness design work. It makes no claim of compliance with a standard. Qualified engineers must check each design under their own processes.
- **Status.** This is a free, non-commercial project. There is no support, no service level and no promise of updates.
- **How it was made.** An AI coding assistant generated most of the Harness Design Studio code, tests and documents. The owner of the repository set the requirements and reviewed the work.
- **WireViz.** Harness Design Studio uses WireViz (GPL-3.0) as its engine and does not change it. This project is not affiliated with the WireViz project.
- **Privacy.** Harness Design Studio works offline. It collects no personal data and sends nothing over a network.

---

<details>
<summary>Original WireViz README (this repository is a fork of WireViz)</summary>

# Original WireViz README

The text below is the README of [wireviz/WireViz](https://github.com/wireviz/WireViz), taken from `docs/README.md` at commit [`e4fe099`](https://github.com/wireviz/WireViz/commit/e4fe099f8c7b86736aee7b4227cc794b6e8b36f0) (2025-01-16, WireViz 0.4.1). Its text is the upstream text. Its headings are one level lower and its relative links point to the right place in this repository. The known problems of that code, which this repository does not change, are listed under [Known problems](docs/WIREVIZ_IN_THIS_REPOSITORY.md#known-problems-in-the-bundled-upstream-wireviz-code-not-changed-in-this-repository). An untouched copy is in [`docs/upstream/README.upstream.md`](docs/upstream/README.upstream.md). The steps to refresh it are in [Refresh the embedded README](docs/WIREVIZ_IN_THIS_REPOSITORY.md#refresh-the-embedded-readme).

<!-- BEGIN UPSTREAM README -->

## WireViz


[![PyPI - Version](https://img.shields.io/pypi/v/wireviz.svg?colorB=blue)](https://pypi.org/project/wireviz/)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/wireviz.svg?)](https://pypi.org/project/wireviz/)
[![PyPI - Downloads](https://img.shields.io/pypi/dm/wireviz)](https://pypi.org/project/wireviz/)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

### Summary

WireViz is a tool for easily documenting cables, wiring harnesses and connector pinouts. It takes plain text, YAML-formatted files as input and produces beautiful graphical output (SVG, PNG, ...) thanks to [GraphViz](https://www.graphviz.org/). It handles automatic BOM (Bill of Materials) creation and has a lot of extra features.


### Features

* WireViz input files are fully text based
  * No special editor required
  * Human readable
  * Easy version control
  * YAML syntax
  * UTF-8 input and output files for special character support
* Understands and uses color abbreviations as per [IEC 60757](https://en.wikipedia.org/wiki/Electronic_color_code#Color_band_system) (black=BK, red=RD, ...)
  <!-- * Optionally outputs colors as abbreviation (e.g. 'YE'), full name (e.g. 'yellow') or hex value (e.g. '#ffff00'), with choice of UPPER or lower case (#158) -->
* Auto-generates standard wire color schemes and allows custom ones if needed
  * [DIN 47100](https://en.wikipedia.org/wiki/DIN_47100) (WT/BN/GN/YE/GY/PK/BU/RD/BK/VT/...)
  * [IEC 60757](https://en.wikipedia.org/wiki/Electronic_color_code#Color_band_system)   (BN/RD/OR/YE/GN/BU/VT/GY/WT/BK/...)
  * [25 Pair Color Code](https://en.wikipedia.org/wiki/25-pair_color_code#Color_coding) (BUWH/WHBU/OGWH/WHOG/GNWH/WHGN/BNWH/...)
  * [TIA/EIA 568 A/B](https://en.wikipedia.org/wiki/TIA/EIA-568#Wiring)  (Subset of 25-Pair, used in CAT-5/6/...)
* Understands wire gauge in mm² or AWG
  * Optionally auto-calculates equivalent gauge between mm² and AWG
* Is suitable for both very simple cables, and more complex harnesses.
* Allows for easy-autorouting for 1-to-1 wiring
* Generates BOM (Bill of Materials)

_Note_: WireViz is not designed to represent the complete wiring of a system. Its main aim is to document the construction of individual wires and harnesses.


### Examples

#### Demo 01

[WireViz input file](examples/demo01.yml):

```yaml
connectors:
  X1:
    type: D-Sub
    subtype: female
    pinlabels: [DCD, RX, TX, DTR, GND, DSR, RTS, CTS, RI]
  X2:
    type: Molex KK 254
    subtype: female
    pinlabels: [GND, RX, TX]

cables:
  W1:
    gauge: 0.25 mm2
    length: 0.2
    color_code: DIN
    wirecount: 3
    shield: true

connections:
  -
    - X1: [5,2,3]
    - W1: [1,2,3]
    - X2: [1,3,2]
  -
    - X1: 5
    - W1: s
```

Output file:

![Sample output diagram](examples/demo01.png)

[Bill of Materials](examples/demo01.bom.tsv) (auto-generated)

#### Demo 02

![](examples/demo02.png)

[Source](examples/demo02.yml) - [Bill of Materials](examples/demo02.bom.tsv)

#### Syntax, tutorial and example gallery

Read the [syntax description](docs/syntax.md) to learn about WireViz' features and how to use them.

See the [tutorial page](tutorial/readme.md) for sample code, as well as the [example gallery](examples/readme.md) to see more of what WireViz can do.


### Usage

#### Installation

##### Requirements

WireViz requires Python 3.7 or later.

WireWiz requires GraphViz to be installed in order to work. See the [GraphViz download page](https://graphviz.org/download/) for OS-specific instructions.

_Note_: Ubuntu 18.04 LTS users in particular may need to separately install Python 3.7 or above, as that comes with Python 3.6 as the included system Python install.

##### Installing the latest release

The latest WireViz release can be downloaded from [PyPI](https://pypi.org/project/wireviz/) with the following command:
```
pip3 install wireviz
```

##### Installing the development version

Access to the current state of the development branch can be gained by cloning the repo and installing manually:

```
git clone <repo url>
cd <working copy>
git checkout dev
pip3 install -e .
```

If you would like to contribute to this project, make sure you read the [contribution guidelines](docs/CONTRIBUTING.md)!

#### How to run

```
$ wireviz ~/path/to/file/mywire.yml
```

Depending on the options specified, this will output some or all of the following files:

```
mywire.gv         GraphViz output
mywire.svg        Wiring diagram as vector image
mywire.png        Wiring diagram as raster image
mywire.bom.tsv    BOM (bill of materials) as tab-separated text file
mywire.html       HTML page with wiring diagram and BOM embedded
```

Wildcards in the file path are also supported to process multiple files at once, e.g.:
```
$ wireviz ~/path/to/files/*.yml
```

To see how to specify the output formats, as well as additional options, run:

```
$ wireviz --help
```


#### (Re-)Building the example projects

Please see the [documentation](docs/buildscript.md) of the `build_examples.py` script for info on building the demos, examples and tutorial.

### Changelog

See [CHANGELOG.md](docs/CHANGELOG.md)


### Status

This is very much a work in progress. Source code, API, syntax and functionality may change wildly at any time.


### License

[GPL-3.0](LICENSE)

<!-- END UPSTREAM README -->


</details>
