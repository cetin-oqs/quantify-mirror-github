"""Cache for past experiments."""

from collections import deque
import logging
from pathlib import Path

from orangeqs.juice.settings import SHARED_RUNTIME_PATH

from quantify.juice.plotmon.schemas import (
    PlotmonExperiments,
    PlotmonMessageEvent,
    PlotmonSnapshot,
    SnapshotEvent,
)
from quantify.visualization.plotmon.utils.commands import CommandType

_logger = logging.getLogger(__name__)


_PLOTMON_FOLDER_NAME = "plotmon"


def _get_snapshot_file_name(snapshot_id: int, max_snapshots: int = 3) -> str:
    return f"snap_{snapshot_id % max_snapshots}.json"


def load_snapshot(snapshot_id: int, max_snapshots: int = 3) -> PlotmonSnapshot:
    """Load cached experiments from disk.

    Args:
        snapshot_id: The snapshot ID to load.
        max_snapshots: The total number of snapshots available.

    Returns
    -------
        A list of PlotmonExperimentsEvent objects.
    """
    folder_path = Path(SHARED_RUNTIME_PATH)
    filename = (
        folder_path
        / _PLOTMON_FOLDER_NAME
        / _get_snapshot_file_name(snapshot_id, max_snapshots)
    )
    with open(filename) as f:
        data = f.read()
        _logger.debug(f"Loaded snapshot data: {data}")
    return PlotmonSnapshot.model_validate_json(data)


class Cache:
    """Saves past experiments to the disk."""

    def __init__(self, max_experiments: int = 5, max_snapshots: int = 3) -> None:
        """Initialize the cache.

        Args:
            max_experiments: Number of past experiments to keep in the cache.
            max_snapshots: Number of snapshots to keep in the cache.
        """
        self._max_experiments = max_experiments
        self._experiments_deque = deque[PlotmonExperiments](maxlen=max_experiments)
        self._max_snapshots = max_snapshots
        self._current_snapshot: int = 0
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
        """Save the current messages to disk as a snapshot."""
        # Generate a random filename
        self._current_snapshot += 1

        folder_path = Path(SHARED_RUNTIME_PATH)
        plotmon_dir = folder_path / _PLOTMON_FOLDER_NAME
        plotmon_dir.mkdir(parents=True, exist_ok=True)
        filename = plotmon_dir / _get_snapshot_file_name(
            self._current_snapshot, self._max_snapshots
        )
        experiment_list = list(self._experiments_deque)
        snapshot = PlotmonSnapshot(experiments=experiment_list)
        with open(filename, mode="w") as f:
            f.write(snapshot.model_dump_json())

    def get_snapshot(self, data_source_name: str) -> SnapshotEvent:
        """Get the current snapshot event.

        Returns
        -------
            A SnapshotEvent object.
        """
        return SnapshotEvent(
            snapshot_id=self._current_snapshot,
            max_snapshots=self._max_snapshots,
            data_source_name=data_source_name,
        )
