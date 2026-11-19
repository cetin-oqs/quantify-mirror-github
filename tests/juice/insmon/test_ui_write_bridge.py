from __future__ import annotations

import logging
import queue
import subprocess
import sys
import threading
import time
from typing import Any

import numpy as np
import pytest

from quantify.juice.insmon import _control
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
        "quantify.juice.insmon._control.publisher_blocking",
        _Publisher,
    )
    monkeypatch.setattr(
        "quantify.juice.insmon._control.subscriber_blocking",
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
        "quantify.juice.insmon._control.set_parameter_from_text",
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
        "quantify.juice.insmon._control.publisher_blocking",
        _Publisher,
    )
    monkeypatch.setattr(
        "quantify.juice.insmon._control.subscriber_blocking",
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
        "quantify.juice.insmon._control.publisher_blocking",
        _Publisher,
    )
    monkeypatch.setattr(
        "quantify.juice.insmon._control.subscriber_blocking",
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


class _FakeBus:
    """Stands in for the blocking Juice subscriber and publisher of the bridge."""

    def __init__(self) -> None:
        self.inbox: queue.Queue[object] = queue.Queue()
        self.replies: list[InstrumentMonitorSetParameterResultEvent] = []
        self.replied = threading.Event()
        self.publish_failures = 0
        self.get_calls = 0
        self.always_fail = False
        self.timeouts = 0
        self.in_get = threading.Event()
        self.close_socket: threading.Event | None = None

    def subscriber(self) -> Any:
        bus = self

        class _Subscriber:
            def subscribe(self, *_args: Any, **_kwargs: Any) -> None:
                pass

            def get(self, timeout: float | None = None) -> object:
                bus.get_calls += 1
                bus.in_get.set()
                if bus.close_socket is not None:
                    bus.close_socket.wait(timeout=5)
                    raise ConnectionError("socket closed while polling")
                if bus.always_fail:
                    raise ConnectionError("socket closed")
                if bus.timeouts:
                    bus.timeouts -= 1
                    raise TimeoutError
                try:
                    item = bus.inbox.get(timeout=timeout)
                except queue.Empty:
                    raise TimeoutError from None
                if isinstance(item, Exception):
                    raise item
                return item

        return _Subscriber()

    def publisher(self) -> Any:
        bus = self

        class _Publisher:
            def publish(self, event: InstrumentMonitorSetParameterResultEvent) -> None:
                if bus.publish_failures:
                    bus.publish_failures -= 1
                    raise ConnectionError("bus down")
                bus.replies.append(event)
                bus.replied.set()

        return _Publisher()


@pytest.fixture
def bus(monkeypatch: pytest.MonkeyPatch) -> _FakeBus:
    fake = _FakeBus()
    monkeypatch.setattr(_control, "subscriber_blocking", fake.subscriber)
    monkeypatch.setattr(_control, "publisher_blocking", fake.publisher)
    monkeypatch.setattr(_control, "set_parameter_from_text", lambda **_kw: 1.0)
    monkeypatch.setattr(_control, "_ERROR_BACKOFF_SECONDS", 0.0)
    return fake


def _command(request_id: str) -> InstrumentMonitorSetParameterEvent:
    return InstrumentMonitorSetParameterEvent(
        identity="user.test",
        parameter_full_name="dc_voltage",
        value="1.0",
        current_value=0.0,
        request_id=request_id,
    )


def test_command_bridge_survives_a_malformed_frame(bus: _FakeBus) -> None:
    bridge = InstrumentMonitorCommandBridge(identity="user.test")
    bridge.start()
    try:
        bus.inbox.put(ValueError("malformed frame"))
        bus.inbox.put(_command("after-malformed"))

        assert bus.replied.wait(timeout=5)
    finally:
        bridge.stop()

    assert [r.request_id for r in bus.replies] == ["after-malformed"]


def test_command_bridge_survives_a_failed_reply(bus: _FakeBus) -> None:
    bus.publish_failures = 1
    bridge = InstrumentMonitorCommandBridge(identity="user.test")
    bridge.start()
    try:
        bus.inbox.put(_command("reply-lost"))
        bus.inbox.put(_command("reply-sent"))

        assert bus.replied.wait(timeout=5)
    finally:
        bridge.stop()

    assert [r.request_id for r in bus.replies] == ["reply-sent"]


def _wait_for_get_calls(bus: _FakeBus, calls: int) -> None:
    deadline = time.monotonic() + 5
    while bus.get_calls < calls and time.monotonic() < deadline:
        time.sleep(0.005)
    assert bus.get_calls >= calls


def test_command_bridge_waits_before_retrying_when_get_keeps_failing(
    bus: _FakeBus, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_control, "_ERROR_BACKOFF_SECONDS", 60.0)
    bus.always_fail = True
    bridge = InstrumentMonitorCommandBridge(identity="user.test")
    bridge.start()
    try:
        _wait_for_get_calls(bus, 1)
        threading.Event().wait(0.2)
        assert bus.get_calls == 1
    finally:
        bridge.stop()


def test_command_bridge_stops_without_waiting_for_the_error_backoff(
    bus: _FakeBus, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_control, "_ERROR_BACKOFF_SECONDS", 60.0)
    bus.always_fail = True
    bridge = InstrumentMonitorCommandBridge(identity="user.test")
    bridge.start()
    thread = bridge._thread  # pyright: ignore[reportPrivateUsage]
    assert thread is not None
    _wait_for_get_calls(bus, 1)

    started = time.monotonic()
    bridge.stop()
    elapsed = time.monotonic() - started

    assert not thread.is_alive()
    assert elapsed < 0.5


def test_command_bridge_ignores_timeouts_and_events_of_other_types(
    bus: _FakeBus, caplog: pytest.LogCaptureFixture
) -> None:
    bus.timeouts = 2
    bridge = InstrumentMonitorCommandBridge(identity="user.test")
    bridge.start()
    try:
        bus.inbox.put(
            InstrumentMonitorSetParameterResultEvent(
                identity="user.test", request_id="not-a-command", ok=True, message=""
            )
        )
        bus.inbox.put(_command("the-command"))

        assert bus.replied.wait(timeout=5)
    finally:
        bridge.stop()

    assert [r.request_id for r in bus.replies] == ["the-command"]
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_command_bridge_does_not_report_a_failure_while_stopping(
    bus: _FakeBus, caplog: pytest.LogCaptureFixture
) -> None:
    """A socket closed under the bridge while it stops is teardown, not a failure."""
    bus.close_socket = threading.Event()
    bridge = InstrumentMonitorCommandBridge(identity="user.test")
    bridge.start()
    thread = bridge._thread  # pyright: ignore[reportPrivateUsage]
    assert thread is not None
    assert bus.in_get.wait(timeout=5)

    stopper = threading.Thread(target=bridge.stop)
    stopper.start()
    assert bridge._stop.wait(timeout=5)  # pyright: ignore[reportPrivateUsage]
    bus.close_socket.set()
    stopper.join(timeout=5)

    assert not thread.is_alive()
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


class _FakeAtexit:
    def __init__(self) -> None:
        self.hooks: list[Any] = []

    def register(self, hook: Any) -> None:
        self.hooks.append(hook)

    def unregister(self, hook: Any) -> None:
        self.hooks = [h for h in self.hooks if h != hook]


def test_command_bridge_stops_from_its_exit_hook_and_then_removes_it(
    bus: _FakeBus, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_atexit = _FakeAtexit()
    monkeypatch.setattr(_control, "atexit", fake_atexit)
    bridge = InstrumentMonitorCommandBridge(identity="user.test")
    bridge.start()
    thread = bridge._thread  # pyright: ignore[reportPrivateUsage]
    assert thread is not None
    _wait_for_get_calls(bus, 1)
    assert len(fake_atexit.hooks) == 1

    fake_atexit.hooks[0]()  # what the interpreter does at exit

    assert not thread.is_alive()
    assert fake_atexit.hooks == []


_EXIT_WITHOUT_STOPPING_THE_BRIDGE = """
import atexit, logging, sys, threading, time


def _report_bridge_thread() -> None:
    names = [t.name for t in threading.enumerate()]
    alive = "InstrumentMonitorCommandBridge" in names
    print(f"bridge thread alive after the exit hooks: {alive}", file=sys.stderr)


# Registered before any socket exists, so it runs after the hook that closes them.
atexit.register(_report_bridge_thread)
logging.basicConfig(level=logging.INFO, stream=sys.stderr)

from orangeqs.juice.messaging.zmq import ZMQPublisherBlocking, ZMQSubscriberBlocking
from quantify.juice.insmon import _control

sockets_created = threading.Event()


def _publisher() -> ZMQPublisherBlocking:
    publisher = ZMQPublisherBlocking("tcp://127.0.0.1:9")
    sockets_created.set()
    return publisher


_control.subscriber_blocking = lambda: ZMQSubscriberBlocking("tcp://127.0.0.1:9")
_control.publisher_blocking = _publisher
_control.InstrumentMonitorCommandBridge(identity="test").start()
sockets_created.wait(timeout=30)
time.sleep(0.2)  # let the bridge thread reach its poll
"""


def test_command_bridge_stops_before_its_sockets_close_at_exit() -> None:
    """Exit while the bridge polls its real Juice sockets, without calling stop().

    Juice closes its sockets with ``weakref.finalize``, which also runs at exit.
    If the bridge thread still polls then, the poll can fail with "Socket
    operation on non-socket".
    """
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-W", "ignore", "-c", _EXIT_WITHOUT_STOPPING_THE_BRIDGE],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )

    assert result.returncode == 0, result.stderr
    assert "bridge thread alive after the exit hooks: False" in result.stderr, (
        result.stderr
    )
    assert "Instrument monitor command bridge stopped" in result.stderr
    assert "ERROR" not in result.stderr, result.stderr
