"""Measurement client module for handling experiment communication and data updates."""

import logging
from datetime import datetime

from quantify.measurement.control import MeasurementControl
from quantify.measurement.services.experiments import start_experiment, stop_experiment
from quantify.measurement.services.plot_config import (
    get_config_from_dataset,
)
from quantify.visualization.plotmon.utils.commands import CommandType
from quantify.visualization.plotmon.utils.communication import (
    Message,
)


class MeasurementClient(MeasurementControl):
    """Measurement client for handling experiment communication and data updates."""

    def __init__(self, name: str) -> None:
        """Initialize the measurement client.

        Args:
            name: Name of the measurement control instance.

        """
        super().__init__(name)
        self._last_experiment_name: str | None = None

    def _init(self, name: str) -> None:
        super()._init(name)
        if self._dataset is None:
            logging.warning(
                "Failed to initialize experiment '%s': Dataset not found.", name
            )
            return

        if self._last_experiment_name != name:
            # Reconfigure graphs on new experiment
            graph_config_message = Message(
                event=get_config_from_dataset(self._dataset, self.name),
                event_type=CommandType.GRAPH_CONFIG,
                timestamp=datetime.now().isoformat(),
            )
            self._send_message(graph_config_message)
            self._last_experiment_name = name

        message = Message(
            event=start_experiment(self._dataset, self.name),
            event_type=CommandType.START,
            timestamp=datetime.now().isoformat(),
        )
        self._send_message(message)

    def _finish(self) -> None:
        super()._finish()

        if self._dataset is None:
            logging.warning(
                "Failed to end experiment '%s': Dataset not found.",
                self._last_experiment_name,
            )
            return
        message = Message(
            event=stop_experiment(self._dataset, self.name),
            event_type=CommandType.STOP,
            timestamp=datetime.now().isoformat(),
        )

        self._send_message(message)

    def _send_message(self, _: Message) -> None:
        return
