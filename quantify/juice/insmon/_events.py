# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Events exchanged for instrument monitor streaming."""

from typing import Annotated, Any, Literal

from orangeqs.juice.messaging import Event
from pydantic import BaseModel, Discriminator

from quantify.visualization.instrument_monitor.models import Reading

InstrumentMonitorEventMode = Literal["full", "delta"]


class DeltaUpdate(BaseModel):
    """Model representing a delta update of readings."""

    update_mode: Literal["delta"] = "delta"
    readings: list[Reading]
    """List of readings that have changed since the last update."""


class FullUpdate(BaseModel):
    """Model representing a full update of readings.

    This message does not contain the data itself, but an identifier which
    indicates which file to load from disk containing the full data.
    """

    update_mode: Literal["full"] = "full"
    snapshot_id: int
    """Snapshot identifier to load from disk."""


class InstrumentMonitorUpdateEvent(Event):
    """Event carrying instrument monitor updates.

    Contains either a delta update or a full update.
    This update should always be applied by the subscriber.
    """

    mode: InstrumentMonitorEventMode
    update: Annotated[DeltaUpdate | FullUpdate, Discriminator("update_mode")]
    identity: str | None = None
    """Source Juice identity that produced this monitor stream."""


class InstrumentMonitorSnapshotEvent(Event):
    """Event indicating that a periodic snapshot is available to be loaded from disk.

    This event is sent periodically to allow subscribers to catch up with the current
    state of the instrument monitor. This event should be disregarded if the subscriber
    is already up to date.

    Any {class}`.InstrumentMonitorUpdateEvent` that arrives after this event is
    guaranteed to be an update on top of the snapshot indicated by this event.
    """

    snapshot_id: int
    """Snapshot identifier to load from disk."""
    identity: str | None = None
    """Source Juice identity that produced this monitor stream."""


class InstrumentMonitorSetParameterEvent(Event):
    """Command event requesting a parameter write in the process owning the instruments.

    This is used to bridge Quantify's in-browser editing UI, which normally expects
    local instrument objects, to Juice's cross-process pub/sub integration.
    """

    identity: str
    """Logical Juice identity used to scope commands to one user/session."""

    parameter_full_name: str
    """Full QCoDeS parameter name, e.g. ``q1_flux_bias``."""

    value: str
    """Raw string value submitted by the UI."""

    current_value: Any = None
    """Current parameter value as observed by the UI, used for type coercion."""

    request_id: str | None = None
    """Correlation identifier for request/response matching."""

    def topic(self) -> str:
        """Scope command events to one Juice identity."""
        return self.identity


class InstrumentMonitorSetParameterResultEvent(Event):
    """Result event for a UI parameter write command."""

    identity: str
    """Logical Juice identity used to scope responses to one user/session."""

    request_id: str
    """Correlation identifier matching the original set command."""

    ok: bool
    """Whether setting the parameter succeeded."""

    message: str
    """Human-readable success/error message for the UI."""

    def topic(self) -> str:
        """Scope result events to one Juice identity."""
        return self.identity
