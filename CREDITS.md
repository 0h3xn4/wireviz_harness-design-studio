# Credits and sources

Harness Design Studio is built on the work of other people. This page names each work that the program, its packages and its documents use or refer to, with its authors and its licence. The licence texts ship with the program (see [Where the licence texts are](#where-the-licence-texts-are)). Read the [Disclaimer](DISCLAIMER.md) too: none of the people or bodies on this page made, checked or endorsed Harness Design Studio.

## Contents

- [The engine: WireViz](#the-engine-wireviz)
- [Programs and libraries that the program uses](#programs-and-libraries-that-the-program-uses)
- [Fonts and icons in the program](#fonts-and-icons-in-the-program)
- [What the release packages also hold](#what-the-release-packages-also-hold)
- [Tools that build and test the program](#tools-that-build-and-test-the-program)
- [Standards and documents that the program refers to](#standards-and-documents-that-the-program-refers-to)
- [The example data](#the-example-data)
- [The tutorial videos](#the-tutorial-videos)
- [How the program was made](#how-the-program-was-made)
- [Where the licence texts are](#where-the-licence-texts-are)

## The engine: WireViz

| Work | Authors | Licence | Where it is |
| --- | --- | --- | --- |
| [WireViz](https://github.com/wireviz/WireViz) 0.4.1 | Daniel Rojas and the WireViz contributors | GPL-3.0 | `src/wireviz/`, `examples/`, `tutorial/`, `docs/upstream/` and the other upstream pages of `docs/` |

This repository is a fork of WireViz. Harness Design Studio calls WireViz for each harness drawing, BOM and HTML page, and does not change the WireViz code. The original WireViz README is at the end of the [README](README.md#original-wireviz-readme). How the program uses WireViz is in [WireViz in this repository](docs/WIREVIZ_IN_THIS_REPOSITORY.md). This project is not affiliated with the WireViz project.

## Programs and libraries that the program uses

| Work | Authors (as the work states them) | Licence | What it does here |
| --- | --- | --- | --- |
| [Graphviz](https://graphviz.org) | AT&T Corp. and the Graphviz authors | EPL-1.0 | The program `dot` lays out and draws each WireViz diagram |
| [Python](https://www.python.org) | Python Software Foundation | PSF-2.0 | The language and run time of the program |
| [Qt](https://www.qt.io) and [Qt for Python](https://pyside.org) (PySide6, shiboken6) | The Qt Company and the Qt for Python Team | LGPL-3.0-only (or GPL-2.0-only or GPL-3.0-only) | The Workbench windows |
| [click](https://github.com/pallets/click) | Pallets | BSD-3-Clause | The command line |
| [PyYAML](https://pyyaml.org) | Kirill Simonov, Ingy döt Net | MIT | Reads and writes the YAML files |
| [Pillow](https://python-pillow.org) | Secret Labs AB, Fredrik Lundh, Jeffrey A. Clark and contributors | MIT-CMU | Draws the pages of the PDF outputs and the PNG pictures; WireViz reads image sizes with it |
| [graphviz (Python package)](https://github.com/xflr6/graphviz) | Sebastian Bank | MIT | Runs `dot` for WireViz |
| [openpyxl](https://openpyxl.readthedocs.io) and et-xmlfile | The openpyxl authors | MIT | Reads `.xlsx` parts lists and wire lists |
| [defusedxml](https://github.com/tiran/defusedxml) | Christian Heimes | PSF-2.0 | Reads the XML of `.ods` files safely |
| [typing_extensions](https://github.com/python/typing_extensions) (imported by click) | Guido van Rossum, Jukka Lehtosalo, Łukasz Langa, Michael Lee and the typing_extensions contributors | PSF-2.0 | Typing helpers that click imports; the frozen programs hold it |

The exact version of each Python package of a release is in its SBOM (`sbom-*.cdx.json` in the release bundle). `tools/collect_licences.py` reads the licence of each package from the package itself and stops the build when a licence cannot be combined with GPL-3.0-only.

## Fonts and icons in the program

| Work | Authors | Licence | Where it is |
| --- | --- | --- | --- |
| [Inter](https://github.com/rsms/inter) (font) | The Inter Project Authors | SIL Open Font License 1.1 | `src/hds/fonts/`; Inter and Inter SemiBold are also embedded, with only the letters each document uses, in every PDF that Harness Design Studio writes (the harness sheet, the connection overview, the block diagram), which the licence allows. The embedded font keeps its copyright and licence notice. The PDF documents in the packages embed it too. |
| [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) (font) | The JetBrains Mono Project Authors | SIL Open Font License 1.1 | `src/hds/fonts/`; also embedded in the PDF documents in the packages (the code and commands) |
| [Lucide](https://lucide.dev) (icon shapes), with parts from [Feather](https://feathericons.com) | Lucide Contributors; Cole Bemis | ISC and MIT | `src/hds/gui/icons.py`, `src/hds/gui/resources/` |

The program icon, the banner and the pictures of the documents are made for Harness Design Studio (GPL-3.0-only).

## What the release packages also hold

The `.deb`, `.tar.gz`, Windows setup and `.zip` packages hold a complete program: Python, the packages above, Qt and Graphviz.

- **Linux.** Graphviz and the libraries that Graphviz and Qt need come from the Ubuntu 24.04 packages. The Debian copyright file of each Ubuntu package is in `LICENSES/ubuntu/`, and the licence texts that these files name from `/usr/share/common-licenses` are in `LICENSES/ubuntu/common-licenses/`.
- **Windows.** Graphviz comes from its Windows release. It brings the libraries GTS, cairo, pixman, Pango, GLib, libffi, gettext (libintl), GNU libiconv, PCRE2, HarfBuzz, GNU FriBidi, FreeType, Fontconfig, Expat, libpng, zlib, bzip2 and Brotli, and the Microsoft Visual C++ run time. `LICENSES/graphviz-windows/README.txt` names the project and the licence of each file.
- **Python.** `LICENSES/Python.txt` also holds the licences of the code that is compiled into Python, for example libmpdec and HACL\*. On Windows, Python, Qt and Graphviz bring the Microsoft Visual C++ run time and the Windows Universal C Runtime (`LICENSES/graphviz-windows/msvc-runtime.txt`).
- **Pillow.** The Pillow wheel brings its own copies of libraries: libavif, Brotli, FreeType, HarfBuzz, libjpeg-turbo, Little CMS, liblzma, OpenJPEG, libpng, libtiff, libwebp, libXau, libxcb and Zstandard (on Linux in the folder `pillow.libs`). The licence file of Pillow in `LICENSES/` holds their licence texts, and the Linux SBOM names the licence of each library.
- **FreeType.** The packages hold FreeType (in the Windows Graphviz bundle, and on Linux from Ubuntu when Graphviz needs it). This software is based in part on the work of the FreeType Team ([freetype.org](https://freetype.org)). Portions of this software are copyright © The FreeType Project. All rights reserved.
- **Qt.** Qt and Qt for Python are offered under the LGPL-3.0-only, the GPL-2.0-only, the GPL-3.0-only or a commercial licence of The Qt Company. The packages use them under the LGPL-3.0-only (`LICENSES/LGPL-3.0.txt`) and hold no commercial Qt licence; the notice of the commercial licence that the Windows wheels of Qt for Python carry is not copied into the packages. The Qt libraries hold code of other authors (for example zlib, HarfBuzz, PCRE2, libjpeg, libpng, libtiff, libwebp and the Unicode data); `LICENSES/qt-third-party.txt` in each package lists it with the copyright lines and licence texts that Qt names in the `qt_attribution.json` files of the same Qt version, and the other libraries in the Qt folder of the package: ICU 73.2 on Linux, and on Windows Mesa 11.2.2 with LLVM 3.6.2, the software OpenGL `opengl32sw.dll`.
- **Both.** The packages are made with [PyInstaller](https://pyinstaller.org) (GPL-2.0-or-later with the PyInstaller bootloader exception; the run-time hooks that it puts into each program are Apache-2.0; both licence texts are in `LICENSES/pyinstaller.txt`). The Windows setup is made with [Inno Setup](https://jrsoftware.org/isinfo.php) by Jordan Russell, with portions by Martijn Laan (the Inno Setup License).
- **Source code.** `LICENSES/SOURCES.txt` in each package names the version of each part and where its source code is. Each release also has the source code of the bundled parts under the LGPL, the GPL and the EPL, in the exact versions of its packages, as release files: `harness-design-studio-<version>-source-linux.tar` (Qt, Qt for Python and the Ubuntu source package of each bundled Ubuntu library and of Graphviz) and `harness-design-studio-<version>-source-windows.tar` (Qt, Qt for Python, Graphviz, GTS, cairo, Pango, GLib, gettext, libiconv and FriBidi, with the build recipe that the Graphviz project used). `MANIFEST.tsv` in each archive names every file with its SHA-256 and where it came from.

## Tools that build and test the program

These tools are not in the program or its packages. The project uses them to test the program, to check its packages and to make its documents: pytest and its plug-ins (pytest-qt, pytest-xdist, pytest-timeout, pytest-cov) with coverage.py, mypy, Ruff, jsonschema, the REUSE tool (the licence lines of every file), markdown-it-py, pypdf, Playwright with Chromium (the PDF documents), the CycloneDX format (the SBOMs), the advisory databases of osv.dev (the vulnerability scan), lintian (the check of the `.deb`), strace and Xvfb (the offline audit and the Workbench tests on Linux) and GitHub Actions.

## Standards and documents that the program refers to

The rules, the plans and the manuals name these documents. Harness Design Studio does not hold the documents. It names their clauses, and some config files of the examples and the opt-in profile hold values that a person copied from them. Get each document from its publisher and check each value against it.

| Document | Publisher | Where the program uses it |
| --- | --- | --- |
| ECSS-Q-ST-30-11C Rev.2, Derating of EEE components | European Cooperation for Space Standardization (ECSS) | The requirement IDs of the rules, the family-group codes, the opt-in derating profile |
| ECSS-E-ST-20-07C Rev.2, Electromagnetic compatibility | ECSS | The requirement IDs of the rules |
| ESCC 3901, wires and cables | European Space Components Coordination (ESCC) | One requirement ID of the rules |
| NASA-STD-8739.4A with Change 4, Workmanship Standard for Crimping, Interconnecting Cables, Harnesses, and Wiring | NASA | The workmanship references of the opt-in profile `nasa-std-8739.4a` and of `workmanship.json` in the flatsat example |
| MIL-STD-681, the colour code by pin number | U.S. Department of Defense | The shipped pigtail colour code `MIL-STD-681`: Table I of MIL-STD-681F with Change 1 in order, as Glenair prints it in "MIL-STD-681 Color Code Chart for Micro-D Connectors" |
| MIL-DTL-83513, micro-D connectors | U.S. Department of Defense | A name of a connector family in the examples and of the opt-in profile `mil-dtl-83513`; the shipped pigtail colour code `MIL-DTL-83513/3` (note 5 of that sheet). The specification gives no contact current rating |
| MIL-DTL-24308, D-subminiature connectors | U.S. Department of Defense | The pin faces of the high-density D-sub inserts (arrangement 2) in the Inspector and the connection overview |
| Micro-D Performance Specifications (page A-12, Rev. 12.07.20), which names EIA-364-70 as the test of its current rating | Glenair, Inc. | The contact rating of 3 A of the opt-in profile `mil-dtl-83513`: a maker's rating, not a value of MIL-DTL-83513 |
| IEC 60757, DIN 47100 and the other colour codes of WireViz | IEC, DIN and the other publishers | The colour names and codes of WireViz (`docs/syntax.md`) |

## The example data

The examples in `src/hds/examples/`, `examples/` and `tutorial/` are made up to show the program. Their parts, makers (`EXAMPLE`), part numbers, values and requirement IDs are examples. They are not real data and are not approved for any use. A part in the examples that has `unverified: true` is marked as such in the program.

## The tutorial videos

The four [tutorial videos](README.md#tutorial-videos) were made for Harness Design Studio (GPL-3.0-only). They show the Workbench of version 6.43 with the made-up flatsat example; the slides use the Inter font.

| Work | Authors | Licence | What it did for the videos |
| --- | --- | --- | --- |
| [Chatterbox Turbo](https://github.com/resemble-ai/chatterbox) (text to speech) | Resemble AI | MIT | Spoke the narration. The voice is an AI voice made from a voice sample of the owner of the repository, with the owner's consent. |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) with the Whisper model `small.en` | SYSTRAN; OpenAI | MIT | Listened to the narration to find misspoken words |
| [FFmpeg](https://ffmpeg.org) | The FFmpeg developers | LGPL-2.1-or-later (parts GPL) | Encoded the videos and mixed in the narration |
| [LibreOffice](https://www.libreoffice.org) Calc | The Document Foundation and the LibreOffice contributors | MPL-2.0 | Printed the pages of a harness plan that video 4 shows |

None of these tools is in the program, its packages or the videos as code.

## How the program was made

An AI coding assistant generated most of the Harness Design Studio code, tests and documents. The owner of the repository set the requirements and reviewed the work.

## Where the licence texts are

- **This program and WireViz:** GPL-3.0-only, in [`LICENSE`](LICENSE). Copyright 2020-2026 Daniel Rojas and the WireViz contributors; 2026 0h3xn4.
- **The fonts and the icons:** beside them in `src/hds/fonts/` and `src/hds/gui/resources/`; [`REUSE.toml`](REUSE.toml) names their authors and licences.
- **The files of the repository:** each file names its licence in its SPDX lines or in [`REUSE.toml`](REUSE.toml), and the folder [`LICENSES/`](LICENSES) holds each licence text that they name (`reuse lint` checks it).
- **The release packages:** the folder `LICENSES/` of the installed program holds the licence text of Python, of each Python package, of Qt, of Graphviz and of each library, and `SOURCES.txt`.

When a work on this page is missing or named wrongly, please tell us in an [issue](https://github.com/0h3xn4/wireviz_harness-design-studio/issues).
