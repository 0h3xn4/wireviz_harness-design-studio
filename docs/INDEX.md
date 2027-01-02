# Documentation index

This page lists the documents of this repository. The repository holds WireViz (the core engine) and Harness Design Studio, a thin layer over it.

## Start here

| You are | Read first | Then |
| --- | --- | --- |
| New to the tool | [Install](../README.md#install), [Your first harness](../README.md#your-first-harness) | [Quick start](QUICK_START.md), [Words used in this manual](QUICK_START.md#words-used-in-this-manual) |
| A systems engineer | [Plan the system](QUICK_START.md#plan-the-system) | [Part C of Getting started](GETTING_STARTED.md#part-c-the-block-diagram-for-systems-engineers), [Block diagram format](BLOCKS_FORMAT.md) |
| A harness designer or AIT engineer | [Build a harness](QUICK_START.md#build-a-harness) | [Part A of Getting started](GETTING_STARTED.md#part-a-the-workbench), [ECSS rules](ECSS_RULES.md) |
| Reviewing a design made with the tool | [Validation](VALIDATION.md) | [ECSS rules](ECSS_RULES.md), [Disclaimer](../DISCLAIMER.md) |
| Writing scripts or CI jobs | [Part B of Getting started](GETTING_STARTED.md#part-b-the-command-line) | [Command line reference](CLI.md) |
| Changing the code | [Contributing](../CONTRIBUTING.md) | [Components](COMPONENTS.md), [WireViz in this repository](WIREVIZ_IN_THIS_REPOSITORY.md) |

## Harness Design Studio

| Page | What it gives you |
| --- | --- |
| [Repository README](../README.md) | What Harness Design Studio is, how to install and start it, what it can do, and its status and licence |
| [Quick start](QUICK_START.md) | The two ways in: plan the system (block diagram) or build a harness (from a link, with library connectors); the setup lines of the start card; F1 in every window |
| [Getting started](GETTING_STARTED.md) | The first steps in the Workbench and on the command line: a small harness, save, check, waive, export; the block diagram of a project (highlight, fold, redundant pairs, lines, link sums, Import list, new harnesses from the links); your own types, harness fields, label pattern and team standard |
| [Command line reference](CLI.md) | Each command and option of Harness Design Studio, the exit codes and the outputs |
| [Sidecar and config format](META_FORMAT.md) | Each key of `<harness>.meta.yaml` and of the `config/` files, inline connectors, requirement IDs and team standards |
| [Block diagram format](BLOCKS_FORMAT.md) | Each key of `system.blocks.yaml`, the block diagram of a project (blocks, subsystems, interfaces), your own types (`config/types.json`), its check and the harnesses against it |
| [Examples](EXAMPLES.md) | The example harnesses and the example project of Harness Design Studio, and each command with its Workbench entry and its example |
| [ECSS rules](ECSS_RULES.md) | Each design rule with its requirement IDs, the checks that are never done, and the opt-in profile |
| [Validation](VALIDATION.md) | What the results of Harness Design Studio were compared with (ngspice, LibreOffice, KiCad, upstream WireViz, the standards), on how many cases, what failed and where it is fixed, and how to run the quick checks yourself |
| [Family-group codes](FAMILY_GROUPS.md) | A worksheet that maps the family-group codes of ECSS-Q-ST-30-11C to the part classes of `parts.json` |
| [WireViz in this repository](WIREVIZ_IN_THIS_REPOSITORY.md) | How Harness Design Studio uses WireViz, and the known problems of the bundled WireViz code |
| [Requirement trace](TRACEABILITY.md) | How each requirement of the tool traces to its code and its tests ([table](traceability.csv)), and the metrics tool |
| [Components](COMPONENTS.md) | Each module of `src/hds`: its layer, purpose, inputs, outputs and imports, made from the code |
| [Requirements of 5.3.0](REQUIREMENTS_5.3.md) | How each of the 187 requirements of Harness Design Studio 5.3.0 maps onto this tool: met, still to build, or not possible on the WireViz core ([table](requirements_5.3_map.csv)) |
| [Tutorial videos](videos/README.md) | Four short videos of the Workbench of version 6.43 with the made-up flatsat example, each with English subtitles |
| Manual pages ([`packaging/man/`](../packaging/man)) | `man harness-design-studio`, `man harness-design-studio-gui` and `man wireviz`: the commands in short, installed by the `.deb` |
| [Changelog](../CHANGELOG.md) | The changes of Harness Design Studio |
| [Contributing](../CONTRIBUTING.md) | How to propose a change, the rules and the tests |
| [Support](../.github/SUPPORT.md), [Security](../.github/SECURITY.md), [Code of conduct](../.github/CODE_OF_CONDUCT.md) | What to expect, what the program does about security and how to report a vulnerability, and how to take part in issues and pull requests |
| [Credits and sources](../CREDITS.md) | Each work that Harness Design Studio uses or refers to (WireViz, Graphviz, Qt, the Python packages, the fonts and icons, the libraries of the packages, the standards and the maker's data, the tools of the tutorial videos), with its authors and its licence |
| [Disclaimer](../DISCLAIMER.md) | No warranty, not certified, no claim of compliance, not endorsed by the sources, names and trademarks of their owners, made-up example data, the tutorial videos |

The release packages (the `.deb`, the `.tar.gz`, the `.zip` and the Windows setup) also hold these documents as a set of PDF documents, made by `tools/build_pdfs.py`. The `.deb` puts them into `/usr/share/doc/harness-design-studio/`; the other packages have them in the `docs` folder of the program. They are not separate files of the release. The wheel and the source do not hold them.

The older standalone program (HDS 5.3) and its documents are on the branch `archive/standalone-hds-5.3`.

## Upstream WireViz documentation

These pages belong to [WireViz](https://github.com/wireviz/WireViz). They are kept as upstream wrote them.

| Page | What it is |
| --- | --- |
| [Original README](upstream/README.upstream.md) | The WireViz README, unchanged. The text is also in the [repository README](../README.md#original-wireviz-readme). |
| [Syntax](syntax.md) | The WireViz input file syntax |
| [Advanced image usage](advanced_image_usage.md) | Images in connectors and cables |
| [Build script](buildscript.md) | How to rebuild the examples and the tutorial |
| [Contributing](CONTRIBUTING.md) | How to contribute to WireViz |
| [Changelog](CHANGELOG.md) | The WireViz changelog |
| [Tutorial](../tutorial/readme.md), [Examples](../examples/readme.md) | Sample files and the example gallery |
