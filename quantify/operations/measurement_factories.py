# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
A module containing factory functions for measurements on the quantum-device layer.

These factories are used to take a parametrized representation of on a operation
and use that to create an instance of the operation itself.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Literal
import warnings

import numpy as np

from quantify.enums import BinMode, TimeRef, TimeSource
from quantify.operations.acquisition_library import (
    NumericalSeparatedWeightedIntegration,
    NumericalWeightedIntegration,
    # NumericalWeightedIntegrationComplex,
    SSBIntegrationComplex,
    ThresholdedAcquisition,
    Timetag,
    TimetagTrace,
    Trace,
    TriggerCount,
    WeightedThresholdedAcquisition,
)
from quantify.operations.control_flow_library import ConditionalOperation, LoopOperation
from quantify.operations.gate_library import Measure, X
from quantify.operations.operation import Operation
from quantify.operations.pulse_library import (
    IdlePulse,
    ReferenceMagnitude,
    ResetClockPhase,
    SetClockFrequency,
    SquarePulse,
    VoltageOffset,
)
from quantify.schedules.schedule import Schedule

if TYPE_CHECKING:
    from collections.abc import Hashable


class DispersiveMeasurementFactory:
    """
    Factory class for dispersive measurement schedules.

    Subclass this class to customize only selected steps, such as
    ``add_measurement_pulse``.
    """

    def __new__(
        cls,
        pulse_amp: float,
        pulse_duration: float,
        port: str,
        gate_pulse_amp: float | None,
        gate_port: str | None,
        clock: str,
        acq_duration: float,
        acq_delay: float,
        acq_channel: Hashable,
        acq_channel_override: Hashable | None,
        coords: dict | None,
        acq_index: int | None,
        acq_protocol: str | None,
        pulse_type: Literal["SquarePulse"],
        bin_mode: BinMode | None,
        acq_protocol_default: str,
        reset_clock_phase: bool,
        reference_magnitude: ReferenceMagnitude | None,
        acq_weights_a: list[complex] | np.ndarray | None,
        acq_weights_b: list[complex] | np.ndarray | None,
        acq_weights_sampling_rate: float | None,
        feedback_trigger_label: str | None,
        acq_rotation: float | None,
        acq_threshold: float | None,
        num_points: float | None,
        freq: float | None,
        next_operation_delay: float,
    ) -> Schedule:
        factory = object.__new__(cls)
        return factory.create(
            pulse_amp=pulse_amp,
            pulse_duration=pulse_duration,
            port=port,
            gate_pulse_amp=gate_pulse_amp,
            gate_port=gate_port,
            clock=clock,
            acq_duration=acq_duration,
            acq_delay=acq_delay,
            acq_channel=acq_channel,
            acq_channel_override=acq_channel_override,
            coords=coords,
            acq_index=acq_index,
            acq_protocol=acq_protocol,
            pulse_type=pulse_type,
            bin_mode=bin_mode,
            acq_protocol_default=acq_protocol_default,
            reset_clock_phase=reset_clock_phase,
            reference_magnitude=reference_magnitude,
            acq_weights_a=acq_weights_a,
            acq_weights_b=acq_weights_b,
            acq_weights_sampling_rate=acq_weights_sampling_rate,
            feedback_trigger_label=feedback_trigger_label,
            acq_rotation=acq_rotation,
            acq_threshold=acq_threshold,
            num_points=num_points,
            freq=freq,
            next_operation_delay=next_operation_delay,
        )

    def create(
        self,
        *,
        pulse_amp: float,
        pulse_duration: float,
        port: str,
        gate_pulse_amp: float | None,
        gate_port: str | None,
        clock: str,
        acq_duration: float,
        acq_delay: float,
        acq_channel: Hashable,
        acq_channel_override: Hashable | None,
        coords: dict | None,
        acq_index: int | None,
        acq_protocol: str | None,
        pulse_type: Literal["SquarePulse"],
        bin_mode: BinMode | None,
        acq_protocol_default: str,
        reset_clock_phase: bool,
        reference_magnitude: ReferenceMagnitude | None,
        acq_weights_a: list[complex] | np.ndarray | None,
        acq_weights_b: list[complex] | np.ndarray | None,
        acq_weights_sampling_rate: float | None,
        feedback_trigger_label: str | None,
        acq_rotation: float | None,
        acq_threshold: float | None,
        num_points: float | None,
        freq: float | None,
        next_operation_delay: float,
    ) -> Schedule:
        if bin_mode is None:
            bin_mode = BinMode.AVERAGE

        schedule_data = {}
        if next_operation_delay:
            schedule_data["next_operation_delay"] = next_operation_delay
        subschedule = Schedule("dispersive_measurement", data=schedule_data)

        if acq_protocol != "LongTimeTrace":
            if reset_clock_phase:
                subschedule.add(ResetClockPhase(clock=clock))
            self.add_measurement_pulse(
                subschedule,
                pulse_type=pulse_type,
                pulse_amp=pulse_amp,
                pulse_duration=pulse_duration,
                port=port,
                clock=clock,
                reference_magnitude=reference_magnitude,
            )
            self.add_gate_pulse(
                subschedule,
                gate_pulse_amp=gate_pulse_amp,
                pulse_duration=pulse_duration,
                gate_port=gate_port,
                reference_magnitude=reference_magnitude,
            )

        if acq_protocol is None:
            acq_protocol = acq_protocol_default

        if acq_channel_override is not None:
            acq_channel = acq_channel_override

        self.add_acquisition(
            subschedule,
            acq_protocol=acq_protocol,
            pulse_amp=pulse_amp,
            acq_duration=acq_duration,
            acq_delay=acq_delay,
            acq_channel=acq_channel,
            coords=coords,
            acq_index=acq_index,
            bin_mode=bin_mode,
            port=port,
            clock=clock,
            gate_pulse_amp=gate_pulse_amp,
            gate_port=gate_port,
            acq_weights_a=acq_weights_a,
            acq_weights_b=acq_weights_b,
            acq_weights_sampling_rate=acq_weights_sampling_rate,
            feedback_trigger_label=feedback_trigger_label,
            acq_rotation=acq_rotation,
            acq_threshold=acq_threshold,
            num_points=num_points,
        )

        if freq is not None:
            subschedule_with_freq = Schedule("dispersive_measurement_with_freq")
            subschedule_with_freq.add(
                SetClockFrequency(clock=clock, clock_freq_new=freq)
            )
            subschedule_with_freq.add(subschedule)
            subschedule_with_freq.add(
                SetClockFrequency(clock=clock, clock_freq_new=None)
            )
            return subschedule_with_freq

        return subschedule

    def add_measurement_pulse(
        self,
        subschedule: Schedule,
        *,
        pulse_type: Literal["SquarePulse"],
        pulse_amp: float,
        pulse_duration: float,
        port: str,
        clock: str,
        reference_magnitude: ReferenceMagnitude | None,
    ) -> None:
        if pulse_type == "SquarePulse":
            subschedule.add(
                SquarePulse(
                    amp=pulse_amp,
                    duration=pulse_duration,
                    port=port,
                    clock=clock,
                    reference_magnitude=reference_magnitude,
                ),
                ref_pt="start",
                ref_pt_new="start",
            )
            return
        raise NotImplementedError(
            f'Invalid pulse_type "{pulse_type}" specified as argument to '
            "dispersive_measurement. Currently dispersive_measurement only"
            ' allows "SquarePulse". Please correct your device config.'
        )

    def add_gate_pulse(
        self,
        subschedule: Schedule,
        *,
        gate_pulse_amp: float | None,
        pulse_duration: float,
        gate_port: str | None,
        reference_magnitude: ReferenceMagnitude | None,
    ) -> None:
        if gate_pulse_amp is not None or gate_port is not None:
            subschedule.add(
                SquarePulse(
                    amp=gate_pulse_amp,
                    duration=pulse_duration,
                    port=gate_port,
                    clock="cl0.baseband",
                    reference_magnitude=reference_magnitude,
                ),
                ref_pt="start",
                ref_pt_new="start",
            )

    def add_acquisition(
        self,
        subschedule: Schedule,
        *,
        acq_protocol: str,
        pulse_amp: float,
        acq_duration: float,
        acq_delay: float,
        acq_channel: Hashable,
        coords: dict | None,
        acq_index: int | None,
        bin_mode: BinMode,
        port: str,
        clock: str,
        gate_pulse_amp: float | None,
        gate_port: str | None,
        acq_weights_a: list[complex] | np.ndarray | None,
        acq_weights_b: list[complex] | np.ndarray | None,
        acq_weights_sampling_rate: float | None,
        feedback_trigger_label: str | None,
        acq_rotation: float | None,
        acq_threshold: float | None,
        num_points: float | None,
    ) -> None:
        if acq_protocol == "SSBIntegrationComplex":
            subschedule.add(
                SSBIntegrationComplex(
                    port=port,
                    clock=clock,
                    duration=acq_duration,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    bin_mode=bin_mode,
                    t0=acq_delay,
                ),
                ref_pt="start",
                ref_pt_new="start",
            )
        elif acq_protocol in (
            "NumericalSeparatedWeightedIntegration",
            "NumericalWeightedIntegration",
            "WeightedThresholdedAcquisition",
        ):
            self._add_weighted_acquisition(
                subschedule,
                acq_protocol=acq_protocol,
                acq_duration=acq_duration,
                acq_delay=acq_delay,
                acq_channel=acq_channel,
                coords=coords,
                acq_index=acq_index,
                bin_mode=bin_mode,
                port=port,
                clock=clock,
                acq_weights_a=acq_weights_a,
                acq_weights_b=acq_weights_b,
                acq_weights_sampling_rate=acq_weights_sampling_rate,
                feedback_trigger_label=feedback_trigger_label,
                acq_threshold=acq_threshold,
            )
        elif acq_protocol == "ThresholdedAcquisition":
            subschedule.add(
                ThresholdedAcquisition(
                    port=port,
                    clock=clock,
                    duration=acq_duration,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    bin_mode=bin_mode,
                    t0=acq_delay,
                    feedback_trigger_label=feedback_trigger_label,
                    acq_rotation=acq_rotation,
                    acq_threshold=acq_threshold,
                ),
                ref_pt="start",
                ref_pt_new="start",
            )
        elif acq_protocol == "Trace":
            subschedule.add(
                Trace(
                    port=port,
                    clock=clock,
                    duration=acq_duration,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    t0=acq_delay,
                ),
                ref_pt="start",
                ref_pt_new="start",
            )
        elif acq_protocol == "LongTimeTrace":
            self._add_long_time_trace(
                subschedule,
                pulse_amp=pulse_amp,
                acq_duration=acq_duration,
                acq_delay=acq_delay,
                coords=coords,
                acq_index=acq_index,
                bin_mode=bin_mode,
                port=port,
                clock=clock,
                gate_pulse_amp=gate_pulse_amp,
                gate_port=gate_port,
                num_points=num_points,
            )
        else:
            raise ValueError(f'Acquisition protocol "{acq_protocol}" is not supported.')

    def _add_weighted_acquisition(
        self,
        subschedule: Schedule,
        *,
        acq_protocol: str,
        acq_duration: float,
        acq_delay: float,
        acq_channel: Hashable,
        coords: dict | None,
        acq_index: int | None,
        bin_mode: BinMode,
        port: str,
        clock: str,
        acq_weights_a: list[complex] | np.ndarray | None,
        acq_weights_b: list[complex] | np.ndarray | None,
        acq_weights_sampling_rate: float | None,
        feedback_trigger_label: str | None,
        acq_threshold: float | None,
    ) -> None:
        if (
            acq_weights_a is None
            or acq_weights_b is None
            or acq_weights_sampling_rate is None
        ):
            raise TypeError(
                f"Keyword arguments 'acq_weights_a', 'acq_weights_b' and "
                f"'acq_weights_sampling_rate' must not be None when {acq_protocol=} is "
                f"selected. These arguments can be specified in the device "
                f"configuration."
            )

        dur_from_weights = len(acq_weights_a) / acq_weights_sampling_rate
        if not math.isclose(acq_duration, dur_from_weights):
            warnings.warn(
                f"The specified weights and sampling rate lead to a weighted "
                f"integration duration of {dur_from_weights:0.1e} s, which is "
                f"different from the specified default acquisition duration of "
                f"{acq_duration:0.1e} s. The default acquisition duration will be "
                f"ignored for weighted acquisition.",
                UserWarning,
            )

        if acq_protocol == "NumericalSeparatedWeightedIntegration":
            subschedule.add(
                NumericalSeparatedWeightedIntegration(
                    port=port,
                    clock=clock,
                    weights_a=acq_weights_a,
                    weights_b=acq_weights_b,
                    weights_sampling_rate=acq_weights_sampling_rate,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    bin_mode=bin_mode,
                    t0=acq_delay,
                ),
                ref_pt="start",
                ref_pt_new="start",
            )
        elif acq_protocol == "NumericalWeightedIntegration":
            subschedule.add(
                NumericalWeightedIntegration(
                    port=port,
                    clock=clock,
                    weights_a=acq_weights_a,
                    weights_b=acq_weights_b,
                    weights_sampling_rate=acq_weights_sampling_rate,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    bin_mode=bin_mode,
                    t0=acq_delay,
                ),
                ref_pt="start",
                ref_pt_new="start",
            )
        elif acq_protocol == "WeightedThresholdedAcquisition":
            subschedule.add(
                WeightedThresholdedAcquisition(
                    port=port,
                    clock=clock,
                    weights_a=acq_weights_a,
                    weights_b=acq_weights_b,
                    weights_sampling_rate=acq_weights_sampling_rate,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    bin_mode=bin_mode,
                    t0=acq_delay,
                    feedback_trigger_label=feedback_trigger_label,
                    acq_threshold=acq_threshold,
                ),
                ref_pt="start",
                ref_pt_new="start",
            )

    def _add_long_time_trace(
        self,
        subschedule: Schedule,
        *,
        pulse_amp: float,
        acq_duration: float,
        acq_delay: float,
        coords: dict | None,
        acq_index: int | None,
        bin_mode: BinMode,
        port: str,
        clock: str,
        gate_pulse_amp: float | None,
        gate_port: str | None,
        num_points: float | None,
    ) -> None:
        if bin_mode != BinMode.APPEND:
            raise ValueError(
                f"For measurement protocol 'LongTimeTrace' bin_mode set to "
                f"'{bin_mode}', but only 'BinMode.APPEND' is supported."
            )
        if not isinstance(num_points, int):
            raise ValueError(
                "For measurement protocol 'LongTimeTrace', "
                f"num_points is set to '{num_points}',"
                "but only integer values are supported."
            )

        pulse_op = VoltageOffset(
            offset_path_I=np.real(pulse_amp),
            offset_path_Q=np.imag(pulse_amp),
            port=port,
            clock=clock,
        )
        subschedule.add(pulse_op)

        if gate_pulse_amp is not None or gate_port is not None:
            gate_pulse_op = SquarePulse(
                amp=np.real(gate_pulse_amp),
                duration=num_points * acq_duration,
                port=gate_port,
                clock="cl0.baseband",
            )
            subschedule.add(gate_pulse_op)

        loop_subschedule = Schedule("loop_SSB")
        acquisition = SSBIntegrationComplex(
            port=port,
            clock=clock,
            duration=acq_duration,
            acq_channel=0,
            coords=coords,
            acq_index=acq_index,
            bin_mode=bin_mode,
            t0=0,
        )
        loop_subschedule.add(ResetClockPhase(clock=clock))
        loop_subschedule.add(acquisition, ref_pt="start", ref_pt_new="start")
        subschedule.add(
            LoopOperation(
                body=loop_subschedule,
                repetitions=num_points,
            ),
            rel_time=acq_delay,
            ref_pt="start",
            ref_pt_new="start",
        )

        pulse_op_off = VoltageOffset(
            offset_path_I=0,
            offset_path_Q=0,
            port=port,
            clock=clock,
        )
        subschedule.add(pulse_op_off)
        subschedule.add(IdlePulse(duration=4e-9))


