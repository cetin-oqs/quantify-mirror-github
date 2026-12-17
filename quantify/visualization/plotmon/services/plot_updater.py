# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""plot_updater module: moves experiment data from the cache and the data queue
into the plots' data sources."""

from collections.abc import Callable, Sequence
import datetime
import logging
import queue
from typing import Any

from bokeh.models.sources import ColumnDataSource

from quantify.visualization.plotmon.caching.experiment_store import ExperimentStore
from quantify.visualization.plotmon.services import data_processor
from quantify.visualization.plotmon.utils.communication import ParamInfo, PlotmonConfig
from quantify.visualization.plotmon.utils.figures import PlotType

_logger = logging.getLogger(__name__)


def plot_names(config: PlotmonConfig | None) -> list[str]:
    """Return the names of all plots in ``config``."""
    if not config:
        return []

    return [
        param.plot_name for row_config in config.graph_configs for param in row_config
    ]


def plot_type(
    config: PlotmonConfig | None, plot_name: str
) -> tuple[PlotType, ParamInfo]:
    """
    Return the plot type and the configuration of ``plot_name`` in ``config``.

    Raises
    ------
    ValueError
        If there is no configuration, or it has no plot called ``plot_name``.

    """
    if not config:
        raise ValueError("No configuration available to get plot type from.")

    for row_config in config.graph_configs:
        for param in row_config:
            if param.plot_name == plot_name:
                return PlotType.from_str(param.plot_type), param

    raise ValueError(f"Plot name '{plot_name}' not found in configurations.")


def source_name(tuid: str, plot_name: str) -> str:
    """Return the name of the data source of ``plot_name`` in experiment ``tuid``."""
    return f"{tuid}_{plot_name}"


