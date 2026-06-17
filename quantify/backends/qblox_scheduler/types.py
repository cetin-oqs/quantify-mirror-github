# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Qblox backend-specific data structures."""

from __future__ import annotations

from pydantic import ConfigDict, Field

from quantify.backends.graph_compilation import SimpleNodeConfig
from quantify.backends.types.common import (
    Connectivity,
    HardwareCompilationConfig,
    HardwareDescription,
    HardwareDistortionCorrection,
    HardwareOptions,
    SoftwareDistortionCorrection,
)
from quantify.structure.model import DataStructure

SAMPLING_RATE = 1e9
"""Default sample rate used for Qblox waveform and distortion settings."""


class QbloxRealInputGain(DataStructure):
    """Input gain settings for a Qblox sequencer input."""

    gain_I: float = 0.0  # noqa: N815
    gain_Q: float = 0.0  # noqa: N815


class QbloxSequencerOptions(DataStructure):
    """Sequencer-level options for a Qblox port-clock."""

    model_config = ConfigDict(extra="allow", validate_assignment=True)
    ttl_acq_threshold: float | None = None


class QbloxHardwareDistortionCorrection(HardwareDistortionCorrection):
    """Realtime distortion correction parameters for Qblox flux control."""

    model_config = ConfigDict(extra="allow", validate_assignment=True)

    bt_coeffs: list[float] | None = None
    exp0_coeffs: list[float] | None = None
    exp1_coeffs: list[float] | None = None
    exp2_coeffs: list[float] | None = None
    exp3_coeffs: list[float] | None = None
    fir_coeffs: list[float] | None = None


class QbloxHardwareOptions(HardwareOptions):
    """Hardware options used by Qblox-based hardware configs."""

    output_att: dict[str, int] | None = None
    input_att: dict[str, int] | None = None
    input_gain: dict[str, QbloxRealInputGain] | None = None
    sequencer_options: dict[str, QbloxSequencerOptions] | None = None
    # Qblox accepts backend-specific hardware corrections in addition to the
    # generic software corrections from the base schema.
    distortion_corrections: (  # pyright: ignore[reportIncompatibleVariableOverride]
        dict[
            str,
            SoftwareDistortionCorrection | QbloxHardwareDistortionCorrection,
        ]
        | None
    ) = None


class QbloxHardwareDescription(HardwareDescription):
    """
    Hardware description for Qblox instruments.

    Extra fields are allowed to keep this structure forward-compatible with the
    provider-specific schema.
    """

    model_config = ConfigDict(extra="allow", validate_assignment=True)


class QbloxHardwareCompilationConfig(HardwareCompilationConfig):
    """Hardware compilation config schema for Qblox-like setups."""

    config_type: type[QbloxHardwareCompilationConfig] = Field(  # type: ignore
        default="quantify.backends.qblox_scheduler.types.QbloxHardwareCompilationConfig",
        validate_default=True,
    )
    hardware_description: dict[str, HardwareDescription | QbloxHardwareDescription]
    # Narrow the generic base field to the Qblox-specific options model.
    hardware_options: QbloxHardwareOptions  # pyright: ignore[reportIncompatibleVariableOverride]
    connectivity: Connectivity | dict


QbloxHardwareCompilationConfig.model_rebuild(
    _types_namespace={"SimpleNodeConfig": SimpleNodeConfig}
)


__all__ = [
    "QbloxHardwareCompilationConfig",
    "QbloxHardwareDescription",
    "QbloxHardwareDistortionCorrection",
    "QbloxHardwareOptions",
    "QbloxRealInputGain",
    "QbloxSequencerOptions",
    "SAMPLING_RATE",
]
