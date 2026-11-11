# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for app-level user-facing error formatting."""

from __future__ import annotations

from types import SimpleNamespace

from bokeh.document import Document

from quantify.visualization.instrument_monitor.app import (
    InstrumentMonitorApp,
    _format_user_error_message,
    create_bokeh_app,
)
from quantify.visualization.instrument_monitor.ui import InstrumentMonitorUI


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
    recent_changes_calls: list[int] = []

    class _FakeDiscovery:
        def get_current_state(self):
            return []

        def get_recent_changes(self, limit: int = 100):
            recent_changes_calls.append(limit)
            return []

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
    assert recent_changes_calls == []


def test_custom_set_value_handler_is_used(monkeypatch) -> None:
    def _handler(
        full_name: str, raw_value: str, current_value: object
    ) -> tuple[bool, str]:
        return True, "queued"

    received: list[object] = []
    monkeypatch.setattr(
        InstrumentMonitorUI,
        "set_value_handler",
        lambda _ui, handler: received.append(handler),
    )
    app = InstrumentMonitorApp(start_poller=False, set_value_handler=_handler)

    app.create_document(Document())

    assert received == [_handler]


class _FakePoller:
    def __init__(self) -> None:
        self.started = 0
        self.stopped = 0

    def start(self) -> None:
        self.started += 1

    def stop(self) -> None:
        self.stopped += 1


def test_stopping_the_server_stops_the_poller_the_app_started() -> None:
    poller = _FakePoller()
    application = create_bokeh_app(poller=poller)  # type: ignore[arg-type]
    application.create_document()  # the first browser session starts the poller
    assert poller.started == 1

    # What bokeh's Server.stop() runs for every application.
    application.on_server_unloaded(SimpleNamespace())  # type: ignore[arg-type]

    assert poller.stopped == 1


def test_stopping_the_server_leaves_a_poller_that_never_started_alone() -> None:
    poller = _FakePoller()
    application = create_bokeh_app(poller=poller)  # type: ignore[arg-type]

    application.on_server_unloaded(SimpleNamespace())  # type: ignore[arg-type]

    assert poller.stopped == 0


def test_stopping_the_app_twice_stops_the_poller_once() -> None:
    poller = _FakePoller()
    app = InstrumentMonitorApp(poller=poller)  # type: ignore[arg-type]
    app.create_document(Document())

    app.stop()
    app.stop()

    assert poller.stopped == 1
