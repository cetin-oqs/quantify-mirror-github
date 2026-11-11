# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Publish Quantify instrument monitor updates over Juice pub/sub."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
from typing import TYPE_CHECKING, Any

from orangeqs.juice.client.identity import get_identity
from orangeqs.juice.client.pubsub import publisher_async
from pydantic import TypeAdapter
from pydantic_core import PydanticSerializationError

from quantify.visualization.instrument_monitor.discovery import InstrumentDiscovery
from quantify.visualization.instrument_monitor.models import Reading
from quantify.visualization.instrument_monitor.serialization import to_jsonable
from quantify.visualization.instrument_monitor.streaming import (
    InstrumentMonitorStreamHandle,
    start_instrument_monitor_stream,
)

from ._control import InstrumentMonitorCommandBridge
from ._events import (
    DeltaUpdate,
    FullUpdate,
    InstrumentMonitorSnapshotEvent,
    InstrumentMonitorUpdateEvent,
)
from ._util import (
    snapshot_path,
)

if TYPE_CHECKING:
    from collections.abc import Coroutine

    from quantify.visualization.instrument_monitor.updates import (
        InstrumentMonitorUpdate,
    )

_logger = logging.getLogger(__name__)

_SNAPSHOT_ADAPTER = TypeAdapter(list[Reading])
_READING_ADAPTER = TypeAdapter(Reading)


def _serialize_snapshot(snapshot: list[Reading]) -> bytes:
    """Serialize readings to JSON bytes.

    pydantic's Rust serializer is several times faster than ``to_jsonable`` and
    creates no Python objects, so it does not trigger the garbage collector on
    every snapshot. A reading it cannot serialize (for example invalid UTF-8
    bytes or a lone surrogate) is written by ``to_jsonable`` instead, which gives
    the same JSON. With pydantic older than 2.11, ``dump_json`` has no
    ``fallback`` argument (``TypeError``) and the whole snapshot is written that
    way.
    """
    try:
        return _SNAPSHOT_ADAPTER.dump_json(snapshot, fallback=to_jsonable)
    except PydanticSerializationError:
        return b"[" + b",".join(_serialize_reading(r) for r in snapshot) + b"]"
    except TypeError:
        return json.dumps(to_jsonable(snapshot)).encode()


def _serialize_reading(reading: Reading) -> bytes:
    try:
        return _READING_ADAPTER.dump_json(reading, fallback=to_jsonable)
    except PydanticSerializationError:
        return json.dumps(to_jsonable(reading)).encode()


