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
_DEFAULT_MAX_BYTES = 64 * 1024 * 1024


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
        A PlotmonRepresentation of the current state of the experiments
        to be displayed.

    Raises
    ------
        OSError:
            If the file cannot be read or it does not exist.
        ValueError:
            If the file data is not a valid json, is invalid or corrupt.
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

    def __init__(
        self,
        max_representations: int = 3,
        max_runs: int = 3,
        max_bytes: int | None = _DEFAULT_MAX_BYTES,
    ) -> None:
        """Initialize the cache.

        Args:
            max_representations: Number of representations to keep in the cache.
                Saved on disk as a rolling window of snapshots.
            max_runs: Rolling window of experiments in total to keep in the cache.
            max_bytes: Byte budget for a single serialized snapshot file.
        """
        self._max_representations = max_representations
        self._max_runs = max_runs
        self._max_bytes = max_bytes
        self._current_representation: int = 0
        self._experiment: PlotmonExperiments | None = None
        self._current_messages = PlotmonExperiments(messages=[])
        self._current_runs: deque[list[PlotmonMessageEvent]] = deque(
            [[]], maxlen=max_runs
        )

    def record_experiment(self, message: PlotmonMessageEvent) -> None:
        """Record messages and save experiments when a new graph config is received.

        Args:
            message: The Plotmon message event to record.
        """
        event_type = message.event.event_type
        if event_type == CommandType.GRAPH_CONFIG:
            self._current_messages = PlotmonExperiments(messages=[])
            self._experiment = self._current_messages
            self._current_runs = deque([[]], maxlen=self._max_runs)
        elif event_type == CommandType.START:
            # New experiment run; oldest run drops once the window is full.
            self._current_runs.append([])

        self._current_runs[-1].append(message)
        self._current_messages.messages = [
            msg for run in self._current_runs for msg in run
        ]

    def save(self) -> None:
        """Save the current messages to disk as a representation."""
        self._current_representation += 1

        folder_path = Path(SHARED_RUNTIME_PATH)
        plotmon_dir = folder_path / _PLOTMON_FOLDER_NAME
        plotmon_dir.mkdir(parents=True, exist_ok=True)
        filename = plotmon_dir / _get_representation_file_name(
            self._current_representation, self._max_representations
        )
        payload = self._prune_to_budget()
        with open(filename, mode="w") as f:
            f.write(payload)

    def _serialized_payload(self) -> str:
        """Serialize the current cache contents to JSON."""
        experiments = [] if self._experiment is None else [self._experiment]
        representation = PlotmonRepresentation(experiments=experiments)
        return representation.model_dump_json()

    def _prune_to_budget(self) -> str:
        """Prune live queues until the serialized snapshot fits ``max_bytes``."""
        payload = self._serialized_payload()
        if self._max_bytes is None:
            return payload

        # Experiment over budget: drop its oldest complete runs.
        while len(payload.encode("utf-8")) > self._max_bytes:
            removed = self._drop_oldest_complete_run()
            if removed is None:
                _logger.debug(
                    "Plotmon snapshot still over %d byte budget with no complete "
                    "run left to drop; keeping remaining data intact.",
                    self._max_bytes,
                )
                break
            _logger.debug(
                "Plotmon snapshot over %d byte budget; dropped oldest complete "
                "run (%d messages).",
                self._max_bytes,
                removed,
            )
            payload = self._serialized_payload()

        return payload

    def _drop_oldest_complete_run(self) -> int | None:
        """Drop the oldest complete run of the current experiment from memory."""
        runs = list(self._current_runs)
        for idx in range(1, len(runs)):
            run = runs[idx]
            if any(m.event.event_type == CommandType.STOP for m in run):
                del runs[idx]
                self._current_runs = deque(runs, maxlen=self._max_runs)
                self._current_messages.messages = [
                    msg for bucket in runs for msg in bucket
                ]
                return len(run)
        return None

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