class DispersiveMeasurementSpinFactory(DispersiveMeasurementFactory):
    """Factory class for spin-qubit dispersive measurement."""


class DispersiveMeasurementTransmonFactory(DispersiveMeasurementFactory):
    """Factory class for transmon dispersive measurement."""

    def __new__(
        cls,
        pulse_amp: float,
        pulse_duration: float,
        port: str,
        clock: str,
        acq_duration: float,
        acq_delay: float,
        acq_channel: Hashable,
        acq_channel_override: Hashable | None,
        coords: dict | None,
        acq_index: int | None,
        acq_protocol: str | None,
        pulse_type: Literal["SquarePulse"] = "SquarePulse",
        bin_mode: BinMode | None = BinMode.AVERAGE,
        acq_protocol_default: str = "SSBIntegrationComplex",
        reset_clock_phase: bool = True,
        reference_magnitude: ReferenceMagnitude | None = None,
        acq_weights_a: list[complex] | np.ndarray | None = None,
        acq_weights_b: list[complex] | np.ndarray | None = None,
        acq_weights_sampling_rate: float | None = None,
        feedback_trigger_label: str | None = None,
        acq_rotation: float | None = None,
        acq_threshold: float | None = None,
        num_points: float | None = None,
        freq: float | None = None,
        next_operation_delay: float = 0,
    ) -> Schedule:
        return super().__new__(
            cls,
            pulse_amp=pulse_amp,
            pulse_duration=pulse_duration,
            port=port,
            gate_pulse_amp=None,
            gate_port=None,
            clock=clock,
            acq_duration=acq_duration,
            acq_delay=acq_delay,
            acq_channel=acq_channel,
            acq_channel_override=acq_channel_override,
            coords=coords,
            acq_index=acq_index,
            acq_protocol=acq_protocol,
            pulse_type=pulse_type,
            bin_mode=bin_mode,
            acq_protocol_default=acq_protocol_default,
            reset_clock_phase=reset_clock_phase,
            reference_magnitude=reference_magnitude,
            acq_weights_a=acq_weights_a,
            acq_weights_b=acq_weights_b,
            acq_weights_sampling_rate=acq_weights_sampling_rate,
            feedback_trigger_label=feedback_trigger_label,
            acq_rotation=acq_rotation,
            acq_threshold=acq_threshold,
            num_points=num_points,
            freq=freq,
            next_operation_delay=next_operation_delay,
        )


