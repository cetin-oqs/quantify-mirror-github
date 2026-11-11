# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for instrument discovery behavior."""

from __future__ import annotations

import gc
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from qcodes.instrument import Instrument

from quantify.visualization.instrument_monitor.discovery import InstrumentDiscovery

if TYPE_CHECKING:
    from collections.abc import Iterator

_DISCOVERY = "quantify.visualization.instrument_monitor.discovery"


def _discovered_names() -> set[str]:
    """Run discovery and check that it never scans the whole Python heap."""
    heap_scans: list[str] = []

    def spy_get_objects(*_args: Any, **_kwargs: Any) -> list[object]:
        # Record instead of raising: discovery catches broad exceptions.
        heap_scans.append("gc.get_objects() called")
        return []

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(gc, "get_objects", spy_get_objects)
        names = {inst.name for inst in InstrumentDiscovery().discover_instruments()}

    assert not heap_scans, "discovery must not scan the whole Python heap"
    return names


@pytest.fixture
def nested_instruments() -> Iterator[dict[str, Instrument]]:
    """Real QCoDeS instruments, one per level of a subclass chain."""

    class Level1(Instrument):
        pass

    class Level2(Level1):
        pass

    class Level3(Level2):
        pass

    instruments: dict[str, Instrument] = {
        "base": Instrument("insmon_disc_base"),
        "level1": Level1("insmon_disc_level1"),
        "level2": Level2("insmon_disc_level2"),
        "level3": Level3("insmon_disc_level3"),
    }
    try:
        yield instruments
    finally:
        for inst in instruments.values():
            inst.close()


def test_discover_instruments_finds_nested_subclass_instances_without_heap_scan(
    nested_instruments: dict[str, Instrument],
) -> None:
    names = _discovered_names()

    assert {inst.name for inst in nested_instruments.values()} <= names


def test_discover_instruments_skips_closed_instruments(
    nested_instruments: dict[str, Instrument],
) -> None:
    closed = nested_instruments["level3"]
    closed.close()

    names = _discovered_names()

    assert closed.name not in names
    assert nested_instruments["level2"].name in names


def test_discover_instruments_combines_station_and_subclass_sources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FakeInstrument:
        _instances: list[_FakeInstrument] = []

        def __init__(self, name: str) -> None:
            self.name = name
            self.root_instrument = self

        @classmethod
        def instances(cls) -> list[_FakeInstrument]:
            return list(cls._instances)

        @staticmethod
        def is_valid(inst: object) -> bool:
            return isinstance(inst, _FakeInstrument)

    class _FakeDriver(_FakeInstrument):
        _instances: list[_FakeInstrument] = []

    class _FakeNestedDriver(_FakeDriver):
        _instances: list[_FakeInstrument] = []

    station_inst = _FakeDriver("station_inst")
    direct_inst = _FakeDriver("direct_inst")
    nested_inst = _FakeNestedDriver("nested_inst")
    _FakeDriver._instances = [direct_inst]
    _FakeNestedDriver._instances = [nested_inst]

    class _FakeStation:
        default = SimpleNamespace(components={"station_inst": station_inst})

    monkeypatch.setattr(f"{_DISCOVERY}.Instrument", _FakeInstrument)
    monkeypatch.setattr(f"{_DISCOVERY}.Station", _FakeStation)

    assert _discovered_names() == {"station_inst", "direct_inst", "nested_inst"}


def test_discover_instruments_continues_after_a_subclass_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FakeInstrument:
        _instances: list[_FakeInstrument] = []

        def __init__(self, name: str) -> None:
            self.name = name
            self.root_instrument = self

        @classmethod
        def instances(cls) -> list[_FakeInstrument]:
            return list(cls._instances)

        @staticmethod
        def is_valid(inst: object) -> bool:
            return isinstance(inst, _FakeInstrument)

    class _BrokenDriver(_FakeInstrument):
        @classmethod
        def instances(cls) -> list[_FakeInstrument]:
            raise RuntimeError("instances() failed")

    class _WorkingChildDriver(_BrokenDriver):
        _instances: list[_FakeInstrument] = []

        @classmethod
        def instances(cls) -> list[_FakeInstrument]:
            return list(cls._instances)

    _WorkingChildDriver._instances = [_WorkingChildDriver("working_inst")]

    class _FakeStation:
        default = None

    monkeypatch.setattr(f"{_DISCOVERY}.Instrument", _FakeInstrument)
    monkeypatch.setattr(f"{_DISCOVERY}.Station", _FakeStation)

    assert _discovered_names() == {"working_inst"}


def test_discover_instruments_skips_instances_that_are_not_valid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FakeInstrument:
        _instances: list[_FakeInstrument] = []

        def __init__(self, name: str, *, valid: bool = True) -> None:
            self.name = name
            self.valid = valid
            self.root_instrument = self

        @classmethod
        def instances(cls) -> list[_FakeInstrument]:
            return list(cls._instances)

        @staticmethod
        def is_valid(inst: object) -> bool:
            return isinstance(inst, _FakeInstrument) and inst.valid

    class _FakeDriver(_FakeInstrument):
        _instances: list[_FakeInstrument] = []

    _FakeDriver._instances = [
        _FakeDriver("valid_inst"),
        _FakeDriver("stale_inst", valid=False),
    ]

    class _FakeStation:
        default = None

    monkeypatch.setattr(f"{_DISCOVERY}.Instrument", _FakeInstrument)
    monkeypatch.setattr(f"{_DISCOVERY}.Station", _FakeStation)

    assert _discovered_names() == {"valid_inst"}
