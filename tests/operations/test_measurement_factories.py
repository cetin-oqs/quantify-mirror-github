from __future__ import annotations

import numpy as np
import pytest

from quantify.enums import BinMode
from quantify.operations.control_flow_library import ConditionalOperation
from quantify.operations.gate_library import Measure, X
from quantify.operations.measurement_factories import (
    conditional_reset,
    optical_measurement,
)
from quantify.schedules.schedule import Schedule


@pytest.fixture
def typical_kwargs_optical_measurement_single_pulse():
    """Default keyword arguments for optical_measurement function.

    Missing are the optional arguments.
    """
    return {
        "pulse_amplitudes": [0.23],
        "pulse_durations": [100e-6],
        "pulse_ports": ["pulse_port_name"],
        "pulse_clocks": ["pulse_clock_name"],
        "acq_duration": 200e-6,
        "acq_delay": 0,
        "acq_port": "acq_port_name",
        "acq_clock": "acq_clock_name",
        "acq_channel_override": None,
        "acq_channel": -1,
        "coords": None,
        "acq_index": 0,
        "acq_protocol": None,
        "bin_mode": None,
        "acq_protocol_default": "TriggerCount",
        "pulse_type": "SquarePulse",
    }


@pytest.fixture
def typical_kwargs_optical_measurement_multiple_pulses():
    """Default keyword arguments for optical_measurement function.

    Missing are the optional arguments.
    """
    return {
        "pulse_amplitudes": [1, 2],
        "pulse_durations": [50e-9, 70e-9],
        "pulse_ports": ["pulse1_port", "pulse2_port"],
        "pulse_clocks": ["pulse1_clock", "pulse2_clock"],
        "acq_duration": 200e-6,
        "acq_delay": 0,
        "acq_port": "acq_port_name",
        "acq_clock": "acq_clock_name",
        "acq_channel_override": "ch_2",
        "acq_channel": 1,
        "acq_index": 0,
        "coords": None,
        "acq_protocol": None,
        "bin_mode": None,
        "acq_protocol_default": "TriggerCount",
        "pulse_type": "SquarePulse",
    }


def assert_pulse_equal(pulse_info: dict, optical_meas_kwargs: dict, index: int):
    """Assert that info of pulse is equal to arguments used as input to
    optical_meas_kwargs."""
    assert isinstance(pulse_info, dict)
    assert pulse_info["amp"] == optical_meas_kwargs["pulse_amplitudes"][index]
    assert pulse_info["duration"] == optical_meas_kwargs["pulse_durations"][index]
    assert pulse_info["port"] == optical_meas_kwargs["pulse_ports"][index]
    assert pulse_info["clock"] == optical_meas_kwargs["pulse_clocks"][index]
    if optical_meas_kwargs["acq_delay"] >= 0:
        assert pulse_info["t0"] == 0
    else:
        assert pulse_info["t0"] == -optical_meas_kwargs["acq_delay"]


def assert_acquisition_equal(acq_info: dict, optical_meas_kwargs: dict):
    """Assert that info of acquisition is equal to arguments used as input to
    optical_meas_kwargs."""
    assert acq_info["duration"] == optical_meas_kwargs["acq_duration"]
    assert acq_info["port"] == optical_meas_kwargs["acq_port"]
    assert acq_info["clock"] == optical_meas_kwargs["acq_clock"]
    assert (
        acq_info["acq_channel"] == optical_meas_kwargs["acq_channel_override"]
        or optical_meas_kwargs["acq_channel"]
    )
    assert acq_info["acq_index"] == optical_meas_kwargs["acq_index"]
    if optical_meas_kwargs["acq_delay"] >= 0:
        assert acq_info["t0"] == optical_meas_kwargs["acq_delay"]
    else:
        assert acq_info["t0"] == 0


def test_optical_measurement(typical_kwargs_optical_measurement_single_pulse):
    # Arrange
    kwargs = typical_kwargs_optical_measurement_single_pulse

    # Act
    operation = optical_measurement(**kwargs)

    # Assert
    assert operation.valid_acquisition
    assert operation.valid_pulse
    assert len(operation.data["pulse_info"]) == 1
    assert len(operation.data["acquisition_info"]) == 1
    square_pulse_info = operation.data["pulse_info"][0]
    assert_pulse_equal(square_pulse_info, kwargs, 0)


