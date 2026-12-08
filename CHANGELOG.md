# Changelog

This page lists the changes of Harness Design Studio (`hds`). The changes of WireViz itself are in [`docs/CHANGELOG.md`](docs/CHANGELOG.md), the unchanged upstream file.

`hds --version` shows the `hds` version and the WireViz version, for example `hds 6.0.0 (WireViz 0.4.1)`.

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
