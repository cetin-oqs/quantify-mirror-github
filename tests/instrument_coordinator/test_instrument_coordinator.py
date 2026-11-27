# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch


from __future__ import annotations

from dataclasses import dataclass
import gc
from unittest.mock import call

import pytest
from qcodes import Instrument
from xarray import DataArray, Dataset

from quantify.backends.circuit_to_device import ACQ_CHANNEL_DEVICE_ELEMENTS
from quantify.instrument_coordinator import (
    InstrumentCoordinator,
)
from quantify.instrument_coordinator.components import base as base_component
from quantify.instrument_coordinator.components.generic import CompiledSettings
from quantify.operations.pulse_library import StaticSettings
from quantify.schedules.schedule import CompiledSchedule, Schedule
from tests.fixtures.mock_setup import *  # noqa: F403


class MyICC(base_component.InstrumentCoordinatorComponentBase):
    @property
    def is_running(self):
        pass

    def start(self):
        pass

    def stop(self):
        pass

    def prepare(self, options):
        pass

    def retrieve_acquisition(self):
        pass

    def wait_done(self, timeout_sec: int = 10):
        pass

    def get_hardware_log(self, compiled_schedule: CompiledSchedule):
        pass


@pytest.fixture(scope="function", name="component_names")
def fixture_component_names() -> int:
    return [f"dev{i}" for i in range(3)]


# creates a few dummy components available to be used in each test
@pytest.fixture(scope="function", name="dummy_components")
def fixture_dummy_components(
    mocker, component_names
) -> base_component.InstrumentCoordinatorComponentBase:
    # Create a QCoDeS instrument for realistic emulation
    instruments = [Instrument(name) for name in component_names]
    components = []

    for instrument in instruments:
        comp = MyICC(instrument)
        for func in ("prepare", "start", "stop", "wait_done", "retrieve_acquisition"):
            mocker.patch.object(
                comp,
                func,
                wraps=getattr(comp, func),
            )
        components.append(comp)

    return components


@pytest.fixture(scope="function", name="instrument_coordinator")
def fixture_instrument_coordinator(component_names) -> InstrumentCoordinator:
    instrument_coordinator = InstrumentCoordinator(
        "ic_0000", add_default_generic_icc=False
    )

    # Mock compiled instructions to make sure data is acquired from components,
    # because in these tests we do not create a compiled schedule.
    instrument_coordinator._compiled_schedule = dict(
        compiled_instructions={name: {} for name in component_names}
    )

    return instrument_coordinator


def test_constructor(instrument_coordinator):
    # Assert
    assert len(instrument_coordinator.components()) == 0


@pytest.mark.parametrize(
    "states,expected",
    [
        ([True, True], True),
        ([False, True], True),
        ([False, False], False),
    ],
)
def test_is_running(
    instrument_coordinator,
    dummy_components,
    states: list[bool],
    expected: bool,
    mocker,
):
    # Arrange
    mocker.patch.object(MyICC, "is_running")  # necessary for overriding `is_running`

    for state in states:
        # popping ensures the reference to the object is released after this for loop
        component = dummy_components.pop(0)
        instrument_coordinator.add_component(component)
        component.is_running = state

    # force garbage collection to emulate qcodes correctly
    gc.collect()

    # Act
    is_running = instrument_coordinator.is_running

    # Assert
    assert is_running == expected


def test_get_component(instrument_coordinator, dummy_components):
    for i in range(len(dummy_components)):
        # Arrange
        component_ = dummy_components.pop(0)
        instrument_coordinator.add_component(component_)

        # Act
        component = instrument_coordinator.get_component(f"ic_dev{i}")

        # Assert
        assert component_ == component


def test_get_component_failed(instrument_coordinator):
    # Act
    with pytest.raises(KeyError) as execinfo:
        instrument_coordinator.get_component("ic_dev1234")

    # Assert
    assert execinfo.value.args[0] == (
        "'dev1234' appears in the hardware config,"
        " but was not added as a component to InstrumentCoordinator 'ic_0000'."
    )


def test_add_component_failed_duplicate(instrument_coordinator, dummy_components):
    # Arrange
    component1 = dummy_components.pop(0)
    instrument_coordinator.add_component(component1)

    # Act
    with pytest.raises(ValueError) as execinfo:
        instrument_coordinator.add_component(component1)

    # Assert
    assert execinfo.value.args[0] == "'ic_dev0' has already been added!"


def test_add_component_failed_type_validation(instrument_coordinator):
    @dataclass
    class DummyComponent:
        name: str

        def __repr__(self) -> str:
            return "<DummyComponent>"

    component = DummyComponent("abc")

    # Act
    with pytest.raises(TypeError) as execinfo:
        instrument_coordinator.add_component(component)

    # Assert
    assert execinfo.value.args[0] == (
        "<DummyComponent> is not quantify.instrument_coordinator."
        "components.base.InstrumentCoordinatorComponentBase."
    )


