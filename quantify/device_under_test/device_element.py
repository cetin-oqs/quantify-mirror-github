# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""The module contains definitions for device elements."""

from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from qcodes import validators
from qcodes.instrument import Instrument
from qcodes.parameters import ManualParameter
import ruamel.yaml as ry

from quantify.helpers.importers import export_python_object_to_path_string
from quantify.json_utils import JSONSerializable
from quantify.utilities.instrument_idn import QuantifyIDNMixin
from quantify.yaml_utils import YAMLSerializable

if TYPE_CHECKING:
    from quantify.backends.graph_compilation import (
        DeviceCompilationConfig,
        OperationCompilationConfig,
    )


@runtime_checkable
class OperationSubmoduleProtocol(Protocol):
    """Interface that operation submodules must satisfy for selector-based routing."""

    operation_type: str

    def generate_operation_compilation_config(
        self, **kwargs: Any
    ) -> OperationCompilationConfig: ...


def resolve_factory_callable(factory_func: Any) -> Any:
    """
    Return a stable callable for operation factories.

    Function objects assigned on classes become bound methods when accessed via an
    instance. ``OperationCompilationConfig`` must store the underlying callable
    itself, so we unwrap bound methods.
    """
    maybe_unbound = getattr(factory_func, "__func__", None)
    if maybe_unbound is None:
        return factory_func

    # Keep true instance methods bound (they require ``self``/``cls``).
    first_param = next(iter(inspect.signature(maybe_unbound).parameters.values()), None)
    if first_param is not None and first_param.name in {"self", "cls"}:
        return factory_func

    # Unwrap plain functions attached to classes (legacy pattern).
    return maybe_unbound


def _extract_serializable_root_parameters(snapshot: dict[str, Any]) -> dict[str, Any]:
    """
    Extract root-level parameters that should be persisted in element state.

    DeviceElement serialization has historically persisted submodule parameters only.
    We include ``default_*`` selectors to keep operation routing stable across
    serialization round-trips.
    """
    return {
        name: parameter_data["value"]
        for name, parameter_data in snapshot.get("parameters", {}).items()
        if name.startswith("default_")
    }


