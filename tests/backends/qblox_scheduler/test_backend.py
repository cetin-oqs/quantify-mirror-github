from __future__ import annotations

from typing import TYPE_CHECKING
import warnings

import numpy as np
import pytest
from qblox_scheduler import Schedule as TimeableSchedule
from qblox_scheduler.operations.control_flow_library import (
    LoopOperation as QBSLoopOperation,
)

from quantify.backends import SerialCompiler
from quantify.backends.circuit_to_device import (
    compile_circuit_to_device_with_config_validation,
)
from quantify.backends.graph_compilation import (
    DeviceCompilationConfig,
    SerialCompilationConfig,
)
from quantify.backends.qblox_scheduler import (
    QbloxSchedulerHardwareCompilationConfig,
    build_timeable_schedule,
    prepare_qblox_scheduler_execution_program,
)
from quantify.backends.qblox_scheduler.backend import (
    _drop_edges_of_dropped_instruments,
    _translate_pulse_info_for_qblox_scheduler,
    _warn_reference_magnitude_ignored,
)
from quantify.compilation import _determine_absolute_timing
from quantify.device_under_test.quantum_device import QuantumDevice
from quantify.enums import SchedulingStrategy
from quantify.operations import ConditionalReset, conditional_reset
from quantify.operations.control_flow_library import (
    ConditionalOperation,
    LoopOperation,
)
from quantify.operations.gate_library import Measure, Reset, Rxy, X
from quantify.operations.operation import Operation
from quantify.operations.pulse_library import (
    DRAGPulse,
    ReferenceMagnitude,
    SquarePulse,
    StaticSettings,
)
from quantify.resources import ClockResource
from quantify.schedules.schedule import Schedule
from quantify.schedules.timedomain_schedules import t1_sched
from tests.fixtures.mock_setup import *  # noqa: F403

if TYPE_CHECKING:
    from tests.backends.qblox_scheduler.conftest import DummyClusterSetup


def _device_compiled(sched: Schedule, mock_setup) -> Schedule:
    """
    Device-compile a gate-level schedule.

    This backend takes a schedule that has already been compiled from gates to
    pulses, so a test that starts from gates has to go through the device layer
    first.
    """
    config = SerialCompilationConfig(
        name="test",
        device_compilation_config=mock_setup["quantum_device"].generate_device_config(),
    )
    return compile_circuit_to_device_with_config_validation(sched, config=config)


def _flattened_abs_times(schedule: Schedule) -> list[float]:
    """
    Absolute start times of every leaf operation in `schedule`.

    The backend flattens a subschedule into its children, so a multiplexed Reset or
    Measure becomes several schedulables. A child's `abs_time` is relative to the
    subschedule that holds it, so the parent's is accumulated into it. qblox-scheduler
    has no ``t0``, so the backend folds an operation's ``t0`` into its start time.
    """
    times: list[float] = []
    for schedulable in schedule.schedulables.values():
        operation = schedule.operations[schedulable["operation_id"]]
        if isinstance(operation, Schedule):
            times.extend(
                schedulable["abs_time"] + inner
                for inner in _flattened_abs_times(operation)
            )
        else:
            infos = operation.data["pulse_info"] + operation.data["acquisition_info"]
            t0 = infos[0].get("t0", 0.0) if infos else 0.0
            times.append(schedulable["abs_time"] + t0)
    return times


# ---------------------------------------------------------------------------
# Integration tests (require qblox-scheduler)
# ---------------------------------------------------------------------------
@pytest.fixture
def _require_qblox_scheduler():
    pytest.importorskip("qblox_scheduler.schedules.schedule")