def _dispersive_measurement(
    pulse_amp: float,
    pulse_duration: float,
    port: str,
    gate_pulse_amp: float | None,
    gate_port: str | None,
    clock: str,
    acq_duration: float,
    acq_delay: float,
    acq_channel: Hashable,
    acq_channel_override: Hashable | None,
    coords: dict | None,
    acq_index: int | None,
    acq_protocol: str | None,
    pulse_type: Literal["SquarePulse"],
    bin_mode: BinMode | None,
    acq_protocol_default: str,
    reset_clock_phase: bool,
    reference_magnitude: ReferenceMagnitude | None,
    acq_weights_a: list[complex] | np.ndarray | None,
    acq_weights_b: list[complex] | np.ndarray | None,
    acq_weights_sampling_rate: float | None,
    feedback_trigger_label: str | None,
    acq_rotation: float | None,
    acq_threshold: float | None,
    num_points: float | None,
    freq: float | None,
    next_operation_delay: float = 0,
) -> Schedule:
    """Backward-compatible wrapper around :class:`DispersiveMeasurementFactory`."""
    return DispersiveMeasurementFactory(
        pulse_amp=pulse_amp,
        pulse_duration=pulse_duration,
        port=port,
        gate_pulse_amp=gate_pulse_amp,
        gate_port=gate_port,
        clock=clock,
        acq_duration=acq_duration,
        acq_delay=acq_delay,
        acq_channel=acq_channel,
        acq_channel_override=acq_channel_override,
        coords=coords,
        acq_index=acq_index,
        acq_protocol=acq_protocol,
        pulse_type=pulse_type,
        bin_mode=bin_mode,
        acq_protocol_default=acq_protocol_default,
        reset_clock_phase=reset_clock_phase,
        reference_magnitude=reference_magnitude,
        acq_weights_a=acq_weights_a,
        acq_weights_b=acq_weights_b,
        acq_weights_sampling_rate=acq_weights_sampling_rate,
        feedback_trigger_label=feedback_trigger_label,
        acq_rotation=acq_rotation,
        acq_threshold=acq_threshold,
        num_points=num_points,
        freq=freq,
        next_operation_delay=next_operation_delay,
    )


