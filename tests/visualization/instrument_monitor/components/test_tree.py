# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for hierarchy tree focus behavior."""

from __future__ import annotations

from datetime import datetime, timezone

from bokeh.document import Document

from quantify.visualization.instrument_monitor.components.tree import SnapshotTree
from quantify.visualization.instrument_monitor.components.tree_rendering import (
    TREE_LEGEND_HTML,
    TREE_STYLESHEET,
)
from quantify.visualization.instrument_monitor.models import Reading


def test_focus_on_qcodes_full_name_expands_corresponding_dot_path() -> None:
    tree = SnapshotTree()
    readings = [
        Reading(
            full_name="qcm0.chan0.frequency",
            qcodes_full_name="qcm0_chan0_frequency",
            instrument="qcm0",
            parameter="chan0.frequency",
            value=1.0,
            unit="Hz",
            ts=datetime.now(timezone.utc),
        )
    ]
    tree.update_readings(readings)

    tree.focus_on_full_name("qcm0_chan0_frequency")

    assert "qcm0" in tree._expanded
    assert "qcm0::chan0" in tree._expanded
    assert 'data-node-id="qcm0::chan0::frequency"' in tree.rows_container.text
    assert "tree-item--focused" in tree.rows_container.text


def test_tree_legend_order_matches_hierarchy_levels() -> None:
    instrument_idx = TREE_LEGEND_HTML.find(">Instrument<")
    module_idx = TREE_LEGEND_HTML.find(">Module<")
    parameter_idx = TREE_LEGEND_HTML.find(">Parameter<")

    assert instrument_idx != -1
    assert module_idx != -1
    assert parameter_idx != -1
    assert instrument_idx < module_idx < parameter_idx


def test_tree_colors_keep_red_for_errors_not_hierarchy_entities() -> None:
    assert "#ed2024" not in TREE_LEGEND_HTML.lower()
    assert "#ed2024" not in TREE_STYLESHEET.lower()
    assert "#0f766e" in TREE_LEGEND_HTML.lower()


def test_tree_js_toggle_binding_exports_global_toggle_function() -> None:
    tree = SnapshotTree()
    doc = Document()
    tree.bind_js(doc)

    callbacks = doc.callbacks._js_event_callbacks.get("document_ready", [])
    assert callbacks

    code = callbacks[0].code
    assert "window.toggleTreeNode" in code
    assert "__insmonRowToggleBound" in code
    assert "event.composedPath" in code
    assert "data-model-id" in code
    assert "closest('[data-is-group" in code


def test_tree_event_bridge_toggles_group_node_from_js_payload() -> None:
    tree = SnapshotTree()
    readings = [
        Reading(
            full_name="inst0.modA.param0",
            qcodes_full_name="inst0_modA_param0",
            instrument="inst0",
            parameter="modA.param0",
            value=1.0,
            unit="V",
            ts=datetime.now(timezone.utc),
        )
    ]
    tree.update_readings(readings)
    tree.bind_python_toggle_handler()

    tree.events.data = {"node_id": ["inst0"], "tick": [1]}

    assert "inst0" in tree._expanded
    assert "modA" in tree.rows_container.text


def test_tree_group_rows_expose_toggle_metadata() -> None:
    tree = SnapshotTree()
    readings = [
        Reading(
            full_name="inst0.modA.param0",
            qcodes_full_name="inst0_modA_param0",
            instrument="inst0",
            parameter="modA.param0",
            value=1.0,
            unit="V",
            ts=datetime.now(timezone.utc),
        )
    ]
    tree.update_readings(readings)

    # Root instrument row exposes metadata used by delegated JS click handling.
    assert 'data-node-id="inst0"' in tree.rows_container.text
    assert 'data-is-group="1"' in tree.rows_container.text
