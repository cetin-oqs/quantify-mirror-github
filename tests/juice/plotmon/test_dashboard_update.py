"""
Unit tests for the _update function in dashboard.py.
"""
# pyright: strict, reportPrivateUsage=false

import asyncio
from collections.abc import Sequence
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from quantify.juice.plotmon import dashboard
from quantify.juice.plotmon.dashboard import _update
from quantify.juice.plotmon.schemas import (
    PlotmonMessageEvent,
    PlotmonRepresentationEvent,
)
from quantify.visualization.plotmon.utils.communication import StartExperimentMessage


class DummyEvent:
    event_type = "start_experiment"
    data_source_name = "test_source"


class DummyExp:
    messages = [
        None,
        None,
    ]


class DummyExperiments:
    experiments = [DummyExp()]


def make_mock_subscriber(
    events: Sequence[PlotmonMessageEvent | PlotmonRepresentationEvent | object],
) -> MagicMock:
    queue: asyncio.Queue[PlotmonMessageEvent | PlotmonRepresentationEvent | object] = (
        asyncio.Queue()
    )
    for event in events:
        queue.put_nowait(event)
    idle = asyncio.Event()

    async def get() -> object:
        if queue.empty():
            # The loop asks for the next event: all queued events are handled.
            idle.set()
        return await queue.get()

    subscriber = MagicMock()
    subscriber.get = get
    subscriber.idle = idle
    subscriber.subscribe = MagicMock()
    subscriber.stop = MagicMock()
    subscriber.listen = MagicMock()
    return subscriber