def dispersive_measurement_transmon(
    pulse_amp: float,
    pulse_duration: float,
    port: str,
    clock: str,
    acq_duration: float,
    acq_delay: float,
    acq_channel: Hashable,
    acq_channel_override: Hashable | None,
    coords: dict | None,
    acq_index: int | None,
    acq_protocol: str | None,
    pulse_type: Literal["SquarePulse"] = "SquarePulse",
    bin_mode: BinMode | None = BinMode.AVERAGE,
    acq_protocol_default: str = "SSBIntegrationComplex",
    reset_clock_phase: bool = True,
    reference_magnitude: ReferenceMagnitude | None = None,
    acq_weights_a: list[complex] | np.ndarray | None = None,
    acq_weights_b: list[complex] | np.ndarray | None = None,
    acq_weights_sampling_rate: float | None = None,
    feedback_trigger_label: str | None = None,
    acq_rotation: float | None = None,
    acq_threshold: float | None = None,
    num_points: float | None = None,
    freq: float | None = None,
    next_operation_delay: float = 0,
) -> Schedule:
    """
    Creates a dispersive measurement schedule for a transmon qubit.

    Parameters
    ----------
    pulse_amp
        The amplitude of the pulse.
    pulse_duration
        The duration of the pulse.
    port
        The port for the pulse.
    clock
        The clock for the pulse.
    acq_duration
        The duration of the acquisition.
    acq_delay
        The delay before the acquisition starts.
    acq_channel
        The acquisition channel.
    acq_channel_override
        An optional override for the acquisition channel.
    coords
        Coords.
    acq_index
        The index of the acquisition.
    acq_protocol
        The acquisition protocol to use.
    pulse_type
        The type of pulse to use. Default is "SquarePulse".
    bin_mode
        The binning mode for the acquisition. Default is BinMode.AVERAGE.
    acq_protocol_default
        The default acquisition protocol to use. Default is "SSBIntegrationComplex".
    reset_clock_phase
        Whether to reset the clock phase. Default is True.
    reference_magnitude
        An optional reference magnitude.
    acq_weights_a
        Optional acquisition weights A.
    acq_weights_b
        Optional acquisition weights B.
    acq_weights_sampling_rate
        The sampling rate for the acquisition weights.
    feedback_trigger_label
        Optional feedback trigger label.
    acq_rotation
        Optional acquisition rotation.
    acq_threshold
        Optional acquisition threshold.
    num_points
        Optional number of points for the acquisition.
    freq
        Optional frequency to override clock for this operation.
    next_operation_delay
        Delay in seconds that the next operation is delayed. Default is 0.

    Returns
    -------
    :
        The resulting schedule for the dispersive measurement.

    """
    return DispersiveMeasurementTransmonFactory(
        pulse_amp=pulse_amp,
        pulse_duration=pulse_duration,
        port=port,
        clock=clock,
        acq_duration=acq_duration,
        acq_delay=acq_delay,
        acq_channel=acq_channel,
        acq_channel_override=acq_channel_override,
        coords=coords,
        acq_index=acq_index,
        acq_protocol=acq_protocol,
        pulse_type=pulse_type,
        bin_mode=bin_mode,
        acq_protocol_default=acq_protocol_default,
        reset_clock_phase=reset_clock_phase,
        reference_magnitude=reference_magnitude,
        acq_weights_a=acq_weights_a,
        acq_weights_b=acq_weights_b,
        acq_weights_sampling_rate=acq_weights_sampling_rate,
        feedback_trigger_label=feedback_trigger_label,
        acq_rotation=acq_rotation,
        acq_threshold=acq_threshold,
        num_points=num_points,
        freq=freq,
        next_operation_delay=next_operation_delay,
    )