def test_remove_component(instrument_coordinator, dummy_components):
    # Arrange
    component1, component2 = dummy_components.pop(0), dummy_components.pop(0)
    instrument_coordinator.add_component(component1)
    instrument_coordinator.add_component(component2)

    # Act
    assert instrument_coordinator.components() == ["ic_dev0", "ic_dev1"]
    instrument_coordinator.remove_component("ic_dev0")
    assert instrument_coordinator.components() == ["ic_dev1"]


def test_prepare(
    instrument_coordinator, dummy_components, mocker
):  # NB order of fixtures matters for teardown, keep mocker as last!
    # Arrange
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    instrument_coordinator.add_component(component1)
    instrument_coordinator.add_component(component2)

    get_component_spy = mocker.patch.object(
        instrument_coordinator,
        "get_component",
        wraps=instrument_coordinator.get_component,
    )

    # Act
    test_sched = Schedule(name="test_schedule")
    args = {"dev0": {"foo": 0}, "dev1": {"foo": 1}}
    test_sched["compiled_instructions"] = args
    compiled_sched = CompiledSchedule(test_sched)

    instrument_coordinator.prepare(compiled_sched)

    # Assert
    assert get_component_spy.call_args_list == [call("ic_dev0"), call("ic_dev1")]

    component1.prepare.assert_called_with(args["dev0"])
    component2.prepare.assert_called_with(args["dev1"])


def test_start(instrument_coordinator, dummy_components):
    # Arrange
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    component3 = dummy_components.pop(0)
    instrument_coordinator.add_component(component1)
    instrument_coordinator.add_component(component2)
    instrument_coordinator.add_component(component3)

    # Act
    test_sched = Schedule(name="test_schedule")
    args = {"dev0": {"foo": 0}, "dev1": {"foo": 1}}
    test_sched["compiled_instructions"] = args
    compiled_sched = CompiledSchedule(test_sched)
    instrument_coordinator.prepare(compiled_sched)

    instrument_coordinator.start()

    # Assert
    component1.start.assert_called()
    component2.start.assert_called()
    component3.start.assert_not_called()


def test_stop(instrument_coordinator, dummy_components):
    # Arrange
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    instrument_coordinator.add_component(component1)
    instrument_coordinator.add_component(component2)

    # Act
    instrument_coordinator.stop()

    # Assert
    component1.stop.assert_called()
    component2.stop.assert_called()


def test_retrieve_acquisition(instrument_coordinator, dummy_components):
    # Arrange
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    component3 = dummy_components.pop(0)
    instrument_coordinator.add_component(component1)
    instrument_coordinator.add_component(component2)
    instrument_coordinator.add_component(component3)

    dummy_dataarray = DataArray(
        [[1, 2, 3, 4]], coords=[[0], [0, 1, 2, 3]], dims=["repetition", "acq_index"]
    )

    component1.retrieve_acquisition.return_value = Dataset({0: dummy_dataarray})
    component2.retrieve_acquisition.return_value = None

    # Act
    data = instrument_coordinator.retrieve_acquisition()

    # Assert
    component1.retrieve_acquisition.assert_called()
    component2.retrieve_acquisition.assert_called()
    component3.retrieve_acquisition.assert_called()

    expected_dataset = Dataset({0: dummy_dataarray})
    assert data.equals(expected_dataset)


def test_wait_done(instrument_coordinator, dummy_components):
    # Arrange
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    instrument_coordinator.add_component(component1)
    instrument_coordinator.add_component(component2)

    timeout: int = 1

    # Act
    instrument_coordinator.wait_done(timeout)

    # Assert
    component1.wait_done.assert_called_with(timeout)
    component2.wait_done.assert_called_with(timeout)


def test_last_schedule(instrument_coordinator, dummy_components):
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    instrument_coordinator.add_component(component1)
    instrument_coordinator.add_component(component2)

    # assert that first there is no schedule prepared yet
    with pytest.raises(ValueError):
        _ = instrument_coordinator.last_schedule

    test_sched = Schedule(name="test_schedule")
    compiled_sched = CompiledSchedule(test_sched)

    # assert that the uploaded schedule is retrieved
    instrument_coordinator.prepare(compiled_sched)
    last_sched = instrument_coordinator.last_schedule

    assert last_sched == compiled_sched


# ---------------------------------------------------------------------------
# Fixtures for CW / mixed tests
# ---------------------------------------------------------------------------


