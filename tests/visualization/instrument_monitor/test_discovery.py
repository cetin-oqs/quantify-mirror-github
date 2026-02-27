# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for instrument discovery behavior."""

from __future__ import annotations

from abc import ABC
from types import SimpleNamespace

from quantify.visualization.instrument_monitor.discovery import InstrumentDiscovery


def test_discover_instruments_includes_gc_augmentation(monkeypatch) -> None:
    class _FakeInstrument:
        _instances: list[_FakeInstrument] = []

        def __init__(self, name: str) -> None:
            self.name = name
            self.root_instrument = self

        @classmethod
        def instances(cls) -> list[_FakeInstrument]:
            return list(getattr(cls, "_instances", []))

        @staticmethod
        def is_valid(inst: object) -> bool:
            return isinstance(inst, _FakeInstrument)

    class _FakeDriver(_FakeInstrument):
        _instances: list[_FakeDriver] = []

    station_inst = _FakeDriver("station_inst")
    subclass_inst = _FakeDriver("subclass_inst")
    gc_inst = _FakeDriver("gc_inst")

    _FakeDriver._instances = [subclass_inst]

    class _FakeStation:
        default = SimpleNamespace(components={"station_inst": station_inst})

    monkeypatch.setattr(
        "quantify.visualization.instrument_monitor.discovery.Instrument",
        _FakeInstrument,
    )
    monkeypatch.setattr(
        "quantify.visualization.instrument_monitor.discovery.Station",
        _FakeStation,
    )
    monkeypatch.setattr(
        "quantify.visualization.instrument_monitor.discovery.gc.get_objects",
        lambda: [gc_inst],
    )

    discovery = InstrumentDiscovery()
    names = {inst.name for inst in discovery.discover_instruments()}

    assert names == {"station_inst", "subclass_inst", "gc_inst"}


def test_discover_instruments_gc_ignores_uninspectable_objects(monkeypatch) -> None:
    class _FakeInstrument(ABC):
        _instances: list[_FakeInstrument] = []

        def __init__(self, name: str) -> None:
            self.name = name
            self.root_instrument = self

        @classmethod
        def instances(cls) -> list[_FakeInstrument]:
            return list(getattr(cls, "_instances", []))

        @staticmethod
        def is_valid(inst: object) -> bool:
            return isinstance(inst, _FakeInstrument)

    class _FakeDriver(_FakeInstrument):
        _instances: list[_FakeDriver] = []

    class _UninspectableObject:
        def __getattribute__(self, key: str) -> object:
            if key == "__class__":
                raise AttributeError(key)
            return object.__getattribute__(self, key)

    gc_inst = _FakeDriver("gc_inst")

    class _FakeStation:
        default = None

    monkeypatch.setattr(
        "quantify.visualization.instrument_monitor.discovery.Instrument",
        _FakeInstrument,
    )
    monkeypatch.setattr(
        "quantify.visualization.instrument_monitor.discovery.Station",
        _FakeStation,
    )
    monkeypatch.setattr(
        "quantify.visualization.instrument_monitor.discovery.gc.get_objects",
        lambda: [_UninspectableObject(), gc_inst],
    )

    discovery = InstrumentDiscovery()
    names = {inst.name for inst in discovery.discover_instruments()}

    assert names == {"gc_inst"}