def dispersive_measurement_spin(
    pulse_amp: float,
    pulse_duration: float,
    port: str,
    gate_pulse_amp: float | None,
    gate_port: str | None,
    clock: str,
    acq_duration: float,
    acq_delay: float,
    acq_channel: Hashable,
    acq_channel_override: Hashable | None,
    coords: dict | None,
    acq_index: int | None,
    acq_protocol: str | None,
    pulse_type: Literal["SquarePulse"] = "SquarePulse",
    bin_mode: BinMode | None = BinMode.AVERAGE,
    acq_protocol_default: str = "SSBIntegrationComplex",
    reset_clock_phase: bool = True,
    reference_magnitude: ReferenceMagnitude | None = None,
    acq_weights_a: list[complex] | np.ndarray | None = None,
    acq_weights_b: list[complex] | np.ndarray | None = None,
    acq_weights_sampling_rate: float | None = None,
    feedback_trigger_label: str | None = None,
    acq_rotation: float | None = None,
    acq_threshold: float | None = None,
    num_points: float | None = None,
    freq: float | None = None,
    next_operation_delay: float = 0,
) -> Schedule:
    """
    Creates a dispersive measurement schedule for a spin qubit.

    Parameters
    ----------
    pulse_amp
        The amplitude of the pulse.
    pulse_duration
        The duration of the pulse.
    port
        The port for the pulse.
    clock
        The clock for the pulse.
    acq_duration
        The duration of the acquisition.
    acq_delay
        The delay before the acquisition starts.
    acq_channel
        The acquisition channel.
    acq_channel_override
        An optional override for the acquisition channel.
    coords
        Coords.
    acq_index
        The index of the acquisition.
    acq_protocol
        The acquisition protocol to use.
    pulse_type
        The type of pulse to use. Default is "SquarePulse".
    bin_mode
        The binning mode for the acquisition. Default is BinMode.AVERAGE.
    acq_protocol_default
        The default acquisition protocol to use. Default is "SSBIntegrationComplex".
    reset_clock_phase
        Whether to reset the clock phase. Default is True.
    reference_magnitude
        An optional reference magnitude.
    acq_weights_a
        Optional acquisition weights A.
    acq_weights_b
        Optional acquisition weights B.
    acq_weights_sampling_rate
        The sampling rate for the acquisition weights.
    feedback_trigger_label
        Optional feedback trigger label.
    acq_rotation
        Optional acquisition rotation.
    acq_threshold
        Optional acquisition threshold.
    num_points
        Optional number of points for the acquisition.
    gate_pulse_amp
        Optional amplitude for the gate pulse.
    gate_port
        Optional port for the gate pulse.
    freq
        Optional frequency to override clock for this operation.
    next_operation_delay
        Delay in seconds that the next operation is delayed. Default is 0.

    Returns
    -------
    :
        The resulting schedule for the dispersive measurement.

    """
    return DispersiveMeasurementSpinFactory(
        pulse_amp=pulse_amp,
        pulse_duration=pulse_duration,
        port=port,
        gate_pulse_amp=gate_pulse_amp,
        gate_port=gate_port,
        clock=clock,
        acq_duration=acq_duration,
        acq_delay=acq_delay,
        acq_channel=acq_channel,
        acq_channel_override=acq_channel_override,
        coords=coords,
        acq_index=acq_index,
        acq_protocol=acq_protocol,
        pulse_type=pulse_type,
        bin_mode=bin_mode,
        acq_protocol_default=acq_protocol_default,
        reset_clock_phase=reset_clock_phase,
        reference_magnitude=reference_magnitude,
        acq_weights_a=acq_weights_a,
        acq_weights_b=acq_weights_b,
        acq_weights_sampling_rate=acq_weights_sampling_rate,
        feedback_trigger_label=feedback_trigger_label,
        acq_rotation=acq_rotation,
        acq_threshold=acq_threshold,
        num_points=num_points,
        freq=freq,
        next_operation_delay=next_operation_delay,
    )


