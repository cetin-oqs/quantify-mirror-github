# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""The module contains definitions related to spin qubit elements."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from qcodes.instrument import InstrumentChannel
from qcodes.instrument.parameter import ManualParameter
from qcodes.utils import validators

from quantify.backends.graph_compilation import (
    DeviceCompilationConfig,
    OperationCompilationConfig,
)
from quantify.device_under_test.device_element import (
    DeviceElement,
    resolve_factory_callable,
)
from quantify.device_under_test.transmon_element import (
    DispersiveMeasurement,
    IdlingReset,
    PulseCompensationModule,
    ReferenceMagnitude,
)
from quantify.helpers.validators import Numbers
from quantify.operations import (
    composite_factories,
    measurement_factories,
    pulse_factories,
    pulse_library,
)

if TYPE_CHECKING:
    from qcodes.instrument.base import InstrumentBase


class PortsChargeSensor(InstrumentChannel):
    """Submodule containing the ports."""

    def __init__(
        self,
        parent: InstrumentBase,
        name: str,
        *,
        gate: str | None = None,
        readout: str | None = None,
    ) -> None:
        """Initialize PortsChargeSensor.

        Parameters
        ----------
        parent
            The parent instrument.
        name
            The name of the submodule.
        gate
            Name of the gate port.
        readout
            Name of the readout port.

        """
        super().__init__(parent=parent, name=name)

        self.gate = ManualParameter(
            name="gate",
            instrument=self,
            initial_value=gate or f"{parent.name}:gt",
        )
        """Name of the element's ohmic gate port."""

        self.readout = ManualParameter(
            name="readout",
            instrument=self,
            initial_value=readout or f"{parent.name}:res",
        )
        """Name of the element's readout port."""


class PortsSpin(PortsChargeSensor):
    """Submodule containing the ports."""

    def __init__(
        self,
        parent: InstrumentBase,
        name: str,
        *,
        microwave: str | None = None,
        gate: str | None = None,
        readout: str | None = None,
    ) -> None:
        """Initialize PortsSpin.

        Parameters
        ----------
        parent
            The parent instrument.
        name
            The name of the submodule.
        microwave
            Name of the microwave port.
        gate
            Name of the gate port.
        readout
            Name of the readout port.

        """
        super().__init__(parent=parent, name=name, gate=gate, readout=readout)

        self.microwave = ManualParameter(
            name="microwave",
            instrument=self,
            initial_value=microwave or f"{parent.name}:mw",
        )
        """Name of the element's microwave port."""


class ClocksFrequenciesSensor(InstrumentChannel):
    """Submodule containing clock frequencies specifying transitions to address."""

    def __init__(
        self,
        parent: InstrumentBase,
        name: str,
        *,
        readout: float = math.nan,
    ) -> None:
        """Initialize ClocksFrequenciesSensor.

        Parameters
        ----------
        parent
            The parent instrument.
        name
            The name of the submodule.
        readout
            Readout frequency.

        """
        super().__init__(parent=parent, name=name)

        self.readout = ManualParameter(
            name="readout",
            instrument=self,
            label="Readout frequency",
            unit="Hz",
            initial_value=readout,
            vals=Numbers(min_value=0, max_value=1e12, allow_nan=True),
        )
        """Frequency of the ro clock. """


class ClocksFrequenciesSpin(ClocksFrequenciesSensor):
    """Submodule containing clock frequencies specifying transitions to address."""

    def __init__(
        self,
        parent: InstrumentBase,
        name: str,
        *,
        f_larmor: float = math.nan,
        readout: float = math.nan,
    ) -> None:
        """Initialize ClocksFrequenciesSpin.

        Parameters
        ----------
        parent
            The parent instrument.
        name
            The name of the submodule.
        f_larmor
            Larmor frequency.
        readout
            Readout frequency.

        """
        super().__init__(parent=parent, name=name, readout=readout)

        self.f_larmor = ManualParameter(
            name="f_larmor",
            instrument=self,
            label="Larmor frequency",
            unit="Hz",
            initial_value=f_larmor,
            vals=Numbers(min_value=0, max_value=1e12, allow_nan=True),
        )
        """Larmor frequency for the spin device element"""


