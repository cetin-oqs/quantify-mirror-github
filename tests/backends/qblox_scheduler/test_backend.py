from __future__ import annotations

import numpy as np
import pytest

from quantify.backends.graph_compilation import SerialCompilationConfig
from quantify.backends.qblox_scheduler import (
    QbloxSchedulerHardwareCompilationConfig,
    build_timeable_schedule,
    prepare_qblox_scheduler_execution_program,
)
from quantify.device_under_test.quantum_device import QuantumDevice
from quantify.device_under_test.transmon_element import BasicTransmonElement
from quantify.operations.gate_library import Measure, Reset
from quantify.operations.operation import Operation
from quantify.operations.pulse_library import SquarePulse
from quantify.resources import ClockResource
from quantify.schedules.schedule import Schedule
from quantify.schedules.timedomain_schedules import t1_sched

# ---------------------------------------------------------------------------
# Integration tests (require qblox-scheduler)
# ---------------------------------------------------------------------------


@pytest.fixture
def _require_qblox_scheduler():
    pytest.importorskip("qblox_scheduler.schedules.schedule")


@pytest.mark.usefixtures("_require_qblox_scheduler")
class TestBuildTimeableSchedule:
    def test_returns_timeable_schedule(self):
        from qblox_scheduler import Schedule as TimeableSchedule

        sched = Schedule("test")
        sched.add(Reset("q0"))

        result = build_timeable_schedule(sched)

        assert isinstance(result, TimeableSchedule)

    def test_flattens_measure_subschedule(self):
        sched = Schedule("test")
        sched.add(Reset("q0"))
        sched.add(Measure("q0", acq_index=0))

        result = build_timeable_schedule(sched)

        # Measure compiles to a sub-schedule with inner operations.
        # All should be flattened to top level.
        assert len(result.operations) >= 2

    def test_translates_loop_operation_to_qblox_loop(self):
        # Regression: a LoopOperation previously fell through to an empty
        # operation with no gate_info, which later crashed the qblox
        # circuit-to-device pass with KeyError 'device_elements'.
        from qblox_scheduler.operations.control_flow_library import (
            LoopOperation as QBSLoopOperation,
        )

        from quantify.operations.control_flow_library import LoopOperation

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

    def test_resources_are_plain_dicts(self):
        sched = Schedule("test")
        sched.add_resource(ClockResource("q0.01", 6e9))
        sched.add(Reset("q0"))

        result = build_timeable_schedule(sched)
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
        from qblox_scheduler import Schedule as TimeableSchedule

        sched = Schedule("test")
        sched.add(Reset("q0"))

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

    def test_prepare_drops_invalid_hardware_description_entries(self, caplog):
        sched = Schedule("test")
        sched.add(Reset("q0"))

        hw_cfg = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                "config_type": "quantify.backends.qblox_scheduler"
                ".QbloxSchedulerHardwareCompilationConfig",
                "hardware_description": {
                    "cluster0": {
                        "instrument_type": "Cluster",
                        "ref": "internal",
                    },
                    # Invalid for QbloxHardwareDescription: missing instrument_type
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

        with caplog.at_level("WARNING"):
            result = prepare_qblox_scheduler_execution_program(sched, config)

        hd = result["compiled_instructions"]["qblox_scheduler"][
            "hardware_configuration"
        ]["hardware_description"]

        assert "cluster0" in hd
        assert "test_device" not in hd
        assert any(
            "not valid as per QbloxHardwareDescription" in rec.message
            for rec in caplog.records
        )

    def test_default_timing_preserved(self):
        sched = Schedule("default-timing")
        for _ in range(3):
            sched.add(SquarePulse(amp=0.1, duration=20e-9, port="q0:mw", clock="q0.01"))

        timeable_schedule = build_timeable_schedule(sched)

        for schedulable in timeable_schedule.schedulables.values():
            (timing_constraint,) = schedulable.data["timing_constraints"]
            assert timing_constraint.rel_time == 0
            assert timing_constraint.ref_schedulable is None
            assert timing_constraint.ref_pt is None
            assert timing_constraint.ref_pt_new is None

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

    def test_t1_round_trip_preserves_taus(self):
        quantum_device = QuantumDevice("dev_t1")
        try:
            quantum_device.add_element(BasicTransmonElement("q0"))
            times = np.array([0.0, 1e-6, 5e-6])
            sched = t1_sched(times=times, qubit="q0", repetitions=1)

            timeable_schedule = build_timeable_schedule(sched)
        finally:
            quantum_device.close()

        # The Measurement at each tau index should carry rel_time=tau.
        rel_times = [
            schedulable.data["timing_constraints"][0].rel_time
            for schedulable in timeable_schedule.schedulables.values()
        ]
        assert all(np.isclose(tau, rel_times).any() for tau in times), (
            f"Expected taus {times.tolist()} to be present in {rel_times}"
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
            },
            {
                "wf_func": "quantify.waveforms.drag",
                "duration": 20e-9,
                "clock": "q0.01",
                "port": "q0:mw",
                "t0": 20e-9,
            },
        ]
        op.data["pulse_info"] = []
        sched.add(op)

        with pytest.raises(ValueError, match="'acquisition' contains 2 acquisitions"):
            build_timeable_schedule(sched)
