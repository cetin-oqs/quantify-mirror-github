from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from qcodes.instrument import InstrumentChannel

from quantify.device_under_test.nv_element import (
    BasicElectronicNVElement,
    Measure,
    ResetSpinpump,
    RxyNV,
)
from quantify.device_under_test.spin_element import (
    BasicSpinElement,
    ChargeSensor,
    DispersiveMeasurementSpin,
)
from quantify.device_under_test.transmon_element import (
    BasicTransmonElement,
    DispersiveMeasurement,
    RxyDRAG,
)
from quantify.operations import measurement_factories

if TYPE_CHECKING:
    from qcodes.instrument import InstrumentBase


class _TransmonWithAltMeasure(BasicTransmonElement):
    submodules_to_add = {
        **BasicTransmonElement.submodules_to_add,
        "measure_alt": DispersiveMeasurement,
    }


class _SpinWithAltMeasure(BasicSpinElement):
    submodules_to_add = {
        **BasicSpinElement.submodules_to_add,
        "measure_alt": DispersiveMeasurementSpin,
    }


class _ChargeSensorWithAltMeasure(ChargeSensor):
    submodules_to_add = {
        **ChargeSensor.submodules_to_add,
        "measure_alt": DispersiveMeasurementSpin,
    }


class _NvWithAltOps(BasicElectronicNVElement):
    submodules_to_add = {
        **BasicElectronicNVElement.submodules_to_add,
        "reset_alt": ResetSpinpump,
        "measure_alt": Measure,
        "rxy_alt": RxyNV,
    }


class _LegacyFunctionMeasurement(DispersiveMeasurement):
    # Simulates legacy class-level function assignment.
    factory_func = measurement_factories.dispersive_measurement_transmon


class _TransmonWithLegacyMeasure(BasicTransmonElement):
    submodules_to_add = {
        **BasicTransmonElement.submodules_to_add,
        "measure_legacy": _LegacyFunctionMeasurement,
    }


class _AltTransmonMeasureFactory(
    measurement_factories.DispersiveMeasurementTransmonFactory
):
    pass


class _MeasureWithoutOperationType(DispersiveMeasurement):
    operation_type = None


class _TransmonWithBadMeasure(BasicTransmonElement):
    submodules_to_add = {
        **BasicTransmonElement.submodules_to_add,
        "measure_bad": _MeasureWithoutOperationType,
    }


class _BareSubmodule(InstrumentChannel):
    """Submodule with no generate_operation_compilation_config method."""

    def __init__(self, parent: InstrumentBase, name: str, **kwargs) -> None:
        super().__init__(parent=parent, name=name)


class _TransmonWithBareSubmodule(BasicTransmonElement):
    submodules_to_add = {
        **BasicTransmonElement.submodules_to_add,
        "measure_bare": _BareSubmodule,
    }


class _Rxy12Channel(RxyDRAG):
    operation_type = "Rxy_12"

    def generate_operation_compilation_config(self):
        cfg = super().generate_operation_compilation_config()
        cfg.factory_kwargs["clock"] = f"{self.parent.name}.12"
        return cfg


class _TransmonWithRxy12(BasicTransmonElement):
    submodules_to_add = {
        **BasicTransmonElement.submodules_to_add,
        "rxy12": _Rxy12Channel,
    }

    def _generate_config(self):
        cfg = super()._generate_config()
        cfg[self.name]["Rxy_12"] = self.rxy12.generate_operation_compilation_config()
        return cfg


def test_transmon_default_measure_selects_config_source() -> None:
    qubit = _TransmonWithAltMeasure("q30")
    qubit.measure.pulse_amp(0.11)
    qubit.measure_alt.pulse_amp(0.22)
    qubit.default_measure("measure_alt")

    cfg = qubit._generate_config()["q30"]["measure"]

    assert cfg.factory_kwargs["pulse_amp"] == 0.22


def test_transmon_invalid_default_measure_raises() -> None:
    qubit = BasicTransmonElement("q31")
    qubit.default_measure("does_not_exist")

    with pytest.raises(ValueError, match="Invalid default_measure"):
        qubit._generate_config()


def test_transmon_incompatible_default_rxy_raises() -> None:
    qubit = BasicTransmonElement("q35")
    qubit.default_rxy("reset")

    with pytest.raises(ValueError, match="expected 'Rxy'"):
        qubit._generate_config()


