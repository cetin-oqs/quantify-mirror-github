# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for instrument monitor server configuration."""

from __future__ import annotations

from quantify.visualization.instrument_monitor import server as server_module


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
