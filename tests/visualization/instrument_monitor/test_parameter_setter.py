# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for parameter setting helpers used by instrument monitor UI."""

from __future__ import annotations

import pytest

from quantify.visualization.instrument_monitor import parameter_setter


class _FakeParameter:
    def __init__(self, *, settable: bool = True, fail_on: object = object()) -> None:
        self.settable = settable
        self._fail_on = fail_on
        self.calls: list[object] = []

    def set(self, value: object) -> None:
        self.calls.append(value)
        if value == self._fail_on:
            raise RuntimeError("set failed")


class _FakeNode:
    def __init__(
        self,
        *,
        name: str | None = None,
        submodules: dict[str, _FakeNode] | None = None,
        parameters: dict[str, _FakeParameter] | None = None,
    ) -> None:
        self.name = name or ""
        self.submodules = submodules or {}
        self.parameters = parameters or {}
        for submodule_name, sub in self.submodules.items():
            setattr(self, submodule_name, sub)
        for parameter_name, param in self.parameters.items():
            setattr(self, parameter_name, param)

    def get_component(self, full_name: str) -> _FakeNode | _FakeParameter:
        parts = [part for part in full_name.split("_") if part]
        if not parts:
            raise KeyError(full_name)
        target: _FakeNode = self
        for segment in parts[:-1]:
            target = target.submodules[segment]
        param_name = parts[-1]
        if param_name in target.parameters:
            return target.parameters[param_name]
        if param_name in target.submodules:
            return target.submodules[param_name]
        raise KeyError(full_name)


def _patch_registry(
    monkeypatch: pytest.MonkeyPatch, registry: dict[str, _FakeNode]
) -> type:
    for name, node in registry.items():
        if not getattr(node, "name", ""):
            node.name = name

    class _FakeInstrumentAPI:
        @staticmethod
        def find_instrument(name: str) -> _FakeNode | None:
            return registry.get(name)

        @staticmethod
        def instances() -> list[_FakeNode]:
            return list(registry.values())

    class _FakeStation:
        default = None

    class _FakeStationInstance:
        def __init__(self, components: dict[str, _FakeNode | _FakeParameter]) -> None:
            self._components = components

        def get_component(self, full_name: str) -> _FakeNode | _FakeParameter:
            if full_name not in self._components:
                raise KeyError(full_name)
            return self._components[full_name]

    monkeypatch.setattr(parameter_setter, "Instrument", _FakeInstrumentAPI)
    monkeypatch.setattr(parameter_setter, "Station", _FakeStation)
    return _FakeStationInstance


def test_resolve_nested_parameter(monkeypatch: pytest.MonkeyPatch) -> None:
    param = _FakeParameter()
    instrument = _FakeNode(submodules={"drive": _FakeNode(parameters={"freq": param})})
    _patch_registry(monkeypatch, {"qcm": instrument})

    resolved = parameter_setter.resolve_parameter_from_full_name("qcm.drive.freq")

    assert resolved is param


def test_resolve_qcodes_full_name_via_station(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    param = _FakeParameter()
    station_instance_cls = _patch_registry(monkeypatch, {"qcm": _FakeNode()})
    parameter_setter.Station.default = station_instance_cls({"qcm_drive_freq": param})

    resolved = parameter_setter.resolve_parameter_from_full_name("qcm_drive_freq")

    assert resolved is param


def test_resolve_qcodes_full_name_without_station(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    param = _FakeParameter()
    instrument = _FakeNode(submodules={"drive": _FakeNode(parameters={"freq": param})})
    station_instance_cls = _patch_registry(monkeypatch, {"qcm": instrument})
    parameter_setter.Station.default = station_instance_cls({})

    resolved = parameter_setter.resolve_parameter_from_full_name("qcm_drive_freq")

    assert resolved is param


def test_set_parameter_from_text_coerces_bool(monkeypatch: pytest.MonkeyPatch) -> None:
    param = _FakeParameter()
    _patch_registry(monkeypatch, {"qrm": _FakeNode(parameters={"enabled": param})})

    applied = parameter_setter.set_parameter_from_text(
        full_name="qrm.enabled",
        raw_value="true",
        current_value=False,
    )

    assert applied is True
    assert param.calls == [True]


def test_set_parameter_from_text_raises_for_read_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    param = _FakeParameter(settable=False)
    _patch_registry(monkeypatch, {"qrm": _FakeNode(parameters={"status": param})})

    with pytest.raises(ValueError, match="read-only"):
        parameter_setter.set_parameter_from_text(
            full_name="qrm.status",
            raw_value="1",
            current_value=0,
        )


def test_set_parameter_from_text_falls_back_to_raw_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    param = _FakeParameter(fail_on=2)
    _patch_registry(monkeypatch, {"qcm": _FakeNode(parameters={"gain": param})})

    applied = parameter_setter.set_parameter_from_text(
        full_name="qcm.gain",
        raw_value="2",
        current_value=1,
    )

    assert applied == "2"
    assert param.calls == [2, "2"]


def test_set_parameter_from_text_requires_valid_full_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_registry(monkeypatch, {})

    with pytest.raises(ValueError, match="'invalid_name' is not available"):
        parameter_setter.set_parameter_from_text(
            full_name="invalid_name",
            raw_value="1",
            current_value=0,
        )


def test_set_parameter_from_text_keeps_primary_error_when_fallback_also_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _AlwaysFailParameter:
        settable = True

        def __init__(self) -> None:
            self.calls: list[object] = []

        def set(self, value: object) -> None:
            self.calls.append(value)
            if isinstance(value, int):
                raise ValueError("typed out of range")
            raise TypeError("raw type mismatch")

    param = _AlwaysFailParameter()
    _patch_registry(monkeypatch, {"qcm": _FakeNode(parameters={"count": param})})

    with pytest.raises(ValueError, match="typed out of range"):
        parameter_setter.set_parameter_from_text(
            full_name="qcm.count",
            raw_value="5000",
            current_value=0,
        )

    assert param.calls == [5000, "5000"]