async def run_update_until_idle(
    subscriber: MagicMock, app: MagicMock, cache: MagicMock
) -> None:
    """Run ``_update`` until it has handled every queued event, then stop it.

    Waiting for the loop to ask for the next event, instead of sleeping a fixed
    time, does not depend on how fast the machine is. Stopping must end with a
    ``CancelledError``, which also shows the loop was still alive.
    """
    task = asyncio.create_task(_update(subscriber, app, cache))
    await asyncio.wait_for(subscriber.idle.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_update_plotmon_message(monkeypatch: pytest.MonkeyPatch) -> None:
    app = MagicMock()
    cache = MagicMock()
    event = PlotmonMessageEvent(
        event=StartExperimentMessage(data_source_name="test_source", tuid="tuid-1"),
        timestamp="2024-01-01T00:00:00Z",
    )
    subscriber = make_mock_subscriber([event])
    # Setup singleton

    monkeypatch.setattr(dashboard, "_singleton", {"synced": True})
    monkeypatch.setattr(
        "quantify.juice.plotmon.dashboard.process_message",
        # pyright: ignore[reportArgumentType, reportFunctionMemberAccess]
        MagicMock(),
    )
    await run_update_until_idle(subscriber, app, cache)
    dashboard.process_message.assert_called_with(event, app, cache)  # type: ignore[reportFunctionMemberAccess]


@pytest.mark.asyncio
async def test_update_snapshot_event(monkeypatch: pytest.MonkeyPatch) -> None:
    app = MagicMock()
    cache = MagicMock()
    event = PlotmonRepresentationEvent(
        representation_id=1, max_representations=1, data_source_name="test_source"
    )
    subscriber = make_mock_subscriber([event])
    # Setup singleton
    monkeypatch.setattr(dashboard, "_singleton", {"synced": False})

    msg1 = PlotmonMessageEvent(
        event=StartExperimentMessage(data_source_name="test_source", tuid="exp1"),
        timestamp="2024-01-01T00:00:00Z",
    )
    msg2 = PlotmonMessageEvent(
        event=StartExperimentMessage(data_source_name="test_source", tuid="exp2"),
        timestamp="2024-01-01T00:00:01Z",
    )

    class DummyExp:
        messages = [msg1, msg2]

    class DummyExperiments:
        experiments = [DummyExp()]

    monkeypatch.setattr(
        "quantify.juice.plotmon.dashboard.load_representation",
        lambda **kwargs: DummyExperiments(),  # type: ignore[reportArgumentType]  # noqa: ARG005
    )
    monkeypatch.setattr(
        "quantify.juice.plotmon.dashboard.process_message",
        MagicMock(),
    )
    await run_update_until_idle(subscriber, app, cache)
    # No assert_awaited_with since lambda is not async
    for msg in DummyExp.messages:
        dashboard.process_message.assert_any_call(msg, app, cache)  # type: ignore[reportFunctionMemberAccess]


@pytest.mark.asyncio
async def test_update_unknown_event(monkeypatch: pytest.MonkeyPatch) -> None:
    app = MagicMock()
    cache = MagicMock()
    event = object()
    subscriber = make_mock_subscriber([event])
    logger = MagicMock()

    monkeypatch.setattr(dashboard, "_singleton", {"synced": True})
    monkeypatch.setattr(dashboard, "_logger", logger)
    await run_update_until_idle(subscriber, app, cache)

    logger.warning.assert_called_once()
    assert "Unknown event type" in logger.warning.call_args.kwargs["msg"]


@pytest.mark.asyncio
async def test_update_plotmon_message_before_sync(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = MagicMock()
    cache = MagicMock()

    event = PlotmonMessageEvent(
        event=StartExperimentMessage(data_source_name="test_source", tuid="exp1"),
        timestamp="2024-01-01T00:00:00Z",
    )
    subscriber = make_mock_subscriber([event])
    process_message = MagicMock()

    monkeypatch.setattr(dashboard, "_singleton", {"synced": False})
    monkeypatch.setattr(dashboard, "process_message", process_message)
    await run_update_until_idle(subscriber, app, cache)

    process_message.assert_not_called()


@pytest.mark.asyncio
async def test_update_snapshot_event_already_synced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = MagicMock()
    cache = MagicMock()
    event = PlotmonRepresentationEvent(
        representation_id=1, max_representations=1, data_source_name="test_source"
    )
    subscriber = make_mock_subscriber([event])
    load_representation = MagicMock()

    monkeypatch.setattr(dashboard, "_singleton", {"synced": True})
    monkeypatch.setattr(dashboard, "load_representation", load_representation)
    await run_update_until_idle(subscriber, app, cache)

    load_representation.assert_not_called()


@pytest.mark.asyncio
async def test_update_survives_malformed_message(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A message that fails to deserialize must not kill the update loop."""
    app = MagicMock()
    cache = MagicMock()
    event = PlotmonMessageEvent(
        event=StartExperimentMessage(data_source_name="test_source", tuid="tuid-1"),
        timestamp="2024-01-01T00:00:00Z",
    )
    subscriber = make_mock_subscriber([event])
    queue_get = subscriber.get
    calls = 0

    async def get() -> object:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise AssertionError
        return await queue_get()

    subscriber.get = get
    monkeypatch.setattr(dashboard, "_singleton", {"synced": True})
    monkeypatch.setattr(
        "quantify.juice.plotmon.dashboard.process_message",
        MagicMock(),
    )
    await run_update_until_idle(subscriber, app, cache)
    dashboard.process_message.assert_called_once_with(event, app, cache)  # pyright: ignore[reportFunctionMemberAccess]
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert errors[0].exc_info is not None


@pytest.mark.asyncio
async def test_update_retries_sync_after_failed_load(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event = PlotmonRepresentationEvent(
        representation_id=1, max_representations=1, data_source_name="test_source"
    )
    subscriber = make_mock_subscriber([event, event])
    monkeypatch.setattr(dashboard, "_singleton", {"synced": False})
    load = MagicMock(
        side_effect=[FileNotFoundError("snap_1.json"), SimpleNamespace(experiments=[])]
    )
    monkeypatch.setattr("quantify.juice.plotmon.dashboard.load_representation", load)
    await run_update_until_idle(subscriber, MagicMock(), MagicMock())
    assert load.call_count == 2
    assert dashboard._singleton["synced"] is True  # type: ignore[reportFunctionMemberAccess]
