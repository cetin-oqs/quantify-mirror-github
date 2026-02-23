# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for snapshot parser identity and hierarchy mapping."""

from __future__ import annotations

from quantify.visualization.instrument_monitor.snapshot_parser import parse_snapshot


class _FakeInstrument:
    def __init__(self, name: str) -> None:
        self.name = name
        self.root_instrument = self


def test_parse_snapshot_keeps_dot_hierarchy_and_qcodes_full_name() -> None:
    instrument = _FakeInstrument("qcm0")
    snapshot = {
        "parameters": {
            "status": {
                "value": "ready",
                "unit": "",
                "full_name": "qcm0_status",
            }
        },
        "submodules": {
            "chan0": {
                "parameters": {
                    "frequency": {
                        "value": 5_200_000_000.0,
                        "unit": "Hz",
                        "full_name": "qcm0_chan0_frequency",
                    }
                }
            }
        },
    }

    readings = parse_snapshot(instrument, snapshot)
    by_name = {reading.full_name: reading for reading in readings}

    assert "qcm0.status" in by_name
    assert "qcm0.chan0.frequency" in by_name
    assert by_name["qcm0.status"].qcodes_full_name == "qcm0_status"
    assert by_name["qcm0.chan0.frequency"].qcodes_full_name == "qcm0_chan0_frequency"


def test_parse_snapshot_derives_qcodes_full_name_when_missing() -> None:
    instrument = _FakeInstrument("qcm0")
    snapshot = {
        "submodules": {
            "drive": {
                "parameters": {
                    "gain": {
                        "value": 2.5,
                        "unit": "V",
                    }
                }
            }
        }
    }

    readings = parse_snapshot(instrument, snapshot)

    assert len(readings) == 1
    assert readings[0].full_name == "qcm0.drive.gain"
    assert readings[0].qcodes_full_name == "qcm0_drive_gain"