def test_transmon_missing_operation_type_on_custom_measure_raises() -> None:
    qubit = _TransmonWithBadMeasure("q39")
    qubit.default_measure("measure_bad")

    with pytest.raises(ValueError, match="operation_type"):
        qubit._generate_config()


def test_transmon_submodule_without_generate_config_raises() -> None:
    qubit = _TransmonWithBareSubmodule("q45")
    qubit.default_measure("measure_bare")

    with pytest.raises(ValueError, match="generate_operation_compilation_config"):
        qubit._generate_config()


def test_spin_incompatible_default_rxy_raises() -> None:
    qubit = BasicSpinElement("q42")
    qubit.default_rxy("reset")

    with pytest.raises(ValueError, match="expected 'Rxy'"):
        qubit._generate_config()


def test_charge_sensor_incompatible_default_measure_raises() -> None:
    sensor = ChargeSensor("s12")
    sensor.default_measure("pulse_compensation")

    with pytest.raises(ValueError, match="expected 'measure'"):
        sensor._generate_config()


def test_nv_incompatible_default_measure_raises() -> None:
    qubit = BasicElectronicNVElement("qe13")
    qubit.default_measure("reset")

    with pytest.raises(ValueError, match="expected 'measure'"):
        qubit._generate_config()


def test_spin_default_measure_selects_config_source() -> None:
    qubit = _SpinWithAltMeasure("q40")
    qubit.measure.gate_pulse_amp(0.05)
    qubit.measure_alt.gate_pulse_amp(0.12)
    qubit.default_measure("measure_alt")

    cfg = qubit._generate_config()["q40"]["measure"]

    assert cfg.factory_kwargs["gate_pulse_amp"] == 0.12


def test_charge_sensor_default_measure_selects_config_source() -> None:
    sensor = _ChargeSensorWithAltMeasure("s10")
    sensor.measure.gate_pulse_amp(0.03)
    sensor.measure_alt.gate_pulse_amp(0.15)
    sensor.default_measure("measure_alt")

    cfg = sensor._generate_config()["s10"]["measure"]

    assert cfg.factory_kwargs["gate_pulse_amp"] == 0.15


def test_nv_default_selectors_switch_reset_measure_and_rxy() -> None:
    qubit = _NvWithAltOps("qe10")
    qubit.reset.amplitude(0.01)
    qubit.reset_alt.amplitude(0.02)
    qubit.measure.pulse_amplitude(0.03)
    qubit.measure_alt.pulse_amplitude(0.04)
    qubit.rxy.amp180(0.5)
    qubit.rxy_alt.amp180(0.7)
    qubit.default_reset("reset_alt")
    qubit.default_measure("measure_alt")
    qubit.default_rxy("rxy_alt")

    cfg = qubit._generate_config()["qe10"]

    assert cfg["reset"].factory_kwargs["amp"] == 0.02
    assert cfg["measure"].factory_kwargs["pulse_amplitudes"] == [0.04]
    assert cfg["Rxy"].factory_kwargs["amp180"] == 0.7


def test_transmon_measure_factory_can_be_overridden_per_instance() -> None:
    qubit = BasicTransmonElement("q32")
    qubit.measure.factory_func = _AltTransmonMeasureFactory

    cfg = qubit._generate_config()["q32"]["measure"]

    assert cfg.factory_func is _AltTransmonMeasureFactory


def test_transmon_constructor_selector_override_is_applied() -> None:
    qubit = _TransmonWithAltMeasure("q43", default_measure="measure_alt")

    assert qubit.default_measure() == "measure_alt"


def test_transmon_new_operation_type_rxy12_is_distinct_from_rxy() -> None:
    qubit = _TransmonWithRxy12("q44")
    qubit.rxy.amp180(0.20)
    qubit.rxy12.amp180(0.08)

    cfg = qubit._generate_config()["q44"]

    assert "Rxy_12" in cfg
    assert cfg["Rxy"].factory_kwargs["clock"] == "q44.01"
    assert cfg["Rxy_12"].factory_kwargs["clock"] == "q44.12"
    assert cfg["Rxy"].factory_kwargs["amp180"] != cfg["Rxy_12"].factory_kwargs["amp180"]


def test_transmon_legacy_function_factory_is_unbound() -> None:
    qubit = _TransmonWithLegacyMeasure("q33")
    qubit.default_measure("measure_legacy")

    cfg = qubit._generate_config()["q33"]["measure"]

    assert cfg.factory_func is measurement_factories.dispersive_measurement_transmon


