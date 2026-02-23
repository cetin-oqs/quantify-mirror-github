# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for instrument monitor utility formatting helpers."""

from __future__ import annotations

from quantify.visualization.instrument_monitor.utils import (
    safe_value_and_unit_format,
    safe_value_format,
    safe_value_with_unit_format,
)


def test_safe_value_with_unit_format_scales_hz_to_ghz() -> None:
    assert safe_value_with_unit_format(5_200_000_000.0, "Hz") == "5.2 GHz"


def test_safe_value_with_unit_format_handles_prefixed_units() -> None:
    assert safe_value_with_unit_format(3000.0, "MHz") == "3 GHz"


def test_safe_value_with_unit_format_keeps_non_numeric_values() -> None:
    assert safe_value_with_unit_format("ready", "Hz") == "ready Hz"


def test_safe_value_with_unit_format_handles_none_value() -> None:
    assert safe_value_with_unit_format(None, "Hz") == ""


def test_safe_value_format_simple_scalar() -> None:
    assert safe_value_format(12.5) == "12.5"


def test_safe_value_and_unit_format_scales_numeric_units() -> None:
    value_text, unit_text = safe_value_and_unit_format(5_200_000_000.0, "Hz")
    assert value_text == "5.2"
    assert unit_text == "GHz"


def test_safe_value_and_unit_format_keeps_non_numeric_units() -> None:
    value_text, unit_text = safe_value_and_unit_format("ready", "Hz")
    assert value_text == "ready"
    assert unit_text == "Hz"
