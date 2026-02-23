# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for callback-to-reading mapping."""

from __future__ import annotations

from quantify.visualization.instrument_monitor.callbacks import (
    GlobalParameterCallbackManager,
)


class _FakeRootInstrument:
    def __init__(self, name: str) -> None:
        self.name = name


class _FakeParam:
    def __init__(
        self,
        *,
        root_name: str,
        name_parts: list[str],
        name: str,
        unit: str = "",
        full_name: str = "",
    ) -> None:
        self.root_instrument = _FakeRootInstrument(root_name)
        self.name_parts = name_parts
        self.name = name
        self.unit = unit
        self.full_name = full_name


def test_global_callback_maps_name_parts_and_qcodes_full_name() -> None:
    captured = []
    manager = GlobalParameterCallbackManager(captured.append)
    callback = manager._make_global_callback()
    param = _FakeParam(
        root_name="qcm0",
        name_parts=["qcm0", "chan0", "frequency"],
        name="frequency",
        unit="Hz",
        full_name="qcm0_chan0_frequency",
    )

    callback(param, 5_200_000_000.0)

    assert len(captured) == 1
    reading = captured[0]
    assert reading.full_name == "qcm0.chan0.frequency"
    assert reading.parameter == "chan0.frequency"
    assert reading.qcodes_full_name == "qcm0_chan0_frequency"


def test_global_callback_derives_qcodes_full_name_when_missing() -> None:
    captured = []
    manager = GlobalParameterCallbackManager(captured.append)
    callback = manager._make_global_callback()
    param = _FakeParam(
        root_name="qrm0",
        name_parts=["qrm0", "status"],
        name="status",
        unit="",
        full_name="",
    )

    callback(param, "ready")

    assert len(captured) == 1
    reading = captured[0]
    assert reading.full_name == "qrm0.status"
    assert reading.qcodes_full_name == "qrm0_status"
