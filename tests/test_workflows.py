# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The GitHub workflows: the expected set, no macOS, no signing, no `gh` CLI, pinned actions."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
EXPECTED = ("ci.yml", "real-platform.yml", "offline-audit.yml", "release.yml", "validation.yml")
ALL = sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml"))


def _load(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), path.name
    # YAML 1.1 reads the bare key `on` as the boolean True
    if True in data:
        data["on"] = data.pop(True)
    return data


def _walk(node: Any) -> list[Any]:
    out = [node]
    if isinstance(node, dict):
        for value in node.values():
            out += _walk(value)
    elif isinstance(node, list):
        for value in node:
            out += _walk(value)
    return out


def _steps(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for job in data.get("jobs", {}).values() for s in job.get("steps", [])]


def _runs(data: dict[str, Any]) -> str:
    return "\n".join(str(s.get("run", "")) for s in _steps(data))


def _runners(data: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for job in data.get("jobs", {}).values():
        runs_on = job.get("runs-on")
        out += runs_on if isinstance(runs_on, list) else [str(runs_on)]
        matrix = job.get("strategy", {}).get("matrix", {})
        out += [str(v) for v in _walk(matrix) if isinstance(v, str)]
    return out


def test_expected_workflows_exist() -> None:
    for name in EXPECTED:
        assert (WORKFLOWS / name).is_file(), name
    assert (WORKFLOWS / "main.yml").is_file()  # the upstream WireViz example build stays


def test_the_workflow_folder_holds_no_probe_or_temporary_workflow() -> None:
    """R9: a probe or temporary workflow (a flake hunt, a dry run) stays on its branch. Four of
    them were merged once and their registrations ran on GitHub long after the files were gone;
    they are disabled now (`.../actions/workflows/<id>/disable`). main.yml is upstream WireViz
    (disabled on GitHub); release-check.yml checks the published files of a release."""
    known = {*EXPECTED, "release-check.yml", "main.yml"}
    assert {p.name for p in ALL} == known


def test_no_harness_workflows() -> None:
    assert not list(WORKFLOWS.glob("harness-*"))


@pytest.mark.parametrize("path", ALL, ids=[p.name for p in ALL])
def test_parses_with_trigger(path: Path) -> None:
    data = _load(path)
    assert data.get("on"), path.name
    assert data.get("jobs"), path.name


@pytest.mark.parametrize("path", ALL, ids=[p.name for p in ALL])
def test_no_macos(path: Path) -> None:
    assert not [r for r in _runners(_load(path)) if "macos" in r.lower()]
    assert "macos" not in path.read_text(encoding="utf-8").lower()


@pytest.mark.parametrize("path", ALL, ids=[p.name for p in ALL])
def test_no_gh_cli_no_signing(path: Path) -> None:
    runs = _runs(_load(path))
    assert not re.search(r"(^|[\s;&|(`$])gh\s", runs, re.MULTILINE), path.name
    text = path.read_text(encoding="utf-8").lower()
    assert "cosign" not in text
    assert "sigstore" not in text


@pytest.mark.parametrize("path", ALL, ids=[p.name for p in ALL])
def test_actions_pinned(path: Path) -> None:
    for step in _steps(_load(path)):
        uses = step.get("uses")
        if uses is None:
            continue
        name, _, ref = str(uses).partition("@")
        assert name and ref, f"{path.name}: {uses} has no @ pin"


@pytest.mark.parametrize("name", EXPECTED)
def test_permissions_read_by_default(name: str) -> None:
    data = _load(WORKFLOWS / name)
    assert data.get("permissions") == {"contents": "read"}
    assert data.get("concurrency")
    for job_name, job in data["jobs"].items():
        perms = job.get("permissions")
        if name == "release.yml" and job_name == "tag":
            # the release gate (AUD-42) reads the workflow runs of the commit
            assert perms == {"contents": "write", "actions": "read"}
        elif name == "release.yml" and job_name == "release":
            assert perms == {"contents": "write"}
        else:
            assert perms in (None, {"contents": "read"}), f"{name}:{job_name}"


def test_ci_runs_lint_types_tests_and_upstream_examples() -> None:
    data = _load(WORKFLOWS / "ci.yml")
    assert {"push", "pull_request"} <= set(data["on"])
    runs = _runs(data)
    assert "ruff check src/hds tests tools" in runs
    assert "mypy src/hds" in runs
    assert "pytest -n auto" in runs
    assert "build_examples.py" in runs
    runners = _runners(data)
    assert "ubuntu-24.04" in runners and "windows-2022" in runners
    assert '"3.14"' in (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")


def test_ci_runs_the_offline_audit_tests_under_git_bash_on_windows() -> None:
    """R14: the offline audit test crashed its pytest worker only under Git Bash (the canary scan
    followed a junction loop of AppData\\Local). The CI test job runs it under Git Bash too."""
    data = _load(WORKFLOWS / "ci.yml")
    steps = [s for s in data["jobs"]["test"]["steps"] if s.get("shell") == "bash"]
    assert len(steps) == 1 and steps[0]["if"] == "runner.os == 'Windows'"
    source = (ROOT / "tests" / "test_offline_audit.py").read_text(encoding="utf-8")
    for test in ("test_the_hds_workflow_on_the_fixture_is_clean",
                 "test_the_canary_scan_does_not_follow_a_junction_or_a_link"):  # fmt: skip
        assert f'"tests/test_offline_audit.py::{test}"' in steps[0]["run"]
        assert f"def {test}(" in source


@pytest.mark.parametrize("name", ("ci.yml", "offline-audit.yml"))
def test_a_push_runs_only_on_master(name: str) -> None:
    """A branch is checked through its pull request; a push to it would test the commit twice."""
    data = _load(WORKFLOWS / name)
    assert data["on"]["push"] == {"branches": ["master"]}
    assert "pull_request" in data["on"] and "workflow_dispatch" in data["on"]


def test_ci_runs_lint_and_types_once_for_both_platforms() -> None:
    steps = _steps(_load(WORKFLOWS / "ci.yml"))
    lint = [s for s in steps if any(c in str(s.get("run", "")) for c in ("ruff check", "mypy"))]
    assert lint and all(s.get("if") == "matrix.os == 'ubuntu-24.04'" for s in lint)
    runs = "\n".join(str(s.get("run", "")) for s in lint)
    assert "mypy --platform win32 src/hds" in runs


def test_offline_audit_references_both_tools() -> None:
    data = _load(WORKFLOWS / "offline-audit.yml")
    runs = _runs(data)
    assert "tools/offline_audit.py" in runs
    assert "tools/offline_audit_windows.py" in runs
    assert {"push", "pull_request", "workflow_dispatch"} <= set(data["on"])


def test_real_platform_installs_the_wheel() -> None:
    data = _load(WORKFLOWS / "real-platform.yml")
    assert {"workflow_dispatch", "schedule"} <= set(data["on"])
    runs = _runs(data)
    assert "pip wheel" in runs
    assert "pip install -e" not in runs
    for cmd in (
        "harness-design-studio --version",
        "hds --version",
        "harness-design-studio export",
        "harness-design-studio drc",
    ):
        assert cmd in runs


def test_the_weekly_run_of_the_installed_program_covers_every_ci_platform() -> None:
    """R9: the installed wheel runs each week on the same four runners as the test job of ci.yml
    (Ubuntu 24.04 and 26.04, Windows 2022 and 2025), not on two of them only."""
    weekly = _load(WORKFLOWS / "real-platform.yml")["jobs"]["installed"]["strategy"]
    ci = _load(WORKFLOWS / "ci.yml")["jobs"]["test"]["strategy"]["matrix"]["os"]
    assert weekly["fail-fast"] is False
    assert weekly["matrix"]["os"] == ci
    assert set(ci) == {"ubuntu-24.04", "ubuntu-26.04", "windows-2022", "windows-2025"}


def test_release_on_tags_without_signing() -> None:
    data = _load(WORKFLOWS / "release.yml")
    assert data["on"]["push"]["tags"] == ["v*"]
    runs = _runs(data)
    assert "tools/build_installer.py" in runs
    assert "tools/gen_sbom.py" in runs
    assert "SHA256SUMS" in runs


def test_release_by_run_workflow_checks_the_version() -> None:
    data = _load(WORKFLOWS / "release.yml")
    version = data["on"]["workflow_dispatch"]["inputs"]["version"]
    assert version["required"] is True and version["type"] == "string"
    tag = data["jobs"]["tag"]
    run = "\n".join(str(s.get("run", "")) for s in tag["steps"])
    assert "src/hds/__init__.py" in run  # the input must be the package version
    assert "refs/heads/master" in run  # only from master
    assert "git ls-remote --exit-code --tags" in run  # never moves an existing tag
    assert "tag -a" in run and 'git push origin "refs/tags/$tag"' in run
    assert data["jobs"]["docs"]["needs"] == ["tag"]
    assert data["jobs"]["build"]["needs"] == ["tag", "docs"]
    assert set(data["jobs"]["release"]["needs"]) == {"tag", "build"}  # build needs docs
    steps = data["jobs"]["release"]["steps"]
    release = next(s for s in steps if "action-gh-release" in s.get("uses", ""))
    assert release["with"]["tag_name"] == "${{ needs.tag.outputs.tag }}"


def test_release_files_and_notes_come_from_the_right_place() -> None:
    """The wheel and the sdist come from the Linux build (LF line ends); the release notes come
    from the CHANGELOG section of the version."""
    data = _load(WORKFLOWS / "release.yml")
    build = "\n".join(str(s.get("run", "")) for s in data["jobs"]["build"]["steps"])
    assert 'if [ "$RUNNER_OS" = "Windows" ]' in build and "rm -f dist/*.whl" in build
    steps = data["jobs"]["release"]["steps"]
    names = [str(s.get("name", s.get("uses", ""))) for s in steps]
    checkout = next(s for s in steps if "actions/checkout" in s.get("uses", ""))
    assert "CHANGELOG.md" in checkout["with"]["sparse-checkout"].split()
    run = "\n".join(str(s.get("run", "")) for s in steps)
    assert "CHANGELOG.md" in run and "notes.md" in run and "CRLF" in run
    release = next(s for s in steps if "action-gh-release" in s.get("uses", ""))
    assert release["with"]["body_path"] == "notes.md"
    notes = next(i for i, n in enumerate(names) if "Release notes" in n)
    assert notes < names.index(release.get("name", release["uses"]))


def test_release_has_the_5_3_0_title_and_bundle() -> None:
    data = _load(WORKFLOWS / "release.yml")
    steps = data["jobs"]["release"]["steps"]
    release = next(s for s in steps if "action-gh-release" in s.get("uses", ""))
    assert release["with"]["name"] == "Harness Design Studio ${{ needs.tag.outputs.version }}"
    run = "\n".join(str(s.get("run", "")) for s in steps)
    assert "tools/release_bundle.py build dist" in run
    assert "tools/release_bundle.py check" in run
    assert run.index("release_bundle.py build") < run.index("sha256sum > SHA256SUMS")


def _uses(steps: list[dict[str, Any]], action: str) -> list[dict[str, Any]]:
    return [s for s in steps if str(s.get("uses", "")).startswith(f"{action}@")]


def test_release_builds_the_pdf_documents_once_for_the_packages() -> None:
    """The docs job prints the PDF documents once (Playwright, a build tool only) and passes them
    as the artifact docs-pdf to the build job of each platform, which puts them into the packages
    (build_installer.py --docs). The old Linux-only step of the build job is gone."""
    data = _load(WORKFLOWS / "release.yml")
    jobs = data["jobs"]
    assert list(jobs).index("docs") < list(jobs).index("build")
    docs = jobs["docs"]
    assert docs["runs-on"] == "ubuntu-24.04" and "strategy" not in docs
    run = _job_runs(data, "docs")
    assert '-c packaging/constraints.txt -e ".[dev]" "playwright==' in run
    assert "python -m playwright install --with-deps chromium" in run
    assert "python tools/build_pdfs.py --out docs-pdf" in run
    assert 'python tools/build_pdfs.py --check docs-pdf --version "$VERSION"' in run
    assert "refs/tags/$TAG" in run  # the cover of a release says Released
    text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    assert "Playwright, a build tool only" in " ".join(text.split())
    (upload,) = _uses(docs["steps"], "actions/upload-artifact")
    assert upload["with"] == {"name": "docs-pdf", "if-no-files-found": "error",
                              "path": "docs-pdf/*.pdf"}  # fmt: skip

    steps = jobs["build"]["steps"]
    (download,) = _uses(steps, "actions/download-artifact")
    assert "if" not in download  # both platforms
    assert download["with"] == {"name": "docs-pdf", "path": "${{ runner.temp }}/docs-pdf"}
    build = next(s for s in steps if s.get("name") == "Build the packages")
    assert build["run"].strip() == 'python tools/build_installer.py --docs "$RUNNER_TEMP/docs-pdf"'
    assert steps.index(download) < steps.index(build)
    build_runs = _job_runs(data, "build")
    assert "build_pdfs.py" not in build_runs and "playwright" not in build_runs
    assert "docs-pdf" not in str(_uses(steps, "actions/upload-artifact"))  # not into dist-*


def test_the_release_checks_the_pdfs_in_the_packages_and_has_no_pdf_file() -> None:
    """Before the bundle: each package holds the PDF set of the version (build_pdfs.py --check
    on the unpacked .deb, .tar.gz and .zip; the setup script has the Documentation shortcut), and
    no PDF is a release file. The bundle holds no PDF."""
    data = _load(WORKFLOWS / "release.yml")
    steps = data["jobs"]["release"]["steps"]
    (download,) = _uses(steps, "actions/download-artifact")
    assert download["with"]["pattern"] == "dist-*"  # not the artifact docs-pdf
    checkout = next(s for s in steps if "actions/checkout" in s.get("uses", ""))
    assert "tools/build_pdfs.py" in checkout["with"]["sparse-checkout"].split()
    check = next(s for s in steps if "packages, not in the release files" in str(s.get("name")))
    run = str(check["run"])
    assert "set -euo pipefail" in run
    assert "find dist -iname '*.pdf' | grep ." in run
    for folder in ('"$p/deb/usr/share/doc/harness-design-studio"',
                   '"$p/tar/harness-design-studio-$VERSION/docs"',
                   '"$p/zip/harness-design-studio-$VERSION/docs"'):  # fmt: skip
        assert f'python3 tools/build_pdfs.py --version "$VERSION" --check {folder}' in run
    assert 'Name: "{group}\\Documentation"' in run
    bundle = _step_index(steps, "release_bundle.py build")
    assert steps.index(check) < bundle < _step_index(steps, "sha256sum > SHA256SUMS")
    release = _job_runs(data, "release")
    assert "--docs" not in release and "docs-pdf" not in release
    assert "documentation as PDF, the SBOMs" not in " ".join(release.split())


def test_the_release_check_finds_the_pdfs_in_each_installed_package() -> None:
    """The check of a published release: the PDF set in the installed .deb, the unpacked
    .tar.gz and its install.sh folder, the Windows setup (with its Start menu shortcut) and the
    unpacked .zip."""
    data = _load(WORKFLOWS / "release-check.yml")
    ubuntu = _job_runs(data, "ubuntu")
    for folder in ("/usr/share/doc/harness-design-studio", '"$t/docs"',
                   '"$RUNNER_TEMP/home/.local/opt/harness-design-studio/docs"'):  # fmt: skip
        assert f'python3 tools/build_pdfs.py --version "$VERSION" --check {folder}' in ubuntu
    steps = data["jobs"]["ubuntu"]["steps"]
    pdf = _step_index(steps, "--check /usr/share/doc/harness-design-studio")
    assert _step_index(steps, "sudo dpkg -i") < pdf < _step_index(steps, "apt-get remove")
    assert "--docs" not in ubuntu  # the release bundle has no PDF
    windows = _job_runs(data, "windows")
    for folder in ('"$APP\\\\docs"', '"$z\\\\docs"'):
        assert f'python tools/build_pdfs.py --version "$VERSION" --check {folder}' in windows
    assert "'Documentation.lnk'" in windows and "'INSTALL.txt', 'docs'," in windows
    steps = data["jobs"]["windows"]["steps"]
    pdf = _step_index(steps, '--check "$APP')
    uninstall = next(i for i, s in enumerate(steps) if str(s.get("name")).startswith("Uninstall"))
    assert _step_index(steps, "/VERYSILENT") < pdf < uninstall


def test_the_upload_and_download_actions_have_one_version() -> None:
    """The new artifact steps use the versions that the workflows use already (main.yml is the
    upstream WireViz example build, kept as upstream wrote it)."""
    found: dict[str, set[str]] = {}
    for path in [p for p in ALL if p.name != "main.yml"]:
        for step in _steps(_load(path)):
            name, _, ref = str(step.get("uses", "")).partition("@")
            if name in ("actions/upload-artifact", "actions/download-artifact"):
                found.setdefault(name, set()).add(ref)
    assert found == {"actions/upload-artifact": {"v7"}, "actions/download-artifact": {"v8"}}


def _job_runs(data: dict[str, Any], job: str) -> str:
    return "\n".join(str(s.get("run", "")) for s in data["jobs"][job]["steps"])


def test_the_packages_are_built_with_the_pinned_versions() -> None:
    """REQ-BUILD-01: the package builds of CI and of the release install the exact versions of
    packaging/constraints.txt (tools/build_installer.py stops on another version)."""
    pin = '-c packaging/constraints.txt -e ".[dev,gui,freeze]"'
    assert pin in _job_runs(_load(WORKFLOWS / "ci.yml"), "package")
    release = _load(WORKFLOWS / "release.yml")
    assert pin in _job_runs(release, "build")
    assert '-c packaging/constraints.txt -e ".[dev]" "playwright==' in _job_runs(release, "docs")
    assert (ROOT / "packaging" / "constraints.txt").is_file()


def test_the_release_scans_each_sbom_for_vulnerabilities() -> None:
    """REQ-SEC-01: the release runs tools/check_vulnerabilities.py on the SBOM of each platform
    with a database (without one the tool exits 2). Only this CI step downloads the database."""
    data = _load(WORKFLOWS / "release.yml")
    build = _job_runs(data, "build")
    scan = next(
        s for s in data["jobs"]["build"]["steps"] if "check_vulnerabilities" in str(s.get("run"))
    )
    run = str(scan["run"])
    assert '--sbom "dist/sbom-${{ matrix.platform }}.cdx.json"' in run and "--db " in run
    assert "osv-vulnerabilities.storage.googleapis.com/PyPI/all.zip" in run
    assert "set -euo pipefail" in run and "continue-on-error" not in scan and "if" not in scan
    assert build.index("tools/gen_sbom.py") < build.index("tools/check_vulnerabilities.py")
    for name in ("ci.yml", "offline-audit.yml", "real-platform.yml"):
        assert "osv-vulnerabilities" not in (WORKFLOWS / name).read_text(encoding="utf-8")


def test_the_release_bundle_holds_the_configuration_file() -> None:
    """REQ-SCF-01: each build job writes its part of the configuration file; the release job
    puts the configuration file into the bundle before SHA256SUMS."""
    data = _load(WORKFLOWS / "release.yml")
    build = _job_runs(data, "build")
    assert 'release_bundle.py info --platform "${{ matrix.platform }}"' in build
    assert '--out "dist/build-info-${{ matrix.platform }}.json"' in build
    assert build.index("build_installer.py") < build.index("release_bundle.py info")
    steps = data["jobs"]["release"]["steps"]
    checkout = next(s for s in steps if "actions/checkout" in s.get("uses", ""))
    sparse = checkout["with"]["sparse-checkout"].split()
    assert {"packaging/constraints.txt", "tools/pins.py", "tools/release_bundle.py"} <= set(sparse)
    run = _job_runs(data, "release")
    assert run.index("release_bundle.py build") < run.index("sha256sum > SHA256SUMS")
    assert "configuration.json" in run  # named in the release notes


def test_the_release_job_writes_the_usability_kit() -> None:
    """R-USE-09: the release job checks out the guide and the kit script, so that
    release_bundle.py build writes the usability kit into the bundle; the notes name it."""
    data = _load(WORKFLOWS / "release.yml")
    steps = data["jobs"]["release"]["steps"]
    checkout = next(s for s in steps if "actions/checkout" in s.get("uses", ""))
    sparse = set(checkout["with"]["sparse-checkout"].split())
    assert {"docs/GETTING_STARTED.md", "tools/usability_kit.py"} <= sparse
    run = _job_runs(data, "release")
    assert "the usability kit (usability-kit/:" in run


def _step_index(steps: list[dict[str, Any]], text: str) -> int:
    return next(i for i, s in enumerate(steps) if text in str(s.get("run", "")))


def test_the_offline_audit_workflow_runs_every_lane() -> None:
    """REQ-OFFLINE-02, -03, -06: Linux runs the audit hook with strace in a network namespace
    (strace from apt, CI only); Windows adds the firewall rules and the event log. Both keep
    the JSON report and the Markdown summary as an artifact."""
    data = _load(WORKFLOWS / "offline-audit.yml")
    linux, windows = data["jobs"]["linux"], data["jobs"]["windows"]
    run = _job_runs(data, "linux")
    assert "apt-get install -y" in run and " strace " in run
    assert "sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0" in run
    audit = next(s for s in linux["steps"] if "tools/offline_audit.py" in str(s.get("run")))
    for flag in ("--strace", "--netns", "--require-gui", "--out offline-audit/"):
        assert flag in audit["run"], flag
    win = next(s for s in windows["steps"] if "offline_audit_windows.py" in str(s.get("run")))
    for flag in ("--windows-evidence", "--require-gui", "--out offline-audit/"):
        assert flag in win["run"], flag
    assert windows["runs-on"].startswith("windows-")
    for job in (linux, windows):
        upload = [s for s in job["steps"] if "upload-artifact" in str(s.get("uses"))]
        assert upload and upload[0]["if"] == "always()"
        assert upload[0]["with"]["path"] == "offline-audit/"
        assert any("GITHUB_STEP_SUMMARY" in str(s.get("run")) for s in job["steps"])


def _deb_audit(steps: list[dict[str, Any]]) -> dict[str, Any]:
    return next(
        s for s in steps if "--installed /usr/bin/harness-design-studio" in str(s.get("run"))
    )


def test_the_installed_deb_is_audited_in_ci_and_in_the_release() -> None:
    """REQ-OFFLINE-02: the audit runs on the INSTALLED .deb (dpkg -i, then the program in
    /usr/bin) with strace and a network namespace: in the package job of CI (each push to master,
    each release PR and each PR with the label `package`), in the release (its report goes into
    the release bundle) and in the check of a release."""
    ci = _load(WORKFLOWS / "ci.yml")["jobs"]["package"]["steps"]
    step = _deb_audit(ci)
    assert step["if"] == "runner.os == 'Linux'"
    for part in ("apt-get install -y strace", "sudo dpkg -i dist/harness-design-studio_*_amd64.deb",
                 "--netns", "apparmor_restrict_unprivileged_userns=0", "--out "):  # fmt: skip
        assert part in step["run"], part
    assert ci.index(step) > _step_index(ci, "tools/build_installer.py")
    assert any("offline-audit" in str(s.get("with", {}).get("name")) for s in ci)

    release = _load(WORKFLOWS / "release.yml")
    build = release["jobs"]["build"]["steps"]
    step = _deb_audit(build)
    assert step["if"] == "runner.os == 'Linux'"
    assert "sudo dpkg -i dist/harness-design-studio_*_amd64.deb" in step["run"]
    assert "--out dist/offline-audit-linux.json" in step["run"] and "--netns" in step["run"]
    assert "continue-on-error" not in step  # a finding stops the release
    assert _step_index(build, "tools/build_installer.py") < build.index(step)
    upload = next(i for i, s in enumerate(build) if "upload-artifact" in str(s.get("uses")))
    assert build.index(step) < upload  # dist/* goes to the release job, into the bundle
    notes = _job_runs(release, "release")
    assert "(offline-audit/: JSON report and summary)" in notes  # in the release notes
    assert "release_bundle.py check" in notes

    check = _load(WORKFLOWS / "release-check.yml")["jobs"]["ubuntu"]["steps"]
    step = _deb_audit(check)
    assert "apt-get install -y strace" in step["run"] and "--netns" in step["run"]
    assert _step_index(check, "dpkg -i") < check.index(step) < _step_index(check, "apt-get remove")


def test_strace_and_the_osv_database_are_installed_by_ci_only() -> None:
    """The product works offline; tools that a CI step installs stay in CI."""
    text = (ROOT / "tools" / "offline_audit.py").read_text(encoding="utf-8")
    assert "apt-get install" not in text.replace("(sudo apt-get install strace)", "")
    assert "pip install" not in text


def test_ci_runs_the_gui_tests_on_the_real_qt_platforms() -> None:
    """REQ-GUI-26: tests/gui under xcb (an X server, Xvfb) on Ubuntu and under the windows
    platform on Windows, after a step that fails when Qt starts on another platform."""
    job = _load(WORKFLOWS / "ci.yml")["jobs"]["gui-platform"]
    platforms = {(i["os"], i["qpa"]) for i in job["strategy"]["matrix"]["include"]}
    assert platforms == {
        ("ubuntu-24.04", "xcb"),
        ("ubuntu-26.04", "xcb"),
        ("windows-2022", "windows"),
    }
    assert job["env"]["QT_QPA_PLATFORM"] == "${{ matrix.qpa }}"
    runs = "\n".join(str(s.get("run", "")) for s in job["steps"])
    assert "platformName()" in runs and 'os.environ["QT_QPA_PLATFORM"]' in runs
    gui = 'xvfb-run -a -s "-screen 0 1920x1200x24" python -m pytest -n auto tests/gui'
    assert f"HDS_XVFB_PER_WORKER=1 {gui}" in runs  # R-BLD-29: an X server per worker
    assert "else\n  python -m pytest -n auto tests/gui" in runs  # Windows: no X server
    assert "offscreen" not in yaml.safe_dump(job)


def test_ci_runs_the_timed_test_of_a_large_harness() -> None:
    """REQ-PERF-01: the default run leaves the slow test out; the job performance runs it."""
    job = _load(WORKFLOWS / "ci.yml")["jobs"]["performance"]
    runs = "\n".join(str(s.get("run", "")) for s in job["steps"])
    assert "python -m pytest -m slow -s tests/test_performance.py" in runs
    # the timed tests run longer than the stack dump of a hanging test (R-BLD-55)
    assert "-o faulthandler_timeout=0" in runs
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "addopts = \"-ra --strict-markers -m 'not slow and not generated'\"" in text


def test_the_packages_are_built_on_master_and_for_a_release_pr() -> None:
    """The package job (about 20 minutes) runs on each push to master, on a run by hand, on a
    release PR (branch chore/release-*) and on a PR with the label `package`; not on other PRs."""
    ci = _load(WORKFLOWS / "ci.yml")
    cond = " ".join(ci["jobs"]["package"]["if"].split())
    assert cond == (
        "github.event_name != 'pull_request' "
        "|| startsWith(github.head_ref, 'chore/release-') "
        "|| contains(github.event.pull_request.labels.*.name, 'package')"
    )
    # adding the label starts a new run (the first run of a new PR starts before a label is set)
    assert "labeled" in ci["on"]["pull_request"]["types"]
    for job in ("test", "gui-platform", "performance"):
        assert "if" not in ci["jobs"][job], job  # these run on every pull request


def test_the_generated_pages_are_checked_in_a_release_pr() -> None:
    """docs/COMPONENTS.md and the counts table are made again in a release PR only; the CI job
    `generated` checks them there and on a run by hand."""
    job = _load(WORKFLOWS / "ci.yml")["jobs"]["generated"]
    cond = " ".join(job["if"].split())
    assert cond == (
        "github.event_name == 'workflow_dispatch' || startsWith(github.head_ref, 'chore/release-')"
    )
    run = " ".join(str(s.get("run")) for s in job["steps"])
    assert "python tools/components.py --check" in run and "pytest -m generated" in run
    # pytest-qt of the dev extra refuses to load without Qt, so the job installs the GUI extra
    assert '".[dev,gui]"' in run and job["env"]["QT_QPA_PLATFORM"] == "offscreen"


def test_no_windows_job_needs_unzip() -> None:
    """The Git Bash of the windows-2025 image has no `unzip` (the release check of 6.8.0 failed
    on it). A job that can run on Windows unpacks a zip with `python -m zipfile -e`."""
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for name, job in _load(path)["jobs"].items():
            if "windows" not in str(job.get("runs-on", "")) + str(job.get("strategy", "")):
                continue
            for step in job.get("steps", []):
                run = str(step.get("run", ""))
                assert not re.search(r"(^|[\s;|&])unzip\s", run), f"{path.name}: {name}: {run}"


def test_ci_runs_every_check_of_claude_md() -> None:
    """AUD-67: ruff format, ruff on packaging/, mypy on tools/ and coverage run in CI."""
    runs = _job_runs(_load(WORKFLOWS / "ci.yml"), "test")
    assert "ruff check src/hds tests tools packaging" in runs
    assert "ruff format --check src/hds tests tools packaging" in runs
    assert "mypy tools packaging/frozen_entry.py" in runs
    assert "--cov=hds" in runs and "GITHUB_STEP_SUMMARY" in runs


def test_ci_tests_the_system_python_and_the_lowest_python() -> None:
    """AUD-66, R-BLD-20: Ubuntu's own Python 3.12 runs the whole suite with strace; the wheel is
    checked on Python 3.11, the lowest version of requires-python."""
    data = _load(WORKFLOWS / "ci.yml")
    system = data["jobs"]["system-python"]
    assert system["runs-on"] == "ubuntu-24.04"
    runs = _job_runs(data, "system-python")
    assert "/usr/bin/python3 -m venv" in runs and "strace" in runs and "pytest -n auto" in runs
    assert not [s for s in system["steps"] if "setup-python" in str(s.get("uses", ""))]
    lowest = data["jobs"]["lowest-python"]
    versions = [s["with"]["python-version"] for s in lowest["steps"] if "setup-python" in
                str(s.get("uses", ""))]  # fmt: skip
    assert "3.11" in versions and "3.10" not in versions
    assert "tools/release_check.py" in _job_runs(data, "lowest-python")
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["requires-python"] == ">=3.11"


def test_the_package_job_tests_the_pinned_versions_and_a_planted_dot() -> None:
    """AUD-42: pytest runs with the versions of constraints.txt; AUD-43: a dot.exe in the folder
    of the harness does not run."""
    runs = _job_runs(_load(WORKFLOWS / "ci.yml"), "package")
    assert (
        runs.index('-c packaging/constraints.txt -e ".[dev,gui,freeze]"')
        < runs.index("pytest -n auto")
        < runs.index("tools/build_installer.py")
    )
    assert 'whoami.exe" "$w/dot.exe"' in runs and '"<svg" in svg.read_text' in runs


def test_users_learn_that_the_windows_programs_are_unsigned() -> None:
    """AUD-47 (D19): no certificate yet; the release notes and SECURITY.md tell the user about
    the SmartScreen warning, how to check the file and how IT can allow it."""
    security = (ROOT / ".github" / "SECURITY.md").read_text(encoding="utf-8")
    assert "## The Windows programs are not signed" in security
    for words in ("SmartScreen", "SHA256SUMS", "Get-FileHash", "file hash"):
        assert words in security, words
    notes = _job_runs(_load(WORKFLOWS / "release.yml"), "release")
    assert "not signed" in notes and "SmartScreen" in notes


# R1 (roadmap 6.13): "Ubuntu 24.04 or later" (CLAUDE.md rule 8). GitHub moves `ubuntu-latest`
# to 26.04, so CI and the check of a release test each supported Ubuntu LTS. The packages are
# still built once, on 24.04, so that one .deb serves both.
UBUNTUS = ("ubuntu-24.04", "ubuntu-26.04")


def test_ci_and_the_release_check_cover_every_supported_ubuntu() -> None:
    ci = _load(WORKFLOWS / "ci.yml")["jobs"]
    test_os = ci["test"]["strategy"]["matrix"]["os"]
    assert all(u in test_os for u in UBUNTUS), test_os
    gui = {(i["os"], i["qpa"]) for i in ci["gui-platform"]["strategy"]["matrix"]["include"]}
    assert all((u, "xcb") in gui for u in UBUNTUS), gui
    # one build, on the oldest supported Ubuntu; its .deb on a clean container of each Ubuntu
    assert ci["package"]["strategy"]["matrix"]["os"] == ["ubuntu-24.04", "windows-2022"]
    package = _job_runs(_load(WORKFLOWS / "ci.yml"), "package")
    for u in UBUNTUS:
        assert f"ubuntu:{u.removeprefix('ubuntu-')}" in package, u
    # the PDF documents are built and uploaded once (an artifact name may be used once per run)
    for step in ci["test"]["steps"]:
        text = str(step.get("run", "")) + str(step.get("with", {}))
        if any(w in text for w in ("build_pdfs.py", "playwright", "docs-pdf")):
            assert step.get("if") == "matrix.os == 'ubuntu-24.04'", step.get("name")

    check = _load(WORKFLOWS / "release-check.yml")["jobs"]["ubuntu"]
    include = check["strategy"]["matrix"]["include"]
    assert check["strategy"]["fail-fast"] is False
    assert [(i["os"], i["image"]) for i in include] == [
        (u, f"ubuntu:{u.removeprefix('ubuntu-')}") for u in UBUNTUS
    ]
    assert check["runs-on"] == "${{ matrix.os }}"
    runs = "\n".join(str(s.get("run", "")) for s in check["steps"])
    assert '"$PWD/rel:/dist:ro" "${{ matrix.image }}"' in runs
    assert "ubuntu:24.04" not in runs


DROP_MICROSOFT_SOURCE = (
    r"sudo find /etc/apt/sources.list.d -type f -exec grep -q packages.microsoft.com {} \; "
    "-print -delete"
)


@pytest.mark.parametrize("path", ALL, ids=[p.name for p in ALL])
def test_apt_get_update_runs_without_the_microsoft_source(path: Path) -> None:
    """The runner image ships a packages.microsoft.com apt source that answers 403 at times;
    `apt-get update` then stops with exit 100 (CI and the 6.16.0 release gate). No package comes
    from it, so each step drops it before `apt-get update`, and apt retries a flaky mirror."""
    for step in _steps(_load(path)):
        run = str(step.get("run", ""))
        lines = [line.strip() for line in run.splitlines()]
        updates = [i for i, line in enumerate(lines) if line.startswith("sudo apt-get update")]
        for i in updates:
            assert lines[i] == "sudo apt-get update -o Acquire::Retries=3", (path.name, step)
            assert DROP_MICROSOFT_SOURCE in lines[:i], (path.name, step.get("name"))


def test_every_job_that_installs_the_source_uses_the_pinned_versions() -> None:
    """A new release of a check tool or a test plugin does not break CI before it is tried
    (mypy 2.5.0 failed the test job, 2026-12-16): each `pip install -e` of the source in a
    workflow installs with packaging/constraints.txt. The wheel jobs keep the open ranges that a
    pip user gets."""
    found = 0
    for path in ALL:
        for line in _runs(_load(path)).splitlines():
            if "pip install" in line and " -e " in line:
                found += 1
                assert "-c packaging/constraints.txt -e " in line, f"{path.name}: {line.strip()}"
    assert found >= 8


def test_the_tutorial_videos_come_from_their_branch_only_when_asked() -> None:
    """R-DOC-104: the videos stay outside the history of master; a release attaches the four
    videos and their subtitles from the branch tutorial-videos only when "videos" is ticked."""
    data = _load(WORKFLOWS / "release.yml")
    videos = data["on"]["workflow_dispatch"]["inputs"]["videos"]
    assert videos["type"] == "boolean" and videos["default"] is False
    assert videos["required"] is False  # a pushed tag (no inputs) attaches no videos
    steps = data["jobs"]["release"]["steps"]
    (step,) = [s for s in steps if "tutorial-videos" in str(s.get("run", ""))]
    assert step["if"] == "github.event_name == 'workflow_dispatch' && inputs.videos"
    assert "git fetch --no-tags --depth 1 origin tutorial-videos" in step["run"]
    assert "-eq 4" in step["run"]  # all four or the release stops
    names = [str(s.get("name", "")) for s in steps]
    assert names.index(step["name"]) < names.index("Checksums")  # SHA256SUMS covers them


def test_the_readme_links_each_video_and_its_subtitles() -> None:
    """R-DOC-105: the four videos and their .vtt files are in docs/videos (Burki 2026-12-29: in
    the repo too, not only in the release) and the README links each of them; the credits and
    the disclaimer say that the narrator is an AI voice."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    videos = sorted((ROOT / "docs" / "videos").glob("HDS-*.mp4"))
    assert [v.name[:6] for v in videos] == ["HDS-1-", "HDS-2-", "HDS-3-", "HDS-4-"]
    for v in videos:
        assert v.stat().st_size < 50_000_000  # GitHub warns at 50 MB and refuses 100 MB
        assert v.with_suffix(".vtt").is_file()
        assert f"](docs/videos/{v.name})" in readme
        assert f"](docs/videos/{v.with_suffix('.vtt').name})" in readme
    for page in ("CREDITS.md", "DISCLAIMER.md"):
        text = (ROOT / page).read_text(encoding="utf-8")
        assert "## The tutorial videos" in text and "AI voice" in text
