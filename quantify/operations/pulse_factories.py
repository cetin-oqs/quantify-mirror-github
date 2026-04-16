# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
A module containing factory functions for pulses on the quantum-device layer.

These factories are used to take a parametrized representation of on a operation
and use that to create an instance of the operation itself.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from quantify.operations import pulse_library

if TYPE_CHECKING:
    from quantify.schedules.schedule import Schedule


class RxyDragPulseFactory:
    """
    Factory class for DRAG-based ``Rxy`` rotations.

    Subclass and override ``calculate_gaussian_amplitude``,
    ``calculate_derivative_amplitude`` or ``build_pulse`` to adjust behavior.
    """

    def __new__(
        cls,
        amp180: float,
        motzoi: float,
        theta: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None = None,
    ) -> pulse_library.DRAGPulse:
        factory = object.__new__(cls)
        return factory.create(
            amp180=amp180,
            motzoi=motzoi,
            theta=theta,
            phi=phi,
            port=port,
            duration=duration,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )

    def create(
        self,
        *,
        amp180: float,
        motzoi: float,
        theta: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.DRAGPulse:
        g_amp = self.calculate_gaussian_amplitude(amp180=amp180, theta=theta)
        d_amp = self.calculate_derivative_amplitude(motzoi=motzoi)
        return self.build_pulse(
            g_amp=g_amp,
            d_amp=d_amp,
            phi=phi,
            port=port,
            duration=duration,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )

    def calculate_gaussian_amplitude(self, *, amp180: float, theta: float) -> float:
        # 180 refers to normalization, theta is in degrees.
        return amp180 * theta / 180

    def calculate_derivative_amplitude(self, *, motzoi: float) -> float:
        return motzoi

    def build_pulse(
        self,
        *,
        g_amp: float,
        d_amp: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.DRAGPulse:
        return pulse_library.DRAGPulse(
            G_amp=g_amp,
            D_amp=d_amp,
            phase=phi,
            port=port,
            duration=duration,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )


class RxyGaussPulseFactory:
    """
    Factory class for Gaussian ``Rxy`` rotations.

    Subclass and override ``calculate_gaussian_amplitude`` or ``build_pulse`` to
    adjust behavior.
    """

    def __new__(
        cls,
        amp180: float,
        theta: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None = None,
    ) -> pulse_library.GaussPulse:
        factory = object.__new__(cls)
        return factory.create(
            amp180=amp180,
            theta=theta,
            phi=phi,
            port=port,
            duration=duration,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )

    def create(
        self,
        *,
        amp180: float,
        theta: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.GaussPulse:
        g_amp = self.calculate_gaussian_amplitude(amp180=amp180, theta=theta)
        return self.build_pulse(
            g_amp=g_amp,
            phi=phi,
            port=port,
            duration=duration,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )

    def calculate_gaussian_amplitude(self, *, amp180: float, theta: float) -> float:
        return amp180 * theta / 180

    def build_pulse(
        self,
        *,
        g_amp: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.GaussPulse:
        return pulse_library.GaussPulse(
            G_amp=g_amp,
            phase=phi,
            port=port,
            duration=duration,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )


class RxyPulseFactory:
    """
    Factory class for NV ``Rxy`` rotations.

    Supports ``SkewedHermitePulse`` and ``GaussPulse``.
    """

    def __new__(
        cls,
        amp180: float,
        skewness: float,
        theta: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        pulse_shape: Literal["SkewedHermitePulse", "GaussPulse"],
        reference_magnitude: pulse_library.ReferenceMagnitude | None = None,
    ) -> pulse_library.SkewedHermitePulse | pulse_library.GaussPulse:
        factory = object.__new__(cls)
        return factory.create(
            amp180=amp180,
            skewness=skewness,
            theta=theta,
            phi=phi,
            port=port,
            duration=duration,
            clock=clock,
            pulse_shape=pulse_shape,
            reference_magnitude=reference_magnitude,
        )

    def create(
        self,
        *,
        amp180: float,
        skewness: float,
        theta: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        pulse_shape: Literal["SkewedHermitePulse", "GaussPulse"],
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.SkewedHermitePulse | pulse_library.GaussPulse:
        amp_theta = self.calculate_amplitude(amp180=amp180, theta=theta)
        if pulse_shape == "SkewedHermitePulse":
            return self.build_skewed_hermite(
                amp_theta=amp_theta,
                skewness=skewness,
                phi=phi,
                port=port,
                duration=duration,
                clock=clock,
                reference_magnitude=reference_magnitude,
            )
        if pulse_shape == "GaussPulse":
            return self.build_gaussian(
                amp_theta=amp_theta,
                phi=phi,
                port=port,
                duration=duration,
                clock=clock,
                reference_magnitude=reference_magnitude,
            )
        raise ValueError(
            f"Unsupported pulse shape: {pulse_shape}. "
            "Use 'SkewedHermitePulse' or 'GaussPulse'."
        )

    def calculate_amplitude(self, *, amp180: float, theta: float) -> float:
        return amp180 * theta / 180

    def build_skewed_hermite(
        self,
        *,
        amp_theta: float,
        skewness: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.SkewedHermitePulse:
        return pulse_library.SkewedHermitePulse(
            amplitude=amp_theta,
            skewness=skewness,
            phase=phi,
            port=port,
            duration=duration,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )

    def build_gaussian(
        self,
        *,
        amp_theta: float,
        phi: float,
        port: str,
        duration: float,
        clock: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.GaussPulse:
        return pulse_library.GaussPulse(
            G_amp=amp_theta,
            phase=phi,
            duration=duration,
            port=port,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )


class NvSpecPulseMWFactory:
    """
    Factory class for NV microwave spectroscopy pulses.

    Supports ``SquarePulse``, ``SkewedHermitePulse`` and ``GaussPulse``.
    """

    def __new__(
        cls,
        duration: float,
        amplitude: float,
        clock: str,
        port: str,
        pulse_shape: Literal["SquarePulse", "SkewedHermitePulse", "GaussPulse"],
        reference_magnitude: pulse_library.ReferenceMagnitude | None = None,
    ) -> (
        pulse_library.SquarePulse
        | pulse_library.SkewedHermitePulse
        | pulse_library.GaussPulse
    ):
        factory = object.__new__(cls)
        return factory.create(
            duration=duration,
            amplitude=amplitude,
            clock=clock,
            port=port,
            pulse_shape=pulse_shape,
            reference_magnitude=reference_magnitude,
        )

    def create(
        self,
        *,
        duration: float,
        amplitude: float,
        clock: str,
        port: str,
        pulse_shape: Literal["SquarePulse", "SkewedHermitePulse", "GaussPulse"],
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> (
        pulse_library.SquarePulse
        | pulse_library.SkewedHermitePulse
        | pulse_library.GaussPulse
    ):
        if pulse_shape == "SquarePulse":
            return self.build_square(
                duration=duration,
                amplitude=amplitude,
                clock=clock,
                port=port,
                reference_magnitude=reference_magnitude,
            )
        if pulse_shape == "SkewedHermitePulse":
            return self.build_skewed_hermite(
                duration=duration,
                amplitude=amplitude,
                clock=clock,
                port=port,
                reference_magnitude=reference_magnitude,
            )
        if pulse_shape == "GaussPulse":
            return self.build_gaussian(
                duration=duration,
                amplitude=amplitude,
                clock=clock,
                port=port,
                reference_magnitude=reference_magnitude,
            )
        raise ValueError(
            f"Unsupported pulse shape: {pulse_shape}. Use 'SquarePulse', "
            "'SkewedHermitePulse', or 'GaussPulse'."
        )

    def build_square(
        self,
        *,
        duration: float,
        amplitude: float,
        clock: str,
        port: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.SquarePulse:
        return pulse_library.SquarePulse(
            amp=amplitude,
            duration=duration,
            port=port,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )

    def build_skewed_hermite(
        self,
        *,
        duration: float,
        amplitude: float,
        clock: str,
        port: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.SkewedHermitePulse:
        return pulse_library.SkewedHermitePulse(
            duration=duration,
            amplitude=amplitude,
            reference_magnitude=reference_magnitude,
            skewness=0,
            phase=0,
            clock=clock,
            port=port,
        )

    def build_gaussian(
        self,
        *,
        duration: float,
        amplitude: float,
        clock: str,
        port: str,
        reference_magnitude: pulse_library.ReferenceMagnitude | None,
    ) -> pulse_library.GaussPulse:
        return pulse_library.GaussPulse(
            G_amp=amplitude,
            phase=0,
            duration=duration,
            port=port,
            clock=clock,
            reference_magnitude=reference_magnitude,
        )


def rxy_drag_pulse(
    amp180: float,
    motzoi: float,
    theta: float,
    phi: float,
    port: str,
    duration: float,
    clock: str,
    reference_magnitude: pulse_library.ReferenceMagnitude | None = None,
) -> pulse_library.DRAGPulse:
    """
    Generate a :class:`~.operations.pulse_library.DRAGPulse` that achieves the right
    rotation angle ``theta`` based on a calibrated pi-pulse amplitude and motzoi
    parameter based on linear interpolation of the pulse amplitudes.

    Parameters
    ----------
    amp180
        Unitless amplitude of excitation pulse to get the maximum 180 degree theta.
    motzoi
        Unitless amplitude of the derivative component, the DRAG-pulse parameter.
    theta
        Angle in degrees to rotate around an equatorial axis on the Bloch sphere.
    phi
        Phase of the pulse in degrees.
    port
        Name of the port where the pulse is played.
    duration
        Duration of the pulse in seconds.
    clock
        Name of the clock used to modulate the pulse.
    reference_magnitude :
        :class:`~quantify.operations.pulse_library.ReferenceMagnitude`
        Optional value for an amplitude / power reference level.
        Uses settings in hardware config if not provided.

    Returns
    -------
    :
        DRAGPulse operation.

    """
    return RxyDragPulseFactory(
        amp180=amp180,
        motzoi=motzoi,
        theta=theta,
        phi=phi,
        port=port,
        duration=duration,
        clock=clock,
        reference_magnitude=reference_magnitude,
    )


def rxy_gauss_pulse(
    amp180: float,
    theta: float,
    phi: float,
    port: str,
    duration: float,
    clock: str,
    reference_magnitude: pulse_library.ReferenceMagnitude | None = None,
) -> pulse_library.GaussPulse:
    """
    Generate a Gaussian drive with :class:`~.operations.pulse_library.GaussPulse`
    that achieves the right rotation angle ``theta`` based on a
    calibrated pi-pulse amplitude.

    Parameters
    ----------
    amp180
        Unitless amplitude of excitation pulse to get the maximum 180 degree theta.
    theta
        Angle in degrees to rotate around an equatorial axis on the Bloch sphere.
    phi
        Phase of the pulse in degrees.
    port
        Name of the port where the pulse is played.
    duration
        Duration of the pulse in seconds.
    clock
        Name of the clock used to modulate the pulse.
    reference_magnitude :
        :class:`~quantify.operations.pulse_library.ReferenceMagnitude`
        Optional scaling value and unit for the unitless amplitude.
        Uses settings in hardware config if not provided.

    Returns
    -------
    :
        GaussPulse operation.

    """
    return RxyGaussPulseFactory(
        amp180=amp180,
        theta=theta,
        phi=phi,
        port=port,
        duration=duration,
        clock=clock,
        reference_magnitude=reference_magnitude,
    )


def phase_shift(
    theta: float,
    clock: str,
) -> pulse_library.ShiftClockPhase:
    """
    Generate a :class:`~.operations.pulse_library.ShiftClockPhase`
    that shifts the phase of the ``clock`` by an angle `theta`.

    Parameters
    ----------
    theta
        Angle to shift the clock by, in degrees.
    clock
        Name of the clock to shift.

    Returns
    -------
    :
        ShiftClockPhase operation.

    """
    return pulse_library.ShiftClockPhase(
        phase_shift=theta,
        clock=clock,
    )


def composite_square_pulse(
    square_amp: float,
    square_duration: float,
    square_port: str,
    square_clock: str,
    virt_z_parent_qubit_phase: float,
    virt_z_parent_qubit_clock: str,
    virt_z_child_qubit_phase: float,
    virt_z_child_qubit_clock: str,
    reference_magnitude: pulse_library.ReferenceMagnitude | None = None,
    t0: float = 0,
) -> pulse_library.SquarePulse:
    """
    An example composite pulse to implement a CZ gate.

    It applies the
    square pulse and then corrects for the phase shifts on both the device elements.

    Parameters
    ----------
    square_amp
        Amplitude of the square envelope.
    square_duration
        The square pulse duration in seconds.
    square_port
        Port of the pulse, must be capable of playing a complex waveform.
    square_clock
        Clock used to modulate the pulse.
    virt_z_parent_qubit_phase
        The phase shift in degrees applied to the parent qubit.
    virt_z_parent_qubit_clock
        The clock of which to shift the phase applied to the parent qubit.
    virt_z_child_qubit_phase
        The phase shift in degrees applied to the child qubit.
    virt_z_child_qubit_clock
        The clock of which to shift the phase applied to the child qubit.
    reference_magnitude :
        :class:`~quantify.operations.pulse_library.ReferenceMagnitude`
        Optional scaling value and unit for the unitless amplitude.
        Uses settings in hardware config if not provided.
    t0
        Time in seconds when to start the pulses relative to the start time
        of the Operation in the Schedule.

    Returns
    -------
    :
        SquarePulse operation.

    """
    # Start the flux pulse
    composite_pulse = pulse_library.SquarePulse(
        amp=square_amp,
        reference_magnitude=reference_magnitude,
        duration=square_duration,
        port=square_port,
        clock=square_clock,
        t0=t0,
    )

    # And at the same time apply clock phase corrections
    composite_pulse.add_pulse(
        pulse_library.ShiftClockPhase(
            phase_shift=virt_z_parent_qubit_phase,
            clock=virt_z_parent_qubit_clock,
            t0=t0,
        )
    )
    composite_pulse.add_pulse(
        pulse_library.ShiftClockPhase(
            phase_shift=virt_z_child_qubit_phase,
            clock=virt_z_child_qubit_clock,
            t0=t0,
        )
    )

    return composite_pulse


def rxy_pulse(
    amp180: float,
    skewness: float,
    theta: float,
    phi: float,
    port: str,
    duration: float,
    clock: str,
    pulse_shape: Literal["SkewedHermitePulse", "GaussPulse"],
    reference_magnitude: pulse_library.ReferenceMagnitude | None = None,
) -> pulse_library.SkewedHermitePulse | pulse_library.GaussPulse:
    """
    Generate a Hermite or Gaussian drive pulse for a specified rotation
    on the Bloch sphere.

    The pulse achieves the desired rotation angle ``theta`` using a calibrated pi-pulse
    amplitude ``amp180``. The shape of the pulse can be either a skewed Hermite pulse
    or a Gaussian pulse, depending on the specified `pulse_shape`.

    Parameters
    ----------
    amp180 : float
        Unitless amplitude of the excitation pulse for a 180-degree rotation.
    skewness : float
        Amplitude correction for the Hermite pulse. A value of 0 results in a standard
        Hermite pulse.
    theta : float
        Rotation angle around an equatorial axis on the Bloch sphere, in degrees.
    phi : float
        Phase of the pulse, in degrees.
    port : str
        Name of the port where the pulse will be played.
    duration : float
        Duration of the pulse, in seconds.
    clock : str
        Name of the clock used to modulate the pulse.
    pulse_shape : Literal["SkewedHermitePulse", "GaussPulse"]
        Shape of the pulse to be generated.
    reference_magnitude : pulse_library.ReferenceMagnitude | None, optional
        Reference magnitude for hardware configuration.
        If not provided, defaults to `None`.

    Returns
    -------
    pulse_library.SkewedHermitePulse | pulse_library.GaussPulse
        The generated pulse operation based on the specified shape and parameters.

    """
    return RxyPulseFactory(
        amp180=amp180,
        skewness=skewness,
        theta=theta,
        phi=phi,
        port=port,
        duration=duration,
        clock=clock,
        pulse_shape=pulse_shape,
        reference_magnitude=reference_magnitude,
    )


def nv_spec_pulse_mw(
    duration: float,
    amplitude: float,
    clock: str,
    port: str,
    pulse_shape: Literal["SquarePulse", "SkewedHermitePulse", "GaussPulse"],
    reference_magnitude: pulse_library.ReferenceMagnitude | None = None,
) -> (
    pulse_library.SquarePulse
    | pulse_library.SkewedHermitePulse
    | pulse_library.GaussPulse
):
    """
    Generate a microwave pulse for spectroscopy experiments.

    The pulse can take one of three shapes: Square, Skewed Hermite, or Gaussian,
    based on the specified `pulse_shape`. This function supports frequency-modulated
    pulses for spectroscopy applications.

    Parameters
    ----------
    duration : float
        Duration of the pulse, in seconds.
    amplitude : float
        Amplitude of the pulse.
    clock : str
        Name of the clock used for frequency modulation.
    port : str
        Name of the port where the pulse is applied.
    pulse_shape : Literal["SquarePulse", "SkewedHermitePulse", "GaussPulse"]
        Shape of the pulse. The default is "SquarePulse".
    reference_magnitude : pulse_library.ReferenceMagnitude | None, optional
        Scaling value and unit for the unitless amplitude. If not provided,
        settings from the hardware configuration are used.

    Returns
    -------
    pulse_library.SquarePulse | pulse_library.SkewedHermitePulse |
        pulse_library.GaussPulse
        The generated pulse operation based on the specified shape and parameters.

    """
    return NvSpecPulseMWFactory(
        duration=duration,
        amplitude=amplitude,
        clock=clock,
        port=port,
        pulse_shape=pulse_shape,
        reference_magnitude=reference_magnitude,
    )


def spin_init_pulse(
    square_duration: float,
    ramp_diff: float,
    parent_port: str,
    parent_clock: str,
    parent_square_amp: float,
    parent_ramp_amp: float,
    parent_ramp_rate: float,
    child_port: str,
    child_clock: str,
    child_square_amp: float,
    child_ramp_amp: float,
    child_ramp_rate: float,
) -> Schedule:
    """Device compilation of the spin init operation."""
    # Import Schedule here to avoid circular import
    from quantify.schedules.schedule import Schedule  # noqa: PLC0415

    spin_init_schedule = Schedule("spin_init")

    spin_init_schedule.add(
        pulse_library.SquarePulse(
            amp=parent_square_amp,
            duration=square_duration,
            port=parent_port,
            clock=parent_clock,
        )
    )

    spin_init_schedule.add(
        pulse_library.SquarePulse(
            amp=child_square_amp,
            duration=square_duration,
            port=child_port,
            clock=child_clock,
        ),
        ref_pt="start",
    )

    parent_ramp_rel_time = abs(min(ramp_diff, 0))

    spin_init_schedule.add(
        pulse_library.RampPulse(
            amp=parent_ramp_amp,
            duration=parent_ramp_amp / parent_ramp_rate,
            port=parent_port,
            clock=parent_clock,
        ),
        ref_pt="end",
        rel_time=parent_ramp_rel_time,
    )

    spin_init_schedule.add(
        pulse_library.RampPulse(
            amp=child_ramp_amp,
            duration=child_ramp_amp / child_ramp_rate,
            port=child_port,
            clock=child_clock,
        ),
        ref_pt="start",
        rel_time=ramp_diff,
    )

    return spin_init_schedule


def non_implemented_pulse(**kwargs) -> Schedule:
    """Raise an error indicating that the requested gate or pulse is not implemented."""
    raise NotImplementedError(
        "The gate or pulse you are trying to use is not implemented yet."
    )
