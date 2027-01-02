# WireViz in this repository

This page tells how this repository relates to [WireViz](https://github.com/wireviz/WireViz). It is for people who also use WireViz, or who work on this repository.

## How Harness Design Studio uses WireViz

- This repository is a fork of WireViz. The WireViz package is in `src/wireviz`. It is WireViz 0.4.1 (commit `e4fe099`), unchanged. `tests/test_wireviz_core.py` compares the hash of each upstream file with `tests/wireviz_upstream.sha256`.
- WireViz is the core engine of Harness Design Studio. Harness Design Studio calls `wireviz.parse()` for each harness, diagram, BOM and HTML page. It has no second data model and no second renderer of a harness.
- One part is not a harness: the system block diagram of a project (`system.blocks.yaml`, see [Block diagram format](BLOCKS_FORMAT.md)). It holds blocks, subsystems and typed interfaces, no connectors, pins or wires, so WireViz cannot hold it. Harness Design Studio has its own small model and drawing for it (`src/hds/blocks/`, `src/hds/block_outputs`). A block diagram never writes wires or pins into a harness; a harness refers to it only through its sidecar (`harness.implements`).
- A second part is not a WireViz drawing: the connection overview of a harness (`src/hds/overview.py`, `src/hds/overview_pdf.py`, **View > Connection overview** and `export --overview-pdf`). It shows one box per connector with its pin face and the wires between the same two ends as one line with a count. It reads the harness through `src/hds/adapter.py` and writes nothing into it. It never draws single wires, the BOM or the WireViz drawing.
- The PDF for print (`export --pdf`, `src/hds/harness_pdf.py`) puts the picture and the BOM rows that `wireviz.parse()` returns on a sheet with a title frame. It draws nothing of the harness.
- A harness is a pure WireViz `.yml` file. Standard `wireviz` can read and render each file that Harness Design Studio writes.
- The drawing that Harness Design Studio exports has one addition: the revision line at its bottom right (the last entry of `metadata.revisions`, its date and `metadata.pn`). WireViz draws it, from a `tweak.append` that Harness Design Studio adds to the data that `wireviz.parse()` gets; the `.yml` file is not changed. A harness with a graph label of its own (`tweak`) gets no revision line, so its drawing is the same as the one of upstream WireViz, byte for byte.
- Harness Design Studio gives the `graphviz` Python package, which WireViz uses to run `dot`, the full path of `dot` (so that no `dot` of the current folder runs) and a time limit for each `dot` call (`src/hds/dot_limit.py`). The WireViz code itself is not changed for this.
- The data that WireViz does not hold goes into the sidecar `<harness>.meta.yaml` and the `config/` folder. See [Sidecar and config format](META_FORMAT.md).
- One install gives the upstream command `wireviz` and the commands of Harness Design Studio: `harness-design-studio` and `harness-design-studio-gui`, with the short names `hds` and `hds-gui`. `wireviz --version` shows the WireViz version. `harness-design-studio --version` shows both versions.

| | WireViz (upstream) | Harness Design Studio |
| --- | --- | --- |
| Code | `src/wireviz` | `src/hds` |
| Documents | `docs/upstream/README.upstream.md`, `docs/syntax.md`, `docs/advanced_image_usage.md`, `docs/buildscript.md`, `docs/CONTRIBUTING.md`, `docs/CHANGELOG.md`, `tutorial/`, `examples/` | The root `README.md` and the files that [the documentation index](INDEX.md#harness-design-studio) lists, for example `docs/GETTING_STARTED.md`, `docs/CLI.md`, `docs/META_FORMAT.md`, `docs/BLOCKS_FORMAT.md` and `docs/ECSS_RULES.md` |
| Continuous integration | `.github/workflows/main.yml` (builds the examples) | `.github/workflows/ci.yml`, `offline-audit.yml`, `real-platform.yml`, `release.yml`, `release-check.yml` |

The older standalone program (HDS 5.3) did not use WireViz code. It is on the branch `archive/standalone-hds-5.3`.

## Refresh the embedded README

The root `README.md` holds the WireViz README below the line `# Original WireViz README`, between the comments `<!-- BEGIN UPSTREAM README -->` and `<!-- END UPSTREAM README -->`. Its headings are one level lower, and its relative links point to the correct place in this repository. An untouched copy is [`upstream/README.upstream.md`](upstream/README.upstream.md). The `docs/README.md` of this repository is not the upstream file: it is the way into the documents of Harness Design Studio, which GitHub shows when you open the `docs` folder.

To refresh it:

1. Copy the new upstream `docs/README.md` to `docs/upstream/README.upstream.md`.
2. Put its text between the two comments in the root `README.md`.
3. Add one `#` to each heading.
4. Change each relative link: remove `../` from a link that starts with `../`, and add `docs/` in front of each other relative link.
5. Run `pytest tests/test_docs_sync.py`. It compares the two texts.

## Known problems in the bundled upstream WireViz code (not changed in this repository)

The WireViz code in `src/wireviz` is never changed here. These problems of WireViz 0.4.1 remain. The workaround is given where there is one.

The problems of the input data (H-2 to H-5, H-9) also apply to a harness that you open in Harness Design Studio. Harness Design Studio avoids H-7 and H-8: it gives `parse()` a tuple of formats, a copy of the dict and a new list of image paths each time.

- **PNG output can delete your input file (H-1).** If the input file has no extension (for example `harness`) and you write PNG (`-f p`), the input is gone afterwards (only `harness.png` and `harness.orig` remain). Give input files a `.yml` extension.
- **One connector at both ends of a cable, addressed by pin labels, is wired wrongly (H-2).** `X1: A, W1: 1, X1: B` becomes a wire from pin 2 to pin 2. Numeric pins work; use pin numbers for such a connection.
- **Connector `loops` need pin numbers in order (H-3).** `loops` use the pin ID as the Graphviz port, so pin labels (`A`, `B`) or numbers that are not 1, 2, 3 ... (`5`, `6`) fail with `port ... unrecognized`. Pins in another order can be drawn between the wrong positions. Number the pins 1, 2, 3 in order.
- **`&`, `<` and `>` in text fields stop the rendering (H-4).** Pin labels, wire labels, types, manufacturers, notes and image captions fail with a "not well-formed" error. Write `&amp;` instead of `&`; it then appears as `&amp;` in the BOM `.tsv`.
- **YAML turns some labels into truth values or numbers (H-5).** Unquoted `NO`, `ON`, `OFF` and `Yes` become booleans, `007` becomes `7`, `1:30` becomes `90`. Quote such labels: `"NO"`, `"ON"`, `"007"`.
- **The TELALT colour code has a typo (H-6).** Its first five pairs have a one-colour ring (`BU` where the TEL code has `BUWH`).
- **`parse(output_formats="png")` does nothing or crashes (H-7).** A single string is documented as allowed, but only a tuple works. Pass `("png",)`.
- **`parse()` keeps state between calls (H-8).** `image_paths` is a mutable default that fills up, a dict given as input is changed (a second parse of it fails), and a `Path` or `str` for `image_paths` is rejected. Pass a fresh list of `Path` objects and a fresh dict each time.
- **The HTML page of the `din-6771` template fails the W3C checker (H-24).** `src/wireviz/templates/din-6771.html` declares the character set twice (`<meta charset="UTF-8">` and `<meta http-equiv="Content-Type" ...>`), which the Nu HTML Checker reports as an error. Browsers ignore the second one and show the page correctly. Harness Design Studio writes the page as WireViz makes it and does not change it (found by the validation of HDS 6.45.0, VAL2-07).
- **Cable wire numbers are not checked (H-9).** Wire `0` silently takes the colour of the last wire, a wire number above the wire count fails late with an `IndexError` that names no cable, `s` on a cable without a shield is accepted, and the same wire may be used twice. Check the numbers yourself.

Smaller upstream problems (H-10 to H-23) include text that is not escaped in the HTML and SVG output, `--prepend` that loses sections with the same name, templates that WireViz looks for next to the output, the AWG/mm² table, and a non-UTF-8 locale. `setup.py` reads its description without an encoding, so it fails under a non-UTF-8 locale (H-18).
