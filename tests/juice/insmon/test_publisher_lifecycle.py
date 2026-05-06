from __future__ import annotations

import asyncio
import gc
from typing import TYPE_CHECKING, Any, cast
import warnings

from quantify.juice.insmon._publisher import (
    InstrumentMonitorPublisher,
)

if TYPE_CHECKING:
    from quantify.visualization.instrument_monitor.updates import (
        InstrumentMonitorUpdate,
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
