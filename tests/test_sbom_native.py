# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""AUD-45: the SBOM of a release package lists its native parts (Python, Graphviz, the Ubuntu
libraries, the Windows DLLs), and the scan compares the Ubuntu ones with the Ubuntu advisories."""

from __future__ import annotations

import importlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"

LINUX = {
    "format": "hds-native-components", "version": 1, "platform": "linux",
    "distro": "ubuntu-24.04",
    "components": [
        {"kind": "generic", "name": "CPython", "version": "3.14.10", "licence": "PSF-2.0",
         "files": ["_internal (the Python run time)"]},
        {"kind": "deb", "name": "libexpat1", "version": "2.6.1-2ubuntu0.6", "source": "expat",
         "source_version": "2.6.1-2ubuntu0.6", "files": ["graphviz/lib/libexpat.so.1"]},
        {"kind": "deb", "name": "libgvc6", "version": "2.42.2-9ubuntu0.1", "source": "graphviz",
         "source_version": "2.42.2-9ubuntu0.1", "files": ["graphviz/lib/libgvc.so.6"]},
    ],
}  # fmt: skip


def _tool(name: str) -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module(name)


def _tar(tmp_path: Path, data: dict[str, Any]) -> Path:
    out = tmp_path / "harness-design-studio-1.0.0-linux-x86_64.tar.gz"
    raw = json.dumps(data).encode()
    with tarfile.open(out, "w:gz") as tf:
        info = tarfile.TarInfo("harness-design-studio-1.0.0/LICENSES/components.json")
        info.size = len(raw)
        tf.addfile(info, io.BytesIO(raw))
    return out


def _sbom(tmp_path: Path, package: Path) -> dict[str, Any]:
    out = tmp_path / "sbom.json"
    done = subprocess.run(
        [sys.executable, str(TOOLS / "gen_sbom.py"), "-o", str(out), "--package", str(package)],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    data = json.loads(out.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_the_sbom_of_a_linux_package_lists_its_native_parts(tmp_path: Path) -> None:
    sbom = _sbom(tmp_path, _tar(tmp_path, LINUX))
    purls = [c["purl"] for c in sbom["components"]]
    assert "pkg:generic/cpython@3.14.10" in purls
    deb = "pkg:deb/ubuntu/libexpat1@2.6.1-2ubuntu0.6?arch=amd64&distro=ubuntu-24.04"
    assert deb in purls
    expat = next(c for c in sbom["components"] if c["purl"] == deb)
    props = {p["name"]: p["value"] for p in expat["properties"]}
    assert props["hds:deb-source"] == "expat" and "libexpat.so.1" in props["hds:files"]
    root = sbom["metadata"]["component"]["bom-ref"]
    deps = next(d for d in sbom["dependencies"] if d["ref"] == root)
    assert deb in deps["dependsOn"]
    assert {"name": "platform", "value": "linux"} in sbom["metadata"]["properties"]
    assert any(c["purl"].startswith("pkg:pypi/pyyaml@") for c in sbom["components"])


def test_the_sbom_of_a_windows_zip_lists_its_dlls(tmp_path: Path) -> None:
    data = {"format": "hds-native-components", "version": 1, "platform": "windows",
            "components": [{"kind": "generic", "name": "cairo", "version": "1.18.4",
                            "licence": "LGPL-2.1-only OR MPL-1.1",
                            "files": ["graphviz/bin/cairo-2.dll"]}]}  # fmt: skip
    z = tmp_path / "harness-design-studio-1.0.0-windows-x86_64.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("harness-design-studio-1.0.0/LICENSES/components.json", json.dumps(data))
    sbom = _sbom(tmp_path, z)
    cairo = next(c for c in sbom["components"] if c["name"] == "cairo")
    assert cairo["purl"] == "pkg:generic/cairo@1.18.4"
    assert cairo["licenses"] == [{"expression": "LGPL-2.1-only OR MPL-1.1"}]


def test_a_package_without_the_component_list_is_an_error(tmp_path: Path) -> None:
    z = tmp_path / "x.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("x/README.txt", "x")
    done = subprocess.run(
        [sys.executable, str(TOOLS / "gen_sbom.py"), "--package", str(z)],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 1 and "components.json" in done.stderr


# ---- the Ubuntu advisories -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b", "order"),
    [
        ("2.6.1-2ubuntu0.6", "2.6.1-2ubuntu0.7", -1),
        ("1:0.9.10-1.1build1", "1:0.9.10-1.1ubuntu0.1", -1),
        ("1:1.0", "2.0", 1),
        ("1.0~rc1", "1.0", -1),
        ("2.42.2-9ubuntu0.1", "2.42.2-9ubuntu0.1", 0),
        ("5.6.1+really5.4.5-1ubuntu0.4", "5.6.1+really5.4.5-1ubuntu0.10", -1),
        ("1.0a", "1.0+", -1),
    ],
)
def test_debian_version_order(a: str, b: str, order: int) -> None:
    cv = _tool("check_vulnerabilities")
    assert cv.deb_compare(a, b) == order
    assert cv.deb_compare(b, a) == -order


def _ubuntu(adv_id: str, name: str, events: list[dict[str, str]],
            versions: list[str] | None = None) -> dict[str, Any]:  # fmt: skip
    return {"id": adv_id, "summary": adv_id, "affected": [
        {"package": {"ecosystem": "Ubuntu:24.04:LTS", "name": name},
         "ranges": [{"type": "ECOSYSTEM", "events": events}], "versions": versions or []},
        {"package": {"ecosystem": "Ubuntu:22.04:LTS", "name": name},
         "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "99"}]}]},
    ]}  # fmt: skip


ADVISORIES = [
    # fixed in a newer Ubuntu version than the bundled one: a finding
    _ubuntu("USN-EXAMPLE-1", "expat", [{"introduced": "0"}, {"fixed": "2.6.1-2ubuntu0.7"}]),
    # fixed in the bundled version or before: not affected
    _ubuntu("USN-EXAMPLE-2", "expat", [{"introduced": "0"}, {"fixed": "2.6.1-2ubuntu0.6"}]),
    # no fix from Ubuntu yet: listed, not a finding
    _ubuntu("UBUNTU-CVE-EXAMPLE-3", "graphviz", [{"introduced": "0"}], ["2.42.2-9ubuntu0.1"]),
    # another release of Ubuntu only: not affected
    {"id": "USN-EXAMPLE-4", "affected": [
        {"package": {"ecosystem": "Ubuntu:26.04:LTS", "name": "expat"},
         "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}]}]}]},
    # a PyPI advisory for a package of another name
    {"id": "PYSEC-EXAMPLE-5", "affected": [
        {"package": {"ecosystem": "PyPI", "name": "not-installed-example"},
         "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}]}]}]},
]  # fmt: skip


def test_a_fixable_ubuntu_advisory_is_a_finding_and_an_unfixed_one_is_listed(
    tmp_path: Path,
) -> None:
    cv = _tool("check_vulnerabilities")
    sbom = _sbom(tmp_path, _tar(tmp_path, LINUX))
    found, unfixed = cv.check_all(sbom, ADVISORIES)
    assert [(f["id"], f["package"]) for f in found] == [("USN-EXAMPLE-1", "expat")]
    assert [(f["id"], f["package"]) for f in unfixed] == [("UBUNTU-CVE-EXAMPLE-3", "graphviz")]
    assert cv.not_scanned(sbom) == ["CPython 3.14.10"]


def test_the_scan_reads_zip_databases_and_needs_one_for_each_ecosystem(tmp_path: Path) -> None:
    sbom_path = tmp_path / "sbom.json"
    sbom_path.write_text(json.dumps(_sbom(tmp_path, _tar(tmp_path, LINUX))), encoding="utf-8")
    ubuntu = tmp_path / "ubuntu.zip"
    with zipfile.ZipFile(ubuntu, "w") as zf:
        for adv in ADVISORIES[:4]:
            zf.writestr(f"{adv['id']}.json", json.dumps(adv))
    pypi = tmp_path / "pypi.zip"
    with zipfile.ZipFile(pypi, "w") as zf:
        zf.writestr("PYSEC-EXAMPLE-5.json", json.dumps(ADVISORIES[4]))

    def scan(*dbs: Path) -> subprocess.CompletedProcess[str]:
        args = [a for db in dbs for a in ("--db", str(db))]
        return subprocess.run(
            [sys.executable, str(TOOLS / "check_vulnerabilities.py"), "--sbom", str(sbom_path),
             *args, "--json"], capture_output=True, text=True, check=False,
        )  # fmt: skip

    # the Ubuntu parts without the Ubuntu database are not checked: a failure, not a pass
    done = scan(pypi)
    assert done.returncode == 2 and "Ubuntu:24.04:LTS" in done.stderr
    done = scan(ubuntu)
    assert done.returncode == 2 and "PyPI" in done.stderr
    done = scan(pypi, ubuntu)
    assert done.returncode == 1, done.stderr
    report = json.loads(done.stdout)
    assert [f["id"] for f in report["found"]] == ["USN-EXAMPLE-1"]
    assert [f["id"] for f in report["no_fix_yet"]] == ["UBUNTU-CVE-EXAMPLE-3"]
    assert report["not_scanned"] == ["CPython 3.14.10"]


def test_the_release_lists_and_scans_the_native_parts() -> None:
    import yaml

    data = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text("utf-8"))
    steps = data["jobs"]["build"]["steps"]
    runs = "\n".join(str(s.get("run", "")) for s in steps)
    assert '--package "$pkg"' in runs and "LICENSES/components.json" in (
        ROOT / ".github" / "workflows" / "release.yml"
    ).read_text("utf-8")
    assert "osv-vulnerabilities.storage.googleapis.com/Ubuntu/all.zip" in runs
    assert "--only-upgrade" in runs  # the bundled Ubuntu libraries carry Ubuntu's fixes
    assert runs.index("tools/build_installer.py") < runs.index("tools/gen_sbom.py")


def test_the_release_build_upgrades_only_upgradable_libraries() -> None:
    """`dpkg-query -W` names packages that are not installed; apt-get stops on them (6.12.0)."""
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text("utf-8")
    step = text.split("- name: Graphviz and the X11 libraries of Qt (Linux)", 1)[1]
    step = step.split("- name:", 1)[0]
    assert "--only-upgrade" in step
    assert "apt list --upgradable" in step
    assert "dpkg-query" not in step


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("workflow", ["release.yml", "ci.yml"])
@pytest.mark.parametrize(("runner_os", "package"), [
    ("Linux", "harness-design-studio-1.0.0-linux-x86_64.tar.gz"),
    ("Windows", "harness-design-studio-1.0.0-windows-x86_64.zip"),
])  # fmt: skip
def test_the_sbom_step_finds_the_package_of_its_platform(
    tmp_path: Path, workflow: str, runner_os: str, package: str
) -> None:
    """Under `bash -eo pipefail` a missing name must not end the step (the 6.12.1 build)."""
    data = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text("utf-8"))
    job = data["jobs"]["build" if workflow == "release.yml" else "package"]
    step = next(s for s in job["steps"] if s.get("name") == "SBOM")
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / package).write_bytes(b"")
    (tmp_path / "dist" / "other_1.0.0_amd64.deb").write_bytes(b"")
    run = step["run"].replace("${{ matrix.platform }}", runner_os.lower())
    script = tmp_path / "step.sh"
    script.write_text('python() { echo "$@" > args.txt; }\n' + run, encoding="utf-8")
    done = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", str(script)],
        cwd=tmp_path, env={"PATH": "/usr/bin:/bin", "RUNNER_OS": runner_os},
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"--package dist/{package}" in (tmp_path / "args.txt").read_text()