class InstrumentMonitorPublisher:
    """Bridge Quantify instrument monitor updates to Juice pub/sub."""

    max_snapshots = 5
    """Maximum number of snapshots to save to disk.

    Once this number is exceeded, older snapshots will be overwritten.
    """
    max_pending_updates = 10000
    """Maximum number of pending updates buffered for publishing."""

    def __init__(self) -> None:
        self._snapshot_count = 0
        self._identity = "-".join(get_identity())
        self._queue: asyncio.Queue[InstrumentMonitorUpdate] | None = None
        self._discovery: InstrumentDiscovery = InstrumentDiscovery()
        self._command_bridge: InstrumentMonitorCommandBridge | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stream: InstrumentMonitorStreamHandle | None = None
        self._thread: threading.Thread | None = None
        self._stopping: asyncio.Event | None = None
        self._dropped_updates = 0

    def start(self, *, enable_ui_writes: bool = True) -> None:
        """Start forwarding instrument monitor updates.

        UI writes are enabled by default so ``start()`` brings up the full bridge.
        Pass ``enable_ui_writes=False`` only if read-only behavior is desired.
        """
        if self._thread is not None and not self._thread.is_alive():
            _logger.warning(
                "Instrument monitor publisher thread had ended; "
                "cleaning up before starting again"
            )
            self.stop()
        if (
            self._stream is not None
            or self._loop is not None
            or self._thread is not None
        ):
            raise RuntimeError("Instrument monitor publisher is already running")

        self._queue = asyncio.Queue(maxsize=self.max_pending_updates)
        self._publisher = publisher_async()
        self._loop = asyncio.new_event_loop()
        self._stopping = asyncio.Event()
        self._dropped_updates = 0
        self._thread = threading.Thread(
            target=self._publish_thread,
            name="InstrumentMonitorPublisherThread",
            daemon=True,
        )
        self._thread.start()
        self._stream = start_instrument_monitor_stream(
            self._handle_update,
            discovery=self._discovery,
        )
        if enable_ui_writes:
            self._command_bridge = InstrumentMonitorCommandBridge()
            self._command_bridge.start()

        _logger.info("Instrument monitor publisher started")

    def stop(self) -> None:
        """Stop forwarding updates."""
        if self._stream is None or self._loop is None or self._thread is None:
            _logger.info("Instrument monitor publisher is not running")
            return

        try:
            self._stream.stop()
            if self._command_bridge is not None:
                self._command_bridge.stop()
            if self._stopping is not None and not self._loop.is_closed():
                self._loop.call_soon_threadsafe(self._stopping.set)
            self._thread.join(timeout=5.0)
            if self._thread.is_alive():
                _logger.warning(
                    "Instrument monitor publisher thread did not stop within timeout"
                )
            if self._dropped_updates:
                _logger.warning(
                    "Instrument monitor publisher dropped %d updates due to full queue",
                    self._dropped_updates,
                )
        finally:
            self._command_bridge = None
            self._stream = None
            self._thread = None
            self._loop = None
            self._queue = None
            self._stopping = None
        _logger.info("Instrument monitor publisher stopped")

    @property
    def running(self) -> bool:
        """Whether the publisher is streaming updates and its thread is alive."""
        return (
            self._stream is not None
            and self._thread is not None
            and self._thread.is_alive()
        )

    def _handle_update(self, update: InstrumentMonitorUpdate) -> None:
        """Handle an instrument monitor update by queuing it for publishing."""
        if self._queue is None or self._loop is None or self._stopping is None:
            return
        if self._stopping.is_set() or self._loop.is_closed():
            return
        try:
            self._loop.call_soon_threadsafe(self._enqueue_update, update)
        except RuntimeError:
            # Loop may close between checks;
            # dropping updates during shutdown is expected.
            _logger.debug("Dropping update because publisher loop is unavailable")

    def _enqueue_update(self, update: InstrumentMonitorUpdate) -> None:
        """Enqueue an update from the loop thread without creating coroutines."""
        if self._queue is None:
            return
        try:
            self._queue.put_nowait(update)
        except asyncio.QueueFull:
            self._dropped_updates += 1
            if self._dropped_updates == 1 or self._dropped_updates % 1000 == 0:
                _logger.warning(
                    "Instrument monitor publisher queue is full; "
                    "dropping updates (dropped=%d)",
                    self._dropped_updates,
                )

    def _publish_thread(self) -> None:
        """Thread target to run the publishing loop."""
        if self._loop is None:
            raise RuntimeError("Event loop is not initialized")
        loop = self._loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._publish_task())
        except Exception as exc:
            _logger.error("Instrument monitor publisher thread failed", exc_info=exc)
            if self._stopping is not None:
                self._stopping.set()
        finally:
            loop.close()

    async def _publish_task(self, interval: float = 5.0) -> None:
        """Background task to publish snapshots and updates.

        Publishes snapshots at regular intervals and updates as they arrive.
        This loop handles both publishing and storing snapshots on disk.
        This ensures that snapshots and updates are in sync.
        """
        if self._queue is None:
            raise RuntimeError("Queue is not initialized")

        if self._stopping is None:
            raise RuntimeError("Stopping event is not initialized")

        sleep_future = asyncio.create_task(asyncio.sleep(interval))
        data_future = asyncio.create_task(self._queue.get())
        stopping_future = asyncio.create_task(self._stopping.wait())
        try:
            while True:
                done, _ = await asyncio.wait(
                    (sleep_future, data_future, stopping_future),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if stopping_future in done:
                    break
                if sleep_future in done:
                    sleep_future = asyncio.create_task(asyncio.sleep(interval))
                    await self._keep_running_on_error(self._publish_current_state())
                if data_future in done:
                    message = data_future.result()
                    data_future = asyncio.create_task(self._queue.get())
                    await self._keep_running_on_error(self._publish_update(message))
                    self._queue.task_done()
        finally:
            for fut in (sleep_future, data_future, stopping_future):
                fut.cancel()
            await asyncio.gather(
                sleep_future, data_future, stopping_future, return_exceptions=True
            )

    @staticmethod
    async def _keep_running_on_error(step: Coroutine[Any, Any, None]) -> None:
        """Log a failed step instead of ending the publishing thread."""
        try:
            await step
        except Exception:
            _logger.exception(
                "Instrument monitor publisher failed to publish; going on"
            )

    async def _publish_current_state(self) -> None:
        snapshot = self._discovery.get_current_state()
        snapshot_id = self._save_snapshot_to_disk(snapshot)
        await self._publisher.publish(
            InstrumentMonitorSnapshotEvent(
                snapshot_id=snapshot_id,
                identity=self._identity,
            )
        )

    async def _publish_update(self, message: InstrumentMonitorUpdate) -> None:
        if message.mode == "snapshot":
            snapshot_id = self._save_snapshot_to_disk(message.readings)
            await self._publisher.publish(
                InstrumentMonitorUpdateEvent(
                    mode="full",
                    update=FullUpdate(snapshot_id=snapshot_id),
                    identity=self._identity,
                )
            )
        elif message.mode == "delta":
            await self._publisher.publish(
                InstrumentMonitorUpdateEvent(
                    mode="delta",
                    update=DeltaUpdate(readings=to_jsonable(message.readings)),
                    identity=self._identity,
                )
            )

    def _save_snapshot_to_disk(self, snapshot: list[Reading]) -> int:
        """Save a snapshot to disk and return its identifier."""
        self._snapshot_count += 1
        payload = _serialize_snapshot(snapshot)
        path = snapshot_path(self._snapshot_count % self.max_snapshots)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write next to the target and rename, so a reader in another process
        # sees the old or the new file, never half of one.
        temporary_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            temporary_path.write_bytes(payload)
            temporary_path.replace(path)
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise
        return self._snapshot_count % self.max_snapshots
