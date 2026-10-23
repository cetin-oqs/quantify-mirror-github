from copy import deepcopy

import networkx as nx
import numpy as np
import pytest

from quantify.backends import SerialCompiler
from quantify.backends.circuit_to_device import ConfigKeyError
from quantify.backends.graph_compilation import (
    DeviceCompilationConfig,
    OperationCompilationConfig,
    SerialCompilationConfig,
)
from quantify.backends.types.common import HardwareCompilationConfig
from quantify.compilation import (
    _determine_absolute_timing,
    _device_elements_of_operation,
    _make_timing_constraints_explicit,
    _normalize_absolute_timing,
    _operation_duration,
    _operation_order_from_device_elements,
    _populate_references_graph,
    _raise_on_uncompiled_static_settings,
    _validate_schedulable_references,
)
from quantify.enums import BinMode, SchedulingStrategy
from quantify.operations.composite_factories import hadamard_as_y90z
from quantify.operations.control_flow_library import (
    ConditionalOperation,
    LoopOperation,
)
from quantify.operations.gate_library import (
    CNOT,
    CZ,
    X90,
    H,
    Measure,
    Reset,
    Rxy,
    Rz,
)
from quantify.operations.operation import Operation
from quantify.operations.pulse_compensation_library import PulseCompensation
from quantify.operations.pulse_library import IdlePulse, SquarePulse, StaticSettings
from quantify.resources import BasebandClockResource, ClockResource, Resource
from quantify.schedules import timedomain_schedules
from quantify.schedules.schedule import CompiledSchedule, Schedule, ScheduleBase
from quantify.schemas.examples.device_example_cfgs import example_transmon_cfg

from .fixtures.mock_setup import *  # noqa: F403
from .fixtures.schedule import *  # noqa: F403


def test_determine_absolute_timing_ideal_clock():
    sched = Schedule("Test experiment")

    # define the resources
    # q0, q1 = Qubits(n=2) # assumes all to all connectivity
    q0, q1 = ("q0", "q1")

    ref_label_1 = "my_label"

    sched.add(Reset(q0, q1))
    sched.add(Rxy(90, 0, qubit=q0), label=ref_label_1)
    sched.add(operation=CNOT(qc=q0, qt=q1))
    sched.add(Rxy(theta=90, phi=0, qubit=q0))
    sched.add(Measure(q0, q1), label="M0")

    assert len(sched.data["operation_dict"]) == 4
    assert len(sched.data["schedulables"]) == 5

    for schedulable in sched.data["schedulables"].values():
        assert "abs_time" not in schedulable
        assert schedulable["timing_constraints"][0]["rel_time"] == 0

    timed_sched = _determine_absolute_timing(sched, time_unit="ideal")

    abs_times = [
        schedulable["abs_time"]
        for schedulable in timed_sched.data["schedulables"].values()
    ]
    assert abs_times == [0, 1, 2, 3, 4]

    # add a pulse and schedule simultaneous with the second pulse
    sched.add(Rxy(90, 0, qubit=q1), ref_pt="start", ref_op=ref_label_1)
    timed_sched = _determine_absolute_timing(sched, time_unit="ideal")

    abs_times = [
        constr["abs_time"] for constr in timed_sched.data["schedulables"].values()
    ]
    assert abs_times == [0, 1, 2, 3, 4, 1]

    sched.add(Rxy(90, 0, qubit=q1), ref_pt="start", ref_op="M0")
    timed_sched = _determine_absolute_timing(sched, time_unit="ideal")

    abs_times = [
        schedulable["abs_time"]
        for schedulable in timed_sched.data["schedulables"].values()
    ]
    assert abs_times == [0, 1, 2, 3, 4, 1, 4]

    sched.add(Rxy(90, 0, qubit=q1), ref_pt="end", ref_op=ref_label_1)
    timed_sched = _determine_absolute_timing(sched, time_unit="ideal")

    abs_times = [
        schedulable["abs_time"]
        for schedulable in timed_sched.data["schedulables"].values()
    ]
    assert abs_times == [0, 1, 2, 3, 4, 1, 4, 2]

    sched.add(Rxy(90, 0, qubit=q1), ref_pt="center", ref_op=ref_label_1)
    timed_sched = _determine_absolute_timing(sched, time_unit="ideal")

    abs_times = [
        schedulable["abs_time"]
        for schedulable in timed_sched.data["schedulables"].values()
    ]
    assert abs_times == [0, 1, 2, 3, 4, 1, 4, 2, 1.5]

    bad_sched = Schedule("no good")
    bad_sched.add(Rxy(180, 0, qubit=q1))
    bad_sched.add(Rxy(90, 0, qubit=q1), ref_pt="bad")
    with pytest.raises(NotImplementedError):
        _ = _determine_absolute_timing(schedule=bad_sched, time_unit="ideal")


def test_determine_absolute_timing_alap(
    mock_setup_basic_transmon_with_standard_params, schedule_with_measurement
):
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    quantum_device.scheduling_strategy(SchedulingStrategy.ALAP)
    assert quantum_device.scheduling_strategy() == SchedulingStrategy.ALAP

    schedule = _determine_absolute_timing(
        schedule=schedule_with_measurement,
        time_unit="ideal",
        config=quantum_device.generate_compilation_config(),
    )
    assert isinstance(schedule, Schedule)

    references_graph = _populate_references_graph(schedule)
    schedulable_iterator = nx.topological_sort(references_graph)
    root_schedulable = next(schedulable_iterator)

    # References always point at the schedulable added before, so the root is the
    # first operation added under either strategy. ALAP differs in where the idle
    # sits, not in which way a reference points.
    assert root_schedulable == "reset"


def test_determine_absolute_timing_asap(
    mock_setup_basic_transmon_with_standard_params, schedule_with_measurement
):
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    quantum_device.scheduling_strategy(SchedulingStrategy.ASAP)
    assert quantum_device.scheduling_strategy() == SchedulingStrategy.ASAP

    schedule = _determine_absolute_timing(
        schedule=schedule_with_measurement,
        time_unit="ideal",
        config=quantum_device.generate_compilation_config(),
    )
    assert isinstance(schedule, Schedule)

    references_graph = _populate_references_graph(schedule)
    schedulable_iterator = nx.topological_sort(references_graph)
    root_schedulable = next(schedulable_iterator)

    assert root_schedulable == "reset"


