# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The one way into a harness: `wireviz.parse()` gives the real WireViz `Harness`, and this
module puts the sidecar (`hds.meta`) and the team values (`hds.config`) next to it in one
read-only view for the rules and the harness plan.

Nothing here builds connectors, cables or wires of its own: every value comes from the WireViz
objects (`Connector`, `Cable`, `Connection`) or from the sidecar."""

from __future__ import annotations

import copy
import io
from collections.abc import Iterator
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from hds.config import Config, load_config
from hds.meta import (
    ConnectorMeta,
    Meta,
    PinMeta,
    WireMeta,
    load_meta,
    meta_path_for,
    yaml_error,
)
from wireviz import wireviz  # the core engine: parse() and nothing parallel to it
from wireviz.Harness import Harness


class HarnessError(ValueError):
    """WireViz refused the file. The message is WireViz's own reason."""


def pin_key(pin: object) -> str:
    """A pin or wire number as text: 1 and "1" are the same pin."""
    return str(pin)


def parse_harness(data: dict[str, Any] | str | Path, base_dir: Path | None = None) -> Harness:
    """`wireviz.parse()` for the Harness object only (no files, no Graphviz). A dict is copied
    first, because WireViz fills in missing sections of the dict it gets. `base_dir` resolves
    the image paths of a harness held in memory."""
    inp = copy.deepcopy(data) if isinstance(data, dict) else data
    images: list[Any] = [base_dir] if base_dir is not None else []  # a new list: parse() appends
    try:
        with redirect_stdout(io.StringIO()):  # WireViz prints warnings; the caller reports
            harness = wireviz.parse(inp, return_types="harness", image_paths=images)
    except Exception as exc:  # WireViz raises plain Exception for every input problem
        raise HarnessError(str(exc)) from exc
    assert isinstance(harness, Harness)
    return harness


@dataclass(frozen=True)
class ConnectorView:
    id: str
    type: str | None
    subtype: str | None
    pins: tuple[str, ...]
    signals: dict[str, str]  # pin -> pin label (WireViz `pinlabels`)
    is_splice: bool  # `style: simple`
    meta: ConnectorMeta
    pin_meta: dict[str, PinMeta]

    def pin(self, pin: object) -> PinMeta:
        return self.pin_meta.get(pin_key(pin), PinMeta())


@dataclass(frozen=True)
class CableView:
    id: str
    wirecount: int
    category: str | None
    gauge: str | None  # as WireViz holds it ("0.5", "24")
    gauge_unit: str | None
    length: float
    length_unit: str | None
    colors: tuple[str, ...]
    wirelabels: tuple[str, ...]
    shield: bool


@dataclass(frozen=True)
class WireView:
    """One connection of a WireViz cable: a wire (or the shield, `wire == "s"`) and its ends.
    An end without a connector is `None`."""

    cable: str
    wire: str
    from_connector: str | None
    from_pin: str | None
    to_connector: str | None
    to_pin: str | None
    colour: str | None
    gauge: str | None
    gauge_unit: str | None
    length: float
    length_unit: str | None
    label: str | None  # WireViz `wirelabels`
    meta: WireMeta

    @property
    def id(self) -> str:
        return f"{self.cable}:{self.wire}"

    @property
    def is_shield(self) -> bool:
        return self.wire == "s"


