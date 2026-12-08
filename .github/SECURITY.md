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
- The packages hold no network-capable native file: no Qt Network module or plug-in (TLS, network status, VNC, TUIO), no Python `ssl`, no OpenSSL `libssl` and no Kerberos. `tools/freeze.py` leaves them out and stops the build when one is still there. Each refused file and each kept file that can use a network (Python `socket`, `libcrypto` for the hash functions, D-Bus, GLib GIO) has its reason in `tools/freeze.py`.
- The Getting started (F1) and About texts of the Workbench are plain text. They load nothing and open no link (`tests/gui/test_help_offline.py`).

## The offline audit

`tools/offline_audit.py` (Linux) and `tools/offline_audit_windows.py` (Windows) run the steps of a user (`export`, `drc`, `plan` and the Workbench) on a copy of `tests/fixtures/bench.yml` and record each attempt to use a network. The audit has these lanes:

| Lane | What it does | Where it runs |
| --- | --- | --- |
| Audit hook | A Python audit hook in each step blocks and records sockets, name look-ups, URLs, browsers and programs other than Graphviz `dot`. | Source (`offline-audit.yml`, Linux and Windows) |
| strace (`--strace`) | Each step runs under `strace -f`. The report lists the files that it opens, the libraries that it loads, the programs that it starts and each socket call. A connect, sendto, sendmsg or bind to an address that is not local, a DNS packet, another program or a file outside the work folder that the allow-list does not name is a finding. | Source and the installed `.deb` (Linux) |
| Network namespace (`--netns`) | Each step runs without a network (`unshare -rn`). | Linux |
| Installed program (`--installed PROGRAM`) | The steps run the installed program, for example `/usr/bin/harness-design-studio` of the `.deb`, as a user does. | `ci.yml` (package job), `release.yml`, `release-check.yml` |
| Canaries | The audit plants unique canary strings in the design data (the harness file name and title, a signal name, the sidecar notes). After the run it scans each file written outside the project: the HOME, temp and XDG folders of the steps, the temp folders of the computer and the real HOME (Linux), and APPDATA, LOCALAPPDATA, TEMP and `HKCU\Software` (Windows). A canary there is a finding. | All runs of the steps |
| Windows evidence (`--windows-evidence`) | Windows Defender Firewall block rules for the audited programs, the audit policy for the Windows Filtering Platform and for process creation, and the Security events 5156, 5157, 5152 and 4688 of the run. A part that cannot be collected is named in the report with the reason. | `offline-audit.yml` (Windows) |

Each step also lists the native libraries (DLLs) loaded in its process.

`tools/offline_audit_allow.json` is the allow-list. Each entry has a reason: the programs (only Graphviz `dot`), the exact command lines (only the Windows version probe of Python), the files outside the work folder that a step may open (`path`, with `read` or `write`), and the places where a canary may be found (`canary`; none today). The files of a name look-up (`/etc/resolv.conf`, `/etc/hosts`) are not in the list on purpose.

`--out FILE.json` writes the JSON report and a Markdown summary (`FILE.md`) next to it. The release workflow audits the installed `.deb` and puts the report into the release bundle (`offline-audit/offline-audit-linux.json` and `.md`); `tools/release_bundle.py check` fails when it is missing or not clean. The exit code is 0 when the audit is clean, 1 for a network attempt or another finding, and 2 when a step could not run.

To run the audit on your computer:

```
python tools/offline_audit.py --strace --netns
python tools/offline_audit.py --installed /usr/bin/harness-design-studio --out audit.json
```

The audit needs `strace` for the strace lane (`sudo apt install strace`). The program itself needs no network and installs nothing.