@pytest.fixture(scope="function", name="instrument_coordinator_clean")
def fixture_instrument_coordinator_clean() -> InstrumentCoordinator:
    """IC with no pre-set state — used for CW and mixed scenario tests."""
    return InstrumentCoordinator("ic_0000", add_default_generic_icc=False)


def _make_compiled_sched(
    compiled_instructions: dict | None = None,
    compiled_settings: dict | None = None,
) -> CompiledSchedule:
    sched = Schedule(name="test_schedule")
    compiled_sched = CompiledSchedule(sched)
    compiled_sched["compiled_instructions"] = compiled_instructions or {}
    compiled_sched["compiled_settings"] = compiled_settings or {}
    return compiled_sched


# ---------------------------------------------------------------------------
# CompiledSettings
# ---------------------------------------------------------------------------


def test_compiled_settings_stores_kwargs():
    # Arrange / Act
    settings = CompiledSettings({"dev0": {"freq": 5e9}, "dev1": {}})

    # Assert
    assert settings.kwargs == {"dev0": {"freq": 5e9}, "dev1": {}}


def test_compiled_settings_empty():
    settings = CompiledSettings({})
    assert settings.kwargs == {}


def test_compiled_schedule_compiled_settings_property():
    # CompiledSchedule.compiled_settings wraps the raw dict in a CompiledSettings
    compiled_sched = _make_compiled_sched(compiled_settings={"dev0": {"freq": 5e9}})

    settings = compiled_sched.compiled_settings

    assert isinstance(settings, CompiledSettings)
    assert settings.kwargs == {"dev0": {"freq": 5e9}}


# ---------------------------------------------------------------------------
# prepare() — CW-only
# ---------------------------------------------------------------------------


def test_prepare_cw_only(instrument_coordinator_clean, dummy_components):
    # Arrange
    component1 = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component1)

    compiled_sched = _make_compiled_sched(compiled_settings={"dev0": {"freq": 5e9}})

    # Act
    instrument_coordinator_clean.prepare(compiled_sched)

    # Assert
    component1.prepare.assert_called_once_with({"freq": 5e9})
    assert instrument_coordinator_clean._compiled_schedule is compiled_sched


# ---------------------------------------------------------------------------
# prepare() — mixed (timed schedule + CW)
# ---------------------------------------------------------------------------


def test_prepare_mixed(instrument_coordinator_clean, dummy_components):
    # Arrange — component1 is the timed instrument, component2 is the CW instrument
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component1)
    instrument_coordinator_clean.add_component(component2)

    compiled_sched = _make_compiled_sched(
        compiled_instructions={"dev0": {"pulse_amp": 0.5}},
        compiled_settings={"dev1": {"freq": 5e9}},
    )

    # Act
    instrument_coordinator_clean.prepare(compiled_sched)

    # Assert — each component receives its own args
    component1.prepare.assert_called_once_with({"pulse_amp": 0.5})
    component2.prepare.assert_called_once_with({"freq": 5e9})


# ---------------------------------------------------------------------------
# start() — CW-only and mixed
# ---------------------------------------------------------------------------


def test_start_cw_only(instrument_coordinator_clean, dummy_components):
    # Arrange — component1 is the CW instrument, component2 is not used
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component1)
    instrument_coordinator_clean.add_component(component2)

    compiled_sched = _make_compiled_sched(compiled_settings={"dev0": {}})
    instrument_coordinator_clean.prepare(compiled_sched)

    # Act
    instrument_coordinator_clean.start()

    # Assert
    component1.start.assert_called()
    component2.start.assert_not_called()


def test_start_mixed(instrument_coordinator_clean, dummy_components):
    # Arrange — component1 timed, component2 CW, component3 unused
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    component3 = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component1)
    instrument_coordinator_clean.add_component(component2)
    instrument_coordinator_clean.add_component(component3)

    compiled_sched = _make_compiled_sched(
        compiled_instructions={"dev0": {}},
        compiled_settings={"dev1": {}},
    )
    instrument_coordinator_clean.prepare(compiled_sched)

    # Act
    instrument_coordinator_clean.start()

    # Assert
    component1.start.assert_called()
    component2.start.assert_called()
    component3.start.assert_not_called()


# ---------------------------------------------------------------------------
# retrieve_acquisition() — CW-only and mixed
# ---------------------------------------------------------------------------


def test_retrieve_acquisition_raises_without_instructions(
    instrument_coordinator_clean,
):
    with pytest.raises(ValueError):
        instrument_coordinator_clean.retrieve_acquisition()


