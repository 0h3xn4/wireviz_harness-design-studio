# Requirement trace

This page tells how the requirements of Harness Design Studio trace to the code and to the tests. It is for the developers and the reviewers of the tool.

## Contents

- [The trace file](#the-trace-file)
- [The trace and the map of 5.3.0](#the-trace-and-the-map-of-530)
- [The components](#the-components)
- [The metrics](#the-metrics)
- [Change the trace](#change-the-trace)

## The trace file

The file [`traceability.csv`](traceability.csv) holds the requirements of this tool, one row each. The rules of the repository (`CLAUDE.md`) and the user documents are the source of the requirements.

| Column | Contents |
| --- | --- |
| `id` | The ID of the requirement, for example `R-CORE-01`. |
| `requirement` | The requirement, in one sentence. |
| `source` | Where the requirement comes from: a rule of `CLAUDE.md` or a page in `docs/`. |
| `code` | The files or folders that meet the requirement, separated by `; `. |
| `tests` | The tests that verify it, as `path::test_function`, separated by `; `. |
| `req_5_3` | The requirements of Harness Design Studio 5.3.0 that this requirement covers, separated by `; `. It can be empty. |

`tests/test_traceability.py` checks the file:

- Each ID is there once.
- Each file and folder of `code` exists.
- Each test of `tests` exists.
- Each ID of `req_5_3` is a row of the map of 5.3.0.
- Each of the eight rules of `CLAUDE.md` has a requirement.
- Each `source` that is not a rule of `CLAUDE.md` is a file of the repository.

## The trace and the map of 5.3.0

The file [`requirements_5.3_map.csv`](requirements_5.3_map.csv) has a different job. It lists the 187 requirements of the older program, Harness Design Studio 5.3.0. For each of them, it tells whether this tool meets it, still has to build it, or cannot meet it on the WireViz core. The page [Requirements of 5.3.0](REQUIREMENTS_5.3.md) explains it.

The trace file lists the requirements of this tool. The column `req_5_3` links the two files: it names the rows of the map that a requirement of this tool covers. The trace file does not copy the status or the notes of the map.

## The components

The page [Components](COMPONENTS.md) lists each module of `src/hds` with its layer, its purpose, its inputs and outputs, its imports and the requirements that name it. It ends with the trace from each requirement to its components. `tools/components.py` makes the page from the code and from the trace file. The release PR makes it again; its CI job `generated` fails when the page is not current.

The layers of the page are the import boundaries of the code. `tests/test_architecture.py` checks them.

## The metrics

`tools/metrics.py` collects the size, complexity and test metrics of the code: the files, the lines, the lines of code, the functions and their complexity, the test functions, the rules, the commands and the requirements of the trace. The output is JSON. The same code gives the same bytes.

To collect the metrics, type:

```
python tools/metrics.py -o metrics.json
```

To add the line coverage, make a coverage report with coverage.py (`coverage json`). Then give it with `--coverage coverage.json`.

## Change the trace

1. Add or change the row in `docs/traceability.csv`. Parallel branches use separate blocks of row numbers. Git merges the file with the union driver (`.gitattributes`), so a local merge keeps the new rows of both sides.
2. Run the tests: `pytest tests/test_traceability.py`.
3. The release PR types `python tools/components.py` to make the page *Components* again.