class RxyGaussian(InstrumentChannel):
    """
    Submodule containing parameters for performing an Rxy operation.

    The Rxy operation uses a Gaussian pulse.
    """

    operation_type = "Rxy"
    factory_func = pulse_factories.RxyGaussPulseFactory

    def __init__(
        self,
        parent: InstrumentBase,
        name: str,
        *,
        amp180: float = math.nan,
        duration: float = 20e-9,
        reference_magnitude_dBm: float = math.nan,
        reference_magnitude_V: float = math.nan,
        reference_magnitude_A: float = math.nan,
    ) -> None:
        """Initialize RxyGaussian.

        Parameters
        ----------
        parent
            The parent instrument.
        name
            The name of the submodule.
        amp180
            Amplitude for pi pulse.
        duration
            Duration of the control pulse.
        reference_magnitude_dBm
            Reference magnitude in dBm.
        reference_magnitude_V
            Reference magnitude in V.
        reference_magnitude_A
            Reference magnitude in A.

        """
        super().__init__(parent=parent, name=name)
        self.amp180 = ManualParameter(
            name="amp180",
            instrument=self,
            label=r"$\pi-pulse amplitude$",
            initial_value=amp180,
            unit="",
            vals=Numbers(min_value=-10, max_value=10, allow_nan=True),
        )
        r"""Amplitude required to perform a $\pi$ pulse."""

        self.duration = ManualParameter(
            name="duration",
            instrument=self,
            initial_value=duration,
            unit="s",
            vals=validators.Numbers(min_value=0, max_value=1),
        )
        """Duration of the control pulse."""

        self.add_submodule(
            name="reference_magnitude",
            submodule=ReferenceMagnitude(
                parent=self,
                name="reference_magnitude",
                dBm=reference_magnitude_dBm,
                V=reference_magnitude_V,
                A=reference_magnitude_A,
            ),
        )

    def generate_operation_compilation_config(self) -> OperationCompilationConfig:
        """Generate the compilation config for Rxy operation."""
        return OperationCompilationConfig(
            factory_func=resolve_factory_callable(self.factory_func),
            factory_kwargs={
                "amp180": self.amp180(),
                "port": self.parent.ports.microwave(),
                "clock": f"{self.parent.name}.f_larmor",
                "duration": self.duration(),
                "reference_magnitude": (
                    pulse_library.ReferenceMagnitude.from_parameter(
                        self.reference_magnitude
                    )
                ),
            },
            gate_info_factory_kwargs=[
                "theta",
                "phi",
            ],
        )


