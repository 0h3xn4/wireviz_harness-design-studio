# Security policy

This is a free, non-commercial project. There is no support, no service level and no promise of updates.

## Report a vulnerability

Report it **privately** through GitHub. Open the *Security* tab of this repository and choose *Report a vulnerability*. Do not open a public issue with the details.

If the button is not shown, open a public issue that says only that you have a security report. Give no details, and ask for a private way to send it.

A good report gives the output of `hds --version`, what you did, what happened and what you expected. Do not send design data that you may not share.

## What to expect

The software is provided as is, without warranty of any kind. See sections 15 and 16 of the GPL-3.0. Check all results before you use them.

There is no promise of a reply time, a fix, a release date or support. Only the newest version is looked at.

## What `hds` does about security

- `hds` works offline. It imports no network module, fetches no remote data and opens no URL. `tests/test_offline.py` checks this.
- Before each release, the release workflow compares the SBOM of each platform with the PyPI advisories of osv.dev (`tools/check_vulnerabilities.py`). The workflow downloads that database; the tool itself reads a local file only. A known vulnerability, or a scan that cannot run, stops the release.
- The only program that `hds` starts is Graphviz `dot`: WireViz starts it to draw the diagram, and the Workbench starts `dot -V` to see if Graphviz is installed.
- `hds` reads the files that you give it: WireViz `.yml` files, the sidecar `.meta.yaml`, the JSON files of the config folder, and wire lists and parts lists (CSV, TSV, JSON, XLSX). It writes its outputs next to them or into the folder that you give.
- The parts import limits the size of a file (8 MB, and 64 MB unpacked for an `.xlsx`), the number of rows and the number of columns.
