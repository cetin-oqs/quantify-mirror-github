# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Cross-process command bridge for instrument monitor UI writes."""

from __future__ import annotations

import atexit
import logging
import threading
from time import monotonic
from typing import TYPE_CHECKING
import uuid

from orangeqs.juice.client.identity import get_identity
from orangeqs.juice.client.pubsub import publisher_blocking, subscriber_blocking

from quantify.visualization.instrument_monitor.parameter_setter import (
    set_parameter_from_text,
)
from quantify.visualization.instrument_monitor.serialization import to_jsonable

from ._events import (
    InstrumentMonitorSetParameterEvent,
    InstrumentMonitorSetParameterResultEvent,
)

_logger = logging.getLogger(__name__)
_SET_RESULT_TIMEOUT_SECONDS = 1.0
_ERROR_BACKOFF_SECONDS = 1.0
"""Pause after a failed event, so a failure that repeats does not spin the loop."""

if TYPE_CHECKING:
    from orangeqs.juice.messaging import Event
    from orangeqs.juice.messaging.protocol import PublisherBlocking, SubscriberBlocking


def _juice_identity() -> str:
    """Return the current Juice identity, falling back to a stable local scope."""
    return "-".join(get_identity())


def publish_set_parameter_command(
    parameter_full_name: str,
    value: str,
    current_value: object | None = None,
    *,
    identity: str | None = None,
) -> tuple[bool, str]:
    """Publish a UI set command and wait briefly for a result."""
    target_identity = identity or _juice_identity()
    request_id = uuid.uuid4().hex
    subscriber = subscriber_blocking()
    subscriber.subscribe(
        InstrumentMonitorSetParameterResultEvent, topic=target_identity
    )
    publisher = publisher_blocking()
    publisher.publish(
        InstrumentMonitorSetParameterEvent(
            identity=target_identity,
            parameter_full_name=parameter_full_name,
            value=value,
            current_value=to_jsonable(current_value),
            request_id=request_id,
        )
    )

    deadline = monotonic() + _SET_RESULT_TIMEOUT_SECONDS
    while True:
        timeout = deadline - monotonic()
        if timeout <= 0:
            break
        try:
            result = subscriber.get(timeout=timeout)
        except TimeoutError:
            break
        if not isinstance(result, InstrumentMonitorSetParameterResultEvent):
            _logger.debug(
                "Ignoring unexpected result event type: %s", type(result).__name__
            )
            continue
        if result.request_id != request_id:
            continue
        return result.ok, result.message

    return False, f"Requested to set '{parameter_full_name}'. Awaiting confirmation."


class InstrumentMonitorCommandBridge:
    """Listen for UI set commands and apply them to live QCoDeS parameters."""

    def __init__(self, *, identity: str | None = None) -> None:
        self._identity = identity or _juice_identity()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start listening for set commands in a background thread."""
        if self._thread is not None:
            raise RuntimeError("InstrumentMonitorCommandBridge is already running")
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="InstrumentMonitorCommandBridge",
            daemon=True,
        )
        self._thread.start()
        _logger.info(
            "Instrument monitor command bridge started for identity '%s'",
            self._identity,
        )

    def stop(self) -> None:
        """Stop listening for set commands."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        _logger.info("Instrument monitor command bridge stopped")

    def _run(self) -> None:
        subscriber = subscriber_blocking()
        publisher = publisher_blocking()
        # Juice closes these sockets with weakref.finalize, which also runs at
        # interpreter exit. A socket closed while this thread polls it fails with
        # "Socket operation on non-socket", so stop the thread before that.
        # atexit runs the latest registered function first, and creating the
        # sockets above has already registered the weakref.finalize hook.
        atexit.register(self.stop)
        try:
            subscriber.subscribe(
                InstrumentMonitorSetParameterEvent, topic=self._identity
            )
            while not self._stop.is_set():
                try:
                    self._handle_next_event(subscriber, publisher)
                except Exception:
                    if self._stop.is_set():
                        _logger.debug(
                            "Instrument monitor command bridge for identity '%s' "
                            "failed after it was asked to stop, for example "
                            "because its sockets were closed during interpreter "
                            "exit; ignoring the error and stopping",
                            self._identity,
                            exc_info=True,
                        )
                        break
                    _logger.exception(
                        "Instrument monitor command bridge for identity '%s' "
                        "failed to receive a parameter set command or to "
                        "publish its result; that command is not retried, and "
                        "the bridge listens for the next one after a %.1f s "
                        "pause",
                        self._identity,
                        _ERROR_BACKOFF_SECONDS,
                    )
                    self._stop.wait(_ERROR_BACKOFF_SECONDS)
        finally:
            atexit.unregister(self.stop)

    def _handle_next_event(
        self,
        subscriber: SubscriberBlocking[Event],
        publisher: PublisherBlocking,
    ) -> None:
        try:
            event = subscriber.get(timeout=0.5)
        except TimeoutError:
            return
        if not isinstance(event, InstrumentMonitorSetParameterEvent):
            _logger.debug(
                "Ignoring unexpected event type in command bridge: %s",
                type(event).__name__,
            )
            return
        self._apply_command(event, publisher=publisher)

    def _apply_command(
        self,
        event: InstrumentMonitorSetParameterEvent,
        *,
        publisher: PublisherBlocking | None = None,
    ) -> None:
        response_publisher = publisher or publisher_blocking()
        try:
            value = set_parameter_from_text(
                full_name=event.parameter_full_name,
                raw_value=event.value,
                current_value=event.current_value,
            )
            _logger.debug(
                "Set %s to %r from instrument monitor UI",
                event.parameter_full_name,
                value,
            )
            ok = True
            message = f"Set '{event.parameter_full_name}' to {value!r}."
        except Exception as exc:
            _logger.exception(
                "Failed to apply instrument monitor UI set for %s",
                event.parameter_full_name,
            )
            ok = False
            message = f"Failed to set '{event.parameter_full_name}': {exc}"
        if event.request_id:
            response_publisher.publish(
                InstrumentMonitorSetParameterResultEvent(
                    identity=event.identity,
                    request_id=event.request_id,
                    ok=ok,
                    message=message,
                )
            )