class DispersiveMeasurementSpin(DispersiveMeasurement):
    """
    Submodule containing parameters for spin dispersive measurement.

    The generated configuration uses
    :func:`~quantify.operations.measurement_factories.dispersive_measurement_spin`.

    Inherits common readout parameters from
    :class:`~quantify.device_under_test.transmon_element.DispersiveMeasurement`
    and adds ``gate_pulse_amp``.

    Subclassing notes
    -----------------
    When this submodule is selected through ``default_measure``, keep
    ``operation_type = "measure"``.

    For ``BasicSpinElement``, ``generate_operation_compilation_config`` must
    accept ``port``, ``clock``, and ``gate_port`` keyword arguments.

    The usual customization path is to override ``factory_func``. Override
    ``generate_operation_compilation_config`` when keyword mapping or validation
    behavior needs to change.
    """

    operation_type = "measure"
    factory_func = measurement_factories.DispersiveMeasurementSpinFactory

    def __init__(
        self, parent: InstrumentBase, name: str, *, gate_pulse_amp: float = 0, **kwargs
    ) -> None:
        """Initialize DispersiveMeasurementSpin.

        Parameters
        ----------
        parent
            The parent instrument.
        name
            The name of the submodule.
        gate_pulse_amp
            Amplitude of the gate pulse.
        **kwargs
            Additional keyword arguments.

        """
        # Pop integration_time from kwargs to avoid triggering the parent validator
        integration_time = kwargs.pop("integration_time", None)

        super().__init__(parent=parent, name=name, **kwargs)

        # TODO: this should be refactored when we redesign how quantify
        # supports different qubits.
        # See QTFY-738.
        self.integration_time.remove_validator()
        self.integration_time.add_validator(
            vals=validators.Numbers(min_value=0, max_value=10e-3)
        )
        if integration_time is not None:
            self.integration_time(integration_time)

        self.gate_pulse_amp = ManualParameter(
            name="gate_pulse_amp",
            instrument=self,
            initial_value=gate_pulse_amp,
            unit="",
            vals=validators.Numbers(min_value=-1, max_value=1),
        )
        """Amplitude of the gate pulse."""

    def generate_operation_compilation_config(
        self, *, port: str, clock: str, gate_port: str | None = None
    ) -> OperationCompilationConfig:
        """Generate the compilation config for dispersive measurement operation."""
        if gate_port is None:
            raise ValueError(
                "gate_port must be provided for spin dispersive measurement."
            )

        return OperationCompilationConfig(
            factory_func=resolve_factory_callable(self.factory_func),
            factory_kwargs={
                "port": port,
                "clock": clock,
                "gate_port": gate_port,
                "pulse_type": self.pulse_type(),
                "pulse_amp": self.pulse_amp(),
                "gate_pulse_amp": self.gate_pulse_amp(),
                "pulse_duration": self.pulse_duration(),
                "acq_delay": self.acq_delay(),
                "acq_duration": self.integration_time(),
                "acq_channel": self.acq_channel(),
                "acq_protocol_default": "SSBIntegrationComplex",
                "reset_clock_phase": self.reset_clock_phase(),
                "reference_magnitude": (
                    pulse_library.ReferenceMagnitude.from_parameter(
                        self.reference_magnitude
                    )
                ),
                "acq_weights_a": self.acq_weights_a(),
                "acq_weights_b": self.acq_weights_b(),
                "acq_weights_sampling_rate": self.acq_weights_sampling_rate(),
                "acq_rotation": self.acq_rotation(),
                "acq_threshold": self.acq_threshold(),
                "num_points": self.num_points(),
                "freq": None,
            },
            gate_info_factory_kwargs=[
                "acq_channel_override",
                "coords",
                "acq_index",
                "bin_mode",
                "acq_protocol",
                "feedback_trigger_label",
            ],
        )