def _function_stored_on_class() -> None:
    return None


@pytest.mark.parametrize(
    ("element_class", "submodule_name", "operation_name"),
    [
        (BasicTransmonElement, "reset", "reset"),
        (BasicTransmonElement, "rxy", "Rxy"),
        (BasicTransmonElement, "measure", "measure"),
        (BasicSpinElement, "rxy", "Rxy"),
        (BasicSpinElement, "measure", "measure"),
        (BasicElectronicNVElement, "spectroscopy_operation", "spectroscopy_operation"),
        (BasicElectronicNVElement, "reset", "reset"),
        (BasicElectronicNVElement, "charge_reset", "charge_reset"),
        (BasicElectronicNVElement, "measure", "measure"),
        (BasicElectronicNVElement, "cr_count", "cr_count"),
        (BasicElectronicNVElement, "rxy", "Rxy"),
    ],
)
def test_element_config_unwraps_function_stored_on_class(
    element_class: type, submodule_name: str, operation_name: str
) -> None:
    submodule_class = element_class.submodules_to_add[submodule_name]

    class _SubmoduleWithStoredFunction(submodule_class):
        factory_func = _function_stored_on_class

    class _Element(element_class):
        submodules_to_add = {
            **element_class.submodules_to_add,
            submodule_name: _SubmoduleWithStoredFunction,
        }

    element_name = f"fn{element_class.__name__}{submodule_name.replace('_', '')}"
    element = _Element(element_name)
    try:
        cfg = element._generate_config()[element_name][operation_name]
    finally:
        element.close()

    assert cfg.factory_func is _function_stored_on_class


def test_transmon_default_selector_persists_through_json_roundtrip() -> None:
    qubit = _TransmonWithAltMeasure("q34")
    qubit.default_reset("reset_custom")
    qubit.default_rxy("rxy_custom")
    qubit.default_measure("measure_alt")

    serialized = qubit.to_json()
    qubit.close()

    restored = _TransmonWithAltMeasure.from_json(serialized)
    try:
        assert restored.default_reset() == "reset_custom"
        assert restored.default_rxy() == "rxy_custom"
        assert restored.default_measure() == "measure_alt"
    finally:
        restored.close()


def test_spin_default_selectors_persist_through_json_roundtrip() -> None:
    qubit = _SpinWithAltMeasure("q41")
    qubit.default_reset("reset_custom")
    qubit.default_rxy("rxy_custom")
    qubit.default_measure("measure_alt")

    serialized = qubit.to_json()
    qubit.close()

    restored = _SpinWithAltMeasure.from_json(serialized)
    try:
        assert restored.default_reset() == "reset_custom"
        assert restored.default_rxy() == "rxy_custom"
        assert restored.default_measure() == "measure_alt"
    finally:
        restored.close()


def test_charge_sensor_default_selector_persists_through_json_roundtrip() -> None:
    sensor = _ChargeSensorWithAltMeasure("s11")
    sensor.default_measure("measure_alt")

    serialized = sensor.to_json()
    sensor.close()

    restored = _ChargeSensorWithAltMeasure.from_json(serialized)
    try:
        assert restored.default_measure() == "measure_alt"
    finally:
        restored.close()


def test_nv_default_selectors_persist_through_json_roundtrip() -> None:
    qubit = _NvWithAltOps("qe11")
    qubit.default_reset("reset_alt")
    qubit.default_rxy("rxy_alt")
    qubit.default_measure("measure_alt")

    serialized = qubit.to_json()
    qubit.close()

    restored = _NvWithAltOps.from_json(serialized)
    try:
        assert restored.default_reset() == "reset_alt"
        assert restored.default_rxy() == "rxy_alt"
        assert restored.default_measure() == "measure_alt"
    finally:
        restored.close()


def test_nv_default_selectors_persist_through_yaml_roundtrip(tmp_path) -> None:
    qubit = _NvWithAltOps("qe12")
    qubit.default_reset("reset_alt")
    qubit.default_rxy("rxy_alt")
    qubit.default_measure("measure_alt")

    yaml_file = qubit.to_yaml_file(path=tmp_path, add_timestamp=False)
    qubit.close()

    restored = _NvWithAltOps.from_yaml_file(yaml_file)
    try:
        assert restored.default_reset() == "reset_alt"
        assert restored.default_rxy() == "rxy_alt"
        assert restored.default_measure() == "measure_alt"
    finally:
        restored.close()