class OpticalMeasurementFactory:
    """
    Factory class for optical measurement operations.

    Subclass this class to customize pulse generation or acquisition creation.
    """

    def __new__(
        cls,
        pulse_amplitudes: list[float],
        pulse_durations: list[float],
        pulse_ports: list[str],
        pulse_clocks: list[str],
        acq_duration: float,
        acq_delay: float,
        acq_port: str,
        acq_clock: str,
        acq_channel: Hashable,
        acq_channel_override: Hashable | None,
        coords: dict | None,
        acq_index: int,
        bin_mode: BinMode | None,
        acq_protocol: (
            Literal["Trace", "TriggerCount", "Timetag", "TimetagTrace"] | None
        ),
        acq_protocol_default: Literal["Trace", "TriggerCount"],
        pulse_type: Literal["SquarePulse"],
        acq_time_source: TimeSource | None = None,
        acq_time_ref: TimeRef | None = None,
    ) -> Operation:
        factory = object.__new__(cls)
        return factory.create(
            pulse_amplitudes=pulse_amplitudes,
            pulse_durations=pulse_durations,
            pulse_ports=pulse_ports,
            pulse_clocks=pulse_clocks,
            acq_duration=acq_duration,
            acq_delay=acq_delay,
            acq_port=acq_port,
            acq_clock=acq_clock,
            acq_channel=acq_channel,
            acq_channel_override=acq_channel_override,
            coords=coords,
            acq_index=acq_index,
            bin_mode=bin_mode,
            acq_protocol=acq_protocol,
            acq_protocol_default=acq_protocol_default,
            pulse_type=pulse_type,
            acq_time_source=acq_time_source,
            acq_time_ref=acq_time_ref,
        )

    def create(
        self,
        *,
        pulse_amplitudes: list[float],
        pulse_durations: list[float],
        pulse_ports: list[str],
        pulse_clocks: list[str],
        acq_duration: float,
        acq_delay: float,
        acq_port: str,
        acq_clock: str,
        acq_channel: Hashable,
        acq_channel_override: Hashable | None,
        coords: dict | None,
        acq_index: int,
        bin_mode: BinMode | None,
        acq_protocol: (
            Literal["Trace", "TriggerCount", "Timetag", "TimetagTrace"] | None
        ),
        acq_protocol_default: Literal["Trace", "TriggerCount"],
        pulse_type: Literal["SquarePulse"],
        acq_time_source: TimeSource | None,
        acq_time_ref: TimeRef | None,
    ) -> Operation:
        if bin_mode is None:
            bin_mode = BinMode.APPEND

        if (
            not len(pulse_amplitudes)
            == len(pulse_durations)
            == len(pulse_ports)
            == len(pulse_clocks)
        ):
            raise ValueError(
                "For multiple optical excitations, lists must have same length:\n"
                + f"{len(pulse_amplitudes)=},\n"
                + f"{len(pulse_durations)=},\n"
                + f"{len(pulse_ports)=},\n"
                + f"{len(pulse_clocks)=}"
            )

        t0_pulse = max(0, -acq_delay)
        t0_acquisition = max(0, acq_delay)
        device_op = Operation("OpticalMeasurement")

        self.add_excitation_pulses(
            device_op,
            pulse_type=pulse_type,
            pulse_amplitudes=pulse_amplitudes,
            pulse_durations=pulse_durations,
            pulse_ports=pulse_ports,
            pulse_clocks=pulse_clocks,
            t0_pulse=t0_pulse,
        )

        if acq_protocol is None:
            acq_protocol = acq_protocol_default
        if acq_channel_override is not None:
            acq_channel = acq_channel_override

        self.add_acquisition(
            device_op,
            acq_protocol=acq_protocol,
            acq_port=acq_port,
            acq_clock=acq_clock,
            acq_duration=acq_duration,
            t0_acquisition=t0_acquisition,
            acq_channel=acq_channel,
            coords=coords,
            acq_index=acq_index,
            bin_mode=bin_mode,
            acq_time_source=acq_time_source,
            acq_time_ref=acq_time_ref,
        )

        return device_op

    def add_excitation_pulses(
        self,
        device_op: Operation,
        *,
        pulse_type: Literal["SquarePulse"],
        pulse_amplitudes: list[float],
        pulse_durations: list[float],
        pulse_ports: list[str],
        pulse_clocks: list[str],
        t0_pulse: float,
    ) -> None:
        if pulse_type == "SquarePulse":
            settings = zip(
                pulse_amplitudes,
                pulse_durations,
                pulse_ports,
                pulse_clocks,
            )
            for amp, dur, port, clock in settings:
                device_op.add_pulse(
                    SquarePulse(
                        amp=amp,
                        duration=dur,
                        port=port,
                        clock=clock,
                        t0=t0_pulse,
                    )
                )
            return
        raise NotImplementedError(
            f"Invalid pulse_type '{pulse_type}' specified as argument to "
            f"optical_measurement. Currently, only 'SquarePulse' is accepted. "
            f"Please correct your device config."
        )

    def add_acquisition(
        self,
        device_op: Operation,
        *,
        acq_protocol: Literal["Trace", "TriggerCount", "Timetag", "TimetagTrace"],
        acq_port: str,
        acq_clock: str,
        acq_duration: float,
        t0_acquisition: float,
        acq_channel: Hashable,
        coords: dict | None,
        acq_index: int,
        bin_mode: BinMode,
        acq_time_source: TimeSource | None,
        acq_time_ref: TimeRef | None,
    ) -> None:
        if acq_protocol == "TriggerCount":
            device_op.add_acquisition(
                TriggerCount(
                    port=acq_port,
                    clock=acq_clock,
                    duration=acq_duration,
                    t0=t0_acquisition,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    bin_mode=bin_mode,
                )
            )
        elif acq_protocol == "Trace":
            device_op.add_acquisition(
                Trace(
                    port=acq_port,
                    clock=acq_clock,
                    duration=acq_duration,
                    t0=t0_acquisition,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    bin_mode=bin_mode,
                )
            )
        elif acq_protocol == "Timetag":
            timetag_args = {}
            if acq_time_source is not None:
                timetag_args["time_source"] = acq_time_source
            if acq_time_ref is not None:
                timetag_args["time_ref"] = acq_time_ref
            device_op.add_acquisition(
                Timetag(
                    port=acq_port,
                    clock=acq_clock,
                    duration=acq_duration,
                    t0=t0_acquisition,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    bin_mode=bin_mode,
                    **timetag_args,
                )
            )
        elif acq_protocol == "TimetagTrace":
            timetag_args = {}
            if acq_time_ref is not None:
                timetag_args["time_ref"] = acq_time_ref
            device_op.add_acquisition(
                TimetagTrace(
                    port=acq_port,
                    clock=acq_clock,
                    duration=acq_duration,
                    t0=t0_acquisition,
                    acq_channel=acq_channel,
                    coords=coords,
                    acq_index=acq_index,
                    bin_mode=bin_mode,
                    **timetag_args,
                )
            )
        else:
            raise NotImplementedError(
                f"Acquisition protocol '{acq_protocol}' is not supported. "
                f"Currently, only 'TriggerCount' and 'Trace' are accepted."
            )