class BasicSpinElement(DeviceElement):
    """
    A device element representing a Loss-DiVincenzo Spin qubit.
    The element refers to the intrinsic spin-1/2 degree of freedom of
    individual electrons/holes trapped in quantum dots.
    The charge of the particle is coupled to a resonator.

    .. admonition:: Examples

        Qubit parameters can be set through submodule attributes

        .. jupyter-execute::

            from quantify.device_under_test.spin_element import BasicSpinElement

            device_element = BasicSpinElement("q1")

            device_element.rxy.amp180(0.1)
            device_element.measure.pulse_amp(0.25)
            device_element.measure.pulse_duration(300e-9)
            device_element.measure.acq_delay(430e-9)
            device_element.measure.integration_time(1e-6)
            ...


    Parameters
    ----------
    name
        The name of the spin element.
    kwargs
        Can be used to pass submodule initialization data by using submodule name
        as keyword and as argument a dictionary containing the submodule parameter
        names and their value.

    """

    submodules_to_add = {
        "reset": IdlingReset,
        "rxy": RxyGaussian,
        "measure": DispersiveMeasurementSpin,
        "pulse_compensation": PulseCompensationModule,
        "ports": PortsSpin,
        "clock_freqs": ClocksFrequenciesSpin,
    }

    #  TODO replace those submodules with proper parameters,
    #   and set the kwargs parameter type to `Unpack[InstrumentBaseKWArgs]`
    def __init__(self, name: str, **kwargs: Any) -> None:
        """Initialize BasicSpinElement.

        Parameters
        ----------
        name
            The name of the spin element.
        **kwargs
            Additional keyword arguments for submodules.

        """
        submodules_to_add = type(self).submodules_to_add
        selector_overrides = self._pop_selector_overrides(kwargs)
        # the logic below is to support passing a dictionary to the constructor
        # e.g. `DeviceElement("q0", rxy={"amp180": 0.1})`. But we're planning to
        # remove this feature (SE-551).
        submodule_data = {
            sub_name: kwargs.pop(sub_name, {}) for sub_name in submodules_to_add
        }
        super().__init__(name, **kwargs)

        for sub_name, sub_class in submodules_to_add.items():
            self.add_submodule(
                sub_name,
                sub_class(
                    parent=self, name=sub_name, **submodule_data.get(sub_name, {})
                ),
            )

        self.reset: IdlingReset
        """Submodule :class:`~.IdlingReset`."""
        self.rxy: RxyGaussian
        """Submodule :class:`~.RxyGaussian`."""
        self.measure: DispersiveMeasurementSpin
        """Submodule :class:`~.DispersiveMeasurementSpin`."""
        self.pulse_compensation: PulseCompensationModule
        """Submodule :class:`~.PulseCompensationModule`."""
        self.ports: PortsSpin
        """Submodule :class:`~.PortsSpin`."""
        self.clock_freqs: ClocksFrequenciesSpin
        """Submodule :class:`~.ClocksFrequenciesSpin`."""

        self._register_operation_selectors(selector_overrides)

    def _generate_config(self) -> dict[str, dict[str, OperationCompilationConfig]]:
        """
        Generate device configuration for a single qubit trapped in a quantum
        dot. A resonator to perform dispersive readout is attached to the gate
        to perform charge sensing.

        This method is intended to be used when this object is part of a
        device object containing multiple elements.
        """
        reset_submodule = self._resolve_operation_submodule(self.default_reset, "reset")
        rxy_submodule = self._resolve_operation_submodule(self.default_rxy, "Rxy")
        measure_submodule = self._resolve_operation_submodule(
            self.default_measure, "measure"
        )
        pulse_compensation_cfg = (
            self.pulse_compensation.generate_operation_compilation_config(
                port=self.ports.microwave(),
                clock=f"{self.name}.f_larmor",
            )
        )

        device_element_config = {
            f"{self.name}": {
                "reset": reset_submodule.generate_operation_compilation_config(),
                # example of a pulse with a parametrized mapping, using a factory
                "Rxy": rxy_submodule.generate_operation_compilation_config(),
                "Rz": OperationCompilationConfig(
                    factory_func=pulse_factories.phase_shift,
                    factory_kwargs={
                        "clock": f"{self.name}.f_larmor",
                    },
                    gate_info_factory_kwargs=[
                        "theta",
                    ],  # the keys from the gate info to pass to the factory function
                ),
                "H": OperationCompilationConfig(
                    factory_func=composite_factories.hadamard_as_y90z,
                    factory_kwargs={
                        "qubit": f"{self.name}",
                    },
                ),
                # the measurement also has a parametrized mapping, and uses a
                # factory function.
                "measure": measure_submodule.generate_operation_compilation_config(
                    port=self.ports.readout(),
                    clock=f"{self.name}.ro",
                    gate_port=self.ports.gate(),
                ),
                "pulse_compensation": pulse_compensation_cfg,
            }
        }
        return device_element_config

    def generate_device_config(self) -> DeviceCompilationConfig:
        """
        Generate a valid device config.

        The config will be used for the quantify making use of the
        :func:`~.circuit_to_device.compile_circuit_to_device_with_config_validation`
        function.

        This enables the settings of this qubit to be used in isolation.

        .. note:

            This config is only valid for single qubit experiments.
        """
        cfg_dict = {
            "elements": self._generate_config(),
            "clocks": {
                f"{self.name}.f_larmor": self.clock_freqs.f_larmor(),
                f"{self.name}.ro": self.clock_freqs.readout(),
            },
            "edges": {},
        }
        dev_cfg = DeviceCompilationConfig.model_validate(cfg_dict)

        return dev_cfg