@pytest.mark.parametrize("acq_delay", [-50e-6, 0, 52e-5])
def test_optical_measurement_trigger_count(
    typical_kwargs_optical_measurement_single_pulse, acq_delay
):
    """optical_measurement factory works well with TriggerCount protocol"""
    # Arrange
    kwargs = typical_kwargs_optical_measurement_single_pulse
    kwargs["acq_delay"] = acq_delay
    kwargs["acq_protocol"] = "TriggerCount"

    # Act
    operation = optical_measurement(**kwargs)

    # Assert
    assert isinstance(operation.data["acquisition_info"][0], dict)
    acq_info = operation.data["acquisition_info"][0]
    assert acq_info["protocol"] == "TriggerCount"
    assert acq_info["acq_return_type"] is int
    assert_acquisition_equal(acq_info, kwargs)


@pytest.mark.parametrize("acq_delay", [-50e-6, 0, 52e-5])
def test_optical_measurement_trace(
    typical_kwargs_optical_measurement_single_pulse, acq_delay
):
    """optical_measurement factory works well with Trace protocol"""
    # Arrange
    kwargs = typical_kwargs_optical_measurement_single_pulse
    kwargs["acq_delay"] = acq_delay
    kwargs["acq_protocol"] = "Trace"

    # Act
    operation = optical_measurement(**kwargs)

    # Assert
    assert isinstance(operation.data["acquisition_info"][0], dict)
    acq_info = operation.data["acquisition_info"][0]
    assert acq_info["protocol"] == "Trace"
    assert acq_info["acq_return_type"] == np.ndarray
    assert_acquisition_equal(acq_info, kwargs)


@pytest.mark.parametrize("acq_delay", [-50e-6, 0, 52e-5])
def test_optical_measurement_multiple_pulses(
    typical_kwargs_optical_measurement_multiple_pulses,
    acq_delay,
):
    """``optical_measurement`` returns correct pulses."""
    # Arrange
    kwargs = typical_kwargs_optical_measurement_multiple_pulses
    kwargs["acq_delay"] = acq_delay

    # Act
    operation = optical_measurement(**kwargs)

    # Assert
    assert operation.valid_acquisition
    assert operation.valid_pulse

    assert len(operation.data["pulse_info"]) == len(kwargs["pulse_amplitudes"])
    for index, pulse_info in enumerate(operation.data["pulse_info"]):
        assert isinstance(pulse_info, dict)
        assert_pulse_equal(pulse_info, kwargs, index)

    assert len(operation.data["acquisition_info"]) == 1
    acq_info = operation.data["acquisition_info"][0]
    assert isinstance(acq_info, dict)
    assert_acquisition_equal(acq_info, kwargs)


def test_conditional_reset_returns_measure_and_conditional_operation() -> None:
    # Act
    schedule = conditional_reset("q0", feedback_delay=364e-9)

    # Assert
    assert isinstance(schedule, Schedule)
    operations = list(schedule.operations.values())
    assert len(operations) == 2
    assert isinstance(operations[0], Measure)
    assert isinstance(operations[1], ConditionalOperation)


def test_conditional_reset_feedback_trigger_label_matches() -> None:
    # Act
    schedule = conditional_reset("q0", feedback_delay=364e-9)

    # Assert
    measure, conditional_op = schedule.operations.values()
    measure_label = measure.data["gate_info"]["feedback_trigger_label"]
    conditional_label = conditional_op.data["control_flow_info"][
        "feedback_trigger_label"
    ]
    assert measure_label == "q0"
    assert conditional_label == "q0"
    assert measure_label == conditional_label


def test_conditional_reset_body_is_x_gate_on_same_qubit() -> None:
    # Act
    schedule = conditional_reset("q0", feedback_delay=364e-9)

    # Assert
    _, conditional_op = schedule.operations.values()
    body = conditional_op.data["control_flow_info"]["body"]
    assert isinstance(body, X)
    assert body.data["gate_info"]["device_elements"] == ["q0"]


@pytest.mark.parametrize("bin_mode", [None, BinMode.APPEND])
def test_conditional_reset_passes_bin_mode_to_measure(bin_mode) -> None:
    # Act
    schedule = conditional_reset("q0", feedback_delay=364e-9, bin_mode=bin_mode)

    # Assert
    measure, _ = schedule.operations.values()
    assert measure.data["gate_info"]["bin_mode"] == bin_mode


@pytest.mark.parametrize("feedback_delay", [200e-9, 364e-9, 500e-9])
def test_conditional_reset_uses_feedback_delay_as_rel_time(feedback_delay) -> None:
    # Act
    schedule = conditional_reset("q0", feedback_delay=feedback_delay)

    # Assert
    schedulables = list(schedule.schedulables.values())
    conditional_schedulable = schedulables[1]
    rel_time = conditional_schedulable.data["timing_constraints"][0].rel_time
    assert rel_time == feedback_delay
