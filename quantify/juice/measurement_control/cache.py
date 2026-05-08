# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Cache for past experiments."""

from collections import deque
import logging
from pathlib import Path

from orangeqs.juice.settings import SHARED_RUNTIME_PATH

from quantify.juice.plotmon.schemas import (
    PlotmonExperiments,
    PlotmonMessageEvent,
    PlotmonRepresentation,
    PlotmonRepresentationEvent,
)
from quantify.visualization.plotmon.utils.commands import CommandType

_logger = logging.getLogger(__name__)


_PLOTMON_FOLDER_NAME = "plotmon"


def _get_representation_file_name(
    representation_id: int, max_representations: int = 3
) -> str:
    return f"snap_{representation_id % max_representations}.json"


def load_representation(
    representation_id: int, max_representations: int = 3
) -> PlotmonRepresentation:
    """Load cached experiments from disk.

    Args:
        representation_id: The representation ID to load.
        max_representations: The total number of representations available.

    Returns
    -------
        A list of PlotmonExperimentsEvent objects.
    """
    folder_path = Path(SHARED_RUNTIME_PATH)
    filename = (
        folder_path
        / _PLOTMON_FOLDER_NAME
        / _get_representation_file_name(representation_id, max_representations)
    )
    with open(filename) as f:
        data = f.read()
        _logger.debug(f"Loaded representation data: {data}")
    return PlotmonRepresentation.model_validate_json(data)


class Cache:
    """Saves past experiments to the disk."""

    def __init__(self, max_experiments: int = 5, max_representations: int = 3) -> None:
        """Initialize the cache.

        Args:
            max_experiments: Number of past experiments to keep in the cache.
            max_representations: Number of representations to keep in the cache.
        """
        self._max_experiments = max_experiments
        self._experiments_deque = deque[PlotmonExperiments](maxlen=max_experiments)
        self._max_representations = max_representations
        self._current_representation: int = 0
        self._current_messages = PlotmonExperiments(messages=[])

    def record_experiment(self, message: PlotmonMessageEvent) -> None:
        """Record messages and save experiments when a new graph config is received.

        Args:
            message: The Plotmon message event to record.
        """
        if message.event.event_type == CommandType.GRAPH_CONFIG:
            self._current_messages = PlotmonExperiments(messages=[])

            self._experiments_deque.append(self._current_messages)

        self._current_messages.messages.append(message)

    def save(self) -> None:
        """Save the current messages to disk as a representation."""
        # Generate a random filename
        self._current_representation += 1

        folder_path = Path(SHARED_RUNTIME_PATH)
        plotmon_dir = folder_path / _PLOTMON_FOLDER_NAME
        plotmon_dir.mkdir(parents=True, exist_ok=True)
        filename = plotmon_dir / _get_representation_file_name(
            self._current_representation, self._max_representations
        )
        experiment_list = list(self._experiments_deque)
        representation = PlotmonRepresentation(experiments=experiment_list)
        with open(filename, mode="w") as f:
            f.write(representation.model_dump_json())

    def get_representation(self, data_source_name: str) -> PlotmonRepresentationEvent:
        """Get the current representation event.

        Returns
        -------
            A PlotmonRepresentationEvent object.
        """
        return PlotmonRepresentationEvent(
            representation_id=self._current_representation,
            max_representations=self._max_representations,
            data_source_name=data_source_name,
        )
