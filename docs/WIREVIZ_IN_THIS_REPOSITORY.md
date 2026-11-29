# WireViz in this repository

This page is for people who also use WireViz, or who work on this repository. A new user of Harness Design Studio does not need it.

- This repository is a fork of [WireViz](https://github.com/wireviz/WireViz).
- Harness Design Studio is in [`HarnessDesignStudio/`](../HarnessDesignStudio/README.md). It is a separate program.
- The WireViz files stay byte for byte as at the fork base (decision D-220).

The sections below were moved here word for word from the root [`README.md`](../README.md) on 2026-11-29.

## What this repository adds to WireViz

| | WireViz (upstream) | This repository |
| --- | --- | --- |
| Program | The `wireviz` Python package in `src/wireviz`, with its `docs/`, `examples/` and `tutorial/` | Taken from WireViz 0.4.1 (commit `e4fe099`) and unchanged: every upstream file is byte for byte as at that commit. Some had been changed after the fork; the owner had them restored on 2026-11-10 (decision D-220). See [`HarnessDesignStudio/NOTICE`](../HarnessDesignStudio/NOTICE). |
| Second tool | — | **Harness Design Studio** in [`HarnessDesignStudio/`](../HarnessDesignStudio/README.md): a separate codebase. Harness Design Studio does not copy or import WireViz code (decision D-01). |
| Where each one's documents are | `docs/`, `tutorial/`, `examples/` | The tool's documents are in [`HarnessDesignStudio/docs/`](../HarnessDesignStudio/docs/README.md) and `HarnessDesignStudio/compliance/`. [`docs/INDEX.md`](INDEX.md) is the index of both. |
| README | [`docs/README.md`](README.md) (unchanged) | This file, with the original WireViz README embedded below (its text is the upstream text, with headings one level lower and some links changed); an identical copy of the upstream file is at [`docs/upstream/README.upstream.md`](upstream/README.upstream.md). |
| Continuous integration | WireViz's own workflows | The same, plus workflows for the tool: [`harness-ci.yml`](../.github/workflows/harness-ci.yml) (tests and the Ubuntu packages), [`harness-platforms.yml`](../.github/workflows/harness-platforms.yml) (the tests on Windows), [`harness-packages.yml`](../.github/workflows/harness-packages.yml) (the Windows packages, branches `pkg/**`) and [`release.yml`](../.github/workflows/release.yml) (publishes a release when a tag is pushed). |
| Install | `pip install wireviz` (needs GraphViz) | Separate: see the [quick start](../README.md#install). The two do not need each other. |

## Related tools

- **[WireViz](https://github.com/wireviz/WireViz)** draws single cables and harnesses from YAML. Harness Design Studio can export each harness as WireViz-style YAML (best effort, not checked with the WireViz program).
- **[KiCad](https://www.kicad.org/)**: connector pinouts of a device can be imported from a KiCad netlist ([how](../HarnessDesignStudio/docs/KICAD.md)).
- Moving data between this tool and other engineering tools is described, with what does and does not exist, in [Tips: working with other tools](../HarnessDesignStudio/docs/TIPS.md).

Next: [install it](../HarnessDesignStudio/docs/INSTALL.md), then [getting started](../HarnessDesignStudio/docs/GETTING_STARTED.md).

## Known problems in the bundled upstream WireViz code (not changed in this repository)

The pre-release audit ([`AUDIT.md`](../AUDIT.md), area H) read the WireViz code in `src/wireviz`. The owner decided that this code is never changed here, so these problems of upstream WireViz 0.4.1 remain. Each was reproduced by the audit; the workaround is given where there is an obvious one. They do not affect Harness Design Studio, which does not use WireViz code.

- **PNG output can delete your input file (H-1).** If the input file has no extension (for example `harness`) and you write PNG (`-f p`), the input is gone afterwards (only `harness.png` and `harness.orig` remain). Give input files a `.yml` extension.
- **One connector at both ends of a cable, addressed by pin labels, is wired wrongly (H-2).** `X1: A, W1: 1, X1: B` becomes a wire from pin 2 to pin 2. Numeric pins work; use pin numbers for such a connection.
- **Connector `loops` need pin numbers in order (H-3).** `loops` use the pin ID as the Graphviz port, so pin labels (`A`, `B`) or numbers that are not 1, 2, 3 ... (`5`, `6`) fail with `port ... unrecognized`; by reading the code, pins in another order are drawn between the wrong positions. Number the pins 1, 2, 3 in order.
- **`&`, `<` and `>` in text fields stop the rendering (H-4).** Pin labels, wire labels, types, manufacturers, notes and image captions fail with a "not well-formed" error. Write `&amp;` instead of `&`; it then appears as `&amp;` in the BOM `.tsv`.
- **YAML turns some labels into truth values or numbers (H-5).** Unquoted `NO`, `ON`, `OFF` and `Yes` become booleans, `007` becomes `7`, `1:30` becomes `90`. Quote such labels: `"NO"`, `"ON"`, `"007"`.
- **The TELALT colour code has a typo (H-6).** Its first five pairs have a one-colour ring (`BU` where the TEL code has `BUWH`).
- **`parse(output_formats="png")` does nothing or crashes (H-7).** A single string is documented as allowed, but only a tuple works. Pass `("png",)`.
- **`parse()` keeps state between calls (H-8).** `image_paths` is a mutable default that fills up, a dict given as input is changed (a second parse of it fails), and a `Path` or `str` for `image_paths` is rejected. Pass a fresh list of `Path` objects and a fresh dict each time.
- **Cable wire numbers are not checked (H-9).** Wire `0` silently takes the colour of the last wire, a wire number above the wire count fails late with an `IndexError` that names no cable, `s` on a cable without a shield is accepted, and the same wire may be used twice. Check the numbers yourself.

Smaller upstream findings (H-10 to H-23: unescaped text in HTML and SVG output, `--prepend` losing sections that share a name, templates searched next to the output, the AWG/mm2 table, a non-UTF-8 locale, and others) are listed in [`AUDIT.md`](../AUDIT.md). The packaging finding H-18 (`setup.py` reads its description without naming an encoding, so it fails under a non-UTF-8 locale) is upstream's again: a fix made in this fork was undone when the upstream files were restored (D-220).