class DeviceElement(YAMLSerializable, JSONSerializable, QuantifyIDNMixin, Instrument):
    """
    Create a device element for managing parameters.

    The :class:`~DeviceElement` is responsible for compiling operations applied to that
    specific device element from the quantum-circuit to the quantum-device layer.
    """

    def __init__(self, name: str, **kwargs) -> None:
        """Initialize the DeviceElement object."""
        if "-" in name or "_" in name:
            raise ValueError(
                f"Invalid DeviceElement name '{name}'. Hyphens and "
                f"underscores are not allowed due to naming conventions"
            )
        super().__init__(name, **kwargs)

    def __json_getstate__(self) -> dict[str, Any]:  # type: ignore
        """
        Serialize :class:`~DeviceElement` and derived classes.

        Serialization is performed by converting submodules into a dict containing
        the name of the device element and a dict for each submodule containing its
        parameter names and corresponding values.
        """
        snapshot = self.snapshot()

        element_data: dict[str, Any] = {"name": self.name}
        for submodule_name, submodule_data in snapshot["submodules"].items():
            element_data[submodule_name] = {
                name: data["value"]
                for name, data in submodule_data["parameters"].items()
            }
        element_data.update(_extract_serializable_root_parameters(snapshot))

        state = {
            "deserialization_type": export_python_object_to_path_string(self.__class__),
            "mode": "__init__",
            "data": element_data,
        }
        return state

    def __getstate__(self) -> dict[str, Any]:  # type: ignore[override]
        """Get the state of :class:`~DeviceElement` (used for YAML serialization)."""
        snapshot = self.snapshot()

        element_data: dict[str, Any] = {"name": self.name}
        for submodule_name, submodule_data in snapshot["submodules"].items():
            element_data[submodule_name] = {
                name: data["value"]
                for name, data in submodule_data["parameters"].items()
            }
        element_data.update(_extract_serializable_root_parameters(snapshot))

        return element_data

    @classmethod
    def from_yaml(cls, constructor: ry.Constructor, node: ry.MappingNode) -> Instrument:
        """YAML loading logic."""
        if isinstance(constructor, ry.RoundTripConstructor):
            data = ry.CommentedMap()
            constructor.construct_mapping(node, maptyp=data, deep=True)
        else:
            data = constructor.construct_mapping(node, deep=True)
        # The name attribute needs to be passed explicitly
        # and separately to this `Instrument`.
        return cls(name=data.pop("name"), **data)

    _SELECTOR_NAMES: tuple[str, ...] = (
        "default_reset",
        "default_rxy",
        "default_measure",
    )

    @staticmethod
    def _pop_selector_overrides(
        kwargs: dict[str, Any],
        selector_names: tuple[str, ...] = _SELECTOR_NAMES,
    ) -> dict[str, str | None]:
        """Pop ``default_*`` selector keys from *kwargs* before ``super().__init__``.

        Parameters
        ----------
        kwargs
            The element's ``**kwargs`` dict. Selector keys are removed in place.
        selector_names
            Names of the selector parameters to extract.

        Returns
        -------
        :
            Mapping of selector name to override value (or ``None``).

        """
        return {name: kwargs.pop(name, None) for name in selector_names}

    def _register_operation_selectors(
        self,
        overrides: dict[str, str | None],
    ) -> None:
        """Create ``default_*`` selector parameters and apply constructor overrides.

        Call this **after** ``super().__init__()`` and submodule creation.

        Parameters
        ----------
        overrides
            The dict returned by :meth:`_pop_selector_overrides`.

        """
        for name in overrides:
            default_submodule = name.removeprefix("default_")
            setattr(
                self,
                name,
                ManualParameter(
                    name=name,
                    instrument=self,
                    initial_value=default_submodule,
                    vals=validators.Strings(),
                ),
            )

        for name, value in overrides.items():
            if value is not None:
                self.parameters[name](value)

    def _resolve_operation_submodule(
        self, default_selector_parameter: ManualParameter, operation_name: str
    ) -> Any:
        """Resolve and validate the submodule selected for an operation.

        Parameters
        ----------
        default_selector_parameter
            The ``ManualParameter`` whose value names the target submodule.
        operation_name
            Expected ``operation_type`` value (e.g. ``"reset"``, ``"Rxy"``,
            ``"measure"``).

        Returns
        -------
        :
            The validated submodule instance.

        Raises
        ------
        ValueError
            If the submodule does not exist, lacks
            ``generate_operation_compilation_config``, or has a mismatched
            ``operation_type``.

        """
        selected_submodule_name = default_selector_parameter()
        selected_submodule = self.submodules.get(selected_submodule_name)
        if selected_submodule is None:
            available_submodules = list(self.submodules.keys())
            raise ValueError(
                f"Invalid {default_selector_parameter.name}="
                f"'{selected_submodule_name}' for {self.name}. "
                f"Available submodules: {available_submodules}."
            )
        if not hasattr(selected_submodule, "generate_operation_compilation_config"):
            raise ValueError(
                f"Submodule '{selected_submodule_name}' selected for operation "
                f"'{operation_name}' on {self.name} does not implement "
                "'generate_operation_compilation_config'."
            )
        actual_operation = getattr(selected_submodule, "operation_type", None)
        if actual_operation != operation_name:
            raise ValueError(
                f"Invalid {default_selector_parameter.name}="
                f"'{selected_submodule_name}' for {self.name}. "
                f"Submodule supports operation '{actual_operation}', "
                f"expected '{operation_name}'. "
                "Custom submodules must define a matching 'operation_type'."
            )
        return selected_submodule

    def generate_device_config(self) -> DeviceCompilationConfig:
        """Generate the device configuration."""
        raise NotImplementedError
