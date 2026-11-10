"""Fixtures that run schedules through qblox-scheduler on a dummy cluster.

A hardware description without an ``ip`` makes qblox-scheduler's ``HardwareAgent``
create a dummy cluster, so these tests compile and execute with the real
qblox-scheduler code but need no hardware. The acquired values are NaN; the tests
check timing, structure and labels, not values.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
import warnings

import numpy as np
import pytest
from qcodes import Instrument

from quantify.backends.graph_compilation import SerialCompiler
from quantify.backends.qblox_scheduler import COMPONENT_NAME
from quantify.device_under_test import BasicTransmonElement, QuantumDevice
from quantify.instrument_coordinator import InstrumentCoordinator
from quantify.instrument_coordinator.components.qblox_scheduler import (
    QbloxSchedulerInstrumentCoordinatorComponent,
)
from quantify.measurement.control import MeasurementControl
from quantify.operations.control_flow_library import LoopOperation
from quantify.operations.gate_library import Measure, Reset
from quantify.operations.pulse_library import SetClockFrequency, SquarePulse
from quantify.resources import ClockResource
from quantify.schedules.schedule import Schedule

if TYPE_CHECKING:
    import pandas as pd
    from xarray import Dataset

    from quantify.schedules.schedule import CompiledSchedule

ACQ_DELAY = 100e-9

DUMMY_HARDWARE_CONFIG = {
    "config_type": (
        "quantify.backends.qblox_scheduler.QbloxSchedulerHardwareCompilationConfig"
    ),
    "hardware_description": {
        "cluster0": {
            "instrument_type": "Cluster",
            "ref": "internal",
            "modules": {
                "2": {"instrument_type": "QCM"},
                "8": {"instrument_type": "QCM_RF"},
                "12": {"instrument_type": "QRM_RF"},
            },
        }
    },
    "hardware_options": {
        "modulation_frequencies": {
            "q0:res-q0.ro": {"lo_freq": 6.4e9},
            "q1:res-q1.ro": {"lo_freq": 6.4e9},
            "q0:mw-q0.01": {"lo_freq": 4.9e9},
            "q1:mw-q1.01": {"lo_freq": 4.9e9},
        }
    },
    "connectivity": {
        "graph": [
            ["cluster0.module12.complex_output_0", "q0:res"],
            ["cluster0.module12.complex_output_0", "q1:res"],
            ["cluster0.module8.complex_output_0", "q0:mw"],
            ["cluster0.module8.complex_output_1", "q1:mw"],
            ["cluster0.module2.complex_output_0", "q0:fl"],
            ["cluster0.module2.complex_output_1", "q1:fl"],
        ]
    },
}


def two_tone_with_loop(frequencies: Any, repetitions: int) -> Schedule:
    """
    Spectroscopy averaged by a ``LoopOperation``, the way superconducting-qubit-tools
    builds its sweeps (see its ``two_tone_spectroscopy``).

    The schedule itself runs once; per frequency, a loop repeats a drive pulse and a
    measurement ``repetitions`` times, giving one averaged point per frequency.
    """
    frequencies = np.atleast_1d(frequencies)
    schedule = Schedule("two tone spectroscopy", repetitions=1)
    schedule.add_resource(ClockResource("q0.01", frequencies[0]))
    for frequency in frequencies:
        body = Schedule("two tone spectroscopy point")
        body.add(SquarePulse(amp=0.1, duration=1e-6, port="q0:mw", clock="q0.01"))
        body.add(Measure("q0"))
        schedule.add(SetClockFrequency("q0.01", frequency))
        schedule.add(Reset("q0"))
        schedule.add(LoopOperation(body=body, repetitions=repetitions))
    return schedule


@dataclass
class DummyRun:
    """Everything one execution on the dummy cluster produced."""

    compiled: CompiledSchedule
    """The schedule as quantify compiled it."""
    dataset: Dataset
    """The dataset the instrument coordinator returned."""
    qbs_timing_table: pd.DataFrame
    """Timing table of the schedule as qblox-scheduler compiled it."""


@dataclass
class DummyClusterSetup:
    quantum_device: QuantumDevice
    instrument_coordinator: InstrumentCoordinator
    measurement_control: MeasurementControl
    component: QbloxSchedulerInstrumentCoordinatorComponent

    def compile(self, schedule: Schedule) -> CompiledSchedule:
        return SerialCompiler("compiler").compile(
            schedule, config=self.quantum_device.generate_compilation_config()
        )

    def compile_with_hardware_agent(self, schedule: Schedule) -> Any:
        """Compile ``schedule`` down to the hardware with qblox-scheduler, not run it.

        The ``HardwareAgent`` is made the way the component makes it before a run.
        """
        program = self.compile(schedule).compiled_instructions[COMPONENT_NAME]
        hardware_agent = self.component._get_or_create_hardware_agent(program)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return hardware_agent.compile(program["timeable_schedule"])

    def run(self, schedule: Schedule) -> DummyRun:
        """Compile and execute ``schedule`` the way ``ScheduleGettable`` does."""
        compiled = self.compile(schedule)
        with warnings.catch_warnings():
            # The dummy cluster warns about itself and about NaN data.
            warnings.simplefilter("ignore")
            self.instrument_coordinator.prepare(compiled)
            self.instrument_coordinator.start()
            dataset = self.instrument_coordinator.retrieve_acquisition()
        latest = self.component.hardware_agent.latest_compiled_schedule
        return DummyRun(compiled, dataset, latest.timing_table.data)


@pytest.fixture
def dummy_cluster() -> Any:
    """Two transmons, q0 and q1, on a dummy cluster driven by qblox-scheduler."""
    pytest.importorskip("qblox_scheduler.qblox.hardware_agent")

    quantum_device = QuantumDevice("quantum_device")
    for index, name in enumerate(("q0", "q1")):
        qubit = BasicTransmonElement(name)
        quantum_device.add_element(qubit)
        qubit.clock_freqs.f01(5e9)
        qubit.clock_freqs.readout(6.5e9)
        qubit.rxy.amp180(0.3)
        qubit.measure.acq_delay(ACQ_DELAY)
        qubit.measure.acq_channel(index)
    quantum_device.hardware_config(DUMMY_HARDWARE_CONFIG)

    instrument_coordinator = InstrumentCoordinator("ic", add_default_generic_icc=False)
    component = QbloxSchedulerInstrumentCoordinatorComponent()
    instrument_coordinator.add_component(component)
    measurement_control = MeasurementControl("meas_ctrl")
    quantum_device.instr_instrument_coordinator(instrument_coordinator.name)
    quantum_device.instr_measurement_control(measurement_control.name)

    yield DummyClusterSetup(
        quantum_device, instrument_coordinator, measurement_control, component
    )

    # Also closes the clusters and coordinators the HardwareAgent created.
    Instrument.close_all()
