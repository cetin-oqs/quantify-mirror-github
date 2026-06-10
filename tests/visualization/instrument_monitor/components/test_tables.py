# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for current-state table display and key mapping."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from quantify.visualization.instrument_monitor.components.tables import (
    FAVORITES_GROUP,
    CurrentStateTable,
)
from quantify.visualization.instrument_monitor.favorites import FavoritesStore
from quantify.visualization.instrument_monitor.models import Reading


def _reading(
    *,
    full_name: str,
    qcodes_full_name: str,
    parameter: str,
    value: object,
    unit: str = "",
    instrument: str = "qcm0",
) -> Reading:
    return Reading(
        full_name=full_name,
        qcodes_full_name=qcodes_full_name,
        instrument=instrument,
        parameter=parameter,
        value=value,
        unit=unit,
        ts=datetime.now(timezone.utc),
    )


def _table(tmp_path: Path) -> CurrentStateTable:
    """Build a table backed by an isolated favorites file."""
    return CurrentStateTable(favorites=FavoritesStore(path=tmp_path / "favorites.json"))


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


def test_current_state_table_has_favorite_star_column() -> None:
    table = CurrentStateTable()
    fav_column = next(
        (col for col in table.table.columns if col.field == "is_favorite"), None
    )
    assert fav_column is not None
    assert fav_column.formatter is not None
    # The star template is driven by the per-row favorite state.
    assert "data-fav-toggle" in fav_column.formatter.template


def test_favorited_parameter_appears_in_pinned_group(tmp_path: Path) -> None:
    table = _table(tmp_path)
    table.favorites.toggle("qcm0.chan0.frequency")
    table._expanded.add("qcm0")

    rows = table._build_tree(
        [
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
    )

    # The favorites group is pinned first and expanded by default.
    assert rows[0]["is_group"] is True
    assert rows[0]["full_name"] == FAVORITES_GROUP
    fav_param_rows = [
        r
        for r in rows
        if not r["is_group"] and r["full_name"] == "qcm0.chan0.frequency"
    ]
    # Appears in both the favorites group and its instrument group.
    assert len(fav_param_rows) == 2
    assert all(r["is_favorite"] is True for r in fav_param_rows)


def test_non_favorited_rows_report_is_favorite_false(tmp_path: Path) -> None:
    table = _table(tmp_path)
    table._expanded.add("qcm0")

    rows = table._build_tree(
        [
            _reading(
                full_name="qcm0.chan1.enable",
                qcodes_full_name="qcm0_chan1_enable",
                parameter="chan1.enable",
                value=True,
            )
        ]
    )

    param_rows = [r for r in rows if not r["is_group"]]
    assert param_rows
    assert all(r["is_favorite"] is False for r in param_rows)
    # No favorites -> no pinned favorites group.
    assert not any(r["full_name"] == FAVORITES_GROUP for r in rows)


def test_show_favorites_only_filters_to_favorites(tmp_path: Path) -> None:
    table = _table(tmp_path)
    table.favorites.toggle("qcm0.chan0.frequency")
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

    table.set_show_favorites_only(True)
    full_names = table.source.data["full_name"]
    assert "qcm0.chan0.frequency" in full_names
    assert "qcm0.chan1.enable" not in full_names
    # In favorites-only mode the redundant pinned group is suppressed.
    assert FAVORITES_GROUP not in full_names

    table.set_show_favorites_only(False)
    full_names = table.source.data["full_name"]
    assert "qcm0.chan1.enable" in full_names


def test_star_click_event_toggles_favorite(tmp_path: Path) -> None:
    table = _table(tmp_path)
    table.bind_python_toggle_handler()
    table.update_readings(
        [
            _reading(
                full_name="qcm0.chan0.frequency",
                qcodes_full_name="qcm0_chan0_frequency",
                parameter="chan0.frequency",
                value=1.0,
            )
        ]
    )

    # Simulate the JS bridge writing "<seq>|<full_name>" to the hidden signal.
    table.fav_signal.value = "1|qcm0.chan0.frequency"
    assert table.favorites.is_favorite("qcm0.chan0.frequency") is True

    table.fav_signal.value = "2|qcm0.chan0.frequency"
    assert table.favorites.is_favorite("qcm0.chan0.frequency") is False
