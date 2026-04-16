from __future__ import annotations

import inspect

from quantify.backends.graph_compilation import OperationCompilationConfig
from quantify.device_under_test.device_element import resolve_factory_callable
from quantify.operations import measurement_factories, pulse_factories


def test_operation_compilation_config_serializes_class_factory() -> None:
    cfg = OperationCompilationConfig(
        factory_func=measurement_factories.DispersiveMeasurementTransmonFactory,
        factory_kwargs={},
    )

    dumped = cfg.model_dump()

    assert (
        dumped["factory_func"] == "quantify.operations.measurement_factories."
        "DispersiveMeasurementTransmonFactory"
    )

    restored = OperationCompilationConfig.model_validate(dumped)

    assert (
        restored.factory_func
        is measurement_factories.DispersiveMeasurementTransmonFactory
    )


def test_class_factory_signature_exposes_expected_kwargs() -> None:
    pulse_sig = inspect.signature(pulse_factories.RxyDragPulseFactory)
    assert "amp180" in pulse_sig.parameters
    assert "motzoi" in pulse_sig.parameters
    assert "theta" in pulse_sig.parameters
    assert "phi" in pulse_sig.parameters

    meas_sig = inspect.signature(
        measurement_factories.DispersiveMeasurementTransmonFactory
    )
    assert "pulse_amp" in meas_sig.parameters
    assert "acq_duration" in meas_sig.parameters
    assert "acq_protocol" in meas_sig.parameters


def test_rxy_drag_wrapper_matches_factory_class_output() -> None:
    kwargs = {
        "amp180": 0.6,
        "motzoi": 0.2,
        "theta": 200.0,
        "phi": 19.0,
        "port": "q0:res",
        "duration": 1e-7,
        "clock": "q0.ro",
    }

    pulse_from_wrapper = pulse_factories.rxy_drag_pulse(**kwargs)
    pulse_from_class = pulse_factories.RxyDragPulseFactory(**kwargs)

    assert pulse_from_wrapper.data["pulse_info"] == pulse_from_class.data["pulse_info"]


def test_resolve_factory_callable_keeps_self_and_cls_methods_bound() -> None:
    class _FactoryOwner:
        def instance_factory(self):
            return None

        @classmethod
        def class_factory(cls):
            return None

    owner = _FactoryOwner()

    resolved_instance = resolve_factory_callable(owner.instance_factory)
    resolved_class = resolve_factory_callable(owner.class_factory)

    assert getattr(resolved_instance, "__self__", None) is owner
    assert getattr(resolved_class, "__self__", None) is _FactoryOwner
