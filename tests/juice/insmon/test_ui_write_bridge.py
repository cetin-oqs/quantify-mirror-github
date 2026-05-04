from __future__ import annotations

from typing import Any

import numpy as np

from quantify.juice.insmon._control import (
    InstrumentMonitorCommandBridge,
    publish_set_parameter_command,
)
from quantify.juice.insmon._events import (
    InstrumentMonitorSetParameterEvent,
    InstrumentMonitorSetParameterResultEvent,
)


def test_publish_set_parameter_command_publishes_jsonable_payload(
    monkeypatch: Any,
) -> None:
    captured: list[InstrumentMonitorSetParameterEvent] = []
    state: dict[str, str] = {}
    subscribed_topics: list[str | None] = []

    class _Publisher:
        def publish(self, event: InstrumentMonitorSetParameterEvent) -> None:
            captured.append(event)
            if event.request_id is not None:
                state["request_id"] = event.request_id

    class _Subscriber:
        def subscribe(self, *_args: Any, **_kwargs: Any) -> None:
            subscribed_topics.append(_kwargs.get("topic"))

        def get(
            self, *_args: Any, **_kwargs: Any
        ) -> InstrumentMonitorSetParameterResultEvent:
            return InstrumentMonitorSetParameterResultEvent(
                identity="user-test",
                request_id=state["request_id"],
                ok=True,
                message="Set 'awg_trace' to [1.0, 2.0, 3.0].",
            )

    monkeypatch.setattr(
        "orangeqs.juice_ext.device_and_instruments.instrument_monitor._control.publisher_blocking",
        _Publisher,
    )
    monkeypatch.setattr(
        "orangeqs.juice_ext.device_and_instruments.instrument_monitor._control.subscriber_blocking",
        _Subscriber,
    )
    monkeypatch.setenv("JUICE_IDENTITY", "user-test")

    success, message = publish_set_parameter_command(
        "awg_trace",
        "[1, 2, 3]",
        np.array([1.0, 2.0, 3.0]),
    )

    assert success is True
    assert message == "Set 'awg_trace' to [1.0, 2.0, 3.0]."
    assert len(captured) == 1
    assert captured[0].identity == "user-test"
    assert captured[0].parameter_full_name == "awg_trace"
    assert captured[0].value == "[1, 2, 3]"
    assert captured[0].current_value == [1.0, 2.0, 3.0]
    assert captured[0].request_id is not None
    assert subscribed_topics == ["user-test"]


def test_command_bridge_applies_quantify_parameter_setter(monkeypatch: Any) -> None:
    called: dict[str, object] = {}

    def _fake_set_parameter_from_text(
        *,
        full_name: str,
        raw_value: str,
        current_value: object,
    ) -> object:
        called["full_name"] = full_name
        called["raw_value"] = raw_value
        called["current_value"] = current_value
        return 1.25

    monkeypatch.setattr(
        "orangeqs.juice_ext.device_and_instruments.instrument_monitor._control.set_parameter_from_text",
        _fake_set_parameter_from_text,
    )

    bridge = InstrumentMonitorCommandBridge(identity="user.test")
    bridge._apply_command(
        InstrumentMonitorSetParameterEvent(
            identity="user.test",
            parameter_full_name="dc_voltage",
            value="1.25",
            current_value=0.0,
        )
    )

    assert called == {
        "full_name": "dc_voltage",
        "raw_value": "1.25",
        "current_value": 0.0,
    }


def test_publish_set_parameter_command_returns_unconfirmed_on_timeout(
    monkeypatch: Any,
) -> None:
    captured: list[InstrumentMonitorSetParameterEvent] = []

    class _Publisher:
        def publish(self, event: InstrumentMonitorSetParameterEvent) -> None:
            captured.append(event)

    class _Subscriber:
        def subscribe(self, *_args: Any, **_kwargs: Any) -> None:
            return None

        def get(self, *_args: Any, **_kwargs: Any) -> object:
            raise TimeoutError

    monkeypatch.setattr(
        "orangeqs.juice_ext.device_and_instruments.instrument_monitor._control.publisher_blocking",
        _Publisher,
    )
    monkeypatch.setattr(
        "orangeqs.juice_ext.device_and_instruments.instrument_monitor._control.subscriber_blocking",
        _Subscriber,
    )
    monkeypatch.setenv("JUICE_IDENTITY", "user-test")

    success, message = publish_set_parameter_command("awg_trace", "[1, 2, 3]", None)

    assert success is False
    assert message == "Requested to set 'awg_trace'. Awaiting confirmation."
    assert len(captured) == 1


def test_publish_set_parameter_command_uses_explicit_identity(
    monkeypatch: Any,
) -> None:
    captured: list[InstrumentMonitorSetParameterEvent] = []
    state: dict[str, str] = {}
    subscribed_topics: list[str | None] = []

    class _Publisher:
        def publish(self, event: InstrumentMonitorSetParameterEvent) -> None:
            captured.append(event)
            if event.request_id is not None:
                state["request_id"] = event.request_id

    class _Subscriber:
        def subscribe(self, *_args: Any, **_kwargs: Any) -> None:
            subscribed_topics.append(_kwargs.get("topic"))

        def get(
            self, *_args: Any, **_kwargs: Any
        ) -> InstrumentMonitorSetParameterResultEvent:
            return InstrumentMonitorSetParameterResultEvent(
                identity="service-insmon",
                request_id=state["request_id"],
                ok=True,
                message="Set 'awg_trace' to [1.0, 2.0, 3.0].",
            )

    monkeypatch.setattr(
        "orangeqs.juice_ext.device_and_instruments.instrument_monitor._control.publisher_blocking",
        _Publisher,
    )
    monkeypatch.setattr(
        "orangeqs.juice_ext.device_and_instruments.instrument_monitor._control.subscriber_blocking",
        _Subscriber,
    )
    monkeypatch.setenv("JUICE_IDENTITY", "user-test")

    success, message = publish_set_parameter_command(
        "awg_trace",
        "[1, 2, 3]",
        np.array([1.0, 2.0, 3.0]),
        identity="service-insmon",
    )

    assert success is True
    assert message == "Set 'awg_trace' to [1.0, 2.0, 3.0]."
    assert len(captured) == 1
    assert captured[0].identity == "service-insmon"
    assert subscribed_topics == ["service-insmon"]
