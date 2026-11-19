# pylint: disable=missing-function-docstring
# pylint: disable=redefined-outer-name
"""
Dataset v2 from a run with a real ScheduleGettable.

The acquisitions come from the mock readout module, through the compiler and the
instrument coordinator, so these tests use the data layout of a real acquisition and
not one that a test made up.
"""

from types import SimpleNamespace
import warnings

import numpy as np
import pytest
from qcodes.parameters import ManualParameter

from quantify.backends.mock.mock_rom import (
    MockReadoutModule,
    MockROMInstrumentCoordinatorComponent,
    hardware_compilation_config,
)
import quantify.data.handling as dh
from quantify.device_under_test.quantum_device import QuantumDevice
from quantify.gettables import ScheduleGettable
from quantify.instrument_coordinator.instrument_coordinator import (
    InstrumentCoordinator,
)
from quantify.measurement.control import MeasurementControl
from quantify.operations.acquisition_library import SSBIntegrationComplex
from quantify.operations.pulse_library import SquarePulse
from quantify.resources import ClockResource
from quantify.schedules.schedule import Schedule
from quantify.schedules.trace_schedules import trace_schedule


@pytest.fixture
def mock_rom(tmp_path):
    previous_datadir = dh._datadir  # type: ignore
    dh.set_datadir(str(tmp_path))
    # The hardware config refers to the readout module by this name.
    rom = MockReadoutModule(name="mock_rom")
    # No generic component: the test only needs the mock readout module.
    instrument_coordinator = InstrumentCoordinator(
        "ic_dataset_v2", add_default_generic_icc=False
    )
    rom_component = MockROMInstrumentCoordinatorComponent(rom)
    instrument_coordinator.add_component(rom_component)
    quantum_device = QuantumDevice("quantum_device_dataset_v2")
    quantum_device.hardware_config(hardware_compilation_config)
    quantum_device.instr_instrument_coordinator(instrument_coordinator.name)
    meas_ctrl = MeasurementControl("meas_ctrl_dataset_v2")
    amplitude = ManualParameter(
        "trace_amplitude", initial_value=0.1, unit="", label="Amplitude"
    )
    amplitude.batched = False

    def gettable(*, batched, return_xarray):
        # return_xarray=True gives the acquisition itself, and not the numbers that
        # the legacy dataset holds.
        return ScheduleGettable(
            quantum_device=quantum_device,
            schedule_function=trace_schedule,
            schedule_kwargs={
                "pulse_amp": amplitude,
                "pulse_duration": 1e-7,
                "pulse_delay": 0,
                "frequency": 3e9,
                "acquisition_delay": 0,
                "integration_time": 2e-7,
                "port": "q0:res",
                "clock": "q0.ro",
            },
            batched=batched,
            return_xarray=return_xarray,
        )

    yield SimpleNamespace(
        meas_ctrl=meas_ctrl,
        amplitude=amplitude,
        gettable=gettable,
        rom=rom,
        quantum_device=quantum_device,
    )

    # Closing the coordinator does not close its components.
    for instrument in (
        meas_ctrl,
        quantum_device,
        instrument_coordinator,
        rom_component,
    ):
        instrument.close()
    dh._datadir = previous_datadir  # type: ignore


def test_run_return_dataset_v2_iterative_trace(mock_rom):
    amplitudes = np.array([0.1, 0.2, 0.3])
    mock_rom.meas_ctrl.settables(mock_rom.amplitude)
    mock_rom.meas_ctrl.setpoints(amplitudes)
    mock_rom.meas_ctrl.gettables(mock_rom.gettable(batched=False, return_xarray=True))
    # What the gettable gives at each amplitude when it is called on its own.
    acquisitions = []
    for amplitude in amplitudes:
        mock_rom.amplitude(amplitude)
        acquisitions.append(mock_rom.gettable(batched=False, return_xarray=True).get())

    dataset = mock_rom.meas_ctrl.run("mock_rom_iterative", return_dataset_v2=True)

    channel = dataset["0"]
    # One trace per point: no acquisition index dimension.
    assert channel.dims == ("mc_point", "time_0")
    assert channel.attrs == {
        "acq_protocol": "Trace",
        "acq_channel": 0,
        "long_name": "Voltage 0",
        "units": "V",
        "real_imag": True,
    }
    np.testing.assert_array_equal(
        channel.values,
        np.stack([acquisition[0].values[0] for acquisition in acquisitions]),
    )
    np.testing.assert_array_equal(
        dataset["time_0"].values, acquisitions[0]["time_0"].values
    )
    np.testing.assert_array_equal(dataset["x0"].values, amplitudes)
    # The data can be saved and loaded, which needs the text name of the channel.
    loaded = dh.load_dataset(dataset.tuid)
    np.testing.assert_array_equal(loaded["0"].values, channel.values)
    assert loaded["0"].attrs["acq_channel"] == 0