@pytest.mark.usefixtures("_require_qblox_scheduler")
class TestBuildTimeableSchedule:
    def test_device_layer_timing_reaches_the_timeable_schedule(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        """
        #195: the backend used to drop `abs_time` and copy the schedule's own
        timing constraints across, and whatever consumes them re-derives timing
        under ASAP. An ALAP schedule therefore either failed downstream or
        silently came out ASAP-timed.

        Every flattened schedulable must now carry exactly one constraint,
        measured start to start from a single reference, that reproduces the time
        the device layer worked out. Anything that reads those constraints then
        gets the device layer's timing whichever strategy produced it.

        This checks the constraints the backend emits. It does not drive the
        instrument-coordinator path, which needs a cluster to stand up.
        """
        quantum_device = mock_setup_basic_transmon_with_standard_params[
            "quantum_device"
        ]

        def build():
            sched = Schedule("parallel ramsey")
            sched.add(Reset("q0", "q1"), label="reset")
            sched.add(X("q0"), label="q0_first", ref_op="reset", ref_pt="end")
            sched.add(X("q1"), label="q1_first", ref_op="reset", ref_pt="end")
            sched.add(
                Rxy(theta=90, phi=0, qubit="q0"),
                label="q0_second",
                ref_op="q0_first",
                ref_pt="end",
                rel_time=200e-9,
            )
            sched.add(
                Rxy(theta=90, phi=0, qubit="q1"),
                label="q1_second",
                ref_op="q1_first",
                ref_pt="end",
                rel_time=100e-9,
            )
            sched.add(
                Measure("q0", "q1"), label="measure", ref_op="q0_second", ref_pt="end"
            )
            return sched

        for strategy in (SchedulingStrategy.ASAP, SchedulingStrategy.ALAP):
            quantum_device.scheduling_strategy(strategy)
            compiled = SerialCompiler(name="compiler").compile(
                schedule=build(),
                config=quantum_device.generate_compilation_config(),
            )
            timeable = build_timeable_schedule(compiled)

            constraint_by_key = {}
            for key, schedulable in timeable.schedulables.items():
                constraints = schedulable.data["timing_constraints"]
                assert len(constraints) == 1, (
                    f"expected one constraint per schedulable under {strategy}, "
                    f"got {len(constraints)}"
                )
                (constraint,) = constraints
                assert constraint.ref_pt == "start"
                assert constraint.ref_pt_new == "start"
                constraint_by_key[key] = constraint

            # Exactly one root, and every other schedulable measured from it.
            roots = [
                key
                for key, constraint in constraint_by_key.items()
                if constraint.ref_schedulable is None
            ]
            assert len(roots) == 1, f"expected one root under {strategy}, got {roots}"
            (root,) = roots
            assert all(
                constraint.ref_schedulable in (None, root)
                for constraint in constraint_by_key.values()
            )

            # Reconstructing from the constraints reproduces the device layer.
            rebuilt = sorted(
                constraint.rel_time for constraint in constraint_by_key.values()
            )
            device_layer_times = _flattened_abs_times(compiled)
            earliest = min(device_layer_times)
            device_layer = sorted(time - earliest for time in device_layer_times)
            assert rebuilt == pytest.approx(device_layer), (
                f"timing disagrees between the two layers under {strategy}"
            )

    def test_center_reference_to_a_multiplexed_operation_is_timed(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        """
        #194: `ref_pt="center"` against a multiplexed operation used to fail. The
        backend flattens `Reset("q0", "q1")` into its children, and no single child
        sits at the centre of the whole subschedule, so the centre could not be
        expressed as a reference to one of them.

        Handing the device layer's times over removes the question: the centre is
        already accounted for in `abs_time` before the backend sees the schedule.
        """
        config = SerialCompilationConfig(
            name="test",
            device_compilation_config=mock_setup_basic_transmon_with_standard_params[
                "quantum_device"
            ].generate_device_config(),
        )
        sched = Schedule("center reference")
        reset = sched.add(Reset("q0", "q1"), label="reset")
        sched.add(X("q0"), label="x", ref_op=reset, ref_pt="center", rel_time=0)

        compiled = SerialCompiler(name="compiler").compile(sched, config=config)
        timeable = build_timeable_schedule(compiled)

        emitted = sorted(
            schedulable.data["timing_constraints"][0].rel_time
            for schedulable in timeable.schedulables.values()
        )

        # The reset lasts 200 us and flattens into one operation per device
        # element, both at its start. `X` sits at the centre, not at either edge.
        assert emitted == pytest.approx([0.0, 0.0, 100e-6])

        # And that is the device layer's own answer, not a second derivation.
        device_layer_times = _flattened_abs_times(compiled)
        earliest = min(device_layer_times)
        assert emitted == pytest.approx(
            sorted(time - earliest for time in device_layer_times)
        )

    def test_alap_plain_pulses_reference_one_anchor(self):
        # Regression: under ALAP, quantify leaves the last schedulable's
        # ref_schedulable as None. Copying that straight into the
        # qblox-scheduler schedule let qblox-scheduler's own default-filling
        # (which points an empty reference at the *previous* schedulable)
        # fill it in with a schedulable that already referenced it, so two
        # schedulables ended up referencing each other and qblox-scheduler
        # raised "not a Directed Acyclic Graph" once it recompiled the
        # timing. Every schedulable but one must now reference the same
        # anchor, with an explicit rel_time, leaving nothing for a later
        # default to disagree with.

        quantum_device = QuantumDevice("test_device")
        quantum_device.scheduling_strategy(SchedulingStrategy.ALAP)

        sched = Schedule("test")
        sched.add(
            SquarePulse(amp=0.1, duration=40e-9, port="q0:res", clock="cl0.baseband")
        )
        sched.add(
            SquarePulse(amp=0.1, duration=60e-9, port="q0:res", clock="cl0.baseband")
        )
        sched.add(
            SquarePulse(amp=0.1, duration=80e-9, port="q0:res", clock="cl0.baseband")
        )

        config = quantum_device.generate_compilation_config()
        compiled = _determine_absolute_timing(
            sched, time_unit="physical", config=config
        )
        compiled_abs_times = [s["abs_time"] for s in compiled.schedulables.values()]

        result = build_timeable_schedule(compiled)

        schedulables = list(result.data["schedulables"].values())
        refs = [s["timing_constraints"][0].ref_schedulable for s in schedulables]

        # One anchor, and every other schedulable references that *same*
        # anchor - not a chain of different targets, which is what let
        # qblox-scheduler's own default recreate a two-way reference.
        assert refs.count(None) == 1
        assert len({ref for ref in refs if ref is not None}) == 1

        anchor_abs_time = compiled_abs_times[refs.index(None)]
        for position, (schedulable, ref) in enumerate(zip(schedulables, refs)):
            if ref is None:
                continue
            timing_constraint = schedulable["timing_constraints"][0]
            assert timing_constraint.ref_pt == "start"
            assert timing_constraint.ref_pt_new == "start"
            assert timing_constraint.rel_time == pytest.approx(
                compiled_abs_times[position] - anchor_abs_time
            )

    def test_alap_single_qubit_measure_references_one_anchor(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        # Same regression as test_alap_plain_pulses_reference_one_anchor, but
        # for the flattened Measure sub-schedule: quantify leaves *both* the
        # flattened Measure's last inner schedulable and the top-level X
        # with no reference, so two schedulables used to need qblox-scheduler
        # to fill in a default, not just one.

        mock_setup = mock_setup_basic_transmon_with_standard_params
        mock_setup["quantum_device"].scheduling_strategy(SchedulingStrategy.ALAP)
        config = SerialCompilationConfig(
            name="test",
            device_compilation_config=mock_setup[
                "quantum_device"
            ].generate_device_config(),
        )

        sched = Schedule("test")
        sched.add(Measure("q0", acq_index=0))
        sched.add(X("q0"))
        compiled = _determine_absolute_timing(
            compile_circuit_to_device_with_config_validation(sched, config=config),
            time_unit="physical",
            config=config,
        )

        result = build_timeable_schedule(compiled)

        refs = [
            s["timing_constraints"][0].ref_schedulable
            for s in result.data["schedulables"].values()
        ]
        assert refs.count(None) == 1
        assert len({ref for ref in refs if ref is not None}) == 1

    def test_alap_multiplexed_measure_references_one_anchor(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        # Same regression again, for a multiplexed Measure: flattening two
        # qubits' simultaneous readout leaves even more of the flattened
        # schedulables without a reference than the single-qubit case.

        mock_setup = mock_setup_basic_transmon_with_standard_params
        mock_setup["quantum_device"].scheduling_strategy(SchedulingStrategy.ALAP)
        config = SerialCompilationConfig(
            name="test",
            device_compilation_config=mock_setup[
                "quantum_device"
            ].generate_device_config(),
        )

        sched = Schedule("test")
        sched.add(Measure("q0", "q1", acq_index=0))
        sched.add(X("q0"))
        compiled = _determine_absolute_timing(
            compile_circuit_to_device_with_config_validation(sched, config=config),
            time_unit="physical",
            config=config,
        )

        result = build_timeable_schedule(compiled)

        refs = [
            s["timing_constraints"][0].ref_schedulable
            for s in result.data["schedulables"].values()
        ]
        assert refs.count(None) == 1
        assert len({ref for ref in refs if ref is not None}) == 1

    def test_returns_timeable_schedule(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        sched = Schedule("test")
        sched.add(Reset("q0"))

        result = build_timeable_schedule(
            _device_compiled(sched, mock_setup_basic_transmon_with_standard_params)
        )

        assert isinstance(result, TimeableSchedule)

    def test_flattens_measure_subschedule(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        sched = Schedule("test")
        sched.add(Reset("q0"))
        sched.add(Measure("q0", acq_index=0))

        result = build_timeable_schedule(
            _device_compiled(sched, mock_setup_basic_transmon_with_standard_params)
        )

        # Measure compiles to a sub-schedule with inner operations.
        # All should be flattened to top level.
        assert len(result.operations) >= 2

    def test_multi_qubit_reset_builds_one_pulse_per_operation(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        # Regression: a two-qubit Reset used to device-compile into a single
        # operation holding one idle pulse per qubit, which QBS rejects (it allows
        # only one pulse per operation). It must instead become one idle-pulse
        # operation per qubit so each has a single pulse_info entry.

        device_config = mock_setup_basic_transmon_with_standard_params[
            "quantum_device"
        ].generate_device_config()

        sched = Schedule("test")
        sched.add(Reset("q0", "q1"))
        compiled = compile_circuit_to_device_with_config_validation(
            sched,
            config=SerialCompilationConfig(
                name="test",
                device_compilation_config=device_config,
            ),
        )

        result = build_timeable_schedule(compiled)

        # Two separate idle-pulse instances (one per qubit), not one merged
        # operation carrying two pulses. Identical idle pulses deduplicate to a
        # single operation, so assert on the schedulables (instances).
        assert len(result.schedulables) == 2
        for op in result.operations.values():
            pulse_info = op.data.get("pulse_info")
            if pulse_info:
                # QBS stores a single pulse dict per operation, never a list.
                assert isinstance(pulse_info, dict)

    def test_multi_qubit_measure_resolves_ref_schedulables(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        # Regression: a multiplexed Measure compiles to per-qubit sub-schedules
        # that reference one another. Flattening used to leave a dangling
        # ref_schedulable, so build_timeable_schedule raised
        # "ValueError: '<uuid>' is not in list". Each qubit's acquisition must
        # survive as its own single-entry operation.

        device_config = mock_setup_basic_transmon_with_standard_params[
            "quantum_device"
        ].generate_device_config()

        sched = Schedule("test")
        sched.add(Measure("q0", "q1", acq_index=0))
        compiled = compile_circuit_to_device_with_config_validation(
            sched,
            config=SerialCompilationConfig(
                name="test",
                device_compilation_config=device_config,
            ),
        )

        result = build_timeable_schedule(compiled)

        acquisitions = [
            op for op in result.operations.values() if op.data.get("acquisition_info")
        ]
        assert len(acquisitions) == 2
        for op in acquisitions:
            # QBS stores a single acquisition dict per operation, never a list.
            assert isinstance(op.data["acquisition_info"], dict)

    def test_translates_loop_operation_to_qblox_loop(self):
        # Regression: a LoopOperation previously fell through to an empty
        # operation with no gate_info, which later crashed the qblox
        # circuit-to-device pass with KeyError 'device_elements'.

        body = Schedule("loop-body")
        body.add(SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01"))

        sched = Schedule("with-loop")
        sched.add(LoopOperation(body=body, repetitions=5))

        result = build_timeable_schedule(sched)

        loop_ops = [
            op for op in result.operations.values() if isinstance(op, QBSLoopOperation)
        ]
        assert len(loop_ops) == 1
        assert loop_ops[0].repetitions == 5
        assert len(loop_ops[0].body.operations) >= 1

    def test_preserves_wf_func_strings(self):
        sched = Schedule("test")
        op = Operation("drag")
        op.data["pulse_info"] = [
            {
                "wf_func": "quantify.waveforms.drag",
                "G_amp": 0.25,
                "D_amp": -0.04,
                "duration": 20e-9,
                "nr_sigma": 4,
                "clock": "q0.01",
                "port": "q0:mw",
                "t0": 0,
            }
        ]
        op.data["acquisition_info"] = []
        sched.add(op)

        result = build_timeable_schedule(sched)

        qbs_op = list(result.operations.values())[0]
        assert qbs_op.data["pulse_info"]["wf_func"] == "quantify.waveforms.drag"

    def test_translates_square_pulse_for_awg_offset_compilation(self):
        sched = Schedule("test")
        sched.add(SquarePulse(amp=0.5, duration=200e-6, port="q0:mw", clock="q0.01"))

        result = build_timeable_schedule(sched)

        qbs_op = list(result.operations.values())[0]
        pulse_info = qbs_op.data["pulse_info"]
        assert pulse_info["wf_func"] == "qblox_scheduler.waveforms.square"
        assert pulse_info["amplitude"] == 0.5
        assert "amp" not in pulse_info

    @staticmethod
    def _square_pulse_info(**extra):
        # e.g. a downstream subclass of SquarePulse adding its own extra fields.
        return {
            "wf_func": "quantify.waveforms.square",
            "amp": 0.5,
            "duration": 200e-6,
            "port": "q0:mw",
            "clock": "q0.01",
            **extra,
        }

    def test_translate_pulse_info_drops_zero_phase_silently(self):
        pulse_info = self._square_pulse_info(phase=0)

        with warnings.catch_warnings():
            warnings.simplefilter("error")
            translated = _translate_pulse_info_for_qblox_scheduler(pulse_info)

        assert translated["wf_func"] == "qblox_scheduler.waveforms.square"
        assert translated["amplitude"] == 0.5
        assert "phase" not in translated

    def test_translate_pulse_info_warns_and_drops_nonzero_phase(self):
        pulse_info = self._square_pulse_info(phase=45)

        with pytest.warns(RuntimeWarning, match="'phase'"):
            translated = _translate_pulse_info_for_qblox_scheduler(pulse_info)

        assert translated["amplitude"] == 0.5
        assert "phase" not in translated

    def test_translate_pulse_info_warns_and_drops_unrecognized_keys(self):
        pulse_info = self._square_pulse_info(phase=0, my_extra_field=1)

        with pytest.warns(RuntimeWarning, match="'my_extra_field'") as record:
            translated = _translate_pulse_info_for_qblox_scheduler(pulse_info)

        assert "'phase'" not in str(record[0].message)
        assert translated["amplitude"] == 0.5
        assert "my_extra_field" not in translated

    def test_reference_magnitude_is_dropped_with_one_warning(self):
        # qblox-scheduler ignores reference magnitudes (b6) or rejects them (>= 1.0).
        # A schedule can hold many pulses, so the warning is given only once.
        _warn_reference_magnitude_ignored.cache_clear()
        reference_magnitude = ReferenceMagnitude(-10, "dBm")
        sched = Schedule("test")
        for _ in range(3):
            sched.add(
                DRAGPulse(
                    G_amp=0.1,
                    D_amp=0,
                    phase=0,
                    duration=20e-9,
                    port="q0:mw",
                    clock="q0.01",
                    reference_magnitude=reference_magnitude,
                )
            )
        sched.add(
            SquarePulse(
                amp=0.1,
                duration=1e-6,
                port="q0:res",
                clock="q0.ro",
                reference_magnitude=reference_magnitude,
            )
        )

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = build_timeable_schedule(sched)
            build_timeable_schedule(sched)

        assert len([w for w in caught if "reference_magnitude" in str(w.message)]) == 1
        for op in result.operations.values():
            assert "reference_magnitude" not in op.data["pulse_info"]

    def test_unset_reference_magnitude_is_dropped_silently(self):
        _warn_reference_magnitude_ignored.cache_clear()
        sched = Schedule("test")
        sched.add(SquarePulse(amp=0.1, duration=1e-6, port="q0:res", clock="q0.ro"))

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = build_timeable_schedule(sched)

        assert not [w for w in caught if "reference_magnitude" in str(w.message)]
        (op,) = result.operations.values()
        assert "reference_magnitude" not in op.data["pulse_info"]

    def test_translate_pulse_info_passes_through_unknown_wf_func(self):
        pulse_info = {"wf_func": "quantify.waveforms.drag", "G_amp": 0.25}

        assert _translate_pulse_info_for_qblox_scheduler(pulse_info) is pulse_info

    def test_resources_are_plain_dicts(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        sched = Schedule("test")
        sched.add_resource(ClockResource("q0.01", 6e9))
        sched.add(Reset("q0"))

        result = build_timeable_schedule(
            _device_compiled(sched, mock_setup_basic_transmon_with_standard_params)
        )
        assert isinstance(result.data["resource_dict"], dict)

    def test_config_accepts_standard_hardware_fields(self):
        config = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                "config_type": "quantify.backends.qblox_scheduler"
                ".QbloxSchedulerHardwareCompilationConfig",
                "hardware_description": {
                    "cluster0": {
                        "instrument_type": "Cluster",
                        "ref": "internal",
                    },
                    "cluster1": {
                        "instrument_type": "Cluster",
                        "ref": "internal",
                    },
                },
                "hardware_options": {},
                "connectivity": {"graph": []},
            }
        )
        assert "cluster0" in config.hardware_description
        assert "cluster1" in config.hardware_description

    def test_config_accepts_qblox_specific_hardware_options(self):
        config = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                "config_type": "quantify.backends.qblox_scheduler"
                ".QbloxSchedulerHardwareCompilationConfig",
                "hardware_description": {
                    "cluster0": {
                        "instrument_type": "Cluster",
                        "ref": "internal",
                    }
                },
                "hardware_options": {
                    "mixer_corrections": {
                        "q0:res-q0.ro": {
                            "auto_lo_cal": "on_lo_interm_freq_change",
                            "auto_sideband_cal": "on_interm_freq_change",
                        }
                    },
                    "modulation_frequencies": {"q0:res-q0.ro": {"interm_freq": 50e6}},
                },
                "connectivity": {"graph": []},
            }
        )
        hardware_options = config.hardware_options.model_dump(exclude_none=True)
        assert "mixer_corrections" in hardware_options
        assert "modulation_frequencies" in hardware_options

    def test_prepare_stores_timeable_schedule_in_compiled_instructions(self):
        # Pulse level, because compiling with only a hardware configuration does
        # not expand gates, and this checks the plumbing rather than the gates.
        sched = Schedule("test")
        sched.add(SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01"))

        hw_cfg = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                "config_type": "quantify.backends.qblox_scheduler"
                ".QbloxSchedulerHardwareCompilationConfig",
                "hardware_description": {},
                "hardware_options": {},
                "connectivity": {"graph": []},
            }
        )
        config = SerialCompilationConfig(
            name="test-config",
            hardware_compilation_config=hw_cfg,
        )

        result = prepare_qblox_scheduler_execution_program(sched, config)

        program = result["compiled_instructions"]["qblox_scheduler"]
        assert isinstance(program, dict)
        assert isinstance(program["timeable_schedule"], TimeableSchedule)
        assert (
            program["hardware_configuration"]["config_type"]
            == "QbloxHardwareCompilationConfig"
        )

    def test_prepare_drops_non_qblox_hardware_description_entries_at_debug(
        self, caplog
    ):
        # Pulse level, because compiling with only a hardware configuration does
        # not expand gates, and this checks the plumbing rather than the gates.
        sched = Schedule("test")
        sched.add(SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01"))

        hw_cfg = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                "config_type": "quantify.backends.qblox_scheduler"
                ".QbloxSchedulerHardwareCompilationConfig",
                "hardware_description": {
                    "cluster0": {
                        "instrument_type": "Cluster",
                        "ref": "internal",
                    },
                    # Not a Qblox instrument, as in a hybrid setup with e.g. a VNA
                    "test_device": {"instrument_type": "NotACluster"},
                },
                "hardware_options": {},
                "connectivity": {"graph": []},
            }
        )
        config = SerialCompilationConfig(
            name="test-config",
            hardware_compilation_config=hw_cfg,
        )

        with caplog.at_level("DEBUG"):
            result = prepare_qblox_scheduler_execution_program(sched, config)

        hd = result["compiled_instructions"]["qblox_scheduler"][
            "hardware_configuration"
        ]["hardware_description"]

        assert "cluster0" in hd
        assert "test_device" not in hd
        records = [rec for rec in caplog.records if "'test_device'" in rec.message]
        assert records
        assert {rec.levelname for rec in records} == {"DEBUG"}

    def test_prepare_warns_for_invalid_qblox_hardware_description_entry(self, caplog):
        sched = Schedule("test")
        sched.add(SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01"))

        hw_cfg = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                "config_type": "quantify.backends.qblox_scheduler"
                ".QbloxSchedulerHardwareCompilationConfig",
                "hardware_description": {
                    # A Qblox instrument, but "ref" is missing
                    "cluster0": {"instrument_type": "Cluster"},
                },
                "hardware_options": {},
                "connectivity": {"graph": []},
            }
        )
        config = SerialCompilationConfig(
            name="test-config",
            hardware_compilation_config=hw_cfg,
        )

        with caplog.at_level("DEBUG"):
            prepare_qblox_scheduler_execution_program(sched, config)

        warnings_ = [rec for rec in caplog.records if rec.levelname == "WARNING"]
        assert any(
            "'cluster0'" in rec.message
            and "not valid as per QbloxHardwareDescription" in rec.message
            for rec in warnings_
        )

    def test_prepare_drops_connectivity_of_dropped_instruments(self):
        from qblox_scheduler.backends.qblox_backend import (  # noqa: PLC0415
            QbloxHardwareCompilationConfig,
        )

        sched = Schedule("test")
        sched.add(SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01"))

        hw_cfg = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                "config_type": "quantify.backends.qblox_scheduler"
                ".QbloxSchedulerHardwareCompilationConfig",
                "hardware_description": {
                    "cluster0": {
                        "instrument_type": "Cluster",
                        "ref": "internal",
                        "modules": {"2": {"instrument_type": "QCM"}},
                    },
                    "meter": {"instrument_type": "CurrentMeter"},
                },
                "hardware_options": {},
                "connectivity": {
                    "graph": [
                        ["cluster0.module2.real_output_0", "q0:mw"],
                        ["meter.ch1", "L1:I"],
                    ]
                },
            }
        )
        config = SerialCompilationConfig(
            name="test-config",
            hardware_compilation_config=hw_cfg,
        )

        result = prepare_qblox_scheduler_execution_program(sched, config)

        hardware_configuration = result["compiled_instructions"]["qblox_scheduler"][
            "hardware_configuration"
        ]
        assert hardware_configuration["connectivity"]["graph"] == [
            ["cluster0.module2.real_output_0", "q0:mw"]
        ]
        QbloxHardwareCompilationConfig.model_validate(hardware_configuration)

    def test_prepare_keeps_connectivity_of_invalid_qblox_instruments(self):
        from qblox_scheduler.backends.qblox_backend import (  # noqa: PLC0415
            QbloxHardwareCompilationConfig,
        )

        sched = Schedule("test")
        sched.add(SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01"))
        hw_cfg = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                "config_type": "quantify.backends.qblox_scheduler"
                ".QbloxSchedulerHardwareCompilationConfig",
                "hardware_description": {
                    "cluster0": {"instrument_type": "Cluster"},
                },
                "hardware_options": {},
                "connectivity": {
                    "graph": [["cluster0.module2.real_output_0", "q0:mw"]]
                },
            }
        )
        config = SerialCompilationConfig(
            name="test-config",
            hardware_compilation_config=hw_cfg,
        )

        result = prepare_qblox_scheduler_execution_program(sched, config)

        hardware_configuration = result["compiled_instructions"]["qblox_scheduler"][
            "hardware_configuration"
        ]
        assert hardware_configuration["hardware_description"] == {}
        assert hardware_configuration["connectivity"]["graph"] == [
            ["cluster0.module2.real_output_0", "q0:mw"]
        ]
        with pytest.raises(ValueError, match="Instrument 'cluster0' not found"):
            QbloxHardwareCompilationConfig.model_validate(hardware_configuration)

    @pytest.mark.parametrize(
        "operations",
        [
            [StaticSettings("L1:I", {"acq_channel": 0})],
            [
                SquarePulse(
                    amp=0.1, duration=100e-9, port="q0:mw", clock="cl0.baseband"
                ),
                StaticSettings("L1:I", {"acq_channel": 0}),
            ],
        ],
        ids=["lead_only", "mixed"],
    )
    def test_static_settings_reach_qblox_scheduler(self, operations):
        from qblox_scheduler.backends.qblox_backend import (  # noqa: PLC0415
            QbloxHardwareCompilationConfig,
        )

        sched = Schedule("static settings")
        for operation in operations:
            sched.add(operation)
        hw_cfg = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                "config_type": "quantify.backends.qblox_scheduler"
                ".QbloxSchedulerHardwareCompilationConfig",
                "hardware_description": {
                    "cluster0": {
                        "instrument_type": "Cluster",
                        "ref": "internal",
                        "modules": {"2": {"instrument_type": "QCM"}},
                    },
                    "meter": {"instrument_type": "CurrentMeter"},
                },
                "hardware_options": {},
                "connectivity": {
                    "graph": [
                        ["cluster0.module2.real_output_0", "q0:mw"],
                        ["meter.ch1", "L1:I"],
                    ]
                },
            }
        )
        config = SerialCompilationConfig(
            name="test-config",
            device_compilation_config=DeviceCompilationConfig(
                elements={}, clocks={}, edges={}
            ),
            hardware_compilation_config=hw_cfg,
        )

        compiled = SerialCompiler(name="compiler").compile(sched, config=config)

        assert compiled["compiled_settings"] == {"meter": {"ch1": {"acq_channel": 0}}}
        program = compiled["compiled_instructions"]["qblox_scheduler"]
        assert isinstance(program["timeable_schedule"], TimeableSchedule)
        QbloxHardwareCompilationConfig.model_validate(program["hardware_configuration"])

    def test_drop_edges_keeps_instruments_that_were_not_dropped(self):
        hardware_configuration = {
            "connectivity": {
                "graph": [
                    ["cluster9.module2.real_output_0", "q0:mw"],
                    ["meter.ch1", "L1:I"],
                ]
            }
        }

        _drop_edges_of_dropped_instruments(hardware_configuration, {"meter"})

        assert hardware_configuration["connectivity"]["graph"] == [
            ["cluster9.module2.real_output_0", "q0:mw"]
        ]

    def test_default_timing_preserved(self):
        """
        Three back-to-back pulses with no explicit timing. The backend hands the
        times over rather than the schedule's own constraints, so each schedulable
        carries one constraint measured from the earliest one, and those offsets
        have to reproduce the back-to-back layout.
        """
        sched = Schedule("default-timing")
        for _ in range(3):
            sched.add(SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01"))

        timeable_schedule = build_timeable_schedule(sched)

        offsets = []
        for schedulable in timeable_schedule.schedulables.values():
            (timing_constraint,) = schedulable.data["timing_constraints"]
            assert timing_constraint.ref_pt == "start"
            assert timing_constraint.ref_pt_new == "start"
            offsets.append(timing_constraint.rel_time)

        assert sorted(offsets) == pytest.approx([0.0, 20e-9, 40e-9])

    def test_rel_time_and_ref_pt_forwarded(self):
        sched = Schedule("rel-time")
        first_schedulable = sched.add(
            SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01")
        )
        sched.add(
            SquarePulse(amp=0.2, duration=40e-9, port="q0:mw", clock="q0.01"),
            rel_time=100e-9,
            ref_pt="start",
            ref_op=first_schedulable,
        )

        timeable_schedule = build_timeable_schedule(sched)

        schedulables = list(timeable_schedule.schedulables.values())
        (second_timing_constraint,) = schedulables[1].data["timing_constraints"]
        assert second_timing_constraint.rel_time == 100e-9
        assert second_timing_constraint.ref_pt == "start"

    def test_t1_round_trip_preserves_taus(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        """
        Each tau has to survive into the timeable schedule. It is no longer a
        `rel_time` on one constraint, because the backend hands the times over, so
        it shows up as the gap between the pi pulse and the measurement that
        follows it.
        """
        times = np.array([0.0, 1e-6, 5e-6])
        sched = t1_sched(times=times, qubit="q0", repetitions=1)

        timeable_schedule = build_timeable_schedule(
            _device_compiled(sched, mock_setup_basic_transmon_with_standard_params)
        )

        offsets = sorted(
            schedulable.data["timing_constraints"][0].rel_time
            for schedulable in timeable_schedule.schedulables.values()
        )
        gaps = np.diff(offsets)
        for tau in times:
            if tau == 0.0:
                continue
            assert np.isclose(gaps, tau).any(), (
                f"tau {tau} is not a gap between consecutive times {offsets}"
            )

    def test_multiple_pulses_raises_with_operation_name(self):
        sched = Schedule("test")
        op = Operation("drag")
        op.data["pulse_info"] = [
            {
                "wf_func": "quantify.waveforms.drag",
                "duration": 20e-9,
                "clock": "q0.01",
                "port": "q0:mw",
                "t0": 0,
            },
            {
                "wf_func": "quantify.waveforms.drag",
                "duration": 20e-9,
                "clock": "q0.01",
                "port": "q0:mw",
                "t0": 20e-9,
            },
        ]
        op.data["acquisition_info"] = []
        sched.add(op)

        with pytest.raises(ValueError, match="'drag' contains 2 pulses"):
            build_timeable_schedule(sched)

    def test_multiple_acquisitions_raises_with_operation_name(self):
        sched = Schedule("test")
        op = Operation("acquisition")
        op.data["acquisition_info"] = [
            {
                "wf_func": "quantify.waveforms.drag",
                "duration": 20e-9,
                "clock": "q0.01",
                "port": "q0:mw",
                "t0": 0,
                "acq_channel": 0,
                "protocol": "SSBIntegrationComplex",
                "bin_mode": "average",
                "acq_index": None,
                "coords": None,
            },
            {
                "wf_func": "quantify.waveforms.drag",
                "duration": 20e-9,
                "clock": "q0.01",
                "port": "q0:mw",
                "t0": 20e-9,
                "acq_channel": 0,
                "protocol": "SSBIntegrationComplex",
                "bin_mode": "average",
                "acq_index": None,
                "coords": None,
            },
        ]
        op.data["pulse_info"] = []
        sched.add(op)

        with pytest.raises(ValueError, match="'acquisition' contains 2 acquisitions"):
            build_timeable_schedule(sched)

    def test_conditional_reset_translates_to_conditional_operation(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        from qblox_scheduler.operations.control_flow_library import (
            ConditionalOperation as QBSConditionalOperation,
        )

        sched = Schedule("test")
        sched.add(conditional_reset("q0", feedback_delay=364e-9))

        result = build_timeable_schedule(
            _device_compiled(sched, mock_setup_basic_transmon_with_standard_params)
        )

        conditional_ops = [
            op
            for op in result.operations.values()
            if isinstance(op, QBSConditionalOperation)
        ]
        assert len(conditional_ops) == 1

    def test_conditional_operation_keeps_quantify_duration(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        # qblox-scheduler's ConditionalOperation has its own default hardware buffer.
        # If the backend dropped quantify's value, the operation would not last as
        # long as the slot quantify timed it in; a longer one overlaps whatever
        # follows on the same port ("Attempting to wait for -4 ns").
        from qblox_scheduler.operations.control_flow_library import (
            ConditionalOperation as QBSConditionalOperation,
        )

        sched = Schedule("test")
        sched.add(Measure("q0", acq_protocol="ThresholdedAcquisition"))
        sched.add(
            ConditionalOperation(
                body=X("q0"), qubit_name="q0", hardware_buffer_time=8e-9
            ),
            rel_time=364e-9,
        )
        compiled = _device_compiled(
            sched, mock_setup_basic_transmon_with_standard_params
        )

        (quantify_conditional,) = [
            op
            for op in compiled.operations.values()
            if isinstance(op, ConditionalOperation)
        ]
        (qbs_conditional,) = [
            op
            for op in build_timeable_schedule(compiled).operations.values()
            if isinstance(op, QBSConditionalOperation)
        ]
        assert qbs_conditional.duration == pytest.approx(quantify_conditional.duration)

    def test_conditional_operation_buffer_below_qbs_minimum_raises(
        self, mock_setup_basic_transmon_with_standard_params
    ):
        # qblox-scheduler needs 4 ns after a conditional body to end conditional
        # playback; quantify's default of 0 fails deep inside its compilation.
        sched = Schedule("test")
        sched.add(Measure("q0", acq_protocol="ThresholdedAcquisition"))
        sched.add(ConditionalOperation(body=X("q0"), qubit_name="q0"), rel_time=364e-9)
        compiled = _device_compiled(
            sched, mock_setup_basic_transmon_with_standard_params
        )

        with pytest.raises(ValueError, match="hardware_buffer_time"):
            build_timeable_schedule(compiled)

    def test_conditional_reset_gate_matches_function_output(
        self, dummy_cluster: DummyClusterSetup
    ):
        # ConditionalReset (the gate class) and conditional_reset() (the factory
        # function it's wired to via the device config) must compile identically.
        sched_gate = Schedule("gate", repetitions=1)
        sched_gate.add(ConditionalReset("q0", feedback_delay=364e-9))
        compiled_gate = dummy_cluster.compile(sched_gate)

        sched_func = Schedule("func", repetitions=1)
        sched_func.add(conditional_reset("q0", feedback_delay=364e-9))
        compiled_func = dummy_cluster.compile(sched_func)

        assert compiled_gate.get_schedule_duration() == pytest.approx(
            compiled_func.get_schedule_duration()
        )

    def test_conditional_reset_followed_by_measure_compiles(
        self, dummy_cluster: DummyClusterSetup
    ):
        # Regression test: a subschedule-producing operation (conditional_reset)
        # immediately followed by another one (Measure, which also expands into a
        # sub-schedule during device compilation) used to leave the second
        # operation's first child pointing at conditional_reset's vanished
        # top-level schedulable id, raising "ValueError: '<uuid>' is not in list".
        # The backend now hands absolute times to qblox-scheduler instead of
        # copying timing constraints across, which rules this out.
        sched = Schedule("test", repetitions=1)
        sched.add(Reset("q0"))
        sched.add(X("q0"))
        sched.add(conditional_reset("q0", feedback_delay=364e-9))
        sched.add(Measure("q0", acq_channel=1, acq_protocol="SSBIntegrationComplex"))

        compiled = dummy_cluster.compile(sched)  # must not raise

        timeable_schedule = compiled["compiled_instructions"]["qblox_scheduler"][
            "timeable_schedule"
        ]
        assert len(timeable_schedule.operations) == 7

    def test_unknown_control_flow_operation_raises(self):
        # An operation with control_flow_info but a name that isn't
        # LoopOperation or ConditionalOperation must fail loudly instead of
        # silently falling through to the plain-operation branch (which would
        # discard control_flow_info and later crash confusingly, elsewhere,
        # with KeyError 'device_elements').
        fake_control_flow_op = Operation("FakeControlFlow")
        fake_control_flow_op.data["control_flow_info"] = {"body": Reset("q0")}

        sched = Schedule("test")
        # Already timed, so the backend doesn't try to time an operation that has no
        # pulse to take a duration from.
        sched.add(fake_control_flow_op)["abs_time"] = 0.0

        with pytest.raises(NotImplementedError, match="not supported"):
            build_timeable_schedule(sched)