def optical_measurement(
    pulse_amplitudes: list[float],
    pulse_durations: list[float],
    pulse_ports: list[str],
    pulse_clocks: list[str],
    acq_duration: float,
    acq_delay: float,
    acq_port: str,
    acq_clock: str,
    acq_channel: Hashable,
    acq_channel_override: Hashable | None,
    coords: dict | None,
    acq_index: int,
    bin_mode: BinMode | None,
    acq_protocol: Literal["Trace", "TriggerCount", "Timetag", "TimetagTrace"] | None,
    acq_protocol_default: Literal["Trace", "TriggerCount"],
    pulse_type: Literal["SquarePulse"],
    acq_time_source: TimeSource | None = None,
    acq_time_ref: TimeRef | None = None,
) -> Operation:
    """Backward-compatible wrapper around :class:`OpticalMeasurementFactory`."""
    return OpticalMeasurementFactory(
        pulse_amplitudes=pulse_amplitudes,
        pulse_durations=pulse_durations,
        pulse_ports=pulse_ports,
        pulse_clocks=pulse_clocks,
        acq_duration=acq_duration,
        acq_delay=acq_delay,
        acq_port=acq_port,
        acq_clock=acq_clock,
        acq_channel=acq_channel,
        acq_channel_override=acq_channel_override,
        coords=coords,
        acq_index=acq_index,
        bin_mode=bin_mode,
        acq_protocol=acq_protocol,
        acq_protocol_default=acq_protocol_default,
        pulse_type=pulse_type,
        acq_time_source=acq_time_source,
        acq_time_ref=acq_time_ref,
    )


