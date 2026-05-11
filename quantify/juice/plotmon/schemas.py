# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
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


class PlotmonRepresentation(BaseModel):
    """An event that carries a list of experiments."""

    experiments: list[PlotmonExperiments]


class PlotmonRepresentationEvent(Event):
    """An event that carries a PlotmonRepresentation's metadata."""

    representation_id: int
    max_representations: int
    data_source_name: str
