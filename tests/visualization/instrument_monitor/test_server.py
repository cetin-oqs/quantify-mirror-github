# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for instrument monitor server configuration."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from bokeh.client import pull_session
from pydantic import ValidationError
import pytest

from quantify.visualization.instrument_monitor import server as server_module
from quantify.visualization.instrument_monitor.app import create_bokeh_app

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(autouse=True)
def _restore_monitor_logger() -> Iterator[None]:
    """Undo what ``setup_logging`` does to the logger shared by all tests."""
    monitor_logger = logging.getLogger("quantify.instrument_monitor")
    handlers = list(monitor_logger.handlers)
    level = monitor_logger.level
    propagate = monitor_logger.propagate
    yield
    monitor_logger.handlers[:] = handlers
    monitor_logger.setLevel(level)
    monitor_logger.propagate = propagate


def _patch_server_factory(monkeypatch):
    captured: dict[str, object] = {}

    class _FakeServer:
        def __init__(self, apps, **kwargs) -> None:
            captured["apps"] = apps
            captured["kwargs"] = kwargs
            self.apps = apps
            self.kwargs = kwargs

    monkeypatch.setattr(server_module, "Server", _FakeServer)
    monkeypatch.setattr(
        server_module, "create_instrument_monitor_app", lambda _config=None: "APP"
    )
    return captured


def test_create_server_sets_safe_default_websocket_origins(monkeypatch) -> None:
    _patch_server_factory(monkeypatch)

    server, actual_port, url = server_module._create_server(
        host="0.0.0.0",
        port=5007,
        kwargs={},
    )

    assert actual_port == 5007
    assert url == "http://0.0.0.0:5007/"
    assert server is not None

    origins = server.kwargs["allow_websocket_origin"]
    assert "0.0.0.0:5007" in origins
    assert "localhost:5007" in origins
    assert "127.0.0.1:5007" in origins


def test_create_server_merges_additional_websocket_origins(monkeypatch) -> None:
    _patch_server_factory(monkeypatch)

    server, _, _ = server_module._create_server(
        host="localhost",
        port=5008,
        kwargs={"websocket_origins": ["lab-pc.local:5008"]},
    )

    origins = server.kwargs["allow_websocket_origin"]
    assert "localhost:5008" in origins
    assert "127.0.0.1:5008" in origins
    assert "lab-pc.local:5008" in origins


def test_create_server_keeps_explicit_allow_websocket_origin(monkeypatch) -> None:
    _patch_server_factory(monkeypatch)

    server, _, _ = server_module._create_server(
        host="localhost",
        port=5009,
        kwargs={
            "allow_websocket_origin": ["example.com:5009"],
            "websocket_origins": ["lab-pc.local:5009"],
        },
    )

    assert server.kwargs["allow_websocket_origin"] == [
        "example.com:5009",
        "lab-pc.local:5009",
    ]


