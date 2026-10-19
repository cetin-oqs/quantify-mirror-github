from __future__ import annotations

from qblox_scheduler.backends.types.common import (
    IQMixerDescription,
    LocalOscillatorDescription,
)
from qblox_scheduler.backends.types.qblox.hardware import ClusterDescription

from quantify.backends.qblox_scheduler.types import (
    QbloxSchedulerHardwareCompilationConfig,
)
from quantify.backends.types.common import HardwareDescription
from quantify.device_under_test.quantum_device import QuantumDevice


def _resolved_hardware_description(hardware_description: dict) -> dict:
    quantum_device = QuantumDevice("quantum_device")
    quantum_device.hardware_config(
        {
            "config_type": (
                "quantify.backends.qblox_scheduler.types"
                ".QbloxSchedulerHardwareCompilationConfig"
            ),
            "hardware_description": hardware_description,
            "hardware_options": {},
            "connectivity": {"graph": []},
        }
    )
    try:
        resolved = quantum_device.generate_hardware_compilation_config()
    finally:
        quantum_device.close()
    assert isinstance(resolved, QbloxSchedulerHardwareCompilationConfig)
    return resolved.hardware_description


def test_real_qblox_instruments_resolve_to_their_specific_class():
    """A real Qblox instrument entry gets its own qblox-scheduler type, not the
    generic fallback, even when it has no fields beyond instrument_type."""
    hardware_description = _resolved_hardware_description(
        {
            "cluster0": {"instrument_type": "Cluster", "ref": "internal"},
            "lo0": {"instrument_type": "LocalOscillator"},
            "iq_mixer0": {"instrument_type": "IQMixer"},
        }
    )
    assert isinstance(hardware_description["cluster0"], ClusterDescription)
    assert isinstance(hardware_description["lo0"], LocalOscillatorDescription)
    assert isinstance(hardware_description["iq_mixer0"], IQMixerDescription)


def test_custom_instrument_resolves_to_generic_hardware_description():
    """An instrument_type unknown to Qblox falls back to the generic
    HardwareDescription, regardless of whether it also sets `model`."""
    hardware_description = _resolved_hardware_description(
        {
            "vna0": {"instrument_type": "VectorNetworkAnalyzer"},
            "vna1": {"instrument_type": "VectorNetworkAnalyzer", "model": "ZNB20"},
        }
    )
    assert type(hardware_description["vna0"]) is HardwareDescription
    assert type(hardware_description["vna1"]) is HardwareDescription


def test_incomplete_cluster_entry_falls_back_to_generic_rather_than_erroring():
    """A Cluster entry missing its required `ref` field doesn't match
    qblox-scheduler's own ClusterDescription, so it falls back to the generic
    HardwareDescription instead of failing validation outright -- it's still
    dropped later by the real compiler's own stricter check."""
    hardware_description = _resolved_hardware_description(
        {"cluster0": {"instrument_type": "Cluster"}}
    )
    assert type(hardware_description["cluster0"]) is HardwareDescription
