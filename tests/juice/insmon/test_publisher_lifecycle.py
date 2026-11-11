from __future__ import annotations

import asyncio
import gc
import logging
import threading
from typing import TYPE_CHECKING, Any, cast
import warnings

from quantify.juice.insmon import _publisher as publisher_module
from quantify.juice.insmon._publisher import (
    InstrumentMonitorPublisher,
)
from quantify.visualization.instrument_monitor.models import Reading
from quantify.visualization.instrument_monitor.updates import (
    InstrumentMonitorUpdate,
)

if TYPE_CHECKING:
    import pytest

    from quantify.juice.insmon._events import (
        InstrumentMonitorSnapshotEvent,
        InstrumentMonitorUpdateEvent,
    )


class _DummyLoop:
    def __init__(self) -> None:
        self._closed = False
        self.calls: list[tuple[Any, tuple[Any, ...]]] = []

    def is_closed(self) -> bool:
        return self._closed

    def call_soon_threadsafe(self, callback: Any, *args: Any) -> None:
        self.calls.append((callback, args))
        callback(*args)


def _dummy_update() -> InstrumentMonitorUpdate:
    return cast("InstrumentMonitorUpdate", object())


def test_handle_update_enqueues_without_coroutine() -> None:
    publisher = InstrumentMonitorPublisher()
    queue: asyncio.Queue[InstrumentMonitorUpdate] = asyncio.Queue()
    loop = _DummyLoop()

    publisher._queue = queue  # pyright: ignore[reportPrivateUsage]
    publisher._loop = cast("asyncio.AbstractEventLoop", loop)  # pyright: ignore[reportPrivateUsage]
    publisher._stopping = asyncio.Event()  # pyright: ignore[reportPrivateUsage]

    update = _dummy_update()
    publisher._handle_update(update)  # pyright: ignore[reportPrivateUsage]

    assert queue.get_nowait() is update
    assert len(loop.calls) == 1


def test_handle_update_drops_when_stopping() -> None:
    publisher = InstrumentMonitorPublisher()
    queue: asyncio.Queue[InstrumentMonitorUpdate] = asyncio.Queue()
    loop = _DummyLoop()
    stopping = asyncio.Event()
    stopping.set()

    publisher._queue = queue  # pyright: ignore[reportPrivateUsage]
    publisher._loop = cast("asyncio.AbstractEventLoop", loop)  # pyright: ignore[reportPrivateUsage]
    publisher._stopping = stopping  # pyright: ignore[reportPrivateUsage]

    publisher._handle_update(_dummy_update())  # pyright: ignore[reportPrivateUsage]

    assert queue.empty()
    assert loop.calls == []


def test_handle_update_drops_when_loop_closed() -> None:
    publisher = InstrumentMonitorPublisher()
    queue: asyncio.Queue[InstrumentMonitorUpdate] = asyncio.Queue()
    loop = asyncio.new_event_loop()
    loop.close()

    publisher._queue = queue  # pyright: ignore[reportPrivateUsage]
    publisher._loop = loop  # pyright: ignore[reportPrivateUsage]
    publisher._stopping = asyncio.Event()  # pyright: ignore[reportPrivateUsage]

    publisher._handle_update(_dummy_update())  # pyright: ignore[reportPrivateUsage]

    assert queue.empty()


def test_handle_update_closed_loop_emits_no_unawaited_warning() -> None:
    publisher = InstrumentMonitorPublisher()
    queue: asyncio.Queue[InstrumentMonitorUpdate] = asyncio.Queue()
    publisher._queue = queue  # pyright: ignore[reportPrivateUsage]
    loop = asyncio.new_event_loop()
    loop.close()
    publisher._loop = loop  # pyright: ignore[reportPrivateUsage]
    publisher._stopping = asyncio.Event()  # pyright: ignore[reportPrivateUsage]

    # Warnings from garbage that earlier tests left behind must not count here.
    gc.collect()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        publisher._handle_update(_dummy_update())  # pyright: ignore[reportPrivateUsage]
        gc.collect()

    assert not any("was never awaited" in str(w.message) for w in caught)


