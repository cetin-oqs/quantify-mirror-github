"""
Experiments run the way a user runs them, on a dummy cluster.

``MeasurementControl`` drives a ``ScheduleGettable``, which goes through the
instrument coordinator, the qblox-scheduler component and backend, and the real
``HardwareAgent`` on a dummy cluster (see ``conftest.py``). The acquired values are
NaN, so these check the shape and labels of the dataset ``MeasurementControl``
saves, not the values, and that a batched sweep runs as one execution:
``MeasurementControl`` fills in missing points by running the schedule again, so a
backend that returns too few points still gives a dataset of the right size.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest
from qcodes.parameters import ManualParameter

from quantify.data.handling import load_dataset
from quantify.gettables import ScheduleGettable
from quantify.operations.gate_library import Measure, Reset, X
from quantify.schedules import timedomain_schedules
from quantify.schedules.schedule import Schedule
from tests.backends.qblox_scheduler.conftest import two_tone_with_loop

if TYPE_CHECKING:
    from tests.backends.qblox_scheduler.conftest import DummyClusterSetup

TAUS = np.array([0, 1e-6, 2e-6, 3e-6])
DETUNINGS = np.array([0, 100e3, 200e3])
FREQUENCIES = np.linspace(4.9e9, 5.1e9, 5)


@pytest.fixture
def executions(dummy_cluster: DummyClusterSetup, mocker):
    """Counts how many times a schedule is executed on the cluster."""
    return mocker.spy(dummy_cluster.component, "start")


def _batched_parameter(name: str, unit: str) -> ManualParameter:
    parameter = ManualParameter(name, unit=unit)
    parameter.batched = True
    return parameter


def _two_qubit_t1(times: np.ndarray, repetitions: int = 1) -> Schedule:
    """T1 on q0 and q1 at the same time, read out together."""
    schedule = Schedule("two qubit T1", repetitions=repetitions)
    for tau in np.atleast_1d(times):
        schedule.add(Reset("q0", "q1"))
        schedule.add(X("q0"))
        schedule.add(X("q1"), ref_pt="start")
        schedule.add(Measure("q0", "q1"), rel_time=tau)
    return schedule


def test_batched_sweep(dummy_cluster: DummyClusterSetup, executions):
    tau = _batched_parameter("tau", "s")
    meas_ctrl = dummy_cluster.measurement_control
    meas_ctrl.settables(tau)
    meas_ctrl.setpoints(TAUS)
    meas_ctrl.gettables(
        ScheduleGettable(
            dummy_cluster.quantum_device,
            timedomain_schedules.t1_sched,
            schedule_kwargs={"times": tau, "qubit": "q0"},
            batched=True,
        )
    )

    dataset = meas_ctrl.run("T1")

    assert executions.call_count == 1
    np.testing.assert_array_equal(dataset.x0.values, TAUS)
    assert list(dataset.data_vars) == ["y0", "y1"]
    assert [dataset[y].attrs["name"] for y in dataset.data_vars] == ["I", "Q"]
    assert dataset.sizes == {"dim_0": len(TAUS)}
    # MeasurementControl saved it.
    assert load_dataset(dataset.tuid).sizes == dataset.sizes


def test_iterative_outer_batched_inner_sweep(
    dummy_cluster: DummyClusterSetup, executions
):
    tau = _batched_parameter("tau", "s")
    detuning = ManualParameter("detuning", unit="Hz")
    meas_ctrl = dummy_cluster.measurement_control
    meas_ctrl.settables([tau, detuning])
    meas_ctrl.setpoints_grid([TAUS, DETUNINGS])
    meas_ctrl.gettables(
        ScheduleGettable(
            dummy_cluster.quantum_device,
            timedomain_schedules.ramsey_sched,
            schedule_kwargs={
                "times": tau,
                "qubit": "q0",
                "artificial_detuning": detuning,
            },
            batched=True,
        )
    )

    dataset = meas_ctrl.run("Ramsey vs detuning")

    # One batch of all taus per detuning.
    assert executions.call_count == len(DETUNINGS)
    assert dataset.sizes == {"dim_0": len(TAUS) * len(DETUNINGS)}
    np.testing.assert_array_equal(np.unique(dataset.x0.values), TAUS)
    np.testing.assert_array_equal(np.unique(dataset.x1.values), DETUNINGS)


def test_two_qubits_read_out_together(dummy_cluster: DummyClusterSetup, executions):
    tau = _batched_parameter("tau", "s")
    meas_ctrl = dummy_cluster.measurement_control
    meas_ctrl.settables(tau)
    meas_ctrl.setpoints(TAUS)
    meas_ctrl.gettables(
        ScheduleGettable(
            dummy_cluster.quantum_device,
            _two_qubit_t1,
            schedule_kwargs={"times": tau},
            num_channels=2,
            batched=True,
        )
    )

    dataset = meas_ctrl.run("two qubit T1")

    assert executions.call_count == 1
    assert list(dataset.data_vars) == ["y0", "y1", "y2", "y3"]
    # I and Q of q0 (acquisition channel 0), then of q1 (channel 1).
    assert [dataset[y].attrs["long_name"] for y in dataset.data_vars] == [
        "Voltage I0",
        "Voltage Q0",
        "Voltage I1",
        "Voltage Q1",
    ]
    assert dataset.sizes == {"dim_0": len(TAUS)}


@pytest.mark.parametrize(
    ("real_imag", "names"), [(True, ["I", "Q"]), (False, ["magn", "phase"])]
)
def test_real_imag(dummy_cluster: DummyClusterSetup, real_imag, names):
    tau = _batched_parameter("tau", "s")
    meas_ctrl = dummy_cluster.measurement_control
    meas_ctrl.settables(tau)
    meas_ctrl.setpoints(TAUS)
    meas_ctrl.gettables(
        ScheduleGettable(
            dummy_cluster.quantum_device,
            timedomain_schedules.t1_sched,
            schedule_kwargs={"times": tau, "qubit": "q0"},
            batched=True,
            real_imag=real_imag,
        )
    )

    dataset = meas_ctrl.run("T1")

    assert [dataset[y].attrs["name"] for y in dataset.data_vars] == names
    assert dataset.sizes == {"dim_0": len(TAUS)}


def test_frequency_sweep_averaged_by_loop(dummy_cluster: DummyClusterSetup, executions):
    # to mimic scqt schedules
    frequency = _batched_parameter("frequency", "Hz")
    dummy_cluster.quantum_device.cfg_sched_repetitions(4)
    meas_ctrl = dummy_cluster.measurement_control
    meas_ctrl.settables(frequency)
    meas_ctrl.setpoints(FREQUENCIES)
    meas_ctrl.gettables(
        ScheduleGettable(
            dummy_cluster.quantum_device,
            two_tone_with_loop,
            schedule_kwargs={"frequencies": frequency},
            batched=True,
        )
    )

    dataset = meas_ctrl.run("two tone spectroscopy")

    assert executions.call_count == 1
    np.testing.assert_array_equal(dataset.x0.values, FREQUENCIES)
    assert dataset.sizes == {"dim_0": len(FREQUENCIES)}