def conditional_reset(
    qubit: str, feedback_delay: float, bin_mode: BinMode | str | None = None
) -> Schedule:
    r"""
    Generate a schedule that resets a qubit to :math:`|0\rangle` using feedback.

    Also known as active reset. The qubit is measured with a thresholded
    acquisition, and an X gate is played only if the result is :math:`|1\rangle`.

    Schedule sequence
        .. centered:: Measure -- feedback_delay -- Conditional X

    .. warning::

        Currently, the qubit's readout and drive must be on modules in the same
        Qblox cluster. Otherwise the schedule compiles and runs without an error,
        but the X is never played.

    See :ref:`sec-control-flow-conditional-reset` for the other limitations and
    how to check that the reset works.

    Parameters
    ----------
    qubit
        The name of the device element to reset, e.g. :code:`"q0"`.
    feedback_delay
        Time in seconds between the end of the measurement and the start of the
        conditional X. It must be longer than the time the hardware takes to deliver
        the measurement result to the drive sequencer; if it is too short, the X is
        never played.
    bin_mode
        Bin mode of the reset's measurement. ``None`` (the default) averages it over
        the repetitions; ``BinMode.APPEND`` keeps the decision of every shot.

    Returns
    -------
    :
        A conditional reset subschedule, to be added to a parent schedule with
        :meth:`~quantify.schedules.schedule.Schedule.add`.

    """
    qubit_name = qubit

    schedule = Schedule("Conditional Reset")
    schedule.add(
        Measure(
            qubit_name,
            acq_protocol="ThresholdedAcquisition",
            bin_mode=bin_mode,
            feedback_trigger_label=qubit_name,
        ),
        label="Measurement",
    )
    schedule.add(
        ConditionalOperation(
            body=X(qubit_name),
            qubit_name=qubit_name,
            # The time qblox-scheduler reserves after a conditional body
            # (its MIN_TIME_BETWEEN_OPERATIONS) to end conditional playback.
            hardware_buffer_time=4e-9,
        ),
        rel_time=feedback_delay,
    )
    return schedule
