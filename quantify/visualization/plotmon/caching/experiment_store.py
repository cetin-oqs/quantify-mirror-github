# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""experiment_store module: typed access to one data source's cache entries."""

import datetime

from quantify.visualization.plotmon.caching.base_cache import BaseCache
from quantify.visualization.plotmon.utils.commands import ExperimentState
from quantify.visualization.plotmon.utils.communication import PlotmonConfig

START_TIMESTAMP_FORMAT = "%Y-%m-%d_%H-%M-%S.%f"


class ExperimentStore:
    """Read and write one data source's entries in a :class:`BaseCache`."""

    def __init__(self, cache: BaseCache, data_source_name: str) -> None:
        """Store for experiment data backed by a cache."""
        self.cache = cache
        self.data_source_name = data_source_name

    # --- keys ---

    def config_key(self) -> str:
        """Return the key of the data source's configuration."""
        return f"{self.data_source_name}_config"

    def experiments_key(self) -> str:
        """Return the key of the data source's experiment log."""
        return f"{self.data_source_name}_experiments"

    def meta_key(self, tuid: str) -> str:
        """Return the key of the metadata of experiment ``tuid``."""
        return f"{self.data_source_name}_{tuid}_meta"

    def points_key(self, tuid: str, plot_name: str) -> str:
        """Return the key of the data points of ``plot_name`` in experiment ``tuid``."""
        return f"{self.data_source_name}_{tuid}_{plot_name}"

    # --- config ---

    def get_config(self) -> PlotmonConfig | None:
        """Return the cached configuration, or None if there is none."""
        config_dump = self.cache.get(self.config_key())
        if config_dump is None:
            return None
        return PlotmonConfig.model_validate(config_dump)

    def set_config(self, config: PlotmonConfig) -> None:
        """Cache ``config`` as the data source's configuration."""
        self.cache.set(self.config_key(), config.model_dump())

    # --- experiment log ---

    def experiments(self) -> dict[str, tuple[str, ExperimentState]]:
        """Return the experiment log: ``{timestamp: (tuid, state)}``."""
        return self.cache.get(self.experiments_key()) or {}

    def log_experiment(self, timestamp: str, tuid: str, state: ExperimentState) -> None:
        """Add an entry to the experiment log."""
        experiments = self.experiments()
        self.cache.set(
            self.experiments_key(), {**experiments, timestamp: (tuid, state)}
        )

    # --- per-experiment metadata ---

    def get_meta(self, tuid: str) -> dict | None:
        """Return the metadata of experiment ``tuid``, or None if there is none."""
        return self.cache.get(self.meta_key(tuid))

    def all_meta(self) -> dict[str, dict]:
        """Return all metadata entries, by cache key."""
        return self.cache.get_all(prefix=self.data_source_name, suffix="_meta")

    def record_start(self, tuid: str, timestamp: str) -> None:
        """Set the start date of experiment ``tuid``, and its last update to it."""
        meta = self.get_meta(tuid) or {}
        self.cache.set(
            self.meta_key(tuid),
            {
                **meta,
                "start_date": timestamp,
                "last_updated": datetime.datetime.strptime(
                    timestamp, START_TIMESTAMP_FORMAT
                ).isoformat(),
            },
        )

    def set_start_date(self, tuid: str, start_date: str) -> None:
        """Set the start date of experiment ``tuid``."""
        meta = self.get_meta(tuid) or {}
        meta["start_date"] = start_date
        self.cache.set(self.meta_key(tuid), meta)

    def set_end_date(self, tuid: str, end_date: str, *, overwrite: bool = True) -> None:
        """Set the end date of experiment ``tuid``."""
        meta = self.get_meta(tuid) or {}
        meta["end_date"] = end_date if overwrite else meta.get("end_date", end_date)
        self.cache.set(self.meta_key(tuid), meta)

    def set_last_updated(self, tuid: str, last_updated: str) -> None:
        """Set when data of experiment ``tuid`` was last received (ISO format)."""
        meta = self.get_meta(tuid) or {}
        meta["last_updated"] = last_updated
        self.cache.set(self.meta_key(tuid), meta)

    def last_updated(self, tuid: str) -> datetime.datetime:
        """Return when data of experiment ``tuid`` was last received."""
        metadata = self.get_meta(tuid)
        if metadata is None:
            raise ValueError("metadata does not exist, should not be possible")
        return (
            datetime.datetime.fromisoformat(metadata["last_updated"])
            if metadata.get("last_updated", None)
            else datetime.datetime.fromtimestamp(0, datetime.UTC)
        )

    # --- plot data ---

    def get_points(self, tuid: str, plot_name: str) -> dict:
        """Return the data points of ``plot_name`` in experiment ``tuid``."""
        return self.cache.get(self.points_key(tuid, plot_name)) or {}

    def add_points(self, tuid: str, plot_name: str, points: dict[int, dict]) -> None:
        """Add data points to ``plot_name`` in experiment ``tuid``."""
        cached = self.get_points(tuid, plot_name)
        cached.update(points)
        self.cache.set(self.points_key(tuid, plot_name), cached)