def test_enqueue_update_counts_drops_when_queue_is_full() -> None:
    publisher = InstrumentMonitorPublisher()
    queue: asyncio.Queue[InstrumentMonitorUpdate] = asyncio.Queue(maxsize=1)
    queue.put_nowait(_dummy_update())
    publisher._queue = queue  # pyright: ignore[reportPrivateUsage]

    publisher._enqueue_update(_dummy_update())  # pyright: ignore[reportPrivateUsage]

    assert publisher._dropped_updates == 1  # pyright: ignore[reportPrivateUsage]
    assert queue.qsize() == 1


def test_publish_task_exits_immediately_when_stopping_set() -> None:
    publisher = InstrumentMonitorPublisher()
    queue: asyncio.Queue[InstrumentMonitorUpdate] = asyncio.Queue()
    publisher._queue = queue  # pyright: ignore[reportPrivateUsage]
    stopping = asyncio.Event()
    stopping.set()
    publisher._stopping = stopping  # pyright: ignore[reportPrivateUsage]

    class _Publisher:
        def __init__(self, _uri: str = "") -> None:
            pass

        async def publish(self, *_args: Any, **_kwargs: Any) -> None:
            raise AssertionError("publish should not be called when stopping is set")

    publisher._publisher = cast("Any", _Publisher())  # pyright: ignore[reportPrivateUsage]
    asyncio.run(cast("Any", publisher._publish_task(0.01)))  # pyright: ignore[reportPrivateUsage]


def _delta_update(value: float) -> InstrumentMonitorUpdate:
    reading = Reading(
        full_name="inst.param",
        qcodes_full_name="inst_param",
        instrument="inst",
        parameter="param",
        value=value,
        unit=None,
        ts=None,
    )
    return InstrumentMonitorUpdate(
        mode="delta", readings=[reading], change_events=[], current_state=list
    )


def _publisher_ready_to_publish(
    publish: Any,
) -> tuple[InstrumentMonitorPublisher, asyncio.Queue[InstrumentMonitorUpdate]]:
    publisher = InstrumentMonitorPublisher()
    queue: asyncio.Queue[InstrumentMonitorUpdate] = asyncio.Queue()
    publisher._queue = queue  # pyright: ignore[reportPrivateUsage]
    publisher._stopping = asyncio.Event()  # pyright: ignore[reportPrivateUsage]
    publisher._publisher = cast(  # pyright: ignore[reportPrivateUsage]
        "Any", type("_Publisher", (), {"publish": publish})()
    )
    return publisher, queue


