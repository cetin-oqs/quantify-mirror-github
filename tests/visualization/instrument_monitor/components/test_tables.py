# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for current-state table display and key mapping."""

from __future__ import annotations

from datetime import datetime, timezone

from quantify.visualization.instrument_monitor.components.tables import (
    CurrentStateTable,
)
from quantify.visualization.instrument_monitor.models import Reading


def _reading(
    *,
    full_name: str,
    qcodes_full_name: str,
    parameter: str,
    value: object,
    unit: str = "",
) -> Reading:
    return Reading(
        full_name=full_name,
        qcodes_full_name=qcodes_full_name,
        instrument="qcm0",
        parameter=parameter,
        value=value,
        unit=unit,
        ts=datetime.now(timezone.utc),
    )


def test_current_state_table_scales_value_and_unit_for_display() -> None:
    table = CurrentStateTable()
    assert table.table.reorderable is False
    table._expanded.add("qcm0")
    rows = table._build_tree(
        [
            _reading(
                full_name="qcm0.chan0.frequency",
                qcodes_full_name="qcm0_chan0_frequency",
                parameter="chan0.frequency",
                value=5_200_000_000.0,
                unit="Hz",
            )
        ]
    )

    param_rows = [row for row in rows if not bool(row["is_group"])]
    assert len(param_rows) == 1
    assert param_rows[0]["value"] == "5.2"
    assert param_rows[0]["unit"] == "GHz"
    assert param_rows[0]["qcodes_full_name"] == "qcm0_chan0_frequency"


def test_current_state_table_lookup_accepts_ui_and_qcodes_keys() -> None:
    table = CurrentStateTable()
    reading = _reading(
        full_name="qcm0.chan0.enable",
        qcodes_full_name="qcm0_chan0_enable",
        parameter="chan0.enable",
        value=True,
    )

    table._rebuild_view_from_readings([reading])

    assert table.get_full_value_for("qcm0.chan0.enable") == "True"
    assert table.get_full_value_for("qcm0_chan0_enable") == "True"
    assert table.get_raw_value_for("qcm0_chan0_enable") is True


def test_current_state_table_filter_applies_immediately_from_cached_readings() -> None:
    table = CurrentStateTable()
    table._expanded.add("qcm0")
    readings = [
        _reading(
            full_name="qcm0.chan0.frequency",
            qcodes_full_name="qcm0_chan0_frequency",
            parameter="chan0.frequency",
            value=5_200_000_000.0,
            unit="Hz",
        ),
        _reading(
            full_name="qcm0.chan1.enable",
            qcodes_full_name="qcm0_chan1_enable",
            parameter="chan1.enable",
            value=True,
        ),
    ]

    table.update_readings(readings)
    table.set_filter("chan0")

    rows = table.source.data["full_name"]
    assert "qcm0" in rows
    assert "qcm0.chan0.frequency" in rows
    assert "qcm0.chan1.enable" not in rows


def test_current_state_table_value_formatter_escapes_html() -> None:
    table = CurrentStateTable()
    value_column = next(col for col in table.table.columns if col.field == "value")
    assert value_column.formatter is not None
    assert "<%- value %>" in value_column.formatter.template
