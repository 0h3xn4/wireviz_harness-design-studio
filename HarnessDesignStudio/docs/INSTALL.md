# Install

This page tells you how to install Harness Design Studio, how to check the install, and what to do if the app does not start. Read it before you use the tool for the first time.

The tool runs on these computers:

- **Ubuntu 24.04 or newer**, 64-bit (x86-64).
- **Windows 10 and 11**, 64-bit (x86-64).

The tool needs no network. The per-user install needs no administrator account. The package contains Python and Qt, so you do not install other software first.

**The newest release** is 5.3.0 (2026-12-06, tag `v5.3.0` on commit `0440df9`; not signed off by the owner). The release before 5.3.0 is 5.2.0 (2026-12-01, tag `v5.2.0` on commit `1eeeb04`). Before that came 5.1.2 (2026-11-30, tag `v5.1.2` on commit `49951d8`). It carries all of 5.1.1. Version 5.1.1 was tagged but has no release page and no packages (its release workflow failed; D-272). 5.1.0, 5.1.2, 5.2.0 and 5.3.0 save projects in format 5. A project of an older version must be upgraded once: see [Upgrade a project](user-manual/upgrade-a-project.md). What changed in each release: [`CHANGELOG.md`](../CHANGELOG.md) and [`STATUS.md`](STATUS.md).

## Contents

