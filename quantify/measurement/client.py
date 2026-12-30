# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Measurement client module for handling experiment communication and data updates."""

from datetime import datetime
import logging
from typing import TYPE_CHECKING

import xarray as xr

from quantify.measurement.services.experiments import (
    start_experiment,
    stop_experiment,
    update_experiment,
    update_experiment_v2,
)
from quantify.measurement.services.plot_config import (
    get_config_from_dataset,
)
from quantify.measurement.services.plot_view import plot_view, unplottable_channels
from quantify.measurement.services.ui_tool import QuantifyUI, UITool
from quantify.visualization.plotmon.utils.communication import (
    Message,
    PlotmonConfig,
)

_logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from quantify.measurement.control import MeasurementControl


def _has_same_plots(config: PlotmonConfig, other: PlotmonConfig | None) -> bool:
    """Tell if Plotmon shows the plots of ``config`` already, if it has ``other``."""
    return (
        other is not None
        and config.title == other.title
        and config.graph_configs == other.graph_configs
    )


class MeasurementClient:
    """Measurement client for handling experiment communication and data updates."""

    def __init__(
        self, mc: "MeasurementControl", ui_tool: UITool = QuantifyUI()
    ) -> None:
        """Initialize the measurement client.

        Args:
            mc: The measurement control instance.
            ui_tool: The UI tool instance to use for communication.
            Can initialize and sends it to the server.

        """
        self.mc = mc
        self._last_experiment_name: str | None = None
        # The state of a run that returns dataset v2, see _update_v2.
        self._last_config: PlotmonConfig | None = None
        self._run_started = False
        self._plotting_off = False
        self._sent_write: tuple[int, int] | None = None
        self._ui_tool = ui_tool
        self._ui_tool.init(mc._short_name)

        # Keep reference to original methods
        self._mc_init = mc._init
        self._mc_finish = mc._finish
        self._mc_update = mc._update

    def _init(self, name: str) -> None:
        self._mc_init(name)
        if self.mc._return_dataset_v2:
            # The channels of a dataset v2 are only known after the first write, so
            # the layout is sent with the first update, see _update_v2.
            self._run_started = False
            self._plotting_off = False
            return
        if self.mc._dataset is None:
            _logger.warning(
                "Failed to initialize experiment '%s': Dataset not found.", name
            )
            return

        if self._last_experiment_name != name:
            # Reconfigure graphs on new experiment
            graph_config_message = Message(
                event=get_config_from_dataset(self.mc._dataset, self.mc.name),
                timestamp=datetime.now().isoformat(),
            )
            self._send_message(graph_config_message)
            self._last_experiment_name = name
            self._last_config = None  # a later dataset v2 run has to send its own

        message = Message(
            event=start_experiment(self.mc._dataset, self.mc.name),
            timestamp=datetime.now().isoformat(),
        )
        self._send_message(message)

    def _finish(self) -> None:
        self._mc_finish()
        if self.mc._return_dataset_v2:
            self._finish_v2()
            return
        if self.mc._dataset is None:
            _logger.warning(
                "Failed to end experiment '%s': Dataset not found.",
                self._last_experiment_name,
            )
            return
        message = Message(
            event=stop_experiment(self.mc._dataset, self.mc.name),
            timestamp=datetime.now().isoformat(),
        )

        self._send_message(message)

    def _send_message(self, message: Message) -> None:
        """Send a message to the plot monitoring server."""
        try:
            self._ui_tool.callback(message)
        except Exception as e:
            _logger.error("Failed to send message: %s", e)

    def _update(
        self, print_message: str | None = None, verbose: bool | None = None
    ) -> None:
        """Call the parent class update method, send a message with recent data."""
        self._mc_update(print_message, verbose=verbose)
        if self.mc._return_dataset_v2:
            self._update_v2()
            return
        if self.mc._dataset is not None:
            updates = update_experiment(
                self.mc._dataset,
                self.mc.name,
                # run_adaptive counts rows in _adaptive_acquired_values instead.
                self.mc._adaptive_acquired_values or self.mc._nr_acquired_values,
                int(self.mc._batch_size_last) if self.mc._batch_size_last else 1,
            )
            for update in updates:
                message = Message(
                    event=update,
                    timestamp=datetime.now().isoformat(),
                )
                self._send_message(message)

    def _send_event(self, event) -> None:
        self._send_message(Message(event=event, timestamp=datetime.now().isoformat()))

    def _update_v2(self) -> None:
        """Send the points of the latest write into a dataset v2.

        Nothing is sent before the first write, because the channels, and so the plots,
        are only known then. The layout is sent before the first data, and again if the
        title or the plots changed.
        """
        dataset, write = self.mc._dataset, self.mc._last_write
        if dataset is None or write is None or self._plotting_off:
            return
        # run_adaptive updates a second time after a batched write. Every write sets
        # a new tuple, also a write of the same points.
        if write is self._sent_write:
            return
        try:
            if not self._run_started:
                self._start_run_v2(dataset)
            if self._plotting_off:
                return
            # A line plot would get the points again, a heatmap replaces them.
            later_loop = self.mc._loop_count > 0
            for update in update_experiment_v2(
                dataset, self.mc.name, *write, heatmaps_only=later_loop
            ):
                self._send_event(update)
            self._sent_write = write
        except Exception:  # pylint: disable=broad-exception-caught
            self._plotting_off = True
            _logger.exception("Failed to make live plot messages, so there are no more")

    def _start_run_v2(self, dataset: xr.Dataset) -> None:
        skipped = unplottable_channels(dataset)
        if skipped:
            _logger.warning(
                "Plotmon does not plot the channels %s, because they have other "
                "dimensions than 'mc_point'.",
                skipped,
            )
        view = plot_view(dataset, 0, 1)
        if not view.data_vars:
            # There is nothing to plot, and an empty layout would clear the page.
            self._plotting_off = True
            return
        config = get_config_from_dataset(view, self.mc.name)
        if not _has_same_plots(config, self._last_config):
            self._send_event(config)
            self._last_config = config
            self._last_experiment_name = None  # a legacy run has to send its own
        self._send_event(start_experiment(dataset, self.mc.name))
        self._run_started = True

    def _finish_v2(self) -> None:
        """Stop the experiment, if its start was sent."""
        if self._run_started and self.mc._dataset is not None:
            self._send_event(stop_experiment(self.mc._dataset, self.mc.name))
        self._run_started = False
