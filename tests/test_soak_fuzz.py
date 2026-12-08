# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Soak and fuzz tests (standard library only, fixed seeds, so every run is the same).

- Soak: thousands of random edits keep every invariant of the document; save and load cycles
  keep the files byte-identical.
- Fuzz: random bytes and mutated YAML never give a traceback: the loaders raise their own error
  with a message, and the command line ends with exit code 1."""

from __future__ import annotations

import copy
import random
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds.adapter import HarnessError, load_harness, parse_harness
from hds.cli import main
from hds.config import ConfigError
from hds.meta import ConnectorMeta, MetaError, PinMeta, Point, load_meta, load_yaml
from hds.yaml_writer import DocError, HarnessDoc, connection_set, harness_connections
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
STEPS = 3000  # REQ-M7-02: thousands of random steps
MAX_CONNECTORS = 8
MAX_WIRES = 14

WIRE_VALUES: dict[str, list[Any]] = {
    "colour": ["RD", "BK", "WH", "", "GNYE"],
    "signal": ["+28V", "RTN", "CAN_H", ""],
    "gauge": ["0.5 mm2", "24 AWG", ""],
    "length": [0.3, 1.5, 2, ""],
    "part_id": ["WIRE-EXAMPLE-1", ""],
    "strip_a_mm": [4, 5.5, ""],
    "label": ["L-EXAMPLE", ""],
    "twisted_group": ["TP1", ""],
}


def _pin(doc: HarnessDoc, rng: random.Random) -> tuple[str, str]:
    cid = rng.choice(sorted(doc.connectors))
    return cid, rng.choice(doc.pins(cid))


def random_edit(doc: HarnessDoc, rng: random.Random) -> str:
    """One random edit of `doc` (it may raise DocError, as a person's edit may)."""
    conns = sorted(doc.connectors)
    plain = [c for c in conns if doc.connectors[c].get("style") != "simple"]
    wires = doc.wires()
    op = rng.choice(
        [
            "connector",
            "splice",
            "pin",
            "wire",
            "wire",
            "wire",
            "set_wire",
            "set_wire",
            "signal",
            "rename_connector",
            "rename_pin",
            "remove_wire",
            "remove_connector",
            "layout",
            "pin_meta",
            "connector_meta",
        ]
    )
    if len(conns) >= MAX_CONNECTORS and op in ("connector", "splice"):
        op = "remove_connector"  # keep the harness small, so that each step stays fast
    if len(wires) >= MAX_WIRES and op == "wire":
        op = "remove_wire"
    if op == "connector" or not conns:
        doc.add_connector(doc.next_id("J"), str(rng.randint(1, 6)))
        return "connector"
    if op == "splice":
        doc.add_splice()
    elif op == "pin" and plain:
        doc.add_pin(rng.choice(plain))
    elif op == "wire":
        a = _pin(doc, rng)
        b = _pin(doc, rng) if rng.random() < 0.9 else None
        doc.add_wire(a, b, cable=rng.choice([None, None, "C1", "C2"]))
    elif op == "set_wire" and wires:
        w = rng.choice(wires)
        field = rng.choice(sorted(WIRE_VALUES))
        doc.set_wire(w.cable, w.wire, **{field: rng.choice(WIRE_VALUES[field])})
    elif op == "signal" and plain:
        cid = rng.choice(plain)
        doc.set_signal(cid, rng.choice(doc.pins(cid)), rng.choice(["+5V", "GND", ""]))
    elif op == "rename_connector":
        doc.rename_connector(rng.choice(conns), doc.next_id("K"))
    elif op == "rename_pin" and plain:
        cid = rng.choice(plain)
        doc.rename_pin(cid, rng.choice(doc.pins(cid)), f"P{rng.randint(1, 9)}")
    elif op == "remove_wire" and wires:
        w = rng.choice(wires)
        doc.remove_wire(w.cable, w.wire)
    elif op == "remove_connector":
        doc.remove_connector(rng.choice(conns))
    elif op == "layout":
        doc.meta.layout[rng.choice(conns)] = Point(rng.randint(0, 9) * 50, rng.randint(0, 9) * 50)
    elif op == "pin_meta":
        cid, pin = _pin(doc, rng)
        doc.meta.pins.setdefault(cid, {})[pin] = PinMeta(direction=rng.choice(["in", "out"]))
    elif op == "connector_meta":
        doc.meta.connectors[rng.choice(conns)] = ConnectorMeta(part_id="CONN-EXAMPLE")
    return op


def assert_invariants(doc: HarnessDoc) -> None:
    """WireViz reads the document, every sidecar key names an object of it, and every wire is
    one connection set of a cable, on pins that exist."""
    doc.check()
    for w in doc.wires():
        assert w.cable in doc.cables
        assert w.from_connector is None or w.from_pin in doc.pins(w.from_connector)
        assert w.to_connector is None or w.to_pin in doc.pins(w.to_connector)
    ids = [w.id for w in doc.wires()]
    assert len(ids) == len(set(ids))


def assert_pure_yaml(doc: HarnessDoc) -> None:
    """The YAML text is strict YAML (no key twice) with WireViz sections only."""
    data = load_yaml(doc.to_yaml()) or {}
    assert set(data) <= {"connectors", "cables", "connections", "metadata", "options"}


def _files(path: Path) -> tuple[bytes, bytes]:
    side = path.with_name(f"{path.stem}.meta.yaml")
    return path.read_bytes(), side.read_bytes() if side.is_file() else b""


def assert_round_trip(doc: HarnessDoc, folder: Path) -> None:
    """Save, load, save: the loaded document is the same harness (the load may put the
    connections in the normal order, grouped by cable), and from then on each save and load
    gives byte-identical files."""
    path = folder / "soak.yml"
    doc.save(path)
    back = HarnessDoc.load(path)
    assert set(back.connectors) == set(doc.connectors)
    assert set(back.cables) == set(doc.cables)
    assert back.meta.to_dict() == doc.meta.to_dict()
    if doc.cables:
        assert connection_set(list(harness_connections(back.data))) == connection_set(
            list(harness_connections(doc.data))
        )
    back.save(path)
    saved = _files(path)
    for _ in range(2):
        HarnessDoc.load(path).save(path)
        assert _files(path) == saved


@pytest.mark.parametrize("seed", [1, 2])
def test_random_edits_keep_every_invariant(seed: int, tmp_path: Path) -> None:
    """REQ-SOAK-01 / REQ-M7-02: random edit sequences on `HarnessDoc`. A refused edit
    (DocError) changes nothing, as in the Workbench. Every step keeps the invariants; every 20
    steps the YAML text is checked; every 100 steps the document goes through a save and load
    cycle, and upstream WireViz reads the saved file."""
    rng = random.Random(seed)
    doc = HarnessDoc()
    done: dict[str, int] = {}
    for step in range(STEPS):
        work = doc.copy()
        try:
            op = random_edit(work, rng)
        except DocError:
            continue
        assert_invariants(work)
        doc = work
        done[op] = done.get(op, 0) + 1
        if step % 20 == 19:
            assert_pure_yaml(doc)
        if step % 100 == 99:
            assert_round_trip(doc, tmp_path)
            if doc.cables:
                wireviz.parse(tmp_path / "soak.yml", return_types="harness")
    assert len(done) >= 12, done  # the sequence reached (nearly) every kind of edit
    assert len(doc.connectors) > 2


def test_save_and_load_cycles_are_byte_identical(tmp_path: Path) -> None:
    """REQ-SOAK-01: 200 save and load cycles of the bench harness keep both files the same."""
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    shutil.copy(FIX / "bench.meta.yaml", tmp_path / "bench.meta.yaml")
    yml, meta = tmp_path / "bench.yml", tmp_path / "bench.meta.yaml"
    HarnessDoc.load(yml).save(yml)
    first = (yml.read_bytes(), meta.read_bytes())
    for _ in range(200):
        HarnessDoc.load(yml).save(yml)
        assert (yml.read_bytes(), meta.read_bytes()) == first
    assert sorted(p.name for p in tmp_path.iterdir() if p.suffix == ".tmp") == []


# ---- fuzz -------------------------------------------------------------------------------------
SEEDS = [FIX / "bench.yml"] + sorted((ROOT / "examples").glob("*.yml"))[:6]
ALLOWED = (HarnessError, MetaError, DocError, ConfigError)
TOKENS = [":", "- ", "[", "]", "{", "}", "&a ", "*a", "!!python/object:os.system", "\t", "'",
          '"', "\x00", "\n", "  ", "<<: *a", "?", "|", ">", "%YAML 1.1\n", "---\n", "1e9999",
          "null", "true", "~", "J1", "W1", "pins", "connections", "-1", "0x1F", ",",
          "#"]  # fmt: skip


def _mutate(text: str, rng: random.Random) -> str:
    chars = list(text)
    for _ in range(rng.randint(1, 6)):
        kind = rng.random()
        i = rng.randrange(len(chars) + 1)
        if kind < 0.35 and chars:
            del chars[min(i, len(chars) - 1) : min(i + rng.randint(1, 8), len(chars))]
        elif kind < 0.75:
            chars[i:i] = list(rng.choice(TOKENS))
        elif chars:
            j = rng.randrange(len(chars))
            chars[j], chars[min(i, len(chars) - 1)] = chars[min(i, len(chars) - 1)], chars[j]
    return "".join(chars)


WEIRD: list[Any] = [None, 0, -1, 1.5, "", "x", [], {}, [None], {"a": 1}, True, "1-3", [1, 1],
                    {"J1": [1]}, [[1]], "J1", "--", "<=>"]  # fmt: skip


def _mutate_data(data: Any, rng: random.Random) -> Any:
    """Valid YAML of a strange shape: values replaced by values of other kinds, keys removed,
    list items doubled."""
    data = copy.deepcopy(data)
    for _ in range(rng.randint(1, 4)):
        node, parent = data, None
        for _ in range(rng.randint(1, 5)):
            if isinstance(node, dict) and node:
                key: Any = rng.choice(list(node))
            elif isinstance(node, list) and node:
                key = rng.randrange(len(node))
            else:
                break
            parent, node = (node, key), node[key]
        if parent is None:
            continue
        container, key = parent
        kind = rng.random()
        if kind < 0.6:
            container[key] = copy.deepcopy(rng.choice(WEIRD))
        elif kind < 0.8 or isinstance(container, dict):
            del container[key]
        else:
            container.insert(key, copy.deepcopy(container[key]))
    return data


def _inputs(seed: int, count: int) -> list[bytes]:
    """Random bytes, mutated text and mutated structure, from the seed files."""
    rng = random.Random(seed)
    out: list[bytes] = []
    texts = [p.read_text(encoding="utf-8") for p in SEEDS]
    for n in range(count):
        if n % 5 == 0:
            out.append(bytes(rng.randrange(256) for _ in range(rng.randint(0, 200))))
        elif n % 5 in (1, 2):
            data = _mutate_data(yaml.safe_load(rng.choice(texts)), rng)
            out.append(yaml.safe_dump(data, allow_unicode=True).encode("utf-8"))
        else:
            out.append(_mutate(rng.choice(texts), rng).encode("utf-8", "surrogatepass"))
    return out


def _survives(call: Any) -> None:
    try:
        call()
    except ALLOWED as exc:
        assert str(exc).strip()  # a message, never an empty error
        assert "Traceback" not in str(exc)


@pytest.mark.parametrize("seed", [11, 12, 13])
def test_fuzz_the_harness_loaders(seed: int, tmp_path: Path) -> None:
    """REQ-FUZZ-01: random bytes and mutated YAML into `load_harness` and `HarnessDoc.load`
    give HarnessError, MetaError or DocError only."""
    f = tmp_path / "f.yml"
    for data in _inputs(seed, 120):
        f.write_bytes(data)
        _survives(lambda: load_harness(f))
        _survives(lambda: HarnessDoc.load(f).check())


@pytest.mark.parametrize("seed", [21, 22])
def test_fuzz_the_sidecar_loader(seed: int, tmp_path: Path) -> None:
    """REQ-FUZZ-01: random bytes and mutated sidecars into `load_meta` and into a load of the
    bench harness give MetaError only."""
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    side = tmp_path / "bench.meta.yaml"
    rng = random.Random(seed)
    base = (FIX / "bench.meta.yaml").read_text(encoding="utf-8")
    for n in range(150):
        if n % 5 == 0:
            side.write_bytes(bytes(rng.randrange(256) for _ in range(rng.randint(0, 120))))
        elif n % 5 in (1, 2):
            side.write_text(yaml.safe_dump(_mutate_data(yaml.safe_load(base), rng)))
        else:
            side.write_text(_mutate(base, rng), encoding="utf-8", errors="surrogatepass")
        _survives(lambda: load_meta(side))
        _survives(lambda: load_harness(tmp_path / "bench.yml"))


def test_fuzz_the_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """REQ-FUZZ-01: the command line ends with a message and exit 1, never with a traceback."""
    f = tmp_path / "f.yml"
    for data in _inputs(31, 60):
        f.write_bytes(data)
        code = main(["drc", str(f)])
        err = capsys.readouterr().err
        assert "Traceback" not in err
        assert code in (0, 1)  # 1: an error message on stderr, or rule findings
        if err.strip():
            assert err.startswith("harness-design-studio drc: f.yml")


def test_fuzz_never_runs_code_from_a_tag(tmp_path: Path) -> None:
    f = tmp_path / "f.yml"
    f.write_text("connectors: !!python/object/apply:os.system [echo EXAMPLE]\n")
    with pytest.raises(HarnessError, match="line 1"):
        load_harness(f)
    with pytest.raises(yaml.YAMLError):
        load_yaml(f.read_text())


def test_a_deep_nest_is_a_message(tmp_path: Path) -> None:
    f = tmp_path / "f.yml"
    f.write_text("a: " + "[" * 5000 + "]" * 5000 + "\n")
    with pytest.raises(HarnessError, match="not valid YAML"):
        load_harness(f)


def test_parse_harness_wraps_every_wireviz_error() -> None:
    with pytest.raises(HarnessError):
        parse_harness({"connectors": {"X": {"pincount": "many"}}, "connections": [[{"X": [1]}]]})