def test_retrieve_acquisition_cw_only(instrument_coordinator_clean, dummy_components):
    # Arrange
    component1 = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component1)

    expected = Dataset({0: DataArray([1.0 + 2.0j], dims=["acq_index_0"])})
    component1.retrieve_acquisition.return_value = expected

    compiled_sched = _make_compiled_sched(compiled_settings={"dev0": {}})
    instrument_coordinator_clean.prepare(compiled_sched)
    instrument_coordinator_clean.start()

    # Act
    data = instrument_coordinator_clean.retrieve_acquisition()

    # Assert
    component1.retrieve_acquisition.assert_called()
    assert data.equals(expected)


def test_retrieve_acquisition_adds_the_device_elements_of_each_channel(
    instrument_coordinator_clean, dummy_components
):
    component1 = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component1)
    component1.retrieve_acquisition.return_value = Dataset(
        {0: DataArray([1.0 + 2.0j], dims=["acq_index_0"])}
    )
    compiled_sched = _make_compiled_sched(compiled_settings={"dev0": {}})
    # Written by the circuit to device compilation.
    compiled_sched[ACQ_CHANNEL_DEVICE_ELEMENTS] = [[0, ["q0"]]]
    instrument_coordinator_clean.prepare(compiled_sched)
    instrument_coordinator_clean.start()

    data = instrument_coordinator_clean.retrieve_acquisition()

    assert data[0].attrs["device_elements"] == ["q0"]


def test_retrieve_acquisition_mixed(instrument_coordinator_clean, dummy_components):
    # Arrange — timed component on acq_channel=0, CW component on acq_channel=1
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component1)
    instrument_coordinator_clean.add_component(component2)

    timed_data = Dataset({0: DataArray([1.0], dims=["acq_index_0"])})
    cw_data = Dataset({1: DataArray([2.0], dims=["acq_index_1"])})
    component1.retrieve_acquisition.return_value = timed_data
    component2.retrieve_acquisition.return_value = cw_data

    compiled_sched = _make_compiled_sched(
        compiled_instructions={"dev0": {}},
        compiled_settings={"dev1": {}},
    )
    instrument_coordinator_clean.prepare(compiled_sched)
    instrument_coordinator_clean.start()

    # Act
    data = instrument_coordinator_clean.retrieve_acquisition()

    # Assert — both channels present in the merged dataset
    component1.retrieve_acquisition.assert_called()
    component2.retrieve_acquisition.assert_called()
    assert 0 in data
    assert 1 in data
    assert data[0].equals(timed_data[0])
    assert data[1].equals(cw_data[1])


def test_retrieve_acquisition_mixed_components_each_called_once(
    instrument_coordinator_clean, dummy_components
):
    # Each component's retrieve_acquisition must be called exactly once, whether it
    # was reached via the timed path or the CW path.
    component1 = dummy_components.pop(0)
    component2 = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component1)
    instrument_coordinator_clean.add_component(component2)

    component1.retrieve_acquisition.return_value = Dataset(
        {0: DataArray([1.0], dims=["acq_index_0"])}
    )
    component2.retrieve_acquisition.return_value = Dataset(
        {1: DataArray([2.0], dims=["acq_index_1"])}
    )

    compiled_sched = _make_compiled_sched(
        compiled_instructions={"dev0": {}},
        compiled_settings={"dev1": {}},
    )
    instrument_coordinator_clean.prepare(compiled_sched)
    instrument_coordinator_clean.start()

    instrument_coordinator_clean.retrieve_acquisition()

    component1.retrieve_acquisition.assert_called_once()
    component2.retrieve_acquisition.assert_called_once()


def test_prepare_rejects_static_settings_without_compiled_settings(
    instrument_coordinator_clean, dummy_components
):
    component = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component)
    schedule = Schedule(name="test_schedule")
    schedule.add(StaticSettings("L1:I", {"acq_channel": 0}))
    compiled_sched = CompiledSchedule(schedule)
    compiled_sched["compiled_instructions"] = {"dev0": {"pulse_amp": 0.5}}

    with pytest.raises(ValueError, match="would never be applied"):
        instrument_coordinator_clean.prepare(compiled_sched)
    component.prepare.assert_not_called()


def test_prepare_accepts_compiled_static_settings(
    instrument_coordinator_clean, dummy_components
):
    component = dummy_components.pop(0)
    instrument_coordinator_clean.add_component(component)
    schedule = Schedule(name="test_schedule")
    schedule.add(StaticSettings("L1:I", {"acq_channel": 0}))
    compiled_sched = CompiledSchedule(schedule)
    compiled_sched["compiled_settings"] = {"dev0": {"ch1": {"acq_channel": 0}}}

    instrument_coordinator_clean.prepare(compiled_sched)

    component.prepare.assert_called_once_with({"ch1": {"acq_channel": 0}})
