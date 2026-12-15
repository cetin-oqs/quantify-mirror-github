"""
qblox-scheduler compiling and running quantify schedules on a dummy cluster.

Everything here goes through the real ``HardwareAgent`` on a dummy cluster (see
``conftest.py``) and checks the outcome rather than how the backend translates the
schedule, so the tests keep holding when qblox-scheduler changes its internals:

- timing, averaging and the dataset of common schedules, compiled and run;
- every quantify operation the backend supports, compiled only, one test each, so a
  qblox-scheduler release that stops accepting something shows up as exactly that
  operation failing. NV and spin operations are out of scope, and operations that
  need a baseband QRM or a QTM (trigger counts, markers, timetags) are not covered.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest

from quantify.enums import BinMode, SchedulingStrategy
from quantify.measurement.control import MeasurementControl
from quantify.operations import (
    acquisition_library,
    gate_library,
    measurement_factories,
    pulse_library,
)
from quantify.operations.control_flow_library import (
    ConditionalOperation,
    LoopOperation,
)
from quantify.operations.gate_library import Measure, Reset, X
from quantify.resources import ClockResource
from quantify.schedules import spectroscopy_schedules, timedomain_schedules
from quantify.schedules.schedule import Schedule
from quantify.schedules.trace_schedules import trace_schedule
from tests.backends.qblox_scheduler.conftest import ACQ_DELAY, two_tone_with_loop

if TYPE_CHECKING:
    from collections.abc import Callable

    from quantify.operations.operation import Operation
    from tests.backends.qblox_scheduler.conftest import DummyClusterSetup

TAUS = np.array([0, 1e-6, 2e-6, 3e-6])
AMPLITUDES = np.linspace(-1, 1, 5)
FREQUENCIES = np.linspace(6.45e9, 6.55e9, 7)


def _parallel_measure() -> Schedule:
    schedule = Schedule("parallel measure")
    schedule.add(Reset("q0", "q1"))
    schedule.add(X("q0"))
    schedule.add(Measure("q0", "q1"))
    return schedule


# name -> (schedule factory, points expected per acquisition channel)
SCHEDULES = {
    "rabi": (
        lambda: timedomain_schedules.rabi_sched(
            qubit="q0", pulse_amp=AMPLITUDES, pulse_duration=20e-9, frequency=5e9
        ),
        {0: len(AMPLITUDES)},
    ),
    "t1": (lambda: timedomain_schedules.t1_sched(times=TAUS, qubit="q0"), {0: 4}),
    "ramsey": (
        lambda: timedomain_schedules.ramsey_sched(times=TAUS, qubit="q0"),
        {0: 4},
    ),
    "echo": (lambda: timedomain_schedules.echo_sched(times=TAUS, qubit="q0"), {0: 4}),
    "heterodyne_spectroscopy": (
        lambda: spectroscopy_schedules.heterodyne_spec_sched_nco(
            pulse_amp=0.1,
            pulse_duration=1e-6,
            frequencies=FREQUENCIES,
            acquisition_delay=ACQ_DELAY,
            integration_time=1e-6,
            port="q0:res",
            clock="q0.ro",
        ),
        {0: len(FREQUENCIES)},
    ),
    "parallel_measure": (_parallel_measure, {0: 1, 1: 1}),
}


def _expected_starts(schedule: Schedule, offset: float = 0.0) -> list[tuple]:
    """
    ``(port, clock, is_acquisition, start)`` of every pulse and acquisition.

    The start is the schedulable's ``abs_time`` plus the pulse's or acquisition's
    own ``t0``; quantify's timing table leaves the ``t0`` out.
    """
    starts = []
    for schedulable in schedule.schedulables.values():
        operation = schedule.operations[schedulable["operation_id"]]
        abs_time = offset + schedulable["abs_time"]
        if isinstance(operation, Schedule):
            starts.extend(_expected_starts(operation, abs_time))
            continue
        for key, is_acquisition in (("pulse_info", False), ("acquisition_info", True)):
            for info in operation.data[key]:
                if info.get("port") is None:
                    continue
                start = abs_time + (info.get("t0") or 0.0)
                starts.append((info["port"], info["clock"], is_acquisition, start))
    return starts


MW = {"port": "q0:mw", "clock": "q0.01"}
RO = {"port": "q0:res", "clock": "q0.ro"}
FLUX = {"port": "q0:fl", "clock": "cl0.baseband"}
WEIGHTS = {
    "weights_a": np.ones(100),
    "weights_b": np.zeros(100),
    "weights_sampling_rate": 1e9,
}
SAMPLE_TIMES = np.linspace(0, 100e-9, 100)


def _square_weight(amp: float) -> dict:
    return {"wf_func": "quantify.waveforms.square", "amp": amp, "duration": 1e-6}


PULSES: dict[str, Callable[[], Operation]] = {
    "SquarePulse": lambda: pulse_library.SquarePulse(amp=0.1, duration=100e-9, **MW),
    # Long enough to be compiled into voltage offsets.
    "SquarePulse_long": lambda: pulse_library.SquarePulse(amp=0.1, duration=2e-6, **MW),
    "DRAGPulse": lambda: pulse_library.DRAGPulse(
        G_amp=0.1, D_amp=0.05, phase=0, duration=20e-9, **MW
    ),
    "GaussPulse": lambda: pulse_library.GaussPulse(
        G_amp=0.1, phase=0, duration=20e-9, **MW
    ),
    "SoftSquarePulse": lambda: pulse_library.SoftSquarePulse(
        amp=0.1, duration=100e-9, **MW
    ),
    "RampPulse": lambda: pulse_library.RampPulse(
        amp=0.1, offset=0, duration=100e-9, **MW
    ),
    "ChirpPulse": lambda: pulse_library.ChirpPulse(
        amp=0.1, duration=100e-9, start_freq=-50e6, end_freq=50e6, **MW
    ),
    "SmoothChirpPulse": lambda: pulse_library.ChirpPulse(
        amp=0.1, duration=100e-9, start_freq=-50e6, end_freq=50e6, wurst_n=20, **MW
    ),
    "StaircasePulse": lambda: pulse_library.StaircasePulse(
        start_amp=0, final_amp=0.1, num_steps=4, duration=200e-9, **MW
    ),
    "NumericalPulse": lambda: pulse_library.NumericalPulse(
        samples=0.1 * np.sin(2 * np.pi * SAMPLE_TIMES / SAMPLE_TIMES[-1]),
        t_samples=SAMPLE_TIMES,
        **MW,
    ),
    "SkewedHermitePulse": lambda: pulse_library.SkewedHermitePulse(
        duration=100e-9, amplitude=0.1, skewness=0, phase=0, **MW
    ),
    "SuddenNetZeroPulse": lambda: pulse_library.SuddenNetZeroPulse(
        amp_A=0.1,
        amp_B=0.05,
        net_zero_A_scale=0.95,
        t_pulse=20e-9,
        t_phi=4e-9,
        t_integral_correction=8e-9,
        **FLUX,
    ),
    "VoltageOffset": lambda: pulse_library.VoltageOffset(
        offset_path_I=0.1, offset_path_Q=0, **MW
    ),
    "IdlePulse": lambda: pulse_library.IdlePulse(duration=100e-9),
    "ShiftClockPhase": lambda: pulse_library.ShiftClockPhase(
        phase_shift=90, clock="q0.01"
    ),
    "ResetClockPhase": lambda: pulse_library.ResetClockPhase(clock="q0.01"),
    "SetClockFrequency": lambda: pulse_library.SetClockFrequency(
        clock="q0.01", clock_freq_new=5.01e9
    ),
}

GATES: dict[str, Callable[[], Operation]] = {
    **{
        name: (lambda name=name: getattr(gate_library, name)("q0"))
        for name in (
            "X",
            "Y",
            "X90",
            "Y90",
            "Z",
            "Z90",
            "H",
            "S",
            "SDagger",
            "T",
            "TDagger",
            "Reset",
        )
    },
    "Rxy": lambda: gate_library.Rxy(theta=45, phi=30, qubit="q0"),
    "Rz": lambda: gate_library.Rz(theta=45, qubit="q0"),
}

ACQUISITIONS: dict[str, Callable[[], Operation]] = {
    "SSBIntegrationComplex": lambda: acquisition_library.SSBIntegrationComplex(
        duration=1e-6, **RO
    ),
    "SSBIntegrationComplex_append": lambda: acquisition_library.SSBIntegrationComplex(
        duration=1e-6, bin_mode=BinMode.APPEND, **RO
    ),
    "Trace": lambda: acquisition_library.Trace(duration=1e-6, **RO),
    "ThresholdedAcquisition": lambda: acquisition_library.ThresholdedAcquisition(
        duration=1e-6, **RO
    ),
    "NumericalSeparatedWeightedIntegration": lambda: (
        acquisition_library.NumericalSeparatedWeightedIntegration(**WEIGHTS, **RO)
    ),
    "NumericalWeightedIntegration": lambda: (
        acquisition_library.NumericalWeightedIntegration(**WEIGHTS, **RO)
    ),
    "WeightedThresholdedAcquisition": lambda: (
        acquisition_library.WeightedThresholdedAcquisition(**WEIGHTS, **RO)
    ),
    "WeightedIntegratedSeparated": lambda: (
        acquisition_library.WeightedIntegratedSeparated(
            waveform_a=_square_weight(1),
            waveform_b=_square_weight(1),
            duration=1e-6,
            **RO,
        )
    ),
    "Measure": lambda: gate_library.Measure("q0"),
    "Measure_append": lambda: gate_library.Measure("q0", bin_mode=BinMode.APPEND),
    "Measure_Trace": lambda: gate_library.Measure("q0", acq_protocol="Trace"),
    "Measure_ThresholdedAcquisition": lambda: gate_library.Measure(
        "q0", acq_protocol="ThresholdedAcquisition"
    ),
}


def _schedule_with(operation: Operation) -> Schedule:
    schedule = Schedule(operation.name)
    schedule.add_resource(ClockResource("q0.01", 5e9))
    schedule.add_resource(ClockResource("q0.ro", 6.5e9))
    schedule.add(operation)
    return schedule


class TestTiming:
    """Every pulse and acquisition starts where quantify scheduled it."""

    @pytest.mark.parametrize("strategy", list(SchedulingStrategy))
    @pytest.mark.parametrize("name", list(SCHEDULES))
    def test_qbs_timing_matches_quantify(
        self, dummy_cluster: DummyClusterSetup, name, strategy
    ):
        dummy_cluster.quantum_device.scheduling_strategy(strategy)
        make_schedule, _ = SCHEDULES[name]
        run = dummy_cluster.run(make_schedule())
        expected = _expected_starts(run.compiled)
        table = run.qbs_timing_table[run.qbs_timing_table.port.notna()]

        # qblox-scheduler shifts the whole schedule (it starts with a short idle),
        # so compare relative times, aligned on the first pulse.
        offset = table[~table.is_acquisition].abs_time.min() - min(
            start for *_, is_acq, start in expected if not is_acq
        )

        for port, clock, is_acquisition, start in expected:
            rows = table[
                (table.port == port)
                & (table.clock == clock)
                & (table.is_acquisition == is_acquisition)
            ]
            # A pulse can be split into several rows (e.g. a long square pulse
            # becomes voltage offsets), so look for a row starting at that time.
            assert np.isclose(
                rows.abs_time - offset, start, rtol=0, atol=1e-10
            ).any(), (
                f"{'acquisition' if is_acquisition else 'pulse'} on {port}/{clock} "
                f"expected at {start * 1e9:.1f} ns, qblox-scheduler has it at "
                f"{sorted(np.round((rows.abs_time - offset) * 1e9, 1))} ns"
            )

    def test_acquisition_starts_acq_delay_after_readout(
        self, dummy_cluster: DummyClusterSetup
    ):
        run = dummy_cluster.run(timedomain_schedules.t1_sched(times=1e-6, qubit="q0"))
        table = run.qbs_timing_table
        readout = table[(table.port == "q0:res") & ~table.is_acquisition]
        acquisition = table[(table.port == "q0:res") & table.is_acquisition]

        delay = acquisition.abs_time.min() - readout.abs_time.min()

        assert delay == pytest.approx(ACQ_DELAY, abs=1e-10)


class TestAveraging:
    """Averaged data is averaged per measurement, single-shot data is not."""

    @pytest.mark.parametrize("name", list(SCHEDULES))
    def test_one_point_per_measurement(self, dummy_cluster: DummyClusterSetup, name):
        make_schedule, expected_points = SCHEDULES[name]
        schedule = make_schedule()
        schedule.repetitions = 16

        dataset = dummy_cluster.run(schedule).dataset

        assert {
            acq_channel: dataset[acq_channel].size for acq_channel in dataset.data_vars
        } == expected_points

    def test_single_shot_keeps_every_shot(self, dummy_cluster: DummyClusterSetup):
        repetitions, prepared_states = 8, [0, 1]
        schedule = timedomain_schedules.readout_calibration_sched(
            "q0", prepared_states=prepared_states, repetitions=repetitions
        )

        dataset = dummy_cluster.run(schedule).dataset

        assert dataset[0].size == repetitions * len(prepared_states)
        # Repetition-major: all shots of repetition 0, then of repetition 1, ...
        np.testing.assert_array_equal(
            dataset[0]["repetition"].values,
            np.repeat(np.arange(repetitions), len(prepared_states)),
        )

    def test_loop_averages_per_sweep_point(self, dummy_cluster: DummyClusterSetup):
        # superconducting-qubit-tools averages with a LoopOperation per sweep point:
        # every repetition of the loop goes into that point's bin.
        frequencies, loop_repetitions = np.linspace(4.95e9, 5.05e9, 3), 4

        run = dummy_cluster.run(two_tone_with_loop(frequencies, loop_repetitions))

        assert run.dataset[0].size == len(frequencies)
        # Every repetition is still acquired, and averaged into its point.
        acquisitions = run.qbs_timing_table.is_acquisition.sum()
        assert acquisitions == len(frequencies) * loop_repetitions

    def test_conditional_reset_keeps_every_shot(self, dummy_cluster: DummyClusterSetup):
        # The reset's decision and the final readout, both per shot on the qubit's
        # channel, give one value per readout per shot.
        repetitions = 8
        schedule = Schedule("conditional reset single shot", repetitions=repetitions)
        schedule.add(X("q0"))
        schedule.add(
            measurement_factories.conditional_reset(
                "q0", feedback_delay=364e-9, bin_mode=BinMode.APPEND
            )
        )
        schedule.add(
            Measure(
                "q0", acq_protocol="ThresholdedAcquisition", bin_mode=BinMode.APPEND
            )
        )

        dataset = dummy_cluster.run(schedule).dataset

        assert dataset[0].size == 2 * repetitions


class TestDataset:
    """The dataset is labelled the quantify way and quantify can read it."""

    def test_variables_are_named_by_acq_channel(self, dummy_cluster: DummyClusterSetup):
        dataset = dummy_cluster.run(_parallel_measure()).dataset

        assert set(dataset.data_vars) == {0, 1}

    def test_equal_user_coords_are_not_averaged(self, dummy_cluster: DummyClusterSetup):
        # Quantify treats coords as labels; qblox-scheduler would average these two.
        schedule = Schedule("equal coords")
        for _ in range(2):
            schedule.add(Reset("q0"))
            schedule.add(Measure("q0", coords={"amp": 0.1}))

        dataset = dummy_cluster.run(schedule).dataset

        assert dataset[0].size == 2
        np.testing.assert_array_equal(dataset[0]["amp"].values, [0.1, 0.1])

    def test_internal_acq_index_is_not_in_the_dataset(
        self, dummy_cluster: DummyClusterSetup
    ):
        dataset = dummy_cluster.run(_parallel_measure()).dataset

        internal = [
            name
            for name in dataset.coords
            if str(name).startswith("quantify_acq_index")
        ]
        assert not internal

    @pytest.mark.parametrize(
        ("schedule", "protocol"),
        [
            (
                lambda: timedomain_schedules.t1_sched(times=TAUS, qubit="q0"),
                "SSBIntegrationComplex",
            ),
            (
                lambda: trace_schedule(
                    pulse_amp=0.1,
                    pulse_duration=1e-6,
                    pulse_delay=0,
                    frequency=6.5e9,
                    acquisition_delay=ACQ_DELAY,
                    integration_time=1e-6,
                    port="q0:res",
                    clock="q0.ro",
                ),
                "Trace",
            ),
            # Sent to qblox-scheduler under a renamed protocol.
            (
                lambda: _schedule_with(
                    gate_library.Measure("q0", acq_protocol="ThresholdedAcquisition")
                ),
                "ThresholdedAcquisition",
            ),
            (
                lambda: _schedule_with(
                    acquisition_library.NumericalWeightedIntegration(
                        **WEIGHTS, bin_mode=BinMode.AVERAGE, **RO
                    )
                ),
                "NumericalWeightedIntegration",
            ),
        ],
        ids=["integration", "trace", "thresholded", "weighted"],
    )
    def test_acq_protocol_is_the_quantify_protocol(
        self, dummy_cluster: DummyClusterSetup, schedule, protocol
    ):
        dataset = dummy_cluster.run(schedule()).dataset

        assert dataset[0].attrs["acq_protocol"] == protocol

    @pytest.mark.parametrize("batched", [True, False])
    def test_measurement_control_can_read_the_dataset(
        self, dummy_cluster: DummyClusterSetup, batched
    ):
        # ScheduleGettable hands every dataset to this function.
        times = TAUS if batched else TAUS[:1]
        dataset = dummy_cluster.run(
            timedomain_schedules.t1_sched(times=times, qubit="q0")
        ).dataset

        values = MeasurementControl._process_acquired_data(
            dataset, batched=batched, real_imag=True
        )

        assert len(values) == 2  # I and Q
        assert all(np.size(value) == len(times) for value in values)


class TestOperationAcceptance:
    """
    Every quantify operation the backend supports compiles with the HardwareAgent.

    Compilation only: qblox-scheduler compiles down to sequencer programs for the
    dummy cluster, but nothing is uploaded or run.
    """

    @pytest.mark.parametrize("name", list(PULSES))
    def test_pulse_is_accepted(self, dummy_cluster: DummyClusterSetup, name):
        dummy_cluster.compile_with_hardware_agent(_schedule_with(PULSES[name]()))

    @pytest.mark.parametrize("name", list(GATES))
    def test_gate_is_accepted(self, dummy_cluster: DummyClusterSetup, name):
        dummy_cluster.compile_with_hardware_agent(_schedule_with(GATES[name]()))

    @pytest.mark.parametrize("name", list(ACQUISITIONS))
    def test_acquisition_is_accepted(self, dummy_cluster: DummyClusterSetup, name):
        dummy_cluster.compile_with_hardware_agent(_schedule_with(ACQUISITIONS[name]()))

    def test_loop_operation_is_accepted(self, dummy_cluster: DummyClusterSetup):
        body = Schedule("loop body")
        body.add(gate_library.X("q0"))
        body.add(gate_library.Measure("q0"))
        schedule = Schedule("loop")
        schedule.add(LoopOperation(body=body, repetitions=3))

        dummy_cluster.compile_with_hardware_agent(schedule)

    @pytest.mark.parametrize("body_is_schedule", [True, False])
    def test_conditional_operation_is_accepted(
        self, dummy_cluster: DummyClusterSetup, body_is_schedule
    ):
        body = gate_library.X("q0")
        if body_is_schedule:
            body = Schedule("conditional body")
            body.add(gate_library.X("q0"))
        schedule = Schedule("conditional")
        schedule.add(
            gate_library.Measure(
                "q0", acq_protocol="ThresholdedAcquisition", feedback_trigger_label="q0"
            )
        )
        schedule.add(
            ConditionalOperation(body=body, qubit_name="q0", hardware_buffer_time=4e-9),
            rel_time=364e-9,
        )

        dummy_cluster.compile_with_hardware_agent(schedule)

    def test_gate_right_after_conditional_reset_is_accepted(
        self, dummy_cluster: DummyClusterSetup
    ):
        # The conditional X and the next X play on the same port back to back, so
        # the buffer conditional_reset reserves has to cover the end of conditional
        # playback ("Attempting to wait for -4 ns" otherwise).
        schedule = Schedule("conditional reset then X")
        schedule.add(gate_library.ConditionalReset("q0", feedback_delay=364e-9))
        schedule.add(X("q0"))

        dummy_cluster.compile_with_hardware_agent(schedule)
