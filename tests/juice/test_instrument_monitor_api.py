import inspect
from typing import get_type_hints

from orangeqs.juice.client.pubsub import publisher_async, subscriber_async
from orangeqs.juice.messaging import Event

import quantify.juice.insmon as im
from quantify.juice.insmon._publisher import InstrumentMonitorPublisher
from quantify.juice.insmon.dashboard import (
    create_instrument_monitor_doc,
)
from quantify.visualization.instrument_monitor.app import InstrumentMonitorApp
from quantify.visualization.instrument_monitor.discovery import (
    InstrumentDiscovery,
)
from quantify.visualization.instrument_monitor.models import Reading
from quantify.visualization.instrument_monitor.streaming import (
    InstrumentMonitorStreamHandle,
    start_instrument_monitor_stream,
)
from quantify.visualization.instrument_monitor.updates import (
    InstrumentMonitorUpdate,
)


def test_public_api_imports() -> None:
    assert set(
        ["create_instrument_monitor_doc", "InstrumentMonitorPublisher"]
    ).issubset(set(getattr(im, "__all__", [])))

    assert callable(create_instrument_monitor_doc)
    assert hasattr(InstrumentMonitorPublisher, "start")
    assert hasattr(InstrumentMonitorPublisher, "stop")
    assert hasattr(InstrumentMonitorPublisher, "running")


def test_quantify_interfaces_present() -> None:
    assert hasattr(InstrumentMonitorApp, "create_document")
    app = InstrumentMonitorApp(start_poller=False)
    assert hasattr(app, "discovery")

    assert hasattr(InstrumentDiscovery, "update_readings")
    assert hasattr(InstrumentDiscovery, "direct_update_readings")

    assert callable(start_instrument_monitor_stream)
    sig = inspect.signature(start_instrument_monitor_stream)
    assert any(
        p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
        for p in sig.parameters.values()
    )
    assert hasattr(InstrumentMonitorStreamHandle, "stop")

    fields = _get_fields(InstrumentMonitorUpdate)
    assert "mode" in fields
    assert "readings" in fields

    fields = _get_fields(Reading)
    assert "full_name" in fields
    assert "instrument" in fields
    assert "parameter" in fields
    assert "value" in fields
    assert "unit" in fields
    assert "ts" in fields


def test_juice_pubsub_interfaces_present() -> None:
    assert hasattr(Event, "topic")
    assert callable(publisher_async)
    assert callable(subscriber_async)


def _get_fields(model: type) -> set[str]:
    try:
        return set(get_type_hints(model).keys())
    except Exception:
        return set(getattr(model, "__annotations__", {}).keys())
