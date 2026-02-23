# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for parameter edit log panel formatting."""

from __future__ import annotations

from bokeh.models import HTMLTemplateFormatter

from quantify.visualization.instrument_monitor.components.logs import ActionLogPanel


def test_action_log_panel_message_column_uses_html_formatter() -> None:
    panel = ActionLogPanel()
    message_column = panel.table.columns[-1]

    assert message_column.field == "message_html"
    assert isinstance(message_column.formatter, HTMLTemplateFormatter)
    assert "title=" in message_column.formatter.template
    assert "user-select:text" in message_column.formatter.template
    assert panel.table.reorderable is False


def test_action_log_panel_stores_escaped_message_fields() -> None:
    panel = ActionLogPanel()
    panel.add_entry(
        full_name="insmon_mock_001.health_05",
        old_value="warn",
        new_value="asd",
        success=False,
        message="ValueError: \"asd\" is not in {'ok', 'error'}",
    )

    data = panel.source.data
    assert data["message"][0] == "ValueError: \"asd\" is not in {'ok', 'error'}"
    assert "&quot;asd&quot;" in data["message_html"][0]
    assert "&#x27;ok&#x27;" in data["message_title"][0]
