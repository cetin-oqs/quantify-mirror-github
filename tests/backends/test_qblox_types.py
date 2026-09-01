from __future__ import annotations

from quantify.backends.qblox_scheduler import QbloxSchedulerHardwareCompilationConfig
from quantify.backends.qblox_scheduler.types import (
    QbloxHardwareDistortionCorrection,
    QbloxHardwareOptions,
)


def test_qblox_hardware_compilation_config_model_validate():
    config = {
        "config_type": (
            "quantify.backends.qblox_scheduler.QbloxSchedulerHardwareCompilationConfig"
        ),
        "hardware_description": {
            "cluster0": {
                "instrument_type": "Cluster",
                "ref": "internal",
                "modules": {
                    "1": {
                        "instrument_type": "QCM",
                        "complex_output_0": {"marker_debug_mode_enable": True},
                    }
                },
            }
        },
        "hardware_options": {
            "input_att": {"q0:res-q0.ro": 4},
            "output_att": {"q0:mw-q0.01": 10},
            "input_gain": {"q0:res-q0.ro": {"gain_I": 2, "gain_Q": 3}},
            "sequencer_options": {
                "q0:res-q0.ro": {"ttl_acq_threshold": 0.5, "extra_field": 1}
            },
            "distortion_corrections": {
                "q0:fl-cl0.baseband": {
                    "exp0_coeffs": [6.0, -0.1],
                    "fir_coeffs": [1.0] + [0.0] * 31,
                }
            },
        },
        "connectivity": {"graph": [["cluster0.module1.complex_output_0", "q0:mw"]]},
    }

    parsed = QbloxSchedulerHardwareCompilationConfig.model_validate(config)
    assert parsed.config_type is QbloxSchedulerHardwareCompilationConfig
    correction = parsed.hardware_options.distortion_corrections["q0:fl-cl0.baseband"]
    assert isinstance(correction, QbloxHardwareDistortionCorrection)


def test_qblox_hardware_options_allows_half_db_attenuation_steps():
    options = QbloxHardwareOptions.model_validate(
        {
            "input_att": {"q0:res-q0.ro": 11.5},
            "output_att": {"q0:mw-q0.01": 10.5},
        }
    )
    assert options.input_att["q0:res-q0.ro"] == 11.5
    assert options.output_att["q0:mw-q0.01"] == 10.5