@dataclass(frozen=True)
class HarnessView:
    """Read-only: the WireViz harness, the YAML it came from, the sidecar and the config.
    `path` and `meta_path` are the files that were read (None for a harness held in memory, or
    when there is no sidecar file)."""

    harness: Harness
    yaml_data: dict[str, Any]
    meta: Meta
    config: Config
    path: Path | None = None
    meta_path: Path | None = None

    @property
    def name(self) -> str:
        return self.path.stem if self.path else "harness"

    def connectors(self) -> list[ConnectorView]:
        out = []
        for cid, c in self.harness.connectors.items():
            pins = tuple(pin_key(p) for p in c.pins)
            labels = {
                pin_key(p): str(lab) for p, lab in zip(c.pins, c.pinlabels, strict=False) if lab
            }
            out.append(
                ConnectorView(
                    id=cid,
                    type=None if c.type is None else str(c.type),
                    subtype=None if c.subtype is None else str(c.subtype),
                    pins=pins,
                    signals=labels,
                    is_splice=c.style == "simple",
                    meta=self.meta.connector(cid),
                    pin_meta={p: self.meta.pin(cid, p) for p in pins},
                )
            )
        return out

    def connector(self, cid: str) -> ConnectorView | None:
        return next((c for c in self.connectors() if c.id == cid), None)

    def cables(self) -> list[CableView]:
        out = []
        for cid, c in self.harness.cables.items():
            out.append(
                CableView(
                    id=cid,
                    wirecount=int(c.wirecount or 0),
                    category=c.category,
                    gauge=None if c.gauge is None else str(c.gauge),
                    gauge_unit=c.gauge_unit,
                    length=float(c.length or 0),
                    length_unit=c.length_unit,
                    colors=tuple(str(x) for x in c.colors),
                    wirelabels=tuple(str(x) for x in c.wirelabels),
                    shield=bool(c.shield),
                )
            )
        return out

    def wires(self) -> list[WireView]:
        out = []
        for cid, c in self.harness.cables.items():
            for conn in c.connections:
                wire = pin_key(conn.via_port)
                n = int(conn.via_port) - 1 if wire.isdigit() else -1
                colour = str(c.colors[n]) if 0 <= n < len(c.colors) else None
                label = str(c.wirelabels[n]) if 0 <= n < len(c.wirelabels) else None
                out.append(
                    WireView(
                        cable=cid,
                        wire=wire,
                        from_connector=conn.from_name,
                        from_pin=None if conn.from_pin is None else pin_key(conn.from_pin),
                        to_connector=conn.to_name,
                        to_pin=None if conn.to_pin is None else pin_key(conn.to_pin),
                        colour=colour or None,
                        gauge=None if c.gauge is None else str(c.gauge),
                        gauge_unit=c.gauge_unit,
                        length=float(c.length or 0),
                        length_unit=c.length_unit,
                        label=label or None,
                        meta=self.meta.wire(cid, wire),
                    )
                )
        return out

    def signal_of(self, connector: str | None, pin: str | None) -> str | None:
        """The pin label of a pin (its signal), or None."""
        if connector is None or pin is None:
            return None
        c = self.harness.connectors.get(connector)
        if c is None:
            return None
        for p, lab in zip(c.pins, c.pinlabels, strict=False):
            if pin_key(p) == pin and lab:
                return str(lab)
        return None

    def ends(self) -> Iterator[tuple[str, str]]:
        """Every connector pin of the harness, in order."""
        for c in self.connectors():
            for p in c.pins:
                yield c.id, p


def load_harness(
    yaml_path: str | Path,
    meta_path: str | Path | None = None,
    config_dir: str | Path | None = None,
) -> HarnessView:
    """Parse `yaml_path` with WireViz and add the sidecar (default: `<name>.meta.yaml` next to
    it, when it exists) and the config folder (default: none)."""
    path = Path(yaml_path)
    text = path.read_text(encoding="utf-8")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise HarnessError(yaml_error(path, exc)) from exc
    if not isinstance(data, dict):
        raise HarnessError("The YAML file holds no WireViz harness (no mapping at the top).")
    harness = parse_harness(path)
    mp = Path(meta_path) if meta_path is not None else meta_path_for(path)
    meta = load_meta(mp)
    config = load_config(Path(config_dir) if config_dir is not None else None)
    return HarnessView(harness, data, meta, config, path, mp if mp.is_file() else None)


def load_harness_text(
    text: str,
    meta: Meta | None = None,
    base_dir: Path | None = None,
    label: str = "harness",
) -> HarnessView:
    """The same view for the text of a harness file that is not on disk (for example a file of
    a Git revision). `label` names it in a message; `base_dir` resolves its image paths."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise HarnessError(yaml_error(label, exc)) from exc
    if not isinstance(data, dict):
        raise HarnessError(f"{label} holds no WireViz harness (no mapping at the top).")
    return HarnessView(parse_harness(data, base_dir), data, meta or Meta(), Config())


def view_of(
    data: dict[str, Any], meta: Meta | None = None, config: Config | None = None
) -> HarnessView:
    """The same view for a harness held in memory (the editor, the tests)."""
    return HarnessView(parse_harness(data), copy.deepcopy(data), meta or Meta(), config or Config())
