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
- A release is made only from a commit whose CI passed: the release workflow waits for the `ci` and `offline-audit` runs of the commit and stops when one failed (`tools/release_gate.py`). On `master` the `ci` run also tests the exact versions that the packages hold (`packaging/constraints.txt`).
- Each release has an SBOM per platform (in the release bundle). It lists the Python packages and the native parts of the package: Python, Graphviz (the version of `packaging/graphviz.txt`), on Linux each bundled library with its Ubuntu package and version, and on Windows each Graphviz DLL with its project and licence (`LICENSES/components.json` of the package).
- Before each release, the release workflow compares the SBOM with advisory databases of osv.dev (`tools/check_vulnerabilities.py`). The workflow downloads the databases; the tool itself reads local files only. What is compared:
  - the Python packages, with the PyPI advisories: an advisory that affects a package stops the release;
    except an advisory that the maintainer has judged and accepted for one exact package version (`ACCEPTED` in `tools/check_vulnerabilities.py`, each entry with its reason). It is listed as accepted, with the reason, in the job summary and does not stop the release; any other version of that package, and any other advisory, still stops it. The release notes name each accepted advisory. Today one is accepted: GHSA-rr9w-vmjp-9cg9 on Pillow 13.0.0 (moderate; Pillow's `ImageMath` can crash on an integer division or modulo of INT32_MIN by -1; neither `hds` nor WireViz uses `ImageMath`, and no Pillow version with a fix exists yet);
  - on Linux, the bundled Ubuntu libraries, with the Ubuntu advisories: an advisory that Ubuntu has fixed in a newer version stops the release (the build takes Ubuntu's updates first). An advisory that Ubuntu has not fixed is listed in the job summary of the release and does not stop it;
  - not compared, because no database covers them here: Python itself, Graphviz for Windows with its DLLs, and OpenSSL `libcrypto` on Windows. They are listed in the SBOM with their versions.
  A scan that cannot run, or a part whose database is missing, stops the release.
- The libraries in a package are copies made when the release was built. Updates of Ubuntu or Windows do not reach them: install a newer release of Harness Design Studio to get their fixes.
- `hds` starts two programs:
  - Graphviz `dot`: WireViz starts it to draw the diagram, and the Workbench starts `dot -V` to see if Graphviz is installed. The packages start their own `dot` by its full path, so a `dot.exe` in the current folder (for example in a folder of received harness files) does not run.
  - Git, only to read the local repository of a project (`src/hds/git_show.py`): a comparison with a Git revision (`diff --rev`, `diff --project --rev`, `drc --since`, `wires --project --since`, `blocks diff --since`, **Highlight > Changed since…**), **Suggest from Git…** of the change register, and the Git revision in the title frame of each PDF that the program draws. It runs `git rev-parse`, `git show`, `git ls-tree`, `git cat-file --batch`, `git status --porcelain` and `git for-each-ref` (the tags). Every Git transport is off (`-c protocol.allow=never`) and a partial clone fetches nothing (`GIT_NO_LAZY_FETCH=1`). Without Git, or outside a repository, these steps say so or leave the revision out.
- `hds` reads the files that you give it: WireViz `.yml` files, the sidecar `.meta.yaml`, the block diagram `system.blocks.yaml`, the files of the config folder (JSON, `requirements.csv`), the connector library folder, wire lists, ICDs, device tables and parts lists (CSV, TSV, JSON, XLSX, ODS, KiCad netlists). It writes its outputs next to them or into the folder that you give.
- The Workbench keeps its settings, the copy of a harness that has no file name yet (`unsaved/`) and its error log in its settings folder (`~/.config/harness-design-studio` on Linux, `%APPDATA%\harness-design-studio` on Windows). The team standards are a folder too: `--standards DIR`, the variable `HDS_STANDARDS`, or `standards` in the settings folder. A shared standards folder is a folder that the computer already reaches (a shared drive or a Git working copy); `hds` fetches nothing.
- The parts import limits the size of a file (8 MB, and 64 MB unpacked for an `.xlsx`), the number of rows and the number of columns. The other readers limit their input too: the table of an `.ods` file (50 MB unpacked), a KiCad netlist (50 MB), a file of the tool format (5 MB, a picture 20 MB), the text pasted from the clipboard (5 MB) and a picture of a block type (256 KB).
- The packages hold no network-capable native file: no Qt Network module or plug-in (TLS, network status, VNC, TUIO), no Python `ssl`, no OpenSSL `libssl` and no Kerberos. `tools/freeze.py` leaves them out and stops the build when one is still there. Each refused file and each kept file that can use a network (Python `socket`, `libcrypto` for the hash functions, D-Bus, GLib GIO) has its reason in `tools/freeze.py`.
- The user manual of the Workbench (**Help > User manual**, `F1`) shows the Markdown pages that ship in the program (`src/hds/help/`) with no HTML, and its pictures from the program only. It opens no link: a click on a web address copies it to the clipboard. The About text is plain text. Both load nothing (`tests/gui/test_help_offline.py`).

## The Windows programs are not signed

The Windows setup and the programs in it (`harness-design-studio.exe`, `harness-design-studio-gui.exe`) carry no code signature. So Windows SmartScreen can show "Windows protected your PC" when the setup starts, and a managed computer (AppLocker, Windows Defender Application Control or an antivirus) can block or quarantine the program.

- Check the file first: `SHA256SUMS` of the release page lists the SHA-256 of each file (`Get-FileHash .\harness-design-studio-<version>-windows-x86_64-setup.exe` in PowerShell). The sums come from the same page as the files, so they show that the download is complete and unchanged, not who built it.
- Then choose *More info* and *Run anyway* in the SmartScreen window, or ask your IT department to allow the program. IT can allow it by its file hash (the SHA-256 of `SHA256SUMS`) or by its install folder in the application control policy of the company.
- Each release has new files, so an allow rule by hash must be added again for each version.

## The offline audit

`tools/offline_audit.py` (Linux) and `tools/offline_audit_windows.py` (Windows) run the steps of a user (`export`, `drc`, `plan`, `blocks export` and the Workbench) on a copy of `tests/fixtures/bench.yml` and record each attempt to use a network. The audit has these lanes:

| Lane | What it does | Where it runs |
| --- | --- | --- |
| Audit hook | A Python audit hook in each step blocks and records sockets, name look-ups, URLs, browsers and programs other than Graphviz `dot` and, for the `diff --rev` and `wires --project --since` steps, Git. | Source (`offline-audit.yml`, Linux and Windows) |
| strace (`--strace`) | Each step runs under `strace -f`. The report lists the files that it opens, the libraries that it loads, the programs that it starts and each socket call. A connect, sendto, sendmsg or bind to an address that is not local, a DNS packet, another program or a file outside the work folder that the allow-list does not name is a finding. | Source and the installed `.deb` (Linux) |
| Network namespace (`--netns`) | Each step runs without a network (`unshare -rn`). | Linux |
| Installed program (`--installed PROGRAM`) | The steps run the installed program, for example `/usr/bin/harness-design-studio` of the `.deb`, as a user does. | `ci.yml` (package job), `release.yml`, `release-check.yml` |
| Canaries | The audit plants unique canary strings in the design data (the harness file name and title, a signal name, the sidecar notes). After the run it scans each file written outside the project: the HOME, temp and XDG folders of the steps, the temp folders of the computer and the real HOME (Linux), and APPDATA, LOCALAPPDATA, TEMP and `HKCU\Software` (Windows). The scan follows no symbolic link and no Windows junction. A canary there is a finding. | All runs of the steps |
| Windows evidence (`--windows-evidence`) | Windows Defender Firewall block rules for the audited programs, the audit policy for the Windows Filtering Platform and for process creation and termination, and the Security events 5156, 5157, 5152, 4688 and 4689 of the run. A started program is tied to its parent by PID and time, so a PID that Windows reuses for a runner program is listed as reused, not counted as a program of the steps. A part that cannot be collected is named in the report with the reason. | `offline-audit.yml` (Windows) |

Each step also lists the native libraries (DLLs) loaded in its process.

The steps are `export`, `drc`, `plan`, `blocks export` (a block diagram whose block types have pictures, one of them a team SVG file that refers to a URL, which is refused and never fetched), `diff --rev HEAD` and `wires --project --since HEAD` (both in a Git repository made in the work folder, where Git is installed) and the Workbench.

`tools/offline_audit_allow.json` is the allow-list. Each entry has a reason: the programs (Graphviz `dot`, and Git for `diff --rev` and `wires --project --since`), the exact command lines (only the Windows version probe of Python), the files outside the work folder that a step may open (`path`, with `read` or `write`), and the places where a canary may be found (`canary`: only the settings file `Workbench.ini` of the Workbench, whose list of recent files can hold a harness file name). The files of a name look-up (`/etc/resolv.conf`, `/etc/hosts`) are not in the list on purpose.

`--out FILE.json` writes the JSON report and a Markdown summary (`FILE.md`) next to it. The release workflow audits the installed `.deb` and puts the report into the release bundle (`offline-audit/offline-audit-linux.json` and `.md`); `tools/release_bundle.py check` fails when it is missing or not clean. The exit code is 0 when the audit is clean, 1 for a network attempt or another finding, and 2 when a step could not run.

To run the audit on your computer:

```
python tools/offline_audit.py --strace --netns
python tools/offline_audit.py --installed /usr/bin/harness-design-studio --out audit.json
```

The audit needs `strace` for the strace lane (`sudo apt install strace`). The program itself needs no network and installs nothing.
