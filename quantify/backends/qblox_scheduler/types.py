# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch

# pyright: reportIncompatibleVariableOverride=false

"""Qblox backend-specific data structures."""

from __future__ import annotations

from pydantic import ConfigDict, Field

from quantify.backends.graph_compilation import SimpleNodeConfig  # noqa: TC001
from quantify.backends.types.common import (
    Connectivity,
    HardwareCompilationConfig,
    HardwareDescription,
    HardwareDistortionCorrection,
    HardwareOptions,
    MixerCorrections,
    SoftwareDistortionCorrection,
)
from quantify.structure.model import DataStructure

SAMPLING_RATE = 1e9
"""Default sample rate used for Qblox waveform and distortion settings."""


class QbloxDigitizationThresholds(DataStructure):
    """The settings that determine when an analog voltage is counted as a pulse."""

    analog_threshold: float | None = None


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


class QbloxMixerCorrections(MixerCorrections):
    """
    Mixer correction settings with defaults set to None.

    Ported from qblox-scheduler.
    Strict checking done within qblox-scheduler validation

    For information on the different settings options,
    refer qblox-scheduler API reference

    """

    model_config = ConfigDict(extra="allow")

    dc_offset_i: float | None = None
    dc_offset_q: float | None = None
    amp_ratio: float | None = None
    phase_error: float | None = None
    auto_lo_cal: str | None = None
    auto_sideband_cal: str | None = None


class QbloxHardwareOptions(HardwareOptions):
    """Hardware options used by Qblox-based hardware configs."""

    model_config = ConfigDict(extra="allow", validate_assignment=True)

    output_att: dict[str, float] | None = None
    input_att: dict[str, float] | None = None
    input_gain: dict[str, QbloxRealInputGain] | None = None
    sequencer_options: dict[str, QbloxSequencerOptions] | None = None
    # Qblox accepts backend-specific hardware corrections in addition to the
    # generic software corrections from the base schema.
    distortion_corrections: (
        dict[
            str,
            SoftwareDistortionCorrection | QbloxHardwareDistortionCorrection,
        ]
        | None
    ) = None

    mixer_corrections: dict[str, QbloxMixerCorrections] | None = None
    digitization_thresholds: dict[str, QbloxDigitizationThresholds] | None = None
    source_mode: dict[str, str] | None = None
    measure_mode: dict[str, str] | None = None
    slew_rate: dict[str, float] | None = None
    integration_time: dict[str, float] | None = None
    safe_voltage_range: dict[str, tuple[float, float]] | None = None


class _QbloxHardwareDescription(HardwareDescription):
    """
    Loose, forward-compatible hardware description for Qblox instruments.

    Used as a fallback when qblox-scheduler (an optional extra of quantify) isn't
    installed; see `QbloxHardwareDescription` below.
    """

    model_config = ConfigDict(extra="allow", validate_assignment=True)


try:
    from qblox_scheduler.backends.types.qblox import QbloxHardwareDescription
except ImportError:
    QbloxHardwareDescription = _QbloxHardwareDescription


class QbloxSchedulerHardwareCompilationConfig(HardwareCompilationConfig):
    """Hardware compilation config for the ``qblox-scheduler`` backend.

    Example::

        config = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                # Identifies this config class (optional, defaults to this class).
                "config_type": (
                    "quantify.backends.qblox_scheduler"
                    ".QbloxSchedulerHardwareCompilationConfig"
                ),
                # Maps instrument names to their type (required).
                "hardware_description": {
                    "cluster0": {"instrument_type": "Cluster"}
                },
                # Per-port signal options such as mixer corrections (required).
                "hardware_options": {},
                # Maps schedule ports/clocks to physical hardware channels (required).
                "connectivity": {"graph": []},
            }
        )

    See :ref:`sec-compilation` for background on hardware compilation configs.
    """

    config_type: type[QbloxSchedulerHardwareCompilationConfig] = Field(  # type: ignore
        default="quantify.backends.qblox_scheduler.types.QbloxSchedulerHardwareCompilationConfig",
        validate_default=True,
    )
    hardware_description: dict[
        str,
        QbloxHardwareDescription | HardwareDescription,  # type: ignore
    ]
    # Narrow the generic base field to the Qblox-specific options model.
    hardware_options: QbloxHardwareOptions
    connectivity: Connectivity | dict
    compilation_passes: list[SimpleNodeConfig] = Field(  # type: ignore
        default=[
            {
                "name": "qblox_scheduler_prepare_execution",
                "compilation_func": (
                    "quantify.backends.qblox_scheduler.backend."
                    "prepare_qblox_scheduler_execution_program"
                ),
            }
        ],
        validate_default=True,
    )


QbloxSchedulerHardwareCompilationConfig.model_rebuild()

__all__ = [
    "QbloxSchedulerHardwareCompilationConfig",
    "QbloxHardwareDescription",
    "QbloxHardwareDistortionCorrection",
    "QbloxHardwareOptions",
    "QbloxRealInputGain",
    "QbloxSequencerOptions",
    "QbloxDigitizationThresholds",
    "QbloxMixerCorrections",
    "SAMPLING_RATE",
]
