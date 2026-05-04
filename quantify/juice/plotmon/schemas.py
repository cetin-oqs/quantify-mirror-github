"""Schemas for Plotmon communication messages."""

from orangeqs.juice.messaging import Event
from pydantic import BaseModel

from quantify.visualization.plotmon.utils.communication import (
    Message,
)


class PlotmonMessageEvent(Event, Message):
    """An event that carries a Message payload."""

    def topic(self) -> str:
        """Get the topic from the event's data source name."""
        return self.event.data_source_name


class PlotmonExperiments(BaseModel):
    """An event that carries an experiment's messages."""

    messages: list[PlotmonMessageEvent]


class PlotmonSnapshot(BaseModel):
    """An event that carries a list of experiments."""

    experiments: list[PlotmonExperiments]


class SnapshotEvent(Event):
    """An event that carries a snapshot's metadata."""

    snapshot_id: int
    max_snapshots: int
    data_source_name: str