class ChargeSensor(DeviceElement):
    """
    A device element representing a Charge Sensor connected to a tank circuit
    to perform dispersive readout.

    .. admonition:: Examples

        Sensor parameters can be set through submodule attributes

        .. jupyter-execute::

            from quantify.device_under_test.spin_element import ChargeSensor

            sensor = ChargeSensor("s1")

            sensor.measure.pulse_amp(0.25)
            sensor.measure.pulse_duration(300e-9)
            sensor.measure.acq_delay(430e-9)
            sensor.measure.integration_time(1e-6)
            ...

    Parameters
    ----------
    name
        The name of the spin element.
    kwargs
        Can be used to pass submodule initialization data by using submodule name
        as keyword and as argument a dictionary containing the submodule parameter
        names and their value.

    """

    submodules_to_add = {
        "measure": DispersiveMeasurementSpin,
        "pulse_compensation": PulseCompensationModule,
        "ports": PortsChargeSensor,
        "clock_freqs": ClocksFrequenciesSensor,
    }

    def __init__(self, name: str, **kwargs: Any) -> None:
        """Initialize ChargeSensor.

        Parameters
        ----------
        name
            The name of the charge sensor.
        **kwargs
            Additional keyword arguments for submodules.

        """
        submodules_to_add = type(self).submodules_to_add
        selector_overrides = self._pop_selector_overrides(
            kwargs, selector_names=("default_measure",)
        )
        # the logic below is to support passing a dictionary to the constructor
        # e.g. `DeviceElement("q0", rxy={"amp180": 0.1})`. But we're planning to
        # remove this feature (SE-551).
        submodule_data = {
            sub_name: kwargs.pop(sub_name, {}) for sub_name in submodules_to_add
        }
        super().__init__(name, **kwargs)

        for sub_name, sub_class in submodules_to_add.items():
            self.add_submodule(
                sub_name,
                sub_class(
                    parent=self, name=sub_name, **submodule_data.get(sub_name, {})
                ),
            )
        self.measure: DispersiveMeasurementSpin
        """Submodule :class:`~.DispersiveMeasurementSpin`."""
        self.pulse_compensation: PulseCompensationModule
        """Submodule :class:`~.PulseCompensationModule`."""
        self.ports: PortsChargeSensor
        """Submodule :class:`~.PortsChargeSensor`."""
        self.clock_freqs: ClocksFrequenciesSensor
        """Submodule :class:`~.ClocksFrequenciesSensor`."""

        self._register_operation_selectors(selector_overrides)

    def _generate_config(self) -> dict[str, dict[str, OperationCompilationConfig]]:
        """
        Generate part of the device configuration specific to a single qubit.

        This method is intended to be used when this object is part of a
        device object containing multiple elements.
        """
        measure_submodule = self._resolve_operation_submodule(
            self.default_measure, "measure"
        )
        pulse_compensation_cfg = (
            self.pulse_compensation.generate_operation_compilation_config(
                port=self.ports.gate(),
                clock="cl0.baseband",
            )
        )

        qubit_config = {
            f"{self.name}": {
                # the measurement also has a parametrized mapping, and uses a
                # factory function.
                "measure": measure_submodule.generate_operation_compilation_config(
                    port=self.ports.readout(),
                    clock=f"{self.name}.ro",
                    gate_port=self.ports.gate(),
                ),
                "pulse_compensation": pulse_compensation_cfg,
            }
        }
        return qubit_config

    def generate_device_config(self) -> DeviceCompilationConfig:
        """
        Generate a valid device config.

        The config will be used for the quantify making use of the
        :func:`~.circuit_to_device.compile_circuit_to_device_with_config_validation`
        function.

        This enables the settings of this qubit to be used in isolation.

        .. note:

            This config is only valid for single qubit experiments.
        """
        cfg_dict = {
            "elements": self._generate_config(),
            "clocks": {
                f"{self.name}.ro": self.clock_freqs.readout(),
            },
            "edges": {},
        }
        dev_cfg = DeviceCompilationConfig.model_validate(cfg_dict)

        return dev_cfg
