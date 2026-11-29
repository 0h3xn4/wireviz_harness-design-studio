# Install

The tool runs on **Ubuntu 24.04 or newer** (64-bit, x86) and, from version 1.2.0, also on **Windows 10 and 11** (64-bit). It needs no network, no administrator account for the per-user install, and no other software to be installed first (Python and Qt are inside the package). Version 1.1.0 and older are packaged for Ubuntu only; the Windows section below describes the packages from 1.2.0. The newest full release is 5.1.0 (2026-11-24; tag `v5.1.0` on commit `02274a8`, release workflow run 45508804560; not signed off by the owner), a minor release in which the list of examples has a second group, *Feature examples*: fourteen small projects that show one feature each, among them a project whose connectors are fully populated and two that show how to make a spliced harness, and a new project made from an example also gets the extensions and the device library the example keeps beside its model, and it saves a project in format 5 as 5.0.0 does; its page has the four packages, `SHA256SUMS`, its signature `SHA256SUMS.sigstore.json` and one release bundle, which holds the signature of each package (D-232). The patch release 5.1.1 is prepared and is published once it is tagged; in it the Release window can release a harness when the project asks for complete as-built records and they are not complete, with a reason, as the command line can; every place of the editor (As-built, Devices and Next step among them) can be reached from the Go menu in every role; a menu entry that is off says why; the area of versions has one name, Versions; and the editor names the command line where it has no control yet; it saves a project in format 5 as 5.1.0 does. Before 5.1.0 came the major release 5.0.0 (2026-11-24; tag `v5.0.0` on commit `4c9cea5`, release workflow run 45367229630; not signed off by the owner), that saves projects in **format 5**, after a one-time upgrade that a 4.x tool then opens read-only ([Upgrade a project](user-manual/upgrade-a-project.md#9-from-format-4-to-format-5-500)), and it can hold lengths to the mating face with the depth of a connector, a current per device pin, a splice in a harness made from a connection, where a shield end lands, and who checked a library device against which ICD. Before 5.0.0 came the patch release 4.4.1 (2026-11-23; tag `v4.4.1` on commit `27a3736`, release workflow run 45257560693; not signed off by the owner), in which the review of a library device (`update-device` and the editor's review window) also compares the ICD a connector came from (document, issue, link) and the level of a pin, so a new issue of a device's ICD shows as a change, and it saves a project in format 4 as 4.4.0 does. Before 4.4.1 came the minor release 4.4.0 (2026-11-23; tag `v4.4.0` on commit `e6eddc0`, release workflow run 45121757018; not signed off by the owner), in which a project can say that its pin names name the device at the other end, so that Generate gives each interface the port named after its far device and the pairing of a connection reads the far device off a pin name, and it can keep a signal map of its own names, which the pinout and KiCad imports apply; both are off until a project sets them, and it saves a project in format 4 as 4.3.0 does. Before 4.4.0 came the minor release 4.3.0 (2026-11-22; tag `v4.3.0` on commit `20bf8f1`, release workflow run 45045481035; not signed off by the owner), in which the build workbook of each harness has a sheet *Review*, the editor has a *Review* page, and a project can hold its own review checklist, whose ticks the person releasing records in the comment of the release, with no format change, the minor release 4.2.0 (2026-11-21; tag `v4.2.0` on commit `6848510`, release workflow run 44895975583; not signed off by the owner), in which the design rule check has four electrical rules more (43 in all: twisted pairs, shielded signals, signal levels and the directions of drawn wires), with no format change, the minor release 4.1.0 (2026-11-21; tag `v4.1.0` on commit `cb43f31`, release workflow run 44845387838; not signed off by the owner), in which the build workbook and the harness plan have a sheet *Production*, and a new project starts in the label format `harness_device_connector`, which a 4.0.x tool refuses, with no format change, the patch release 4.0.1 (2026-11-20; tag `v4.0.1` on commit `d45da91`, release workflow run 44741460590; not signed off by the owner), in which a project in any label format passes the export's own check of the written files, with no format change, and the major release 4.0.0 (2026-11-20; tag `v4.0.0` on commit `c0e0250`, release workflow run 44699532086; not signed off by the owner), the first that writes format 4, which can hold the rows of pins of a connector. 4.0.0, 4.0.1, 4.1.0, 4.2.0, 4.3.0, 4.4.0 and 4.4.1 save a project only in format 4, after a one-time upgrade ([Upgrade a project](user-manual/upgrade-a-project.md#8-from-format-3-to-format-4-400)), and a 3.x tool then opens that project read-only. Before them came the minor release 3.1.0 (2026-11-19; tag `v3.1.0` on commit `3b183e1`, release workflow run 44605455166; not signed off by the owner), which adds the search boxes of the harness plan (`SEARCH` and `ISNUMBER` in a conditional format), with no format change, the patch release 3.0.1 (2026-11-19; tag `v3.0.1` on commit `1c79beb`, release workflow run 44545771026; not signed off by the owner), in which the editor opens nothing with the system's default program (the guide shows in a window of the program, *Open* of an exported file is *Copy path*), with no format change, and the major release 3.0.0 (2026-11-19; tag `v3.0.0` on commit `711f204`, release workflow run 44444492708; not signed off by the owner), the first that writes format 3 (versions MAJOR.MINOR.PATCH in place of revision letters, the harness plan and splices). 3.0.0, 3.0.1 and 3.1.0 save a project only in format 3, after a one-time upgrade ([Upgrade a project](user-manual/upgrade-a-project.md#7-from-format-2-to-format-3-300)); a 2.x tool then opens that project read-only. Before 3.0.0 came the minor release 2.4.0 (2026-11-18; tag `v2.4.0` on commit `85df2a9`, release workflow run 44314903316; not signed off by the owner) in which a new project makes one harness that branches, the patch release 2.3.1 (2026-11-18; tag `v2.3.1` on commit `764061f`, release workflow run 44275039150; not signed off by the owner) with a new logo, the minor release 2.3.0 (2026-11-18; tag `v2.3.0` on commit `5104988`, release workflow run 44238914945; not signed off by the owner) with branching harnesses, the minor release 2.2.0 (2026-11-17; tag `v2.2.0` on commit `a90ef82`, release workflow run 44137517372; not signed off by the owner) with the device library, the patch release 2.1.1 (2026-11-17; tag `v2.1.1` on commit `5e99d3d`, release workflow run 44042996462; not signed off by the owner) with three fixes of 2.1.0, the minor release 2.1.0 (2026-11-17; tag `v2.1.0` on commit `97e7d24`, release workflow run 43993920392; not signed off by the owner) with several interfaces on one connector, and the patch release 2.0.1 (2026-11-16; tag `v2.0.1` on commit `69c5aac`, release workflow run 43903192546; not signed off by the owner); their pages have seven files too. Before them came the full release 2.0.0 (2026-11-15; tag `v2.0.0` on commit `e6a6763`, release workflow run 43743439114; not signed off by the owner), the first full release that writes format 2; each of its packages has a `.sigstore.json` bundle beside it. 2.0.0, 2.0.1, 2.1.0, 2.1.1, 2.2.0, 2.3.0, 2.3.1 and 2.4.0 save a project only in format 2, after a one-time upgrade ([Upgrade a project to format 2](user-manual/upgrade-a-project.md)); a 1.x tool then opens that project read-only. Before 2.0.0 came the release candidate 2.0.0rc1, published as a pre-release on 2026-11-12 (tag `v2.0.0rc1` on commit `8d1c268`, release workflow run 43175697733; not signed off by the owner), and the full release 1.17.1 (2026-11-11; tag `v1.17.1` on commit `cb72a3c`, release workflow run 43117202544), the first full release with signed packages. Before 1.17.1 came the release candidate 1.17.1rc2, the first signed release, published as a pre-release on 2026-11-11 (tag `v1.17.1rc2` on commit `7fae805`, release workflow run 43067874134; not signed off by the owner), and the full release 1.17.0 (2026-11-09; tag `v1.17.0` on commit `4c5a56c`, release workflow run 42616427035). The versions before it, what each added and how each was published are in [`STATUS.md`](STATUS.md) and the [changelog](../CHANGELOG.md). The releases 1.2.0 to 1.5.0 also carry macOS disk images; macOS is not supported any more (decision D-168) and 1.6.0 and later have none. The file names are listed under [Get the package](#get-the-package). The releases up to 1.17.0 are not signed; the releases after 1.17.0 are signed and attested (see [Check the signature](#check-the-signature)).

## Contents

- [Before you start (two minutes)](#before-you-start-two-minutes)
- [Get the package](#get-the-package)
- [A. The `.deb` package (recommended)](#a-the-deb-package-recommended)
- [B. The `.tar.gz` without administrator rights](#b-the-targz-without-administrator-rights)
- [Check that it works](#check-that-it-works)
- [Your first five minutes after installing](#your-first-five-minutes-after-installing)
- [If the app does not start](#if-the-app-does-not-start)
- [C. Run from source (developers)](#c-run-from-source-developers)
- [D. Windows (from 1.2.0)](#d-windows-from-120)
- [Where things are stored](#where-things-are-stored)

Pick **one** way. On Ubuntu, if you are unsure, use A. On Windows use D.

**Which version do you have?** Run `harness-design-studio --version`. These pages describe the command names that come after version 1.0.0: the command line tool is `harness-design-studio`, the editor `harness-design-studio-gui`, and `harness` is kept as a short alias of the command line tool. The packages of 0.1.0 and 1.0.0 only know the short name `harness` for the command line tool (their `harness-design-studio` is the editor), so type `harness` instead of `harness-design-studio` and `harness-design-studio --selftest` instead of `harness-design-studio-gui --selftest` there. These pages describe version 1.0.0 and later. If you still have the 0.1.0 packages, they lack the five examples (`minimal-satellite` and `flatsat` are new), the `design-worksheet.md` template, the wiring-diagram drawing with wire colours and *Edit > Wire colours…*: `harness-design-studio new --list` shows three examples (`blank`, `first-steps`, `small-satellite`) instead of five. See [`CHANGELOG.md`](../CHANGELOG.md) for what changed.

| | You are | Way |
| --- | --- | --- |
| **A** | an engineer who wants to use the tool | install the `.deb` package |
| **B** | the same, without administrator rights | unpack the `.tar.gz` and run `install.sh` |
| **C** | a developer or you want the newest source | run it from source |
| **D** | on Windows 10 or 11 (from 1.2.0) | run the setup program, or extract the portable `.zip` |

## Before you start (two minutes)

On Windows go straight to [D](#d-windows-from-120); it has its own checks. On Ubuntu, check that your machine is supported. Open a terminal (Ctrl+Alt+T) and run:

```
lsb_release -rs          # must print 24.04 or higher
uname -m                 # must print x86_64
```

If the first command is not found, run `cat /etc/os-release` and read `VERSION_ID`. Ubuntu 22.04 and older are not supported. Other Linux distributions are not supported either (Windows: see D, from version 1.2.0).

You also need about 500 MB of free disk space for the program (`df -h ~` shows it) and a screen of at least 1280 x 720 for the app. The command line tool works without a screen.

## Get the package

You need one file, either `harness-design-studio_<version>_amd64.deb` (way A), `harness-design-studio-<version>-linux-<arch>.tar.gz` (way B), `harness-design-studio-<version>-windows-x86_64-setup.exe` or `harness-design-studio-<version>-windows-x86_64.zip` (way D). Ask your tool administrator, or take it from one of these places:

- the **Releases** page of the project's repository (look for the newest version number). Version 5.1.0 (tag `v5.1.0`, published 2026-11-24) has these seven files attached (D-232); the release workflow (`.github/workflows/release.yml`) attaches them when a tag `vX.Y.Z` is pushed:

  | File | For | Way |
  | --- | --- | --- |
  | `harness-design-studio_5.1.0_amd64.deb` | Ubuntu 24.04 and newer, 64-bit | A |
  | `harness-design-studio-5.1.0-linux-x86_64.tar.gz` | Linux, without administrator rights | B |
  | `harness-design-studio-5.1.0-windows-x86_64-setup.exe` | Windows 10 and 11, 64-bit, the setup program | D |
  | `harness-design-studio-5.1.0-windows-x86_64.zip` | Windows 10 and 11, 64-bit, portable | D |
  | `SHA256SUMS` | the SHA-256 checksum of each package and of the release bundle | |
  | `SHA256SUMS.sigstore.json` | the Sigstore signature of `SHA256SUMS` | |
  | `harness-design-studio-5.1.0-release-bundle.tar` | everything else: the signatures of the packages, the SBOMs, the inventories, the notices, the offline-audit report and the source of the LGPL and GPL components; not needed to install | |

  Versions 1.0.0 and 1.1.0 have only the `.deb`, the `.tar.gz` and a `SHA256SUMS` file; 1.2.0 to 1.5.0 have the same packages as 1.6.0 to 5.1.0 and two macOS disk images that are not maintained any more (D-168); every release from 1.6.0 to 1.17.0 has the same four packages and `SHA256SUMS` as 5.1.0, without the Sigstore bundles, and 1.17.1rc2, 1.17.1, 2.0.0rc1 and 2.0.0 have them with the Sigstore bundles, and every other file of the release attached on its own (221 files for 2.0.0). From 2.0.1 (D-232; first used for 2.0.1, published on 2026-11-16, and used again for 2.1.0, 2.1.1 and 2.2.0, all three published on 2026-11-17, and for 2.3.0, 2.3.1 and 2.4.0, all three published on 2026-11-18, and for 3.0.0, 3.0.1 and 3.1.0, all three published on 2026-11-19, and for 4.0.0 and 4.0.1, both published on 2026-11-20, and for 4.1.0 and 4.2.0, both published on 2026-11-21, and for 4.3.0, published on 2026-11-22, and for 4.4.0 and 4.4.1, both published on 2026-11-23, and for 5.0.0 and 5.1.0, both published on 2026-11-24) a page has seven files: the four packages, `SHA256SUMS`, its signature `SHA256SUMS.sigstore.json` and one release bundle, `harness-design-studio-<version>-release-bundle.tar`, that holds everything else (see *Check the signature*). The release record (`compliance/SIGNOFF.md`, the *Publication* sections) says how each version was published. If the page of the version you want lists no package, use one of the other places or way C;
- the build artifacts of a CI run (Actions, then the run, then *Artifacts*): the artifact `harness-design-studio-ubuntu-24.04` of the CI run holds the `.deb`, the `.tar.gz` and the software bill of materials and licence report (no checksum file); the run of the workflow `harness-design-studio packages (Windows)` on a branch `pkg/...` keeps the Windows packages as the artifact `harness-design-studio-windows-x86_64`. Such a build is made again on another machine and is not the file of a release.

You can also build it yourself (way C, last section). That route needs no release files at all.

Copy the file to the machine. It never needs to reach the network.

**Check the file** if it came over a network or on a stick. The release lists a SHA-256 checksum for each file: the `SHA256SUMS` file on the release page (one file for all the packages of a release from 1.2.0) and `compliance/evidence/release_<version>_SHA256SUMS` in the repository (every release from 0.1.0 to 5.1.0, and the release candidates 1.17.1rc2 and 2.0.0rc1). For 5.1.0 they are:

| File | SHA-256 |
| --- | --- |
| `harness-design-studio_5.1.0_amd64.deb` | `c3e72b2ed9087df80bd6c2c41ac116924dae60394816e1025b9816c0231bb648` |
| `harness-design-studio-5.1.0-linux-x86_64.tar.gz` | `536728522c4d314a8467316863f183bc87a1c607df7acda44c71141bbeaf7b67` |
| `harness-design-studio-5.1.0-windows-x86_64-setup.exe` | `795d9d6001635dceeaed010fe617e7281feca1b7a4757008968c7585b6cca42b` |
| `harness-design-studio-5.1.0-windows-x86_64.zip` | `9adb235c662b438957872637918072f60c953171cf3058800ecb2d0a44f653bd` |
| `harness-design-studio-5.1.0-release-bundle.tar` | `8aaa2ef569f66fb2a109cfc81b36dae1da3c50a6447688d6c3ef29d326f23bf2` |

On Linux, put the package you downloaded and `SHA256SUMS` in one folder and run:

```
sha256sum -c SHA256SUMS --ignore-missing
```

It prints `<file>: OK` for the file you have (`--ignore-missing` skips the packages you did not download). To compare by hand, run `sha256sum <file>` and read the value against the table. On Windows: `Get-FileHash <file> -Algorithm SHA256` in PowerShell.

If a value differs, do not install the file. To check that the program you installed never uses the network and keeps your design data in the project, see [`VERIFY_OFFLINE.md`](VERIFY_OFFLINE.md) (30 minutes, Linux and Windows). The releases up to 1.17.0 are not signed (a recorded deviation, `compliance/DEVIATIONS.md` T-19), so for them the checksum is the only check you have. The releases after 1.17.0 are signed: check the signature as well (next section). A package built by CI is built again on another machine, so its checksum can differ from the recorded one. For such a package compute the checksum yourself (`sha256sum`) on the machine that built it and compare it with the file you received; the recorded list applies to the packages named in it.

### Check the signature

The releases after 1.17.0 are signed with [Sigstore](https://www.sigstore.dev/) without a key: the release workflow signs every package, `SHA256SUMS` and the SBOMs with the identity that GitHub gives to the workflow run, and it adds a build provenance attestation. Up to 2.0.0, for each file the release page has a `.sigstore.json` bundle. From 2.0.1 (D-232) the page has only the signature of `SHA256SUMS`, `SHA256SUMS.sigstore.json`; the signatures of the packages and of the SBOMs are in the folder `signatures/` of the release bundle `harness-design-studio-<version>-release-bundle.tar` on the same page. Unpack it (`tar -xf harness-design-studio-<version>-release-bundle.tar`) and copy the `.sigstore.json` file of your package next to the package before you run the commands below. `SHA256SUMS` lists the bundle too, so checking the signature of `SHA256SUMS` and then `sha256sum -c SHA256SUMS --ignore-missing` covers the packages and the bundle. Nothing here costs money and no private key exists. A valid signature shows that the file was made by the release workflow of this repository for a version tag, not who wrote the code. Releases up to 1.17.0 have no signature.

Install [cosign](https://docs.sigstore.dev/cosign/system_config/installation/) (and, for the attestation, the [GitHub command line tool](https://cli.github.com/)). Then, in the folder with the file and its bundle:

Linux:

```
cosign verify-blob \
  --bundle harness-design-studio_<version>_amd64.deb.sigstore.json \
  --certificate-identity-regexp '(?i)^https://github.com/0h3xn4/wireviz_harness-design-studio/\.github/workflows/release\.yml@refs/tags/v' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  harness-design-studio_<version>_amd64.deb
gh attestation verify harness-design-studio_<version>_amd64.deb --repo 0h3xn4/wireviz_harness-design-studio
```

Windows (PowerShell; the same two checks, with the file name of the setup program or the zip):

```
cosign verify-blob --bundle harness-design-studio-<version>-windows-x86_64-setup.exe.sigstore.json `
  --certificate-identity-regexp '(?i)^https://github.com/0h3xn4/wireviz_harness-design-studio/\.github/workflows/release\.yml@refs/tags/v' `
  --certificate-oidc-issuer https://token.actions.githubusercontent.com `
  harness-design-studio-<version>-windows-x86_64-setup.exe
gh attestation verify harness-design-studio-<version>-windows-x86_64-setup.exe --repo 0h3xn4/wireviz_harness-design-studio
```

`cosign` prints `Verified OK` when the signature is valid. If it fails, or `gh` reports no attestation, do not install the file. The same commands check `SHA256SUMS` (a signed list of the checksums) and the SBOM files. The attestation is checked on its own, with `gh attestation verify`; it needs no file from the release bundle.

The release page also has the SBOM of each package format (`sbom-<version>-linux.cdx.json`, `sbom-<version>-windows.cdx.json`), the inventory of the third-party components (`third-party-inventory-<version>-<format>.md`), the notices (`THIRD_PARTY_NOTICES-<format>.txt`, also inside every package) and the source of the LGPL and GPL components (Qt for Python, Qt and the libraries of Ubuntu that the Linux packages carry). Up to 2.0.0 they are separate files on the page; from 2.0.1 they are in the release bundle `harness-design-studio-<version>-release-bundle.tar` on the release page, each kind in its folder (`sources/` with the list `SOURCES.txt`, `sbom/`, `inventory/`, `notices/`, `offline-audit/`, `signatures/`), with a `README.txt` that says what each folder holds.

## A. The `.deb` package (recommended)

```
sudo apt install ./harness-design-studio_<version>_amd64.deb
```

(Use `./` in front of the name; without it `apt` looks in its online lists. Double-clicking the file in the file manager also works, as the release page says.) This installs the program into `/opt/harness-design-studio` and puts three commands on your path:

- `harness-design-studio-gui`: the app (also in the application menu as **Harness Design Studio**).
- `harness-design-studio`: the command line tool.
- `harness`: a short alias of the command line tool (the same program). Existing scripts that call `harness` keep working.

The names are the same as in a source or `pip` install (way C).

Check it:

```
harness-design-studio --version
```

```
harness 5.1.1
```

Remove it later with `sudo apt remove harness-design-studio`. Upgrade by installing the newer `.deb` the same way.

The `.deb` also brings the program's page for Ubuntu's App Center (an AppStream file, `/usr/share/metainfo/io.github._0h3xn4.harness_design_studio.metainfo.xml`, with the summary, the licence, the age rating and the newest releases). App Center loads the screenshots of that page from the web, so on an offline computer the page shows without them; the program itself never uses the network. App Center still says *Provided by a third party* and *No Software Repository Included* for any `.deb` installed from a file: the program comes from no apt repository, Snap or Flatpak.

## B. The `.tar.gz` without administrator rights

```
tar xzf harness-design-studio-<version>-linux-<arch>.tar.gz
cd harness-design-studio
./install.sh
```

This installs for **your user only**, into `~/.local/opt/harness-design-studio`, and adds links in `~/.local/bin`, an entry in your application menu and the App Center data in `~/.local/share/metainfo`.

If `install.sh` ends with a note that `~/.local/bin` is not on your PATH, the commands `harness-design-studio-gui`, `harness-design-studio` and `harness` are not found yet. Fix it once:

```
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
. ~/.bashrc
```

(or log out and in). Until then you can start the app from the application menu or `~/.local/bin/harness-design-studio-gui`.

Other options of `install.sh`: `sudo ./install.sh --system` installs for everyone into `/usr/local/lib/harness-design-studio`; `--prefix FOLDER` chooses the folder. Remove with `./uninstall.sh` (or `sudo ./uninstall.sh --system`); it removes only what the installer put there. The installer writes a file `.harness-design-studio-install` into the install folder that lists what it installed. `uninstall.sh` removes only the folders on that list and refuses to touch a `cli`, `LICENSES`, `_internal` or `harness-design-studio-gui` item that is not on it (the 0.1.0 `uninstall.sh` deleted such folders without asking); `install.sh` never replaces one either. `install.sh` refuses to install into the folder the package was unpacked from (or a folder that holds it), copies to a temporary name before it replaces an older install (a failed copy leaves the old install and the package intact), and does not replace a `harness`, `harness-design-studio` or `harness-design-studio-gui` link in the bin folder that points to another program. `--prefix ""` is refused. `uninstall.sh` removes a link only if it points into the install it removes and keeps the application-menu entry of another install; `uninstall.sh --help` prints its usage. Files installed as `root` belong to `root`. The `.tar.gz` is built with owner root, sorted entries and fixed times, so building it again gives the same bytes.

If `install.sh` says that a folder "was not installed by this installer", the install folder holds one of these names from something else (or from an older installer, which wrote no list; an install made by the 0.1.0 `install.sh` is of this kind). Choose another `--prefix`, or move that folder away first. To replace a 0.1.0 install, remove it first (run its own `uninstall.sh`, or delete `~/.local/opt/harness-design-studio` yourself), then run the new `install.sh`. Your projects are never inside the install folder.

From version 1.5.0 `install.sh` also checks the machine. The package carries its own Python and Qt; what it cannot carry are the graphics and window-system basics of the computer (`libgl1`, `libegl1`, `libxcb1`), which every desktop has. If one is missing, `install.sh` ends with a **WARNING** that names it and gives the `sudo apt install` line, and the editor says the same in a small window instead of closing without a word. `harness-design-studio-gui --check-system` runs only this check (like `--selftest`, it exists only in the installed editor).

Run `install.sh` from the **unpacked package**. Run from the source tree it refuses and prints: `This folder (...) has no built program, so there is nothing to install.`

## Check that it works

For ways A and B (the installed program):

```
harness-design-studio --version          # prints the version
harness-design-studio-gui --selftest    # opens the editor offscreen, makes a project, generates, exports, and prints "selftest ok"
```

`--selftest` exists only in the installed editor (`harness-design-studio-gui` of the `.deb` and the `.tar.gz`). When you run from source (way C) the app command is also called `harness-design-studio-gui` (and `harness-gui`), but that one does not know the flag and simply starts the app. From source, check with `harness-design-studio --version`, then the five-minute check below, and `pytest` if you installed the `dev` extras.

Then start **Harness Design Studio** from the application menu. It opens on **Home** with nothing open. The first time, Home asks *Who are you working as?* on the page itself (Systems engineer, Electrical engineer or AIT engineer, three big buttons; you can change it any time in **View > Role**).

**What you should see:** a window with the title *Harness Design Studio* (with the name of the project in front of it), a navigation rail down the left edge (*Next step*, *Home*, *Model*, *Checks*, *Drawings*, *Outputs*, *As-built*, *Versions*, *Settings*; each role lists fewer of them), one row at the top with the project name, **Undo** and **Redo**, **Guided** and **Expert**, **Show panels**, **Search**, the steps *Generate*, *Check* and *Release…*, **Export…**, the **Role** button (for example *Role: Systems engineer*) and a status chip, and the menus **File**, **Edit**, **View**, **Design**, **Go** and **Help**. A Systems engineer or an AIT engineer lands on the page headed *What to do next*: one card with one button, the six steps of the work with *done*, *next* or *to do* beside each, and, for a Systems engineer, the links **Library…** and **Show everything**. In the window of the **Systems engineer** the project tree, the Inspector and the Problems panel are closed, and the rail lists only *Next step*, *Model*, *Checks*, *Versions* and *Settings*. An Electrical engineer lands on the diagram.

To see the whole editor (a diagram of boxes joined by lines, the *Project* tree, *Device list* and *Interfaces* on the left, the *Inspector*, *Why* and *Problems* tabs on the right, *Home* in the rail), click **Show everything**, or choose **View > Role > Electrical engineer**. **Show panels** opens only the tree and the Inspector. **View > Role > Systems engineer** goes back; see [choose your role](user-manual/choose-your-role.md). A person who already had a settings file (an older version) starts as an Electrical engineer, without being asked. If you only want a quick block diagram, turn on **Quick mode** (the Role button's menu, **View > Quick mode** or **Settings**): the window then shows only *Home*, *Model* and *Settings* and an **Export diagram** button ([make a block diagram in five minutes](user-manual/quick-diagram.md)). If the window is too small or the text is hard to read, see *If the app does not start* below. **F1** opens the user guide.

## Your first five minutes after installing

```
harness-design-studio new wheel-link --template first-steps
harness-design-studio generate wheel-link
harness-design-studio drc wheel-link
```

Then open `wheel-link` in the app (**File > Open project...**). If this works, the installation is complete. Continue with [`LEARNING_PATH.md`](LEARNING_PATH.md) (the whole route) or [`GETTING_STARTED.md`](GETTING_STARTED.md) (the first step in detail).

## If the app does not start

The app needs a few system libraries that every normal Ubuntu desktop has. On a minimal install (a container, a server image) add them:

```
sudo apt install libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0
```

The `.deb` asks `apt` for these itself. More help: [`FAQ.md`](FAQ.md).

| You see | Do this |
| --- | --- |
| `E: Unable to locate package ./harness-design-studio_...` or `apt` cannot find the file | Run the command in the folder that holds the file, and keep the `./` in front of the name. |
| `dpkg: dependency problems` | Run `sudo apt install -f`. It installs the missing system libraries from your normal Ubuntu sources (this is the only step that may need network). |
| `harness: command not found` after the `.tar.gz` install | `~/.local/bin` is not on your PATH; see way B above. |
| A window or a terminal message says `cannot start because this computer lacks system libraries` (1.5.0 and newer) | Run the `sudo apt install ...` line it gives. It names only the libraries that are really missing. |
| A message says there is no graphical session (`no DISPLAY and no WAYLAND_DISPLAY`) | You are on a text login or an SSH session. Start the app from the desktop, or use the `harness-design-studio` command line tool. |
| The app window is blank or the app closes at once | With way A or B, run `harness-design-studio-gui --selftest` in a terminal. If it prints an error about `xcb`, `libEGL` or `libxkbcommon`, install the libraries above. |
| You are connected by SSH and the app does not open | The app needs a screen. Use the `harness-design-studio` command line tool over SSH, or start the app on the machine itself. |
| `install.sh` says `This folder (...) has no built program, so there is nothing to install.` | You ran it from the source tree. Run it from the unpacked `.tar.gz` folder. |

## C. Run from source (developers)

You need Python 3.14 or newer (Ubuntu 24.04 does not have it in its archive; `uv python install 3.14` is one way to get it) and the Qt libraries above.

```
sudo apt install git libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0
git clone <the repository> && cd <the repository>/HarnessDesignStudio
python3.14 -m venv .venv
. .venv/bin/activate
pip install -e ".[gui,dev]"
```

Run the app with `harness-design-studio-gui`, the command line tool with `harness-design-studio`. The old short names `harness-gui` and `harness` still work as aliases. Run the tests with `pytest` (they run offscreen). **Without network:** build a wheelhouse once on a connected machine with `python -m tools.vendor`, copy it over and install with `pip install --no-index --find-links wheelhouse -e ".[gui,dev]"`.

Build the packages yourself:

```
python -m tools.build_installer      # dist/harness-design-studio/ and the .tar.gz
python -m tools.build_deb            # dist/harness-design-studio_<version>_amd64.deb
dist/harness-design-studio/harness-design-studio-gui --selftest
```

The release procedure and the clean-machine check are in [`RELEASE.md`](RELEASE.md).

## D. Windows (from 1.2.0)

**Needs:** Windows 10 or 11, 64-bit (x86-64), about 600 MB of free disk space and a screen of at least 1280 x 720 for the app. No administrator account, no network and no other software (Python and Qt are inside the package).

There are two files; take either:

- `harness-design-studio-<version>-windows-x86_64-setup.exe`: the **setup program** (recommended). It installs for your user only.
- `harness-design-studio-<version>-windows-x86_64.zip`: the **portable** folder. Nothing is installed.

**The first start of a program with no Windows code-signing certificate.** The Windows packages have none (the Sigstore signature described under *Check the signature* is not one that Windows knows; see [`SECURITY.md`](SECURITY.md)), so Windows SmartScreen shows a blue window, *Windows protected your PC*, the first time you run the setup program or the editor. This is expected. Compare the checksum first (above), then choose **More info** and **Run anyway**. If a browser marked the download, you can also right-click the file, choose **Properties** and tick **Unblock** at the bottom. For the `.zip`, unblock it *before* you extract it; otherwise every program in it asks once. Antivirus programs may scan the new files for a minute on the first start.

**Setup program.** Double-click it and follow the pages (the first page is the read-me). It installs into `%LOCALAPPDATA%\Programs\Harness Design Studio` (you can choose another folder), adds **Harness Design Studio** to the Start menu, puts the install folder and its `cli` folder on your user `PATH`, and registers itself under *Settings > Apps > Installed apps* where you can uninstall it. It never asks for administrator rights. Open a **new** terminal afterwards (an open one does not see the changed `PATH`):

```
harness-design-studio --version
```

```
harness 5.1.1
```

You now have the command line tool `harness-design-studio` (and its short alias `harness`) and the editor `harness-design-studio-gui`. For a script or a shared machine, the setup program also runs without windows: `harness-design-studio-<version>-windows-x86_64-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /CURRENTUSER /DIR="C:\Tools\Harness Design Studio"` (add `/LOG=setup.log` to keep a log). Remove it with *Settings > Apps*, or run `unins000.exe` in the install folder (`/VERYSILENT` makes that silent too). Your projects are never inside the install folder, and uninstalling does not touch them.

**Portable zip.** Extract it into a folder of your choice (right-click, **Extract All**), keep the path short (a very long path can hit the Windows limit of 260 characters), and start `harness-design-studio-gui.exe`. The command line tool is `cli\harness-design-studio.exe` (`cli\harness.exe` is the same program). Nothing is written to the registry or the `PATH`; delete the folder to remove the tool. To type the command from anywhere, add the `cli` folder to your `PATH` yourself.

**Check that it works.** In a terminal, in the install folder (setup program: it is on the `PATH` already; zip: `cd` to the `cli` folder):

```
harness-design-studio --version
harness-design-studio new wheel-link --template first-steps
harness-design-studio generate wheel-link
harness-design-studio drc wheel-link
```

The editor is a Windows program without a console window, so it prints nothing there. Its self-test reports through the exit code and a file. In PowerShell (`Start-Process -Wait` makes the shell wait for the editor):

```
$p = Start-Process .\harness-design-studio-gui.exe -ArgumentList '--selftest','--selftest-out','result.txt' -Wait -PassThru
$p.ExitCode        # 0 means success
Get-Content result.txt    # selftest ok
```

Then start **Harness Design Studio** from the Start menu and continue with [Your first five minutes after installing](#your-first-five-minutes-after-installing).

| You see | Do this |
| --- | --- |
| *Windows protected your PC* | Expected: the Windows packages have no Windows code-signing certificate. **More info**, then **Run anyway** (see above). |
| `harness-design-studio` is not recognized | The terminal was open during the install. Open a new one, or use the full path `%LOCALAPPDATA%\Programs\Harness Design Studio\cli\harness-design-studio.exe`. |
| The editor does not appear, or a black or empty window shows | Update the graphics driver, then run the self-test above to see whether the program itself is intact. |
| Your company blocks programs in `%LOCALAPPDATA%` | Ask for an exception for the install folder, or run the portable `.zip` from a folder that is allowed. |

Settings (theme, scale, role, window layout, the recent projects (each one's name and folder; **Clear list** on Home empties the list); no device, interface or part data) are in `%APPDATA%\HarnessDesigner\HarnessDesigner.ini`.

## Where things are stored

| What | Where |
| --- | --- |
| Your projects | wherever you saved them (a folder per project) |
| App settings (theme, scale, role, window layout, the recent projects (each one's name and folder; **Clear list** on Home empties the list)) | Linux: `~/.config/HarnessDesigner/HarnessDesigner.ini`; Windows: `%APPDATA%\HarnessDesigner\HarnessDesigner.ini` (no device, interface or part data) |
| Autosave of an open project | `<project>/.harness-recovery/` (offered for restore after a crash; ignored by Git) |

Next: [`GETTING_STARTED.md`](GETTING_STARTED.md).