def test_run_return_dataset_v2_batched_trace_matches_the_legacy_dataset(mock_rom):
    # The sample is a batched settable: every sample of a trace is a point of the sweep.
    amplitudes = np.array([0.1, 0.2, 0.3])
    n_samples = (
        mock_rom.gettable(batched=False, return_xarray=True).get()["time_0"].size
    )
    sample = ManualParameter("sample", unit="s", label="Sample time")
    sample.batched = True
    sample_times = np.arange(n_samples) * 1e-9
    mock_rom.meas_ctrl.settables([mock_rom.amplitude, sample])
    mock_rom.meas_ctrl.setpoints_grid([amplitudes, sample_times])
    mock_rom.meas_ctrl.gettables(mock_rom.gettable(batched=True, return_xarray=False))
    legacy = mock_rom.meas_ctrl.run("mock_rom_batched_legacy")
    mock_rom.meas_ctrl.gettables(mock_rom.gettable(batched=True, return_xarray=True))

    dataset = mock_rom.meas_ctrl.run("mock_rom_batched_v2", return_dataset_v2=True)

    assert dataset.sizes["mc_point"] == amplitudes.size * n_samples
    assert dataset["0"].dims == ("mc_point",)
    np.testing.assert_array_equal(dataset["x0"].values, legacy.x0.values)
    np.testing.assert_array_equal(dataset["x1"].values, legacy.x1.values)
    np.testing.assert_array_equal(dataset["0"].values.real, legacy.y0.values)
    np.testing.assert_array_equal(dataset["0"].values.imag, legacy.y1.values)


def test_run_adaptive_return_dataset_v2_batched_trace_matches_the_legacy_dataset(
    mock_rom,
):
    mock_rom.amplitude(0.2)
    n_samples = (
        mock_rom.gettable(batched=False, return_xarray=True).get()["time_0"].size
    )
    sample = ManualParameter("sample", unit="s", label="Sample time")
    sample.batched = True
    sample_times = np.arange(n_samples) * 1e-9
    legacy_results, v2_results = [], []

    def adaptive_function(results):
        def measure_all(measure, **_):
            results.append(measure(sample_times))

        return measure_all

    mock_rom.meas_ctrl.settables(sample)
    mock_rom.meas_ctrl.gettables(mock_rom.gettable(batched=True, return_xarray=False))
    legacy = mock_rom.meas_ctrl.run_adaptive(
        "mock_rom_adaptive_legacy",
        {"adaptive_function": adaptive_function(legacy_results)},
        return_all_gettables=True,
    )
    mock_rom.meas_ctrl.gettables(mock_rom.gettable(batched=True, return_xarray=True))
    dataset = mock_rom.meas_ctrl.run_adaptive(
        "mock_rom_adaptive_v2",
        {"adaptive_function": adaptive_function(v2_results)},
        return_all_gettables=True,
        return_dataset_v2=True,
    )

    # The adaptive function gets the same numbers, and the dataset holds the same data.
    np.testing.assert_array_equal(v2_results[0], legacy_results[0])
    np.testing.assert_array_equal(dataset["x0"].values, legacy.x0.values)
    np.testing.assert_array_equal(dataset["0"].values.real, legacy.y0.values)
    np.testing.assert_array_equal(dataset["0"].values.imag, legacy.y1.values)


def _binned_schedule_with_amplitude_coordinate(pulse_amp, port, clock, repetitions=1):
    # The binned acquisition gets the amplitude as a coordinate, so the coordinate
    # has another value at every point of a sweep of the amplitude.
    schedule = Schedule("binned with a coordinate", repetitions)
    schedule.add_resource(ClockResource(name=clock, freq=3e9))
    pulse = schedule.add(
        SquarePulse(duration=1e-7, amp=pulse_amp, port=port, clock=clock)
    )
    schedule.add(
        SSBIntegrationComplex(
            duration=2e-7,
            port=port,
            clock=clock,
            acq_channel=0,
            coords={"amp": pulse_amp},
        ),
        ref_op=pulse,
        ref_pt="start",
    )
    return schedule


def test_run_return_dataset_v2_stores_a_coordinate_that_changes_per_point(
    mock_rom,
):
    amplitudes = np.array([0.1, 0.2, 0.3])
    gettable = ScheduleGettable(
        quantum_device=mock_rom.quantum_device,
        schedule_function=_binned_schedule_with_amplitude_coordinate,
        schedule_kwargs={
            "pulse_amp": mock_rom.amplitude,
            "port": "q0:res",
            "clock": "q0.ro",
        },
        batched=False,
        return_xarray=True,
    )
    mock_rom.meas_ctrl.settables(mock_rom.amplitude)
    mock_rom.meas_ctrl.setpoints(amplitudes)
    mock_rom.meas_ctrl.gettables(gettable)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        dataset = mock_rom.meas_ctrl.run("mock_rom_coordinate", return_dataset_v2=True)

    # The coordinate of every point is stored, so nothing is lost and nothing is said.
    assert dataset["0"].dims == ("mc_point",)
    assert not np.isnan(dataset["0"].values).any()
    assert dataset["amp"].dims == ("mc_point",)
    np.testing.assert_array_equal(dataset["amp"].values, amplitudes)
    assert not [w for w in caught if "coordinate" in str(w.message)]
