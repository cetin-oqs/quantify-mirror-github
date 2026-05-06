# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Subscribe to instrument monitor updates and feed them into the UI."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from typing import TYPE_CHECKING

from orangeqs.juice.client.pubsub import subscriber_async

from quantify.visualization.instrument_monitor.models import Reading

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
    from concurrent.futures import Future

    from orangeqs.juice.messaging import Event
    from orangeqs.juice.messaging.protocol import SubscriberAsync

    from quantify.visualization.instrument_monitor.discovery import InstrumentDiscovery

_logger = logging.getLogger(__name__)


class InstrumentMonitorSubscriber:
    """Fan-in Juice events into a Quantify instrument discovery instance."""

    def __init__(
        self,
        discovery: InstrumentDiscovery,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        self._discovery = discovery
        self._owns_loop = loop is None
        if self._owns_loop:
            self._loop = asyncio.new_event_loop()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="InstrumentMonitorSubscriberLoop",
                daemon=True,
            )
            self._thread.start()
        else:
            self._loop = loop
            self._thread = None
            if self._loop is None or not self._loop.is_running():
                raise RuntimeError(
                    "Asyncio event loop is not running; unable to schedule subscription"
                    " tasks."
                )

        # Subscriber of generic Event; filter by expected event class at processing time
        self._subscriber: SubscriberAsync[Event] = subscriber_async()
        self._subscriber.subscribe(InstrumentMonitorSnapshotEvent)
        self._subscriber.subscribe(InstrumentMonitorUpdateEvent)
        self._stopped = False
        self._received_snapshot = False
        self._source_identity: str | None = None

        if self._loop is None:
            raise RuntimeError("Event loop is not initialized")
        self._process_future: Future[None] = asyncio.run_coroutine_threadsafe(
            self._process(), self._loop
        )

    def stop(self) -> None:
        """Stop receiving updates."""
        if self._stopped:
            return
        self._stopped = True

        if self._loop is None:
            raise RuntimeError("Event loop is not initialized")

        self._process_future.cancel()

        if self._owns_loop:
            self._loop.call_soon_threadsafe(self._loop.stop)
            if self._thread is not None:
                self._thread.join(timeout=1.0)

    @property
    def source_identity(self) -> str | None:
        """Identity of the source publisher currently feeding this subscriber."""
        return self._source_identity

    async def _process(self) -> None:
        try:
            while True:
                event = await self._subscriber.get()
                event_identity = getattr(event, "identity", None)
                if isinstance(event_identity, str) and event_identity:
                    if self._source_identity is None:
                        self._source_identity = event_identity
                    elif event_identity != self._source_identity:
                        _logger.debug(
                            "Ignoring instrument monitor event from identity '%s'; "
                            "current source is '%s'",
                            event_identity,
                            self._source_identity,
                        )
                        continue
                if isinstance(event, InstrumentMonitorSnapshotEvent):
                    if self._received_snapshot:
                        # Ignore redundant snapshots
                        continue
                    self._received_snapshot = True
                    snapshot = _load_snapshot_from_disk(event.snapshot_id)
                    self._discovery.update_readings(snapshot)
                    self._received_snapshot = True
                elif isinstance(event, InstrumentMonitorUpdateEvent):
                    if event.mode == "full":
                        if not isinstance(event.update, FullUpdate):
                            raise TypeError(
                                "Expected FullUpdate for mode='full', "
                                f"got {type(event.update).__name__}"
                            )
                        snapshot = _load_snapshot_from_disk(event.update.snapshot_id)
                        self._discovery.update_readings(snapshot)
                        self._received_snapshot = True
                    elif event.mode == "delta":
                        if not self._received_snapshot:
                            # Ignore deltas until the full data has been received
                            continue
                        if not isinstance(event.update, DeltaUpdate):
                            raise TypeError(
                                "Expected DeltaUpdate for mode='delta', "
                                f"got {type(event.update).__name__}"
                            )
                        self._discovery.direct_update_readings(event.update.readings)
                else:
                    _logger.warning(
                        "Received unexpected event type: %s", type(event).__name__
                    )
        except asyncio.CancelledError:
            _logger.debug("Instrument monitor subscriber cancelled")
        except Exception as exc:
            _logger.error(
                "Instrument monitor subscriber failed: %s",
                str(exc),
                exc_info=True,
            )

    def _run_loop(self) -> None:
        if self._loop is None:
            raise RuntimeError("Event loop is not initialized")
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_forever()
        finally:
            self._loop.close()


def _load_snapshot_from_disk(snapshot_id: int) -> list[Reading]:
    path = snapshot_path(snapshot_id)
    if not path.exists():
        raise FileNotFoundError(f"Snapshot file not found: {path}")
    with path.open("r") as f:
        snapshot = json.load(f)
    return [Reading.model_validate(r) for r in snapshot]
