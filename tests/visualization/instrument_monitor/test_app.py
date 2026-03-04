# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for app-level user-facing error formatting."""

from __future__ import annotations

from quantify.visualization.instrument_monitor.app import (
    InstrumentMonitorApp,
    _format_user_error_message,
)


def test_format_user_error_message_trims_qcodes_parameter_context() -> None:
    exc = ValueError(
        "'asd' is not in {'armed', 'sweep', 'hold', 'idle'}; "
        "Parameter: insmon_mock_015_mod_2_00.mode_04",
        "setting insmon_mock_015_mod_2_00_mode_04 to asd",
    )

    message = _format_user_error_message(exc)

    assert message == "ValueError: 'asd' is not in {'armed', 'sweep', 'hold', 'idle'}"


def test_format_user_error_message_keeps_simple_message() -> None:
    exc = ValueError("Invalid boolean value. Use true/false.")

    message = _format_user_error_message(exc)

    assert message == "ValueError: Invalid boolean value. Use true/false."


def test_periodic_update_uses_current_state_only(monkeypatch) -> None:
    class _FakeDiscovery:
        def get_current_state(self):
            return []

        def get_recent_changes(self, limit: int = 100):
            raise AssertionError("get_recent_changes() should not be called")

    app = InstrumentMonitorApp(
        discovery=_FakeDiscovery(),  # type: ignore[arg-type]
        start_poller=False,
    )
    called: dict[str, object] = {}

    def _capture_updates(_ui, current_readings):
        called.setdefault("readings", current_readings)

    monkeypatch.setattr(app, "_apply_updates", _capture_updates)

    app._periodic_update(ui=object())  # type: ignore[arg-type]

    assert called["readings"] == []


def test_custom_set_value_handler_is_used() -> None:
    called: dict[str, object] = {}

    def _handler(
        full_name: str, raw_value: str, current_value: object
    ) -> tuple[bool, str]:
        called["args"] = (full_name, raw_value, current_value)
        return True, "queued"

    app = InstrumentMonitorApp(start_poller=False, set_value_handler=_handler)

    success, message = app._set_value_handler("q1_flux_bias", "0.1", 0.0)

    assert (success, message) == (True, "queued")
    assert called["args"] == ("q1_flux_bias", "0.1", 0.0)