- [Before you start (two minutes)](#before-you-start-two-minutes)
- [Get the package](#get-the-package)
- [A. The `.deb` package (recommended)](#a-the-deb-package-recommended)
- [B. The `.tar.gz` without administrator rights](#b-the-targz-without-administrator-rights)
- [Check that it works](#check-that-it-works)
- [Your first five minutes after installing](#your-first-five-minutes-after-installing)
- [If the app does not start](#if-the-app-does-not-start)
- [C. Run from source (developers)](#c-run-from-source-developers)
- [D. Windows 10 and 11](#d-windows-10-and-11)
- [Where things are stored](#where-things-are-stored)

Select **one** way:

| | You are | Way |
| --- | --- | --- |
| **A** | an engineer on Ubuntu (use this way if you are not sure) | install the `.deb` package |
| **B** | an engineer on Ubuntu without administrator rights | unpack the `.tar.gz` and run `install.sh` |
| **C** | a developer, or you want the newest source | run it from source |
| **D** | on Windows 10 or 11 | run the setup program, or extract the portable `.zip` |

The program names are the same for each way:

- `harness-design-studio-gui`: the app (the editor).
- `harness-design-studio`: the command line tool.
- `harness`: a short name of the command line tool (the same program).

`harness-design-studio --version` shows the version that you have. The packages of 0.1.0 and 1.0.0 use other names: there, `harness` is the command line tool and `harness-design-studio` is the editor.

## Before you start (two minutes)

On Windows, go to [D](#d-windows-10-and-11). It has its own checks.

On Ubuntu, open a terminal (Ctrl+Alt+T) and do these checks:

```
lsb_release -rs          # must print 24.04 or higher
uname -m                 # must print x86_64
```

- If `lsb_release` is not found, run `cat /etc/os-release` and read `VERSION_ID`.
- Ubuntu 22.04 and older are not supported. Other Linux distributions are not supported.
- You need about 500 MB of free disk space (`df -h ~` shows it).
- The app needs a screen of at least 1280 x 720. The command line tool works without a screen.

## Get the package

You need one file:

| File | For | Way |
| --- | --- | --- |
| `harness-design-studio_<version>_amd64.deb` | Ubuntu 24.04 and newer, 64-bit | A |
| `harness-design-studio-<version>-linux-<arch>.tar.gz` | Linux, without administrator rights | B |
| `harness-design-studio-<version>-windows-x86_64-setup.exe` | Windows 10 and 11, 64-bit, the setup program | D |
| `harness-design-studio-<version>-windows-x86_64.zip` | Windows 10 and 11, 64-bit, portable | D |

Get the file from one of these places:

- **The Releases page** of the project's repository. Look for the newest version number. The release workflow (`.github/workflows/release.yml`) attaches seven files (D-232). For 5.3.0 (tag `v5.3.0`, published 2026-12-06) they are:

  | File | What it is |
  | --- | --- |
  | `harness-design-studio_5.3.0_amd64.deb` | the package for way A |
  | `harness-design-studio-5.3.0-linux-x86_64.tar.gz` | the package for way B |
  | `harness-design-studio-5.3.0-windows-x86_64-setup.exe` | the setup program for way D |
  | `harness-design-studio-5.3.0-windows-x86_64.zip` | the portable folder for way D |
  | `SHA256SUMS` | the SHA-256 checksum of each package and of the release bundle |
  | `SHA256SUMS.sigstore.json` | the Sigstore signature of `SHA256SUMS` |
  | `harness-design-studio-5.3.0-release-bundle.tar` | all other files: the signatures of the packages, the SBOMs, the inventories, the notices, the offline-audit report and the source of the LGPL and GPL components. You do not need it to install. |

  Releases 2.0.0 and older have other files on their pages. [`STATUS.md`](STATUS.md) and the release record (`compliance/SIGNOFF.md`, the *Publication* sections) tell how each version was published. If the page of a version has no package, use one of the other places or way C.
- **Your tool administrator.**
- **The build artifacts of a CI run** (Actions > the run > *Artifacts*). The artifact `harness-design-studio-ubuntu-24.04` holds the `.deb`, the `.tar.gz`, the software bill of materials and the licence report, but no checksum file. The workflow `harness-design-studio packages (Windows)` on a branch `pkg/...` keeps the Windows packages as the artifact `harness-design-studio-windows-x86_64`. A CI build is not the file of a release.
- **Build it yourself** (way C). This needs no release files.

Copy the file to the computer. The file never needs the network.

### Check the file

Do this check if the file came over a network or on a USB stick.

1. Get the checksums. They are in the file `SHA256SUMS` on the release page. The repository also keeps them in `compliance/evidence/release_<version>_SHA256SUMS`. For 5.3.0 they are:

   | File | SHA-256 |
   | --- | --- |
   | `harness-design-studio_5.3.0_amd64.deb` | `eefbae3606e2c8c273e8057f48bf220e2c55ecbd63f4827dfc7371092e495a02` |
   | `harness-design-studio-5.3.0-linux-x86_64.tar.gz` | `5fe47e66af483a15591e4ea09e931823d778c97b7e5c7d1bbaadef40c6295ba4` |
   | `harness-design-studio-5.3.0-windows-x86_64-setup.exe` | `36db7d5ee7a293ac08df29b1c2635b804c077c82c51abb9c55869ee150c7f264` |
   | `harness-design-studio-5.3.0-windows-x86_64.zip` | `2258cd033537eb623636bc554704b6a6527632bb619298a8c35fb363204b0ab9` |
   | `harness-design-studio-5.3.0-release-bundle.tar` | `afcc0c16585f68ae97571ab0d56562e3237a547eb1dd45ac1c2ac154617f8b8a` |

2. On Linux, put the package and `SHA256SUMS` in one folder and run:

   ```
   sha256sum -c SHA256SUMS --ignore-missing
   ```

   It prints `<file>: OK` for the file that you have. `--ignore-missing` skips the packages that you did not download.
3. On Windows, run `Get-FileHash <file> -Algorithm SHA256` in PowerShell and compare the value with the table.
4. If a value is different, do not install the file.

Notes:

- A package that CI built is built again on another computer, so its checksum can be different from the recorded one. Calculate the checksum (`sha256sum`) on the computer that built it and compare it with the file that you received.
- Releases 1.17.0 and older have no signature (a recorded deviation, `compliance/DEVIATIONS.md` T-19). For them, the checksum is the only check. Newer releases are signed: also check the signature (next section).
- To check that the installed program never uses the network and keeps your design data in the project, read [`VERIFY_OFFLINE.md`](VERIFY_OFFLINE.md) (30 minutes, Linux and Windows).

### Check the signature

The releases after 1.17.0 are signed with [Sigstore](https://www.sigstore.dev/), without a key. The release workflow signs each package, `SHA256SUMS` and the SBOMs with the identity that GitHub gives to the workflow run. It also adds a build provenance attestation. A valid signature shows that the release workflow of this repository made the file for a version tag. It does not show who wrote the code. The check costs no money, and no private key exists.

Where the signatures are:

- `SHA256SUMS.sigstore.json` on the release page is the signature of `SHA256SUMS`. `SHA256SUMS` also lists the release bundle. Thus a check of this signature and then `sha256sum -c SHA256SUMS --ignore-missing` covers the packages and the bundle.
- The signatures of the packages and of the SBOMs are in the folder `signatures/` of the release bundle. Unpack it (`tar -xf harness-design-studio-<version>-release-bundle.tar`). Copy the `.sigstore.json` file of your package next to the package.
- Releases 2.0.0 and older have a `.sigstore.json` file beside each file on the release page.

Do the check:

1. Install [cosign](https://docs.sigstore.dev/cosign/system_config/installation/). For the attestation, also install the [GitHub command line tool](https://cli.github.com/).
2. In the folder with the file and its `.sigstore.json` file, run the commands for your system.

   Linux:

   ```
   cosign verify-blob \
     --bundle harness-design-studio_<version>_amd64.deb.sigstore.json \
     --certificate-identity-regexp '(?i)^https://github.com/0h3xn4/wireviz_harness-design-studio/\.github/workflows/release\.yml@refs/tags/v' \
     --certificate-oidc-issuer https://token.actions.githubusercontent.com \
     harness-design-studio_<version>_amd64.deb
   gh attestation verify harness-design-studio_<version>_amd64.deb --repo 0h3xn4/wireviz_harness-design-studio
   ```

   Windows (PowerShell; use the file name of the setup program or of the zip):

   ```
   cosign verify-blob --bundle harness-design-studio-<version>-windows-x86_64-setup.exe.sigstore.json `
     --certificate-identity-regexp '(?i)^https://github.com/0h3xn4/wireviz_harness-design-studio/\.github/workflows/release\.yml@refs/tags/v' `
     --certificate-oidc-issuer https://token.actions.githubusercontent.com `
     harness-design-studio-<version>-windows-x86_64-setup.exe
   gh attestation verify harness-design-studio-<version>-windows-x86_64-setup.exe --repo 0h3xn4/wireviz_harness-design-studio
   ```

3. `cosign` prints `Verified OK` when the signature is valid. If it fails, or if `gh` finds no attestation, do not install the file.

The same commands check `SHA256SUMS` and the SBOM files. `gh attestation verify` needs no file from the release bundle.

The release bundle also holds, each kind in its folder: the documentation as PDF documents (`docs/`, since 5.2.0: the user manual, the guides, the references, the interface control document and the release notes; start with `HDS-IDX_Documentation-Index.pdf`), the SBOM of each package format (`sbom/`, for example `sbom-<version>-linux.cdx.json`), the inventory of the third-party components (`inventory/`), the notices (`notices/`, also in each package), the source of the LGPL and GPL components (`sources/`, with the list `SOURCES.txt`; Qt for Python, Qt and the Ubuntu libraries of the Linux packages), the offline-audit report (`offline-audit/`) and the signatures (`signatures/`). Its `README.txt` tells what each folder holds.

## A. The `.deb` package (recommended)

1. Open a terminal in the folder that holds the file.
2. Install it:

   ```
   sudo apt install ./harness-design-studio_<version>_amd64.deb
   ```

   Keep the `./` in front of the name. Without it, `apt` looks in its online lists. You can also double-click the file in the file manager.
3. Check the version:

   ```
   harness-design-studio --version
   ```

   ```
   harness 5.3.0
   ```

The package installs the program into `/opt/harness-design-studio`. It puts the three programs on your path. The app is also in the application menu as **Harness Design Studio**.

- To upgrade, install the newer `.deb` in the same way.
- To remove it, run `sudo apt remove harness-design-studio`.

The `.deb` also installs the page of the program for Ubuntu's App Center: the AppStream file `/usr/share/metainfo/io.github._0h3xn4.harness_design_studio.metainfo.xml` (summary, licence, age rating, newest releases). App Center loads the screenshots of that page from the web, so an offline computer shows the page without them. The program itself never uses the network. App Center says *Provided by a third party* and *No Software Repository Included* for each `.deb` that you install from a file, because the program comes from no apt repository, Snap or Flatpak.

## B. The `.tar.gz` without administrator rights

1. Unpack the file and run the installer from the **unpacked package**:

   ```
   tar xzf harness-design-studio-<version>-linux-<arch>.tar.gz
   cd harness-design-studio
   ./install.sh
   ```

   This installs for **your user only**, into `~/.local/opt/harness-design-studio`. It adds links in `~/.local/bin`, an entry in your application menu and the App Center data in `~/.local/share/metainfo`.
2. If `install.sh` says that `~/.local/bin` is not on your PATH, the shell does not find the three programs yet. Do this one time (or log out and log in again):

   ```
   echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
   . ~/.bashrc
   ```

   Until then, start the app from the application menu or with `~/.local/bin/harness-design-studio-gui`.

Options of `install.sh` and `uninstall.sh`:

| Command | What it does |
| --- | --- |
| `sudo ./install.sh --system` | installs for all users, into `/usr/local/lib/harness-design-studio` |
| `./install.sh --prefix FOLDER` | installs into `FOLDER` (`--prefix ""` is refused) |
| `./uninstall.sh` (or `sudo ./uninstall.sh --system`) | removes the install; it removes only what the installer put there |
| `./uninstall.sh --help` | prints the usage |

What the scripts do and do not do:

- `install.sh` writes the file `.harness-design-studio-install` into the install folder. The file lists what it installed.
- `uninstall.sh` removes only the folders on that list. It does not touch a `cli`, `LICENSES`, `_internal` or `harness-design-studio-gui` item that is not on the list. `install.sh` does not replace such an item.
- `install.sh` refuses to install into the folder that you unpacked the package into, or into a folder that holds it.
- `install.sh` copies to a temporary name before it replaces an older install. If the copy fails, the old install and the package stay as they were.
- `install.sh` does not replace a `harness`, `harness-design-studio` or `harness-design-studio-gui` link in the bin folder that points to another program.
- `uninstall.sh` removes a link only if it points into the install that it removes. It keeps the application-menu entry of another install.
- Files installed as `root` belong to `root`. The `.tar.gz` is built with owner root, sorted entries and fixed times, so a new build gives the same bytes.
- Your projects are never in the install folder.

If `install.sh` says that a folder "was not installed by this installer", the install folder holds one of these names from other software, or from an older installer that wrote no list (for example the 0.1.0 `install.sh`). Select another `--prefix`, or move that folder away first. To replace a 0.1.0 install, first remove it (run its own `uninstall.sh`, or delete `~/.local/opt/harness-design-studio`). Then run the new `install.sh`.

`install.sh` also checks the computer. The package has its own Python and Qt. It cannot have the graphics and window-system libraries of the computer (`libgl1`, `libegl1`, `libxcb1`), which each desktop has. If one is missing, `install.sh` ends with a **WARNING** that names it and gives the `sudo apt install` line. The editor then shows the same text in a small window. `harness-design-studio-gui --check-system` does only this check (like `--selftest`, only the installed editor has it).

If you run `install.sh` from the source tree, it refuses and prints: `This folder (...) has no built program, so there is nothing to install.`

## Check that it works

For ways A and B (the installed program):

```
harness-design-studio --version          # prints the version
harness-design-studio-gui --selftest    # opens the editor offscreen, makes a project, generates, exports, and prints "selftest ok"
```

Only the installed editor (`harness-design-studio-gui` of the `.deb` and the `.tar.gz`) has `--selftest`. A source install (way C) also has a program `harness-design-studio-gui` (and `harness-gui`), but it does not know the option and starts the app. For a source install, run `harness-design-studio --version`, then the five-minute check below, and `pytest` if you installed the `dev` extras.

Then start **Harness Design Studio** from the application menu. The app opens on **Home** with no project open. On the first start, Home asks *Who are you working as?* Select Systems engineer, Electrical engineer or AIT engineer. You can change the role at any time in **View > Role**. If you had a settings file of an older version, the app does not ask: you start as an Electrical engineer.

**What you see:**

- The title *Harness Design Studio*, with the name of the project in front of it.
- The rail on the left edge: *Next step*, *Home*, *Model*, *Checks*, *Drawings*, *Outputs*, *As-built*, *Review*, *Versions*, *Settings*. The Electrical engineer role lists all of them. The other roles list fewer.
- The top bar: the project name, **Undo**, **Redo**, **Guided** and **Expert**, **Show panels**, **Search**, the steps *Generate*, *Check* and *Release…*, **Export…**, the **Role** button (for example *Role: Systems engineer*) and a status chip.
- The menus **File**, **Edit**, **View**, **Design**, **Go** and **Help**.

Where each role starts:

| Role | Start page |
| --- | --- |
| Systems engineer | *What to do next* (the **Next step** page): one card with one button, the six steps of the work with *done*, *next* or *to do*, and the links **Library…** and **Show everything**. The project tree, the Inspector and the Problems panel are closed. The rail lists only *Next step*, *Model*, *Checks*, *Versions* and *Settings*. |
| AIT engineer | *What to do next* (the **Next step** page) |
| Electrical engineer | the diagram |

To see the full editor (the diagram, the *Project* tree, *Device list* and *Interfaces* on the left, the *Inspector*, *Why* and *Problems* tabs on the right), click **Show everything**, or select **View > Role > Electrical engineer**. **Show panels** opens only the tree and the Inspector. **View > Role > Systems engineer** goes back. See [choose your role](user-manual/choose-your-role.md).

For a quick block diagram, turn on **Quick mode** (the menu of the Role button, **View > Quick mode** or **Settings**). The rail then shows only *Home*, *Model* and *Settings*, and an **Export diagram** button: see [make a block diagram in five minutes](user-manual/quick-diagram.md).

**F1** opens the user guide. If the window is too small or the text is hard to read, see [If the app does not start](#if-the-app-does-not-start).

## Your first five minutes after installing

1. Make a practice project, generate it and check it:

   ```
   harness-design-studio new wheel-link --template first-steps
   harness-design-studio generate wheel-link
   harness-design-studio drc wheel-link
   ```

2. Open `wheel-link` in the app (**File > Open project…**).

If this works, the install is complete. Then read [`GETTING_STARTED.md`](GETTING_STARTED.md) (the first steps in detail) or [`LEARNING_PATH.md`](LEARNING_PATH.md) (the full route).

## If the app does not start

The app needs some system libraries. A normal Ubuntu desktop has them. A minimal install (a container, a server image) does not. Install them:

```
sudo apt install libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0
```

The `.deb` asks `apt` for these libraries itself.

| You see | Do this |
| --- | --- |
| `E: Unable to locate package ./harness-design-studio_...`, or `apt` does not find the file | Run the command in the folder that holds the file. Keep the `./` in front of the name. |
| `dpkg: dependency problems` | Run `sudo apt install -f`. It installs the missing system libraries from your normal Ubuntu sources. Only this step can need the network. |
| `harness: command not found` after the `.tar.gz` install | `~/.local/bin` is not on your PATH. See way B, step 2. |
| A window or a terminal message says `cannot start because this computer lacks system libraries` | Run the `sudo apt install ...` line that it gives. It names only the libraries that are missing. |
| A message says that there is no graphical session (`no DISPLAY and no WAYLAND_DISPLAY`) | You are on a text login or an SSH session. Start the app from the desktop, or use the command line tool `harness-design-studio`. |
| The app window is blank, or the app closes immediately | With way A or B, run `harness-design-studio-gui --selftest` in a terminal. If it shows an error about `xcb`, `libEGL` or `libxkbcommon`, install the libraries above. |
| You use SSH and the app does not open | The app needs a screen. Use the command line tool `harness-design-studio` over SSH, or start the app on the computer itself. |
| `install.sh` says `This folder (...) has no built program, so there is nothing to install.` | You ran it from the source tree. Run it from the folder of the unpacked `.tar.gz`. |
| The window is tiny, or the text is too small or too large | Use **Settings > Appearance > Interface size** or **View > Interface size**. |

More help: [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md#starting) and [`FAQ.md`](FAQ.md).

## C. Run from source (developers)

You need Python 3.14 or newer and the Qt libraries above. Ubuntu 24.04 does not have Python 3.14 in its archive. One way to get it is `uv python install 3.14`.

```
sudo apt install git libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0
git clone <the repository> && cd <the repository>/HarnessDesignStudio
python3.14 -m venv .venv
. .venv/bin/activate
pip install -e ".[gui,dev]"
```

- Start the app with `harness-design-studio-gui` and the command line tool with `harness-design-studio`. The old short names `harness-gui` and `harness` also work.
- Run the tests with `pytest`. They run offscreen.
- **Without network:** on a computer with network, make a wheelhouse with `python -m tools.vendor`. Copy it to the other computer and install with `pip install --no-index --find-links wheelhouse -e ".[gui,dev]"`.

To build the packages yourself:

```
python -m tools.build_installer      # dist/harness-design-studio/ and the .tar.gz
python -m tools.build_deb            # dist/harness-design-studio_<version>_amd64.deb
dist/harness-design-studio/harness-design-studio-gui --selftest
```

The release procedure and the check on a clean computer: [`RELEASE.md`](RELEASE.md).

## D. Windows 10 and 11

**You need:** Windows 10 or 11, 64-bit (x86-64), about 600 MB of free disk space and a screen of at least 1280 x 720 for the app. You do not need an administrator account, the network or other software (the package contains Python and Qt).

Select one of the two files:

- `harness-design-studio-<version>-windows-x86_64-setup.exe`: the **setup program** (recommended). It installs for your user only.
- `harness-design-studio-<version>-windows-x86_64.zip`: the **portable** folder. It installs nothing.

### The first start: *Windows protected your PC*

The Windows packages have no Windows code-signing certificate. (The Sigstore signature of [Check the signature](#check-the-signature) is not a signature that Windows knows; see [`SECURITY.md`](SECURITY.md).) Thus Windows SmartScreen shows a blue window, *Windows protected your PC*, when you start the setup program or the editor for the first time. This is expected.

1. Compare the checksum first ([Check the file](#check-the-file)).
2. Select **More info**, then **Run anyway**.

If a browser marked the download, you can also right-click the file, select **Properties** and tick **Unblock**. For the `.zip`, do this *before* you extract it. If you do not, each program in it asks one time. Antivirus programs can scan the new files for a minute at the first start.

### The setup program

1. Double-click the file and follow the pages. The first page is the read-me.
2. Open a **new** terminal after the install (an open terminal does not see the changed `PATH`) and check the version:

   ```
   harness-design-studio --version
   ```

   ```
   harness 5.3.0
   ```

What the setup program does:

- It installs into `%LOCALAPPDATA%\Programs\Harness Design Studio`. You can select another folder.
- It adds **Harness Design Studio** to the Start menu.
- It puts the install folder and its `cli` folder on your user `PATH`. You get the command line tool `harness-design-studio` (and its short name `harness`) and the editor `harness-design-studio-gui`.
- It registers itself under *Settings > Apps > Installed apps*.
- It never asks for administrator rights.

For a script or a shared computer, the setup program also runs without windows:

```
harness-design-studio-<version>-windows-x86_64-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /CURRENTUSER /DIR="C:\Tools\Harness Design Studio"
```

Add `/LOG=setup.log` to keep a log. To remove the program, use *Settings > Apps*, or run `unins000.exe` in the install folder (`/VERYSILENT` also works there). Your projects are never in the install folder. The uninstall does not touch them.

### The portable zip

1. Right-click the file and select **Extract All**. Keep the path short: a very long path can go above the Windows limit of 260 characters.
2. Start `harness-design-studio-gui.exe`.

The command line tool is `cli\harness-design-studio.exe` (`cli\harness.exe` is the same program). The zip writes nothing to the registry or the `PATH`. To remove the tool, delete the folder. To type the command from each folder, add the `cli` folder to your `PATH`.

### Check that it works on Windows

1. Open a terminal. With the setup program, the commands are on the `PATH`. With the zip, go (`cd`) to the `cli` folder.
2. Run:

   ```
   harness-design-studio --version
   harness-design-studio new wheel-link --template first-steps
   harness-design-studio generate wheel-link
   harness-design-studio drc wheel-link
   ```

3. Run the self-test of the editor. The editor is a Windows program without a console window, so it prints nothing in the terminal. It gives its result as an exit code and in a file. In PowerShell (`Start-Process -Wait` makes the shell wait for the editor):

   ```
   $p = Start-Process .\harness-design-studio-gui.exe -ArgumentList '--selftest','--selftest-out','result.txt' -Wait -PassThru
   $p.ExitCode        # 0 means success
   Get-Content result.txt    # selftest ok
   ```

4. Start **Harness Design Studio** from the Start menu. Then do [Your first five minutes after installing](#your-first-five-minutes-after-installing).

| You see | Do this |
| --- | --- |
| *Windows protected your PC* | This is expected: the Windows packages have no Windows code-signing certificate. Select **More info**, then **Run anyway** (see above). |
| `harness-design-studio` is not recognized | The terminal was open during the install. Open a new one, or use the full path `%LOCALAPPDATA%\Programs\Harness Design Studio\cli\harness-design-studio.exe`. |
| The editor does not appear, or a black or empty window shows | Update the graphics driver. Then run the self-test above to see if the program itself is intact. |
| Your company blocks programs in `%LOCALAPPDATA%` | Ask for an exception for the install folder, or run the portable `.zip` from a folder that is permitted. |

## Where things are stored

| What | Where |
| --- | --- |
| Your projects | where you saved them (one folder for each project) |
| App settings: theme, scale, role, window layout and the recent projects (the name and folder of each; **Clear list** on Home clears the list). No device, interface or part data. | Linux: `~/.config/HarnessDesigner/HarnessDesigner.ini`; Windows: `%APPDATA%\HarnessDesigner\HarnessDesigner.ini` |
| Autosave of an open project | `<project>/.harness-recovery/` (the app offers it for restore after a crash; Git ignores it) |
| The tool's own settings folder: `install-id` (a random number that the project lock uses; no user name and no computer name) and `trusted_plugins.json` (the Python plug-ins that you trust) | Linux: `~/.config/harness-design-studio/` (or `$XDG_CONFIG_HOME/harness-design-studio/`); Windows: `%APPDATA%\HarnessDesignStudio\`; the environment variable `HARNESS_DESIGN_STUDIO_CONFIG_DIR` sets another folder |
| The machine policy for Python plug-ins (optional; an administrator writes it) | Linux: `/etc/harness-design-studio/policy.json`; Windows: `%ProgramData%\HarnessDesignStudio\policy.json`. Python plug-ins stay off unless it holds `{"python_plugins": "allowed"}` |

Next: [`GETTING_STARTED.md`](GETTING_STARTED.md).