@pytest.mark.parametrize(
    argnames="build_schedule",
    argvalues=[
        lambda: timedomain_schedules.t1_sched(times=np.array([1e-6]), qubit="q0"),
        lambda: timedomain_schedules.ramsey_sched(times=np.array([1e-6]), qubit="q0"),
        lambda: timedomain_schedules.echo_sched(times=np.array([1e-6]), qubit="q0"),
        lambda: timedomain_schedules.allxy_sched(qubit="q0", element_select_idx=0),
    ],
    ids=["t1", "ramsey", "echo", "allxy"],
)
def test_bundled_schedules_are_timed_the_same_under_both_strategies(
    mock_setup_basic_transmon_with_standard_params, build_schedule
):
    """
    A wait written as a `rel_time` gap used to be reattached to a different pair of
    operations under ALAP, and applied with the opposite sign, so `t1_sched` lost
    its whole delay and `ramsey_sched` measured before its first pulse. None of
    these schedules has any unaccounted idle time, so both strategies must place
    every operation at the same time.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]

    times_by_strategy = {}
    for strategy in (SchedulingStrategy.ASAP, SchedulingStrategy.ALAP):
        quantum_device.scheduling_strategy(strategy)
        compiled = SerialCompiler(name="compiler").compile(
            schedule=build_schedule(),
            config=quantum_device.generate_compilation_config(),
        )
        times_by_strategy[strategy] = [
            schedulable["abs_time"] for schedulable in compiled.schedulables.values()
        ]

    assert times_by_strategy[SchedulingStrategy.ALAP] == pytest.approx(
        times_by_strategy[SchedulingStrategy.ASAP]
    )


def test_determine_absolute_timing_recomputes_times_on_a_second_run():
    """
    Compiling a schedule writes `abs_time` onto every schedulable. Compiling the
    same schedule object again must work the times out afresh instead of keeping
    the ones the previous run left behind.

    The ideal time unit gives every operation a length of 1, so the second
    schedulable lands at 1.0. The physical time unit uses the real pulse length,
    so it must land at 100 ns. A leftover 1.0 is larger, so it used to win.
    """
    sched = Schedule("recompiled schedule")
    sched.add(
        SquarePulse(
            amp=0.1,
            duration=100e-9,
            port="q0:mw",
            clock=BasebandClockResource.IDENTITY,
        ),
        label="first",
    )
    sched.add(
        SquarePulse(
            amp=0.1,
            duration=40e-9,
            port="q0:mw",
            clock=BasebandClockResource.IDENTITY,
        ),
        label="second",
    )

    _determine_absolute_timing(sched, time_unit="ideal")
    assert sched.schedulables["second"]["abs_time"] == 1.0

    _determine_absolute_timing(sched, time_unit="physical")
    assert sched.schedulables["second"]["abs_time"] == pytest.approx(100e-9)


def test_missing_ref_op():
    sched = Schedule("test")
    q0, q1 = ("q0", "q1")
    ref_label_1 = "test_label"
    sched.add(operation=CNOT(qc=q0, qt=q1), ref_op=ref_label_1)
    graph = _populate_references_graph(sched)

    with pytest.raises(ValueError):
        _validate_schedulable_references(sched, graph)


def test_circular_reference_names_schedulables_in_error():
    sched = Schedule("test")
    sched.add(X90("q0"), label="a", ref_op="b")
    sched.add(Rxy(theta=90, phi=0, qubit="q0"), label="b", ref_op="a")
    graph = _populate_references_graph(sched)

    with pytest.raises(TypeError, match="a -> b -> a"):
        _validate_schedulable_references(sched, graph)


def test_compile_transmon_program(mock_setup_basic_transmon_with_standard_params):
    sched = Schedule("Test schedule")

    # Define the resources
    q0, q2 = ("q0", "q2")

    sched.add(Reset(q0, q2))
    sched.add(Rxy(90, 0, qubit=q0))
    sched.add(operation=CZ(qc=q0, qt=q2))
    sched.add(Rxy(theta=90, phi=0, qubit=q0))
    sched.add(Measure(q0, q2), label="M0")

    compiler = SerialCompiler(name="compiler")
    compiler.compile(
        sched,
        mock_setup_basic_transmon_with_standard_params[
            "quantum_device"
        ].generate_compilation_config(),
    )


def test_compiled_schedule_returns_compiled_schedule_type(
    device_compile_config_basic_transmon,
):
    """Regression test for !110: compilation must return a CompiledSchedule."""

    sched = Schedule("test")
    sched.add(Rxy(90, 0, qubit="q0"))

    compiler = SerialCompiler(name="compiler")
    result = compiler.compile(sched, config=device_compile_config_basic_transmon)

    assert isinstance(result, CompiledSchedule)


def test_compile_gates_to_subschedule(mock_setup_basic_transmon_with_standard_params):
    compiler = SerialCompiler(name="compiler")

    # Add H composite gate to sched and compile to subschedules
    sched = Schedule("Schedule")
    sched.add(H("q0", "q1"))
    compiled_sched = compiler.compile(
        sched,
        mock_setup_basic_transmon_with_standard_params[
            "quantum_device"
        ].generate_compilation_config(),
    )

    # Add H constituent gates Y90 and Z to sched directly as subschedules
    expected_inner_sched = Schedule("Inner schedule for H('q0','q1')")
    ref_h = expected_inner_sched.add(hadamard_as_y90z("q0"))
    expected_inner_sched.add(hadamard_as_y90z("q1"), ref_op=ref_h, ref_pt="start")

    expected_sched = Schedule("Expected sched")
    expected_sched.add(expected_inner_sched)

    expected_compiled_sched = compiler.compile(
        expected_sched,
        mock_setup_basic_transmon_with_standard_params[
            "quantum_device"
        ].generate_compilation_config(),
    )

    def _compare_op(op, expected_op):
        assert type(op) is type(expected_op)
        if isinstance(op, ScheduleBase):
            assert len(op) == len(expected_op)
            for schedulable, expected_schedulable in zip(
                op.schedulables.values(),
                expected_op.schedulables.values(),
            ):
                inner_op = op.operations[schedulable["operation_id"]]
                inner_expected_op = expected_op.operations[
                    expected_schedulable["operation_id"]
                ]
                _compare_op(inner_op, inner_expected_op)
        elif isinstance(op, LoopOperation):
            assert op.data["control_flow"] == expected_op["control_flow"]
            _compare_op(op.body, expected_op.body)
        else:
            assert op == expected_op

    _compare_op(compiled_sched, expected_compiled_sched)


def test_missing_edge(mock_setup_basic_transmon):
    sched = Schedule("Missing edge")

    quantum_device = mock_setup_basic_transmon["quantum_device"]
    quantum_device.remove_edge("q0_q2")

    q0, q2 = ("q0", "q2")
    sched.add(operation=CZ(qc=q0, qt=q2))
    with pytest.raises(
        ConfigKeyError,
        match='edge "q0_q2" is not present in the configuration file',
    ):
        compiler = SerialCompiler(name="compiler")
        compiler.compile(
            sched,
            quantum_device.generate_compilation_config(),
        )


def test_empty_sched():
    sched = Schedule("empty")
    with pytest.raises(ValueError, match="schedule 'empty' contains no schedulables"):
        _ = _determine_absolute_timing(schedule=sched)


def test_bad_gate(device_compile_config_basic_transmon):
    class NotAGate(Operation):
        def __init__(self, q):
            plot_func = "quantify.schedules._visualization.circuit_diagram.cnot"
            data = {
                "gate_info": {
                    "unitary": np.array(
                        [[1, 1, 1, 1], [1, 1, 1, 1], [1, 1, 1, 1], [1, 1, 1, 1]]
                    ),
                    "tex": r"bad",
                    "plot_func": plot_func,
                    "device_elements": [q],
                    "operation_type": "bad",
                }
            }
            super().__init__(f"bad ({q})")
            self.data.update(data)

    sched = Schedule("Bell experiment")
    sched.add(Reset("q0"))
    sched.add(NotAGate("q0"))
    with pytest.raises(
        ConfigKeyError,
        match='\'operation "bad" is not present in the configuration file.*',
    ):
        compiler = SerialCompiler(name="compiler")
        compiler.compile(
            sched,
            config=device_compile_config_basic_transmon,
        )


def test_pulse_and_clock(device_compile_config_basic_transmon):
    sched = Schedule("pulse_no_clock")
    mystery_clock = "BigBen"
    schedulable = sched.add(SquarePulse(0.5, 20e-9, "q0:mw_ch", clock=mystery_clock))
    op = sched.operations[schedulable["operation_id"]]

    compiler = SerialCompiler(name="compiler")
    with pytest.raises(ValueError) as execinfo:
        compiler.compile(
            sched,
            config=device_compile_config_basic_transmon,
        )
    assert str(execinfo.value) == (
        f"Operation '{op!s}' contains an unknown clock '{mystery_clock}'; "
        f"ensure this resource has been added to the schedule "
        f"or to the device config."
    )

    sched.add_resource(ClockResource(mystery_clock, 6e9))
    compiler.compile(
        sched,
        config=device_compile_config_basic_transmon,
    )


def test_resource_resolution(device_compile_config_basic_transmon):
    sched = Schedule("resource_resolution")
    qcm0_s0 = Resource("qcm0.s0")
    qcm0_s0["type"] = "qcm"
    qrm0_s0 = Resource("qrm0.s0")
    qrm0_s0["type"] = "qrm"

    sched.add(Rxy(90, 0, "q0"))
    sched.add(SquarePulse(0.6, 20e-9, "q0:mw_ch", clock=BasebandClockResource.IDENTITY))
    sched.add(SquarePulse(0.4, 20e-9, "q0:ro_ch", clock=BasebandClockResource.IDENTITY))

    sched.add_resources([qcm0_s0, qrm0_s0])
    compiler = SerialCompiler(name="compiler")
    _ = compiler.compile(
        sched,
        config=device_compile_config_basic_transmon,
    )


def test_schedule_modified(device_compile_config_basic_transmon):
    q0, q1 = ("q0", "q1")

    ref_label_1 = "my_label"
    sched = Schedule("Test experiment")
    sched.add(Reset(q0, q1))
    sched.add(Rxy(90, 0, qubit=q0), label=ref_label_1)
    sched.add(Rxy(theta=90, phi=0, qubit=q0))
    sched.add(Measure(q0, q1), label="M0")

    copy_of_sched = deepcopy(sched)
    # to verify equality of schedule object works
    assert copy_of_sched == sched

    config = device_compile_config_basic_transmon
    config.keep_original_schedule = True

    compiler = SerialCompiler(name="compiler")
    _ = compiler.compile(
        sched,
        config=device_compile_config_basic_transmon,
    )
    # Fails if schedule is modified
    assert copy_of_sched == sched


def test_measurement_specification_of_binmode(device_compile_config_basic_transmon):
    qubit = "q0"

    ####################################################################################
    # Append selected
    ####################################################################################

    schedule = Schedule("binmode-test", 1)
    schedule.add(Reset(qubit), label=f"Reset {0}")
    schedule.add(
        Measure(qubit, coords={"index": 0}, bin_mode=BinMode.APPEND),
        label=f"Measurement {0}",
    )

    compiler = SerialCompiler(name="compiler")
    comp_sched = compiler.compile(
        schedule=schedule,
        config=device_compile_config_basic_transmon,
    )

    for value in comp_sched.data["operation_dict"].values():
        if "Measure" in str(value):
            assert value.data["acquisition_info"][0]["bin_mode"] == BinMode.APPEND

    ####################################################################################
    # AVERAGE selected
    ####################################################################################

    schedule = Schedule("binmode-test", 1)
    schedule.add(Reset(qubit), label=f"Reset {0}")
    schedule.add(
        Measure(qubit, coords={"index": 0}, bin_mode=BinMode.AVERAGE),
        label=f"Measurement {0}",
    )

    comp_sched = compiler.compile(
        schedule=schedule,
        config=device_compile_config_basic_transmon,
    )

    for value in comp_sched.data["operation_dict"].values():
        if "Measure" in str(value):
            assert value.data["acquisition_info"][0]["bin_mode"] == BinMode.AVERAGE

    ####################################################################################
    # Not specified uses default average mode
    ####################################################################################

    schedule = Schedule("binmode-test", 1)
    schedule.add(Reset(qubit), label=f"Reset {0}")
    schedule.add(Measure(qubit, coords={"index": 0}), label=f"Measurement {0}")

    comp_sched = compiler.compile(
        schedule=schedule,
        config=device_compile_config_basic_transmon,
    )

    for value in comp_sched.data["operation_dict"].values():
        if "Measure" in str(value):
            assert value.data["acquisition_info"][0]["bin_mode"] == BinMode.AVERAGE


def test_compile_trace_acquisition(
    device_compile_config_basic_transmon, get_subschedule_operation
):
    sched = Schedule("Test schedule")
    q0 = "q0"
    sched.add(Reset(q0))
    sched.add(Rxy(90, 0, qubit=q0))
    sched.add(Measure(q0, acq_protocol="Trace"), label="M0")

    compiler = SerialCompiler(name="compile")
    sched = compiler.compile(
        schedule=sched, config=device_compile_config_basic_transmon
    )

    assert (
        get_subschedule_operation(sched, [2, 2])["acquisition_info"][0]["protocol"]
        == "Trace"
    )


@pytest.mark.filterwarnings("ignore:.*The specified weights and sampling rate lead.*")
def test_compile_weighted_acquisition(
    device_compile_config_basic_transmon,
    get_subschedule_operation,
):
    sched = Schedule("Test schedule")
    q0 = "q0"
    q1 = "q1"

    sched.add(Reset(q0))
    sched.add(Rxy(90, 0, qubit=q0))
    sched.add(
        Measure(q0, acq_protocol="NumericalSeparatedWeightedIntegration"), label="M0"
    )
    sched.add(Measure(q1, acq_protocol="NumericalWeightedIntegration"), label="M1")

    compiler = SerialCompiler(name="compile")
    sched = compiler.compile(
        schedule=sched,
        config=device_compile_config_basic_transmon,
    )

    assert (
        get_subschedule_operation(sched, [2, 2])["acquisition_info"][0]["protocol"]
        == "NumericalSeparatedWeightedIntegration"
    )
    assert (
        get_subschedule_operation(sched, [3, 2])["acquisition_info"][0]["protocol"]
        == "NumericalWeightedIntegration"
    )


def test_compile_no_device_cfg_determine_absolute_timing(
    mocker, device_compile_config_basic_transmon
):
    sched = Schedule("One pulse schedule")
    sched.add(SquarePulse(amp=1 / 4, duration=12e-9, port="q0:mw", clock="q0.01"))

    mock = mocker.patch("quantify.compilation._determine_absolute_timing")
    compiler = SerialCompiler(name="compile")
    compiler.compile(schedule=sched, config=device_compile_config_basic_transmon)
    assert mock.is_called()


def test_determine_absolute_timing_subschedule():
    sched = Schedule("Outer")
    inner_sched = Schedule("Inner")

    # define the resources
    # q0, q1 = Qubits(n=2) # assumes all to all connectivity
    q0, q1 = ("q0", "q1")

    ref_label_1 = "ref0_2"

    inner_sched.add(Reset(q0, q1), label="ref1_0")
    inner_sched.add(Rxy(90, 0, qubit=q0), label="ref1_1")

    sched.add(operation=CNOT(qc=q0, qt=q1), label="ref0_0")
    sched.add(inner_sched, label="ref0_1")
    sched.add(Measure(q0), label="ref0_2")

    assert len(sched.data["operation_dict"]) == 3
    assert len(sched.data["schedulables"]) == 3

    for schedulable in sched.data["schedulables"].values():
        assert "abs_time" not in schedulable
        assert schedulable["timing_constraints"][0]["rel_time"] == 0

    timed_sched = _determine_absolute_timing(sched, time_unit="ideal")

    abs_times = [
        schedulable["abs_time"]
        for schedulable in timed_sched.data["schedulables"].values()
    ]
    assert abs_times == [0, 1, 3]
    inner_sched_schedulable = timed_sched.data["schedulables"]["ref0_1"]
    timed_inner = timed_sched.operations[inner_sched_schedulable["operation_id"]]
    abs_times = [
        schedulable["abs_time"]
        for schedulable in timed_inner.data["schedulables"].values()
    ]
    assert abs_times == [0, 1]

    # add a pulse and schedule simultaneous with the second pulse
    sched.add(Rxy(90, 0, qubit=q1), ref_pt="start", ref_op=ref_label_1)
    timed_sched = _determine_absolute_timing(sched, time_unit="ideal")

    abs_times = [
        constr["abs_time"] for constr in timed_sched.data["schedulables"].values()
    ]
    assert abs_times == [0, 1, 3, 3]


@pytest.mark.parametrize(
    argnames="operation",
    argvalues=[X90("q0"), LoopOperation(body=X90("q0"), repetitions=1024)],
)
def test_schedule_gets_all_resources(device_compile_config_basic_transmon, operation):
    schedule1 = Schedule("")
    schedule2 = Schedule("")
    schedule2.add(operation)
    schedule1.add(schedule2)

    compiler = SerialCompiler("")
    compiled_schedule = compiler.compile(
        schedule=schedule1,
        config=device_compile_config_basic_transmon,
    )

    expected_resources = {
        "cl0.baseband": {
            "name": "cl0.baseband",
            "type": "BasebandClockResource",
            "freq": 0,
            "phase": 0,
        },
        "digital": {
            "name": "digital",
            "type": "DigitalClockResource",
            "freq": 0,
            "phase": 0,
        },
        "q0.01": {
            "name": "q0.01",
            "type": "ClockResource",
            "freq": 7300000000.0,
            "phase": 0,
        },
    }
    assert (
        list(compiled_schedule.operations.values())[0].resources == expected_resources
    )


def test_negative_absolute_timing_is_normalized():
    schedule = Schedule("test")
    schedule.add(SquarePulse(duration=100e-9, amp=0.1, port="q0:mw", clock="q0.mw"))
    schedule.add(
        SquarePulse(duration=100e-9, amp=0.1, port="q0:mw", clock="q0.mw"), rel_time=-2
    )

    schedule = _normalize_absolute_timing(_determine_absolute_timing(schedule))
    schedulables = schedule.schedulables.values()
    abs_times = [schedulable["abs_time"] for schedulable in schedulables]
    np.testing.assert_almost_equal(abs_times, np.array([2 - 100e-9, 0]))


@pytest.mark.xfail(
    reason="Normalization of absolute timing in subschedules is not yet supported.",
    strict=True,
)
def test_negative_absolute_timing_is_normalized_with_subschedule():
    """Test that absolute timing is properly normalized in schedules with
    subschedules.

    TODO: This test is currently marked as xfail because normalization of
    absolute timing in subschedules is not yet supported. When implementing
    this feature, please remove the xfail marker. See
    https://gitlab.com/quantify-os/quantify/-/issues/62
    """
    schedule = Schedule("test")
    subschedule = Schedule("subschedule")
    subschedule.add(SquarePulse(duration=100e-9, amp=0.1, port="q0:mw", clock="q0.mw"))
    subschedule.add(
        SquarePulse(duration=100e-9, amp=0.1, port="q0:mw", clock="q0.mw"), rel_time=-3
    )
    schedule.add(subschedule, label="subsched")
    schedule.add(SquarePulse(duration=100e-9, amp=0.1, port="q0:mw", clock="q0.mw"))
    schedule.add(
        SquarePulse(duration=100e-9, amp=0.1, port="q0:mw", clock="q0.mw"), rel_time=-2
    )

    schedule = _normalize_absolute_timing(_determine_absolute_timing(schedule))
    schedulables = schedule.schedulables.values()
    abs_times = [schedulable["abs_time"] for schedulable in schedulables]
    np.testing.assert_almost_equal(abs_times, np.array([2 - 200e-9, 2 - 100e-9, 0]))

    operation_id = schedule.schedulables["subsched"]["operation_id"]
    subschedulables = schedule.operations[operation_id].schedulables.values()
    abs_times = [schedulable["abs_time"] for schedulable in subschedulables]
    np.testing.assert_almost_equal(abs_times, np.array([3, 0]))


def test_multiple_timing_constraints_asap(
    mock_setup_basic_transmon_with_standard_params,
):
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    quantum_device.scheduling_strategy(SchedulingStrategy.ASAP)
    assert quantum_device.scheduling_strategy() == SchedulingStrategy.ASAP

    # Create a schedule with multiple timing constraints
    sched = Schedule("Test schedule with multiple timing constraints")

    for idx, theta in enumerate(np.linspace(0, 360, 21)):
        sched.add(Reset("q0", "q2"))
        x0 = sched.add(X90("q0"))
        sched.add(X90("q2"), ref_pt="start")  # Start at the same time as the other X90
        cz = sched.add(CZ("q0", "q2"))
        cz.add_timing_constraint(
            ref_schedulable=x0
        )  # Required in case x1 is longer than x0
        sched.add(Rxy(theta=theta, phi=0, qubit="q0"))

        sched.add(Measure("q0", coords={"index": idx}), label=f"M q0 {theta:.2f} deg")
        sched.add(
            Measure("q2", coords={"index": idx}),
            label=f"M q2 {theta:.2f} deg",
            ref_pt="start",  # Start at the same time as the other measure
        )
    # Setting rxy pulse durations to check for correct scheduling
    mock_setup_basic_transmon_with_standard_params["q0"].rxy.duration(40e-9)
    mock_setup_basic_transmon_with_standard_params["q2"].rxy.duration(20e-9)

    # Compile the schedule
    compiler = SerialCompiler(name="compiler")
    compiled_sched = compiler.compile(
        schedule=sched, config=quantum_device.generate_compilation_config()
    )
    # Timing table of the compiled schedule
    timing_table = compiled_sched.timing_table.data

    # Extract the absolute times of CZ operations and the X90 operations
    cz_abs_time = [
        row["abs_time"]
        for i, row in timing_table.iterrows()
        if row["operation"] == "CZ(qc='q0',qt='q2')"
    ]
    x90_abs_time = [
        row["abs_time"]
        for i, row in timing_table.iterrows()
        if row["operation"] == "X90(qubit='q0')"
    ]
    # Based on the timing constraints, the CZ operation should start 40ns
    # after the X90 operation
    assert cz_abs_time[0] - x90_abs_time[0] == pytest.approx(40e-9), (
        "CZ operation should start 40ns after the X90 operation"
    )


def test_make_timing_constraints_explicit_fills_in_every_constraint():
    """
    A shared reset in a block that runs two device elements in parallel needs one
    timing constraint per element. `_get_start_time` reads every one of them, so
    each needs its own anchors, not only the first.

    Only the first constraint gets a reference filled in for it, because the
    default comes from add order and there is one per schedulable.
    """
    sched = Schedule("shared reset")
    reset = sched.add(Reset("q0", "q1"), label="reset")
    sched.add(X90("q0"), label="q0_gate", ref_op="reset", ref_pt="end")
    sched.add(X90("q1"), label="q1_gate", ref_op="reset", ref_pt="end")
    sched.add(Measure("q0", "q1"), label="measure", ref_op="q0_gate", ref_pt="end")
    reset.add_timing_constraint(ref_schedulable="q1_gate")

    _make_timing_constraints_explicit(sched)

    first_constraint, second_constraint = sched.schedulables["reset"].data[
        "timing_constraints"
    ]

    # The reset is added first, so its own default reference is `None`.
    assert first_constraint.ref_schedulable is None
    assert second_constraint.ref_schedulable == "q1_gate"

    for timing_constraint in (first_constraint, second_constraint):
        assert timing_constraint.ref_pt == "end"
        assert timing_constraint.ref_pt_new == "start"
        assert timing_constraint.rel_time == 0.0


def _square_pulse(port):
    """A 20 ns pulse on `port`, the building block of the parallel pulse block."""
    return SquarePulse(
        amp=0.1, duration=20e-9, port=port, clock=BasebandClockResource.IDENTITY
    )


def test_device_elements_of_operation_reads_gates_and_ports():
    """
    The helper has to work at both compilation layers. A gate names its device
    elements directly; a pulse only carries a port, whose prefix is the element by
    the convention the circuit diagram already relies on. An operation on no port
    at all, such as an `IdlePulse`, belongs to no element.
    """
    assert _device_elements_of_operation(Reset("q0", "q1")) == {"q0", "q1"}
    assert _device_elements_of_operation(X90("q0")) == {"q0"}
    assert _device_elements_of_operation(_square_pulse("q2:mw")) == {"q2"}
    assert _device_elements_of_operation(IdlePulse(duration=40e-9)) == set()


def test_device_elements_of_operation_walks_into_a_subschedule():
    """A subschedule reports everything its children touch."""
    inner = Schedule("inner")
    inner.add(_square_pulse("q0:mw"))
    inner.add(_square_pulse("q1:mw"))

    assert _device_elements_of_operation(inner) == {"q0", "q1"}


def test_operation_duration_counts_one_per_operation_in_the_ideal_unit():
    """
    Physical timing measures an operation in seconds. The ideal unit counts
    operations, which is what lays a circuit diagram out one column per operation.
    """
    pulse = _square_pulse("q0:mw")

    assert _operation_duration(pulse, "physical") == pytest.approx(20e-9)
    assert _operation_duration(pulse, "ideal") == 1


def _durations_of(sched):
    return {
        name: _operation_duration(
            sched.operations[schedulable["operation_id"]], "physical"
        )
        for name, schedulable in sched.schedulables.items()
    }


def _timed_pulse_chain():
    """
    Three pulses on one element and one on another, timed under ASAP.

    `early` and `together` start at the same instant, `late` follows them, and
    `elsewhere` is on a different element.
    """
    sched = Schedule("element order")
    sched.add(_square_pulse("q0:mw"), label="early")
    sched.add(
        _square_pulse("q0:fl"),
        label="together",
        ref_op="early",
        ref_pt="start",
        ref_pt_new="start",
    )
    sched.add(_square_pulse("q0:mw"), label="late", ref_op="early", ref_pt="end")
    sched.add(_square_pulse("q1:mw"), label="elsewhere", ref_op="early", ref_pt="start")
    return _determine_absolute_timing(schedule=sched, time_unit="physical")


def test_device_element_order_skips_overlapping_operations():
    """
    Two operations on one element that do not overlap are put in order. Two that
    start together are not: picking an order would be guesswork, and it would let
    the shift pass pull one away from the other.

    Only the next operation gets an edge. The order carries over, so an edge to
    every later operation would add nothing.
    """
    sched = _timed_pulse_chain()

    order_pairs = _operation_order_from_device_elements(
        sched, _populate_references_graph(sched), _durations_of(sched)
    )

    assert ("early", "late") in order_pairs
    assert ("together", "late") in order_pairs
    assert ("early", "together") not in order_pairs
    assert ("together", "early") not in order_pairs
    # Different element, so no ordering at all.
    assert not any("elsewhere" in edge for edge in order_pairs)


def test_device_element_order_never_closes_a_cycle():
    """
    A negative `rel_time` can place a reference later than the schedulable that
    names it. An added edge in the opposite direction would close a cycle with
    the explicit one, so an edge is only added forward along the explicit order.
    """
    sched = Schedule("negative rel_time")
    sched.add(_square_pulse("q0:mw"), label="anchor")
    sched.add(
        _square_pulse("q0:mw"),
        label="before",
        ref_op="anchor",
        ref_pt="start",
        ref_pt_new="end",
        rel_time=-100e-9,
    )
    timed = _determine_absolute_timing(schedule=sched, time_unit="physical")
    assert (
        timed.schedulables["before"]["abs_time"]
        < timed.schedulables["anchor"]["abs_time"]
    )

    references_graph = _populate_references_graph(timed)
    order_pairs = _operation_order_from_device_elements(
        timed, references_graph, _durations_of(timed)
    )

    assert ("before", "anchor") not in order_pairs
    references_graph.add_edges_from(order_pairs)
    assert nx.is_directed_acyclic_graph(references_graph)


def _reviewers_parallel_ramsey():
    """
    The schedule from the review of !245, written the way any ASAP schedule is:
    every operation refers to one added before it.

    Two device elements share a reset and a measurement, and each waits a different
    time between its two gates. q1 waits the shorter of the two, so under ASAP it
    finishes early and idles in front of the measurement.
    """
    sched = Schedule("parallel ramsey")
    sched.add(Reset("q0", "q1"), label="reset")
    sched.add(X90("q0"), label="q0_first", ref_op="reset", ref_pt="end")
    sched.add(X90("q1"), label="q1_first", ref_op="reset", ref_pt="end")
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
    sched.add(Measure("q0", "q1"), label="measure", ref_op="q0_second", ref_pt="end")
    return sched


def _compile_under(quantum_device, strategy, schedule):
    quantum_device.scheduling_strategy(strategy)
    compiled = SerialCompiler(name="compiler").compile(
        schedule=schedule, config=quantum_device.generate_compilation_config()
    )
    return {
        name: schedulable["abs_time"]
        for name, schedulable in compiled.schedulables.items()
    }


def test_alap_moves_a_parallel_branch_idle_time_after_the_reset(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    The whole point of ALAP. q1 waits 100 ns between its gates against q0's 200 ns,
    so 100 ns of q1's time is unaccounted for. Under ASAP that 100 ns sits in front
    of the shared measurement, where q1 keeps dephasing. Under ALAP it moves to
    straight after the reset, where q1 is still in its ground state.

    The schedule is not edited between the two runs. Its own delays, the
    measurement, and the total duration are all unchanged.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]

    asap = _compile_under(
        quantum_device, SchedulingStrategy.ASAP, _reviewers_parallel_ramsey()
    )
    alap = _compile_under(
        quantum_device, SchedulingStrategy.ALAP, _reviewers_parallel_ramsey()
    )

    # q1's branch is the only thing that moves, and it moves by the difference
    # between the two delays.
    assert alap["reset"] == pytest.approx(asap["reset"])
    assert alap["q0_first"] == pytest.approx(asap["q0_first"])
    assert alap["q0_second"] == pytest.approx(asap["q0_second"])
    assert alap["measure"] == pytest.approx(asap["measure"])
    assert alap["q1_first"] - asap["q1_first"] == pytest.approx(100e-9)
    assert alap["q1_second"] - asap["q1_second"] == pytest.approx(100e-9)

    # The reset still ends where q1's first gate now starts.
    reset_duration = 200e-6
    assert alap["q1_first"] - alap["reset"] == pytest.approx(reset_duration + 100e-9)


def test_alap_preserves_a_delay_it_moves(
    mock_setup_basic_transmon_with_standard_params,
):
    """Advancing a branch must not stretch the delay inside it."""
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    gate_duration = 20e-9

    alap = _compile_under(
        quantum_device, SchedulingStrategy.ALAP, _reviewers_parallel_ramsey()
    )

    assert alap["q1_second"] - (alap["q1_first"] + gate_duration) == pytest.approx(
        100e-9
    )
    assert alap["q0_second"] - (alap["q0_first"] + gate_duration) == pytest.approx(
        200e-9
    )


def test_alap_keeps_operations_aligned_by_a_fixed_offset(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    A pulse deliberately started with another, on a different port of the same
    element, has idle time to spare once the element's later pulse is taken into
    account. It must
    not consume it: `ref_pt` equal to `ref_pt_new` says the two are held at a fixed
    offset, so they move together or not at all.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]

    def build():
        sched = Schedule("alignment")
        sched.add(_square_pulse("q0:mw"), label="drive")
        sched.add(
            _square_pulse("q0:fl"),
            label="flux",
            ref_op="drive",
            ref_pt="start",
            ref_pt_new="start",
        )
        sched.add(
            _square_pulse("q0:mw"),
            label="after",
            ref_op="drive",
            ref_pt="end",
            rel_time=500e-9,
        )
        return sched

    asap = _compile_under(quantum_device, SchedulingStrategy.ASAP, build())
    alap = _compile_under(quantum_device, SchedulingStrategy.ALAP, build())

    assert asap["flux"] == pytest.approx(asap["drive"])
    assert alap["flux"] == pytest.approx(alap["drive"])
    assert alap == pytest.approx(asap)


def test_alap_does_not_change_the_schedule_duration(
    mock_setup_basic_transmon_with_standard_params,
):
    """ALAP decides where idle time sits, so it cannot change a schedule's length."""
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]

    durations = {}
    for strategy in (SchedulingStrategy.ASAP, SchedulingStrategy.ALAP):
        quantum_device.scheduling_strategy(strategy)
        compiled = SerialCompiler(name="compiler").compile(
            schedule=_reviewers_parallel_ramsey(),
            config=quantum_device.generate_compilation_config(),
        )
        durations[strategy] = compiled["duration"]

    assert durations[SchedulingStrategy.ALAP] == pytest.approx(
        durations[SchedulingStrategy.ASAP]
    )


