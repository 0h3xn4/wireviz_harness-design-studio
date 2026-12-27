"""Several interface names on one connector (decision D4 of the harness proposer).

A box connector can feed several links: the flatsat PCDU's J2 feeds the OBC (IF-1) and the TRX
(IF-2). Its sidecar `interface` may then hold a list of names, and every place that matches a
link to a connector by name takes any one of them.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.block_harness import default_ends, project_library
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.config import project_types
from hds.drc.diagram_rules import same_name
from hds.library import read_device, save_device
from hds.meta import (
    ConnectorMeta,
    MetaError,
    interface_names,
    interface_text,
    interface_value,
)

ROOT = Path(__file__).resolve().parent.parent
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def test_the_sidecar_interface_takes_a_list_of_names() -> None:
    rec = ConnectorMeta.read("connectors.J2", {"interface": ["28 V power OBC", "28 V power TRX"]})
    assert rec.interface == ("28 V power OBC", "28 V power TRX")
    assert rec.to_dict() == {"interface": ["28 V power OBC", "28 V power TRX"]}
    assert ConnectorMeta.read("c", {"interface": ["UART1"]}).interface == "UART1"
    assert ConnectorMeta.read("c", {"interface": []}).interface is None
    assert ConnectorMeta.read("c", {"interface": "UART1"}).interface == "UART1"
    with pytest.raises(MetaError, match=r"connectors\.J2\.interface\[1\]: the interface name A"):
        ConnectorMeta.read("connectors.J2", {"interface": ["A", "A"]})
    with pytest.raises(MetaError, match=r"interface\[0\]: give an interface name that is not"):
        ConnectorMeta.read("c", {"interface": [" "]})
    with pytest.raises(MetaError, match=r"interface\[0\]: give a text"):
        ConnectorMeta.read("c", {"interface": [{"a": 1}]})


def test_the_names_as_a_tuple_as_one_text_and_as_typed() -> None:
    assert interface_names(None) == () and interface_names(" UART1 ") == ("UART1",)
    assert interface_names(("A", "B")) == ("A", "B")
    assert interface_text(("A", "B")) == "A, B" and interface_text(None) is None
    assert interface_value("A, B , A") == ("A", "B") and interface_value(" A ") == "A"
    assert interface_value(" , ") is None


def test_a_link_matches_any_name_of_the_connector() -> None:
    both = ("28 V power OBC", "28 V power TRX")
    assert same_name(both, "28 V power TRX") and same_name("28-V power_obc", both)
    assert not same_name(both, "28 V power ADCS")
    assert not same_name(None, both) and not same_name("", "")


def test_new_harness_finds_a_shared_box_connector_by_name() -> None:
    """Before D4 the flatsat PCDU J2 was "28 V power out A" and New harness… asked for it."""
    diagram = load_blocks(FLATSAT / FILE_NAME, project_types(FLATSAT / "config"))
    library = project_library(FLATSAT)
    for ids, connector in ((["IF-1"], "J2"), (["IF-2"], "J2"), (["IF-3", "IF-4"], "J3")):
        pcdu = next(e for e in default_ends(diagram, ids, library) if e.block == "PCDU")
        assert pcdu.connectors == (connector,) and not pcdu.choose, ids
        shown = dict(pcdu.options)
        assert shown["J2"] == "28 V power OBC, 28 V power TRX"


def test_blocks_verify_and_the_checks_of_the_flatsat_stay_clean(
    capsys: pytest.CaptureFixture[str],
) -> None:
    config = str(FLATSAT / "config")
    assert main(["drc", str(FLATSAT / "W101.yml"), "--config", config]) == 0
    out = capsys.readouterr().out
    assert "library-drift" not in out and "interface-tie" not in out


def test_a_device_keeps_its_names_through_the_device_window(tmp_path: Path) -> None:
    """The device window reads a device into rows and saves the rows: a list stays a list."""
    library = tmp_path / "library"
    shutil.copytree(FLATSAT / "library", library)
    before = (library / "PCDU.meta.yaml").read_text(encoding="utf-8")
    connectors = read_device(library, "PCDU")
    j2 = next(c for c in connectors if c.id == "J2")
    assert j2.interface == ("28 V power OBC", "28 V power TRX")
    save_device(library, "PCDU", connectors, replace_device=True)
    assert (library / "PCDU.meta.yaml").read_text(encoding="utf-8").count("- 28 V power") == 4
    assert "interface:\n    - 28 V power OBC\n    - 28 V power TRX\n" in before


def test_library_drift_shows_the_names_as_typed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    meta = folder / "W101.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    two = "interface:\n    - 28 V power OBC\n    - 28 V power TRX\n"
    assert two in text
    meta.write_text(text.replace(two, "interface: 28 V power OBC\n"), encoding="utf-8")
    main(["drc", str(folder / "W101.yml"), "--config", str(folder / "config")])
    out = capsys.readouterr().out
    assert (
        "interface: 28 V power OBC in the harness, 28 V power OBC, 28 V power TRX in the library"
        in out
    )