def test_publish_task_survives_a_failed_snapshot_save(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    published: list[object] = []

    async def publish(_self: object, event: object) -> None:
        published.append(event)
        publisher._stopping.set()  # pyright: ignore[reportPrivateUsage, reportOptionalMemberAccess]

    publisher, _queue = _publisher_ready_to_publish(publish)
    saves: list[object] = []

    def save(snapshot: object) -> int:
        saves.append(snapshot)
        if len(saves) == 1:
            raise OSError("disk full")
        return 3

    monkeypatch.setattr(publisher, "_save_snapshot_to_disk", save)

    asyncio.run(asyncio.wait_for(cast("Any", publisher._publish_task(0.01)), 5))  # pyright: ignore[reportPrivateUsage]

    assert len(saves) == 2
    assert [
        cast("InstrumentMonitorSnapshotEvent", e).snapshot_id for e in published
    ] == [3]
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert "disk full" in str(errors[0].exc_info)


def test_publish_task_survives_a_failed_publish_of_an_update(
    caplog: pytest.LogCaptureFixture,
) -> None:
    published: list[object] = []
    calls = 0

    async def publish(_self: object, event: object) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ConnectionError("bus down")
        published.append(event)
        publisher._stopping.set()  # pyright: ignore[reportPrivateUsage, reportOptionalMemberAccess]

    publisher, queue = _publisher_ready_to_publish(publish)
    queue.put_nowait(_delta_update(1.0))
    queue.put_nowait(_delta_update(2.0))

    asyncio.run(asyncio.wait_for(cast("Any", publisher._publish_task(60.0)), 5))  # pyright: ignore[reportPrivateUsage]

    (event,) = published
    readings = cast("InstrumentMonitorUpdateEvent", event).update.readings  # pyright: ignore[reportAttributeAccessIssue]
    assert [r.value for r in readings] == [2.0]
    assert queue.empty()
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert "bus down" in str(errors[0].exc_info)


class _StreamDouble:
    def stop(self) -> None:
        pass


def _start_without_juice(monkeypatch: pytest.MonkeyPatch, publish_task: Any) -> None:
    """Replace what ``start()`` connects to, so a publisher can start without Juice."""
    monkeypatch.setattr(publisher_module, "publisher_async", object)
    monkeypatch.setattr(
        publisher_module,
        "start_instrument_monitor_stream",
        lambda *_args, **_kwargs: _StreamDouble(),
    )
    monkeypatch.setattr(InstrumentMonitorPublisher, "_publish_task", publish_task)


def _publisher_whose_thread_died(
    monkeypatch: pytest.MonkeyPatch,
) -> InstrumentMonitorPublisher:
    release = threading.Event()

    async def dying_task(_self: object, _interval: float = 5.0) -> None:
        release.wait(timeout=5)
        raise ConnectionError("bus down")

    _start_without_juice(monkeypatch, dying_task)
    publisher = InstrumentMonitorPublisher()
    publisher.start(enable_ui_writes=False)
    thread = publisher._thread  # pyright: ignore[reportPrivateUsage]
    assert thread is not None
    assert publisher.running is True

    release.set()
    thread.join(timeout=5)
    assert not thread.is_alive()
    return publisher


def test_running_is_false_once_the_publishing_thread_has_died(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    publisher = _publisher_whose_thread_died(monkeypatch)

    assert publisher.running is False


def test_start_works_again_after_the_publishing_thread_died(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    publisher = _publisher_whose_thread_died(monkeypatch)

    async def idle_task(self: Any, _interval: float = 5.0) -> None:
        await self._stopping.wait()

    monkeypatch.setattr(InstrumentMonitorPublisher, "_publish_task", idle_task)
    publisher.start(enable_ui_writes=False)
    try:
        assert publisher.running is True
    finally:
        publisher.stop()
    assert publisher.running is False


def test_publish_task_announces_a_warmup_snapshot_as_a_full_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    published: list[object] = []

    async def publish(_self: object, event: object) -> None:
        published.append(event)
        publisher._stopping.set()  # pyright: ignore[reportPrivateUsage, reportOptionalMemberAccess]

    publisher, queue = _publisher_ready_to_publish(publish)
    saved: list[list[Reading]] = []

    def save(snapshot: list[Reading]) -> int:
        saved.append(snapshot)
        return 4

    monkeypatch.setattr(publisher, "_save_snapshot_to_disk", save)
    warmup = _delta_update(1.0)
    queue.put_nowait(
        InstrumentMonitorUpdate(
            mode="snapshot",
            readings=warmup.readings,
            change_events=[],
            current_state=list,
        )
    )

    asyncio.run(asyncio.wait_for(cast("Any", publisher._publish_task(60.0)), 5))  # pyright: ignore[reportPrivateUsage]

    assert saved == [warmup.readings]
    (event,) = published
    update_event = cast("InstrumentMonitorUpdateEvent", event)
    assert update_event.mode == "full"
    assert update_event.update.snapshot_id == 4  # pyright: ignore[reportAttributeAccessIssue]