def test_alap_scales_the_move_to_each_branch(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    Three device elements with three different delays. Each branch is advanced by
    its own share of the unaccounted time, not by one shared amount.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    delays = {"q0": 300e-9, "q1": 200e-9, "q2": 100e-9}

    def build():
        sched = Schedule("three elements")
        sched.add(Reset("q0", "q1", "q2"), label="reset")
        for device_element, delay in delays.items():
            sched.add(
                X90(device_element),
                label=f"{device_element}_first",
                ref_op="reset",
                ref_pt="end",
            )
            sched.add(
                X90(device_element),
                label=f"{device_element}_second",
                ref_op=f"{device_element}_first",
                ref_pt="end",
                rel_time=delay,
            )
        sched.add(
            Measure("q0", "q1", "q2"),
            label="measure",
            ref_op="q0_second",
            ref_pt="end",
        )
        return sched

    asap = _compile_under(quantum_device, SchedulingStrategy.ASAP, build())
    alap = _compile_under(quantum_device, SchedulingStrategy.ALAP, build())

    longest_delay = max(delays.values())
    for device_element, delay in delays.items():
        expected_move = longest_delay - delay
        for suffix in ("first", "second"):
            name = f"{device_element}_{suffix}"
            assert alap[name] - asap[name] == pytest.approx(expected_move), (
                f"{name} moved by the wrong amount"
            )


def test_alap_handles_a_control_flow_body(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    A loop is one schedulable at the top level, and its body is timed as its own
    schedule. Neither has unaccounted idle time here, so both strategies agree.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]

    def build():
        body = Schedule("body")
        body.add(_square_pulse("q0:mw"), label="body_first")
        body.add(
            _square_pulse("q0:mw"),
            label="body_second",
            ref_op="body_first",
            ref_pt="end",
            rel_time=100e-9,
        )
        sched = Schedule("with loop")
        sched.add(LoopOperation(body=body, repetitions=3), label="loop")
        sched.add(_square_pulse("q0:mw"), label="tail", ref_op="loop", ref_pt="end")
        return sched

    assert _compile_under(
        quantum_device, SchedulingStrategy.ALAP, build()
    ) == pytest.approx(_compile_under(quantum_device, SchedulingStrategy.ASAP, build()))


def test_alap_handles_a_schedule_mixing_gates_and_pulses(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    A raw pulse names a port, a gate names its device elements, and an `IdlePulse`
    names neither. The three have to coexist: the pulse and the gates on `q0` are
    ordered against each other, and the idle pulse is ordered against nothing.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]

    def build():
        sched = Schedule("mixed")
        sched.add(Reset("q0", "q1"), label="reset")
        sched.add(X90("q0"), label="q0_gate", ref_op="reset", ref_pt="end")
        sched.add(
            _square_pulse("q0:mw"),
            label="raw",
            ref_op="q0_gate",
            ref_pt="end",
            rel_time=200e-9,
        )
        sched.add(X90("q1"), label="q1_gate", ref_op="reset", ref_pt="end")
        sched.add(
            IdlePulse(duration=40e-9), label="idle", ref_op="q1_gate", ref_pt="end"
        )
        sched.add(Measure("q0", "q1"), label="measure", ref_op="raw", ref_pt="end")
        return sched

    asap = _compile_under(quantum_device, SchedulingStrategy.ASAP, build())
    alap = _compile_under(quantum_device, SchedulingStrategy.ALAP, build())

    # q0's chain is the long one and does not move; the measurement is the sink.
    assert alap["reset"] == pytest.approx(asap["reset"])
    assert alap["q0_gate"] == pytest.approx(asap["q0_gate"])
    assert alap["raw"] == pytest.approx(asap["raw"])
    assert alap["measure"] == pytest.approx(asap["measure"])
    # q1's gate is ordered against the measurement, so it can be advanced.
    assert alap["q1_gate"] >= asap["q1_gate"]
    assert alap["q1_gate"] + 20e-9 <= alap["measure"]


def test_alap_leaves_a_single_chain_with_a_gap_alone(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    One device element, one chain, no parallel branch: there is no unaccounted
    time, so ALAP has nothing to move and must place every operation exactly where
    ASAP does, gap and all.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]

    def build():
        sched = Schedule("single chain")
        sched.add(Reset("q0"), label="reset")
        sched.add(X90("q0"), label="first", ref_op="reset", ref_pt="end")
        sched.add(
            X90("q0"), label="second", ref_op="first", ref_pt="end", rel_time=300e-9
        )
        sched.add(Measure("q0"), label="measure", ref_op="second", ref_pt="end")
        return sched

    assert _compile_under(
        quantum_device, SchedulingStrategy.ALAP, build()
    ) == pytest.approx(_compile_under(quantum_device, SchedulingStrategy.ASAP, build()))


def test_asap_leaves_a_parallel_branch_idle_before_the_measurement(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    The counterpart of the ALAP test: under ASAP the shorter branch runs as early
    as it can and its unaccounted time ends up in front of the shared measurement.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    gate_duration = 20e-9

    asap = _compile_under(
        quantum_device, SchedulingStrategy.ASAP, _reviewers_parallel_ramsey()
    )

    # Both branches start together, right after the reset.
    assert asap["q1_first"] == pytest.approx(asap["q0_first"])
    # And q1 finishes 100 ns before the measurement starts.
    assert asap["measure"] - (asap["q1_second"] + gate_duration) == pytest.approx(
        100e-9
    )


def test_multiple_timing_constraints_are_read_under_both_strategies(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    #62: a schedulable may carry more than one timing constraint under either
    strategy. A shared measurement with one constraint per branch must wait for the
    later of the two, which is the pattern quantify-scheduler#494 asked for.

    The second constraint is what makes the schedule correct: without it the
    measurement would only wait for q0 and would overlap q1's longer branch.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    gate_duration = 20e-9

    def build():
        sched = Schedule("two constraints")
        sched.add(Reset("q0", "q1"), label="reset")
        sched.add(X90("q0"), label="q0_gate", ref_op="reset", ref_pt="end")
        sched.add(
            X90("q1"), label="q1_gate", ref_op="reset", ref_pt="end", rel_time=500e-9
        )
        measure = sched.add(
            Measure("q0", "q1"), label="measure", ref_op="q0_gate", ref_pt="end"
        )
        measure.add_timing_constraint(
            ref_schedulable="q1_gate", ref_pt="end", ref_pt_new="start"
        )
        return sched

    for strategy in (SchedulingStrategy.ASAP, SchedulingStrategy.ALAP):
        times = _compile_under(quantum_device, strategy, build())
        # q1's gate is the later of the two, so the measurement waits for it.
        assert times["measure"] == pytest.approx(times["q1_gate"] + gate_duration), (
            f"measurement did not wait for the later branch under {strategy}"
        )


def test_determine_absolute_timing_alap_leaves_a_single_chain_alone(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    One device element, four operations back to back, every schedulable carrying
    the one constraint `Schedule.add` gives it. There is no unaccounted time, so
    ALAP must lay these out with no gaps.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    quantum_device.scheduling_strategy(SchedulingStrategy.ALAP)

    sched = Schedule("single chain")
    sched.add(Reset("q0"), label="reset")
    sched.add(X90("q0"), label="first")
    sched.add(X90("q0"), label="second")
    sched.add(Measure("q0"), label="measure")

    sched = _determine_absolute_timing(
        schedule=sched,
        time_unit="ideal",
        config=quantum_device.generate_compilation_config(),
    )

    start_times = {
        name: schedulable["abs_time"]
        for name, schedulable in sched.schedulables.items()
    }
    assert start_times == {
        "reset": 0.0,
        "first": 1.0,
        "second": 2.0,
        "measure": 3.0,
    }


def test_determine_absolute_timing_asap_leaves_idle_time_before_the_measurement(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    The same block under ASAP. Both elements start straight after the reset, so
    q1 finishes its second pulse at 340 ns and then has nothing to do until the
    shared measurement at 540 ns. That 200 ns gap sits in front of the
    measurement, which is the layout ALAP exists to avoid. ASAP must keep it.

    The measurement carries one constraint per element, so it waits for the later
    of the two rather than for whichever it happens to name first.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    quantum_device.scheduling_strategy(SchedulingStrategy.ASAP)

    sched = Schedule("parallel pulse block, asap")

    sched.add(IdlePulse(duration=200e-9), label="reset")
    sched.add(_square_pulse("q0:mw"), label="q0_first", ref_op="reset")
    sched.add(IdlePulse(duration=300e-9), label="q0_wait", ref_op="q0_first")
    sched.add(_square_pulse("q0:mw"), label="q0_second", ref_op="q0_wait")
    sched.add(_square_pulse("q1:mw"), label="q1_first", ref_op="reset")
    sched.add(IdlePulse(duration=100e-9), label="q1_wait", ref_op="q1_first")
    sched.add(_square_pulse("q1:mw"), label="q1_second", ref_op="q1_wait")
    # q1 finishes first, so referring to it first means anything that reads only
    # the first constraint puts the measurement 200 ns too early.
    measure = sched.add(IdlePulse(duration=300e-9), label="measure", ref_op="q1_second")
    measure.add_timing_constraint(ref_schedulable="q0_second")

    sched = _determine_absolute_timing(
        schedule=sched,
        time_unit="physical",
        config=quantum_device.generate_compilation_config(),
    )

    start_times_in_ns = {
        name: round(schedulable["abs_time"] * 1e9)
        for name, schedulable in sched.schedulables.items()
    }
    assert start_times_in_ns == {
        "reset": 0,
        "q0_first": 200,
        "q0_wait": 220,
        "q0_second": 520,
        "q1_first": 200,
        "q1_wait": 220,
        "q1_second": 320,
        "measure": 540,
    }


def _drawn_gate_columns(schedule, config=None):
    """
    Read the drawing back: which column each device element's gates end up in.

    The y tick labels name the device elements one row each, and every gate box
    carries its label at its own column, so the drawn positions are enough to
    tell where the strategy put things.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    x90_label = r"$X_{\pi/2}$"  # what `X90` puts in its own gate box

    figure, ax = schedule.plot_circuit_diagram(config=config)
    device_element_of_row = {
        round(tick): label.get_text()
        for tick, label in zip(ax.get_yticks(), ax.get_yticklabels())
    }

    columns: dict[str, list[int]] = {}
    for text in ax.texts:
        if text.get_text() == x90_label:
            column, row = text.get_position()
            columns.setdefault(device_element_of_row[round(row)], []).append(
                round(column)
            )

    plt.close(figure)
    return {name: sorted(drawn) for name, drawn in columns.items()}


def test_plot_circuit_diagram_uses_the_scheduling_strategy(
    mock_setup_basic_transmon_with_standard_params,
):
    """
    A circuit diagram works out its own timing, so it has to be told which
    strategy to use. Left to itself it falls back to ASAP and draws an ALAP
    schedule with its gates in the wrong columns.

    `q0` runs three gates while `q1` runs one, so two of `q1`'s columns are idle.
    Under ASAP `q1`'s gate is drawn straight after the reset, under ALAP against
    the measurement, and the drawing has to show whichever one the schedule was
    compiled with.
    """
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    quantum_device.scheduling_strategy(SchedulingStrategy.ALAP)
    config = quantum_device.generate_compilation_config()

    sched = Schedule("uneven branches")
    sched.add(Reset("q0", "q1"), label="reset")
    sched.add(X90("q0"), label="q0_first", ref_op="reset", ref_pt="end")
    sched.add(X90("q0"), label="q0_middle", ref_op="q0_first", ref_pt="end")
    sched.add(X90("q0"), label="q0_last", ref_op="q0_middle", ref_pt="end")
    sched.add(X90("q1"), label="q1_only", ref_op="reset", ref_pt="end")
    sched.add(Measure("q0", "q1"), label="measure", ref_op="q0_last", ref_pt="end")

    # Without the config the drawing times the schedule as ASAP, which puts
    # `q1`'s gate in the column straight after the reset. This is the half that
    # fails if the config is ever dropped again.
    assert _drawn_gate_columns(sched) == {"q0": [1, 2, 3], "q1": [1]}

    # With it, `q1`'s gate is drawn where ALAP puts it, against the measurement.
    assert _drawn_gate_columns(sched, config=config) == {"q0": [1, 2, 3], "q1": [3]}

    # Drawing must not time the schedule it was given.
    for schedulable in sched.schedulables.values():
        assert "abs_time" not in schedulable


@pytest.mark.parametrize(
    argnames="scheduling_strategy",
    argvalues=[SchedulingStrategy.ASAP, SchedulingStrategy.ALAP],
)
def test_delaying_next_operation(
    mock_setup_basic_transmon_with_standard_params, scheduling_strategy
):
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    quantum_device.scheduling_strategy(scheduling_strategy)

    schedule = Schedule("Test schedule")
    schedule.add(Measure("q0", apply_acquisition_delay=False))
    schedule.add(X90("q0"))
    compiled_schedule = SerialCompiler().compile(
        schedule, config=quantum_device.generate_compilation_config()
    )
    schedulables = iter(compiled_schedule.schedulables.values())
    measurement_schedule = compiled_schedule.operations[
        next(schedulables)["operation_id"]
    ]
    assert isinstance(measurement_schedule, Schedule)
    assert "next_operation_delay" in measurement_schedule.data
    assert measurement_schedule.data.get("next_operation_delay") == pytest.approx(
        -100e-9
    )
    x_schedulable = next(schedulables)
    assert x_schedulable.data["abs_time"] == pytest.approx(1e-6)


@pytest.mark.parametrize(
    argnames="scheduling_strategy",
    argvalues=[SchedulingStrategy.ASAP, SchedulingStrategy.ALAP],
)
def test_delaying_next_operation_acquisition_window_within_pulse(
    mock_setup_basic_transmon_with_standard_params, scheduling_strategy
):
    quantum_device = mock_setup_basic_transmon_with_standard_params["quantum_device"]
    quantum_device.scheduling_strategy(scheduling_strategy)

    q0 = mock_setup_basic_transmon_with_standard_params["q0"]
    q0.measure.pulse_duration(3e-6)
    q0.measure.acq_delay(1e-6)
    q0.measure.integration_time(2e-6)

    schedule = Schedule("Test schedule")
    schedule.add(Measure("q0", apply_acquisition_delay=False))
    schedule.add(X90("q0"))
    compiled_schedule = SerialCompiler().compile(
        schedule, config=quantum_device.generate_compilation_config()
    )
    schedulables = iter(compiled_schedule.schedulables.values())
    measurement_schedulable = next(schedulables)
    measurement_schedule = compiled_schedule.operations[
        measurement_schedulable["operation_id"]
    ]
    assert isinstance(measurement_schedule, Schedule)
    assert "next_operation_delay" not in measurement_schedule.data

    x_schedulable = next(schedulables)
    assert x_schedulable["timing_constraints"][0].rel_time == pytest.approx(0)
    assert x_schedulable.data["abs_time"] == pytest.approx(3e-6)


def test_gate_merging(
    device_compile_config_basic_transmon,
):
    # Create a schedule with multiple Rz gates
    sched = Schedule("Test schedule with multiple Rz gates")
    sched.add(Rz(100, "q0"))
    sched.add(Rz(42, "q0"))
    sched.add(Rz(69, "q0"))
    sched.add(Rz(12, "q1"))

    # Compile the schedule
    compiler = SerialCompiler(name="compiler")
    compiled_sched = compiler.compile(
        schedule=sched,
        config=device_compile_config_basic_transmon,
    )

    # Check if the q0 operations merged
    rz_schedulables = [
        s
        for s in compiled_sched.schedulables.values()
        if isinstance(compiled_sched.operations[s["operation_id"]], Rz)
    ]
    assert len(rz_schedulables) == 2

    # Check the merged parameters
    q0_rz = next(
        op
        for op in compiled_sched.operations.values()
        if isinstance(op, Rz) and op.qubit == "q0"
    )
    assert q0_rz.theta == 100 + 42 + 69

    q1_rz = next(
        op
        for op in compiled_sched.operations.values()
        if isinstance(op, Rz) and op.qubit == "q1"
    )
    assert q1_rz.theta == 12


def test_static_settings_is_a_zero_duration_pulse():
    operation = StaticSettings("L1:I", {"integration_time": 0.02})

    assert operation.duration == 0
    assert operation.valid_pulse
    assert (
        str(operation)
        == "StaticSettings(port='L1:I',settings={'integration_time': 0.02})"
    )


def _lead_readout_schedule(port: str, settings: dict) -> Schedule:
    """A device-level factory returning `StaticSettings` inside a schedule."""
    schedule = Schedule("lead readout")
    schedule.add(IdlePulse(4e-9))
    schedule.add(StaticSettings(port, settings))
    return schedule


METER_HARDWARE = {
    "hardware_description": {"meter": {"instrument_type": "CurrentMeter"}},
    "hardware_options": {},
    "connectivity": {
        "graph": [
            ["meter.ch1", "L1:I"],
            ["meter.ch2", "L2:I"],
            ["meter.ch1", "L3:I"],
            ["meter.ch3", "L4:I"],
            ["meter.ch4", "L4:I"],
            ["L5:I", "q0:mw"],
        ]
    },
}


def _static_settings_config(
    hardware: dict | None = METER_HARDWARE, keep_original_schedule: bool = True
) -> SerialCompilationConfig:
    """
    A config for leads read out by a current meter.

    `measure` on L2 compiles to a schedule, on the other leads to a bare
    `StaticSettings`. L1 and L3 share a meter channel, L4 is wired to two channels
    and L5 to a device port only.
    """

    def measure(factory_func, port: str) -> OperationCompilationConfig:
        return OperationCompilationConfig(
            factory_func=factory_func,
            factory_kwargs={"port": port, "settings": {"acq_channel": 0}},
        )

    device_config = DeviceCompilationConfig(
        elements={
            "L1": {"measure": measure(StaticSettings, "L1:I")},
            "L2": {"measure": measure(_lead_readout_schedule, "L2:I")},
            "L3": {"measure": measure(StaticSettings, "L3:I")},
            "L4": {"measure": measure(StaticSettings, "L4:I")},
            "L5": {"measure": measure(StaticSettings, "L5:I")},
        },
        clocks={},
        edges={},
    )
    return SerialCompilationConfig(
        name="static_settings",
        keep_original_schedule=keep_original_schedule,
        device_compilation_config=device_config,
        hardware_compilation_config=(
            None
            if hardware is None
            else HardwareCompilationConfig.model_validate(hardware)
        ),
    )


def _compile_static(*operations, hardware: dict | None = METER_HARDWARE):
    """Compile `operations` with `_static_settings_config`."""
    schedule = Schedule("static settings")
    for operation in operations:
        schedule.add(operation)
    return SerialCompiler(name="compiler").compile(
        schedule, config=_static_settings_config(hardware)
    )


@pytest.mark.parametrize(
    "operations, expected",
    [
        ([Measure("L1")], {"meter": {"ch1": {"acq_channel": 0}}}),
        ([Measure("L2")], {"meter": {"ch2": {"acq_channel": 0}}}),
        (
            [Measure("L1"), Measure("L2")],
            {"meter": {"ch1": {"acq_channel": 0}, "ch2": {"acq_channel": 0}}},
        ),
        (
            [SquarePulse(amp=0.1, duration=1e-6, port="q0:mw", clock="cl0.baseband")]
            + [StaticSettings("L1:I", {"acq_channel": 3})],
            {"meter": {"ch1": {"acq_channel": 3}}},
        ),
        (
            [
                PulseCompensation(
                    body=Measure("L1"),
                    max_compensation_amp={"q0:mw": 0.1},
                    time_grid=4e-9,
                    sampling_rate=1e9,
                )
            ],
            {"meter": {"ch1": {"acq_channel": 0}}},
        ),
    ],
)
def test_compile_static_settings(operations, expected):
    compiled = _compile_static(*operations)

    assert compiled["compiled_settings"] == expected
    assert CompiledSchedule.is_valid(compiled)


def test_static_settings_pulse_entry_is_idle():
    (pulse_info,) = StaticSettings("L1:I", {"acq_channel": 0})["pulse_info"]

    static_settings = pulse_info.pop("static_settings")

    assert pulse_info == IdlePulse(0)["pulse_info"][0]
    assert static_settings == {"port": "L1:I", "settings": {"acq_channel": 0}}


def test_compile_static_settings_leaves_the_schedule_unchanged():
    operation = StaticSettings("L1:I", {"acq_channel": 0})
    expected = deepcopy(operation["pulse_info"])
    schedule = Schedule("static settings")
    schedule.add(operation)

    compiled = SerialCompiler(name="compiler").compile(
        schedule, config=_static_settings_config(keep_original_schedule=False)
    )

    assert compiled["compiled_settings"] == {"meter": {"ch1": {"acq_channel": 0}}}
    assert operation["pulse_info"] == expected


@pytest.mark.parametrize(
    "operations, message",
    [
        ([Measure("L1"), Measure("L1")], "'L1:I' is scheduled more than once"),
        ([Measure("L2"), Measure("L2")], "'L2:I' is scheduled more than once"),
        (
            [Measure("L1", acq_index=0), Measure("L1", acq_index=1)],
            "set by more than one",
        ),
        ([Measure("L1"), Measure("L3")], "set by more than one"),
        ([LoopOperation(body=Measure("L1"), repetitions=3)], "control flow"),
        ([ConditionalOperation(body=Measure("L1"), qubit_name="q0")], "control flow"),
        (
            [
                LoopOperation(
                    body=PulseCompensation(
                        body=Measure("L1"),
                        max_compensation_amp={"q0:mw": 0.1},
                        time_grid=4e-9,
                        sampling_rate=1e9,
                    ),
                    repetitions=3,
                )
            ],
            "control flow",
        ),
        ([StaticSettings("L9:I", {})], "exactly one instrument port"),
        ([Measure("L4")], "exactly one instrument port"),
        ([Measure("L5")], "exactly one instrument port"),
    ],
)
def test_compile_static_settings_raises(operations, message):
    with pytest.raises(ValueError, match=message):
        _compile_static(*operations)


def test_compile_static_settings_requires_a_connectivity_graph():
    legacy_hardware = {
        "hardware_description": {},
        "hardware_options": {},
        "connectivity": {"cluster0": {"ref": "internal"}},
    }

    with pytest.raises(TypeError, match="connectivity graph"):
        _compile_static(Measure("L1"), hardware=legacy_hardware)


def test_compile_static_settings_ignores_legacy_connectivity_without_them():
    legacy_hardware = {
        "hardware_description": {},
        "hardware_options": {},
        "connectivity": {"cluster0": {"ref": "internal"}},
    }

    compiled = _compile_static(IdlePulse(4e-9), hardware=legacy_hardware)

    assert compiled["compiled_settings"] == {}


def test_compile_static_settings_without_hardware_config_is_a_no_op():
    compiled = _compile_static(Measure("L1"), hardware=None)

    assert compiled["compiled_settings"] == {}
    with pytest.raises(ValueError, match="would never be applied"):
        _raise_on_uncompiled_static_settings(compiled)


def test_compile_static_settings_error_leaves_the_schedule_unchanged():
    schedule = Schedule("static settings")
    schedule.add(Measure("L1"))
    schedule.add(Measure("L3"))
    with pytest.raises(ValueError, match="set by more than one"):
        SerialCompiler(name="compiler").compile(
            schedule, config=_static_settings_config(keep_original_schedule=False)
        )
    rewired = deepcopy(METER_HARDWARE)
    rewired["connectivity"]["graph"][2] = ["meter.ch5", "L3:I"]

    compiled = SerialCompiler(name="compiler").compile(
        schedule, config=_static_settings_config(rewired, keep_original_schedule=False)
    )

    assert compiled["compiled_settings"] == {
        "meter": {"ch1": {"acq_channel": 0}, "ch5": {"acq_channel": 0}}
    }


def test_recompiling_a_compiled_schedule_follows_the_new_wiring():
    first = _compile_static(Measure("L1"))
    rewired = deepcopy(METER_HARDWARE)
    rewired["connectivity"]["graph"][0] = ["meter.ch5", "L1:I"]

    second = SerialCompiler(name="compiler").compile(
        first, config=_static_settings_config(rewired)
    )

    assert second["compiled_settings"] == {"meter": {"ch5": {"acq_channel": 0}}}


def test_recompiling_after_adding_static_settings_keeps_the_first_ones():
    schedule = Schedule("static settings")
    schedule.add(StaticSettings("L1:I", {"acq_channel": 0}))
    config = _static_settings_config(keep_original_schedule=False)
    SerialCompiler(name="compiler").compile(schedule, config=config)
    schedule.add(StaticSettings("L2:I", {"acq_channel": 1}))

    compiled = SerialCompiler(name="compiler").compile(schedule, config=config)

    assert compiled["compiled_settings"] == {
        "meter": {"ch1": {"acq_channel": 0}, "ch2": {"acq_channel": 1}}
    }


def _config_without_the_pass() -> SerialCompilationConfig:
    """A config whose device passes, like `example_transmon_cfg`, skip the pass."""
    return SerialCompilationConfig(
        name="without compile_static_settings",
        device_compilation_config=DeviceCompilationConfig.model_validate(
            example_transmon_cfg
        ),
        hardware_compilation_config=HardwareCompilationConfig.model_validate(
            METER_HARDWARE
        ),
    )


def test_compile_resets_compiled_settings_of_an_earlier_compile():
    first = _compile_static(StaticSettings("L1:I", {"acq_channel": 0}))

    second = SerialCompiler(name="compiler").compile(
        first, config=_config_without_the_pass()
    )

    assert second["compiled_settings"] == {}


@pytest.mark.parametrize(
    "operation",
    [
        StaticSettings("L1:I", {"acq_channel": 0}),
        LoopOperation(body=StaticSettings("L1:I", {"acq_channel": 0}), repetitions=3),
        PulseCompensation(
            body=StaticSettings("L1:I", {"acq_channel": 0}),
            max_compensation_amp={"q0:mw": 0.1},
            time_grid=4e-9,
            sampling_rate=1e9,
        ),
    ],
    ids=["bare", "in_loop", "in_pulse_compensation"],
)
def test_static_settings_skipped_by_own_compilation_passes_raise(operation):
    schedule = Schedule("static settings")
    schedule.add(operation)
    compiled = SerialCompiler(name="compiler").compile(
        schedule, config=_config_without_the_pass()
    )

    with pytest.raises(ValueError, match="would never be applied"):
        _raise_on_uncompiled_static_settings(compiled)


@pytest.mark.parametrize(
    "operations", [[Measure("L1")], [IdlePulse(4e-9)]], ids=["compiled", "absent"]
)
def test_compiled_or_absent_static_settings_pass_the_check(operations):
    _raise_on_uncompiled_static_settings(_compile_static(*operations))