class PlotUpdater:
    """
    Fill the plots' data sources from the cache and from live data.

    Live data arrives from the data thread through ``data_queue``. ``drain`` runs
    in the Bokeh event loop and hands each update to a scheduling function, so
    that the caller decides on which document, and whether, it is applied.
    """

    MAX_QUEUE_SIZE: int = 200
    MAX_ITEMS_FOR_SCHEDULING: int = 100

    def __init__(self, store: ExperimentStore) -> None:
        """
        Create an updater that reads cached data from ``store``.

        Parameters
        ----------
        store : ExperimentStore
            The store holding the cached experiment data.

        """
        self.store = store
        self.data_queue: queue.Queue = queue.Queue(maxsize=self.MAX_QUEUE_SIZE)
        # When the cache last received data of each experiment. Queued data that is
        # older is already in the cache, and so already in the sources.
        self.last_updated: dict[str, datetime.datetime] = {}

    def enqueue(self, plot_name: str, tuid: str, data: dict[str, list]) -> None:
        """
        Queue new data of ``plot_name`` in experiment ``tuid``.

        Drops the data if the queue is full. The caller runs in the event loop
        that drains the queue, so waiting for space would block it forever. The
        data is already in the cache, and a full queue makes the next ``drain``
        reload all sources from the cache.
        """
        try:
            self.data_queue.put_nowait((plot_name, tuid, data))
        except queue.Full:
            _logger.debug("Data queue full, dropped data of %s for %s", plot_name, tuid)

    def clear_queue(self) -> None:
        """Drop all queued data."""
        with self.data_queue.mutex:
            self.data_queue.queue.clear()

    def mark_started(self, tuid: str) -> None:
        """Accept all queued data of experiment ``tuid``, which just started."""
        self.last_updated[tuid] = datetime.datetime.min

    def load_from_cache(
        self,
        config: PlotmonConfig | None,
        sources: dict[str, ColumnDataSource],
        tuids: set[str],
    ) -> None:
        """Set the data of ``sources`` to the cached data of experiments ``tuids``."""
        for name in plot_names(config):
            for tuid in tuids:
                cached_data = self.store.get_points(tuid, name)

                source = sources.get(source_name(tuid, name))
                if cached_data and source:
                    p_type, param = plot_type(config, name)
                    data = data_processor.extract_data(cached_data, p_type, param)
                    data = data_processor.process(p_type, data, param)
                    source.data = data  # type: ignore[assignment]
                self.last_updated[tuid] = self.store.last_updated(tuid)

    def drain(
        self,
        config: PlotmonConfig | None,
        schedule: Callable[[Callable[[], None]], object],
        update: Callable[[str, dict[str, Sequence[Any]], str], None],
        reload: Callable[[], None],
    ) -> None:
        """
        Schedule an update for each queued item.

        Parameters
        ----------
        config : PlotmonConfig | None
            The configuration that gives each plot's type.
        schedule : Callable[[Callable[[], None]], object]
            Runs a function in a later tick of the document.
        update : Callable[[str, dict[str, Sequence[Any]], str], None]
            Applies the data of one queued item: called with the plot name, the
            data and the TUID.
        reload : Callable[[], None]
            Reloads if queue exceeds MAX_ITEMS_FOR_SCHEDULING.

        """

        # If there are more than MAX_ITEMS_FOR_SCHEDULING items in the queue,
        # empty the queue and load the sources from cache
        if self.data_queue.qsize() > self.MAX_ITEMS_FOR_SCHEDULING:
            logging.info(
                "Data queue size exceeded %d items."
                " Clearing queue and reloading sources from cache.",
                self.MAX_ITEMS_FOR_SCHEDULING,
            )
            self.clear_queue()
            schedule(reload)

        count = 0
        rendered_heatmaps: set[tuple[str, str]] = set()

        while not self.data_queue.empty() and count < self.MAX_ITEMS_FOR_SCHEDULING:
            plot_name, tuid, data = self.data_queue.get()

            # Skip if event timestamp is older than last update in cache
            # or if the tuid no longer exists
            if (
                self.last_updated.get(tuid, None)
                and data["timestamp"][0] >= self.last_updated[tuid]
            ):
                data.pop("timestamp")
                p_type, _ = plot_type(config, plot_name)
                if p_type == PlotType.HEATMAP:
                    if (plot_name, tuid) in rendered_heatmaps:
                        # Point is already in the cache the scheduled render
                        # reads, so skip the redundant full recompute.
                        self.data_queue.task_done()
                        count += 1
                        continue
                    rendered_heatmaps.add((plot_name, tuid))

                schedule(lambda pn=plot_name, d=data, t=tuid: update(pn, d, t))
            else:
                _logger.debug(
                    "queue data skipped,"  # noqa: G003
                    + (
                        f"timestamp was {data['timestamp'][0]}"
                        f"compared to {self.last_updated[tuid]}"  # noqa: G003
                        if self.last_updated.get(tuid, None)
                        else "experiment was already finished"
                    )
                )
            self.data_queue.task_done()
            count += 1
        if not self.data_queue.empty():
            logging.info("Task left in queue: %d", self.data_queue.qsize())

    def apply(
        self,
        config: PlotmonConfig | None,
        sources: dict[str, ColumnDataSource],
        plot_name: str,
        data: dict[str, Sequence[Any]],
        tuid: str,
    ) -> None:
        """Append new data to the source of a plot."""
        source = sources.get(source_name(tuid, plot_name))

        if not source:
            logging.info(
                "Data source for plot %s and TUID %s not found. Available sources: %s",
                plot_name,
                tuid,
                list(sources.keys()),
            )
            return

        p_type, param = plot_type(config, plot_name)
        if p_type == PlotType.HEATMAP:
            # For heatmaps we get cache data and then process it
            cache_data = self.store.get_points(tuid, plot_name)
            data = data_processor.extract_data(cache_data, p_type, param)

        processed_data = data_processor.process(p_type, data, param)

        # Use Bokeh's stream method to efficiently
        # append new data to the plot's data source.
        # Validate data agains the source columns, they must have the same keys
        xkey = param.x_key

        source_data = source.data
        if not isinstance(source_data, dict):
            logging.info("Data for plot %s is not a valid DataDict.", plot_name)
            return
        if not set(processed_data.keys()).issubset(set(source_data.keys())):
            logging.info("Data for plot %s missing x_key %s", plot_name, xkey)
            return

        # if source data already contains data for the xkey ignore update
        if p_type == PlotType.ONE_D:
            source.stream(new_data=processed_data, rollover=None)  # type: ignore[arg-type]
        elif p_type == PlotType.HEATMAP:
            source.update(data=processed_data)
            # source.data = data
