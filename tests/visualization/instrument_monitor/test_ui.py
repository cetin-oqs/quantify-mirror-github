# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for InstrumentMonitorUI row-selection behavior."""

from __future__ import annotations

from datetime import datetime, timezone

from quantify.visualization.instrument_monitor.models import Reading
from quantify.visualization.instrument_monitor.ui import InstrumentMonitorUI


def test_selecting_parameter_row_focuses_tree_immediately() -> None:
    ui = InstrumentMonitorUI()
    _ = ui.create_layout()

    readings = [
        Reading(
            full_name="inst0.mod0.param0",
            qcodes_full_name="inst0_mod0_param0",
            instrument="inst0",
            parameter="mod0.param0",
            value=1.23,
            unit="V",
            ts=datetime.now(timezone.utc),
        )
    ]

    # Show parameter rows in current-state table (instrument group expanded).
    ui.current_state_table._expanded.add("inst0")
    ui.current_state_table._rebuild_view_from_readings(readings)
    ui.snapshot_tree.update_readings(readings)

    data = ui.current_state_table.source.data
    parameter_index = data["full_name"].index("inst0.mod0.param0")
    ui._on_current_state_selection("indices", [], [parameter_index])

    # Selection text/value editor updates
    assert "inst0.mod0.param0" in ui._selected_parameter.text
    assert ui._value_input.value == "1.23"

    # Tree focus/expansion happens in the same callback path.
    html = ui.snapshot_tree.rows_container.text
    assert "tree-item--focused" in html
    assert 'data-node-id="inst0::mod0::param0"' in html
    assert "inst0" in ui.snapshot_tree._expanded
    assert "inst0::mod0" in ui.snapshot_tree._expanded


def test_clear_filter_restores_current_state_rows_immediately() -> None:
    ui = InstrumentMonitorUI()
    _ = ui.create_layout()

    readings = [
        Reading(
            full_name="inst0.mod0.param0",
            qcodes_full_name="inst0_mod0_param0",
            instrument="inst0",
            parameter="mod0.param0",
            value=1.23,
            unit="V",
            ts=datetime.now(timezone.utc),
        )
    ]
    ui.current_state_table.update_readings(readings)

    ui._filter_input.value = "no_match"
    ui._on_filter_change("value", "", "no_match")
    assert not ui.current_state_table.source.data["full_name"]

    ui._clear_filter()
    assert ui._filter_input.value == ""
    assert ui.current_state_table._filter == ""
    assert ui.current_state_table.source.data["full_name"]


def test_apply_value_uses_dotted_full_name_when_qcodes_name_exists() -> None:
    ui = InstrumentMonitorUI()
    _ = ui.create_layout()

    called: dict[str, object] = {}

    def _set_value_handler(
        full_name: str, raw_value: str, current_value: object
    ) -> tuple[bool, str]:
        called["full_name"] = full_name
        called["raw_value"] = raw_value
        called["current_value"] = current_value
        return True, "ok"

    ui.set_value_handler(_set_value_handler)

    readings = [
        Reading(
            full_name="inst0.mod0.param0",
            qcodes_full_name="inst0_mod0_param0",
            instrument="inst0",
            parameter="mod0.param0",
            value=1.23,
            unit="V",
            ts=datetime.now(timezone.utc),
        )
    ]

    ui.current_state_table._expanded.add("inst0")
    ui.current_state_table._rebuild_view_from_readings(readings)
    ui.snapshot_tree.update_readings(readings)

    data = ui.current_state_table.source.data
    parameter_index = data["full_name"].index("inst0.mod0.param0")
    ui._on_current_state_selection("indices", [], [parameter_index])

    ui._value_input.value = "2.34"
    ui._apply_selected_value()

    assert called == {
        "full_name": "inst0.mod0.param0",
        "raw_value": "2.34",
        "current_value": 1.23,
    }