def test_create_server_accepts_noarg_app_factory_double(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class _FakeServer:
        def __init__(self, apps, **kwargs) -> None:
            captured["apps"] = apps
            captured["kwargs"] = kwargs
            self.apps = apps
            self.kwargs = kwargs

    monkeypatch.setattr(server_module, "Server", _FakeServer)
    monkeypatch.setattr(
        server_module, "create_instrument_monitor_app", lambda: "APP_NOARG"
    )

    server, _, _ = server_module._create_server(
        host="localhost",
        port=5010,
        kwargs={},
    )

    assert server is not None
    assert captured["apps"] == {"/": "APP_NOARG"}


def test_create_server_routes_app_options_to_instrument_monitor_app(
    monkeypatch,
) -> None:
    captured: dict[str, object] = {}

    class _FakeServer:
        def __init__(self, apps, **kwargs) -> None:
            captured["apps"] = apps
            captured["kwargs"] = kwargs
            self.apps = apps
            self.kwargs = kwargs

    def _handler(
        full_name: str, raw_value: str, current_value: object
    ) -> tuple[bool, str]:
        return True, f"{full_name}={raw_value}:{current_value}"

    def _fake_create_instrument_monitor_app(config=None, *, set_value_handler=None):
        captured["config"] = config
        captured["set_value_handler"] = set_value_handler
        return "APP"

    monkeypatch.setattr(server_module, "Server", _FakeServer)
    monkeypatch.setattr(
        server_module,
        "create_instrument_monitor_app",
        _fake_create_instrument_monitor_app,
    )

    server, _, _ = server_module._create_server(
        host="localhost",
        port=5011,
        kwargs={
            "event_batch_limit": 123,
            "set_value_handler": _handler,
            "warmup_interval_s": 0.25,
            "warmup_total_passes": 2,
        },
    )

    assert server is not None
    config = captured["config"]
    assert config.warmup_total_passes == 2
    assert config.warmup_interval_s == 0.25
    assert config.event_batch_limit == 123
    assert captured["set_value_handler"] is _handler
    assert "event_batch_limit" not in server.kwargs
    assert "set_value_handler" not in server.kwargs
    assert "warmup_interval_s" not in server.kwargs
    assert "warmup_total_passes" not in server.kwargs


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        pytest.param({}, (5, 1.0, 10000), id="no options"),
        pytest.param({"event_batch_limit": 50000}, (5, 1.0, 50000), id="batch limit"),
        pytest.param({"warmup_total_passes": 3}, (3, 1.0, 10000), id="passes"),
        pytest.param(
            {"warmup_total_passes": 2, "warmup_interval_s": 0.5},
            (2, 0.5, 10000),
            id="passes and interval",
        ),
    ],
)
def test_create_server_unset_ingestion_options_keep_documented_defaults(
    monkeypatch: pytest.MonkeyPatch,
    options: dict[str, object],
    expected: tuple[int, float, int],
) -> None:
    """Defaults in docs/source/howto/instrument-monitor/configuration.md."""
    captured: dict[str, object] = {}

    class _FakeServer:
        def __init__(self, apps, **kwargs) -> None:
            self.kwargs = kwargs

    def _fake_create_instrument_monitor_app(config=None):
        captured["config"] = config
        return "APP"

    monkeypatch.setattr(server_module, "Server", _FakeServer)
    monkeypatch.setattr(
        server_module,
        "create_instrument_monitor_app",
        _fake_create_instrument_monitor_app,
    )

    server_module._create_server(host="localhost", port=5012, kwargs=dict(options))

    config = captured["config"]
    assert (
        config.warmup_total_passes,
        config.warmup_interval_s,
        config.event_batch_limit,
    ) == expected


def test_create_server_rejects_an_ingestion_option_that_would_stop_ingestion() -> None:
    with pytest.raises(ValidationError):
        server_module._create_server(
            host="localhost", port=5013, kwargs={"event_batch_limit": 0}
        )


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("warmup_total_passes", 0),
        ("warmup_interval_s", -1.0),
        ("event_batch_limit", 0),
    ],
)
def test_launch_rejects_an_invalid_ingestion_option_before_starting_the_server(
    monkeypatch, option: str, value: float
) -> None:
    create_server_calls: list[object] = []
    monkeypatch.setattr(
        server_module,
        "_create_server",
        lambda **kwargs: create_server_calls.append(kwargs),
    )

    with pytest.raises(ValidationError) as error:
        server_module.launch_instrument_monitor(open_browser=False, **{option: value})

    assert option in str(error.value)
    assert create_server_calls == []


def test_launch_rejects_an_invalid_ingestion_option_before_setting_up_logging(
    monkeypatch,
) -> None:
    logging_calls: list[str] = []
    monkeypatch.setattr(server_module, "setup_logging", logging_calls.append)

    with pytest.raises(ValidationError):
        server_module.launch_instrument_monitor(
            open_browser=False, warmup_total_passes=0
        )

    assert logging_calls == []


def test_stopping_a_launched_monitor_stops_the_poller_of_its_app(monkeypatch) -> None:
    class _Poller:
        def __init__(self) -> None:
            self.started = threading.Event()
            self.stopped = threading.Event()

        def start(self) -> None:
            self.started.set()

        def stop(self) -> None:
            self.stopped.set()

    poller = _Poller()
    monkeypatch.setattr(
        server_module,
        "create_instrument_monitor_app",
        lambda config=None, **_kwargs: create_bokeh_app(config, poller=poller),  # type: ignore[arg-type]
    )

    handle = server_module.launch_instrument_monitor(
        open_browser=False, log_level="CRITICAL"
    )
    try:
        session = pull_session(url=handle.url)
        try:
            assert poller.started.wait(timeout=5)
            assert not poller.stopped.is_set()
        finally:
            session.close()
    finally:
        handle.stop()

    assert poller.stopped.wait(timeout=5)
