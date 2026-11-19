# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Measurement control module for OrangeQS Juice extension."""

import asyncio
import logging
import threading

from influxdb_client.client.write_api import SYNCHRONOUS
from orangeqs.juice.client.influxdb2 import influxdb2_client
from orangeqs.juice.client.pubsub import publisher_async
from orangeqs.juice.identifiers.run_id import current_run_id

from quantify.juice.measurement_control._schemas import ExperimentRun
from quantify.juice.measurement_control._utilities import bucket_name_for_run
from quantify.juice.measurement_control.cache import (
    Cache,
)
from quantify.juice.plotmon.schemas import (
    PlotmonMessageEvent,
)
from quantify.measurement.control import MeasurementControl as _MeasurementControl
from quantify.measurement.services.ui_tool import UITool
from quantify.visualization.plotmon.utils.communication import Message

_logger = logging.getLogger(__name__)


class PlotmonUI(UITool):
    """A UITool extension that publishes Plotmon messages."""

    def __init__(self) -> None:
        self.cache: Cache = Cache()
        self._async_queue = asyncio.Queue[PlotmonMessageEvent]()
        self._loop = asyncio.new_event_loop()

    def init(self, name: str) -> None:
        """
        Initialize publisher.

        Args:
            name: Name of the data source.s.

        """
        super().init(name)
        # Add any additional initialization logic here
        self.publisher = publisher_async()
        self.start_sync()

    def callback(self, msg: Message) -> None:
        """Publish Plotmon message.

        Args:
            msg: Message to be published.
        """
        msg = PlotmonMessageEvent(event=msg.event, timestamp=msg.timestamp)

        self._loop.call_soon_threadsafe(self._async_queue.put_nowait, msg)

    async def _sync_handler(self, interval: float = 5.0) -> None:
        """
        Start a periodic callback executed every few seconds.

        Parameters
        ----------
        interval : float, optional
            Interval in seconds between executions (default is 5.0).
        """
        sleep_future = asyncio.ensure_future(asyncio.sleep(interval))
        data_future = asyncio.ensure_future(self._async_queue.get())
        while True:
            done, _ = await asyncio.wait(
                (sleep_future, data_future), return_when=asyncio.FIRST_COMPLETED
            )
            if sleep_future in done:
                self.cache.save()
                await self.publisher.publish(
                    self.cache.get_representation(data_source_name=self._name or "")
                )
                sleep_future = asyncio.ensure_future(asyncio.sleep(interval))
            if data_future in done:
                message = data_future.result()
                self.cache.record_experiment(message)
                await self.publisher.publish(message)
                data_future = asyncio.ensure_future(self._async_queue.get())

    def start_sync(self, interval: float = 5.0) -> None:
        """
        Start the synchronization process.

        Args:
            interval: The interval in seconds for the synchronization.
        """

        def _sync() -> None:
            asyncio.set_event_loop(self._loop)
            self._loop.run_until_complete(self._sync_handler(interval))

        self._sync_thread = threading.Thread(target=_sync, daemon=True)
        self._sync_thread.start()


class MeasurementControl(_MeasurementControl):
    """
    Juice Measurement Control wrapper.

    Has the same functionality as quantify Measurement Control,
    this class adds the support to publish experimental data live.
    """

    def attach_plotmon(self, ui_tool: UITool = PlotmonUI()) -> None:
        """
        Attach Plotmon UITool to the Measurement Control.

        Args:
            ui_tool: An instance of UITool to be attached.
        """
        super().attach_plotmon(ui_tool)

    def _set_return_dataset_v2(self, return_dataset_v2: bool) -> None:
        """Reject dataset v2, which the Juice Measurement Control cannot publish yet.

        Args:
            return_dataset_v2: The requested dataset format.

        Raises:
            NotImplementedError: If dataset v2 is requested.
        """
        if return_dataset_v2:
            raise NotImplementedError(
                "return_dataset_v2=True is not supported yet. The Juice "
                "MeasurementControl can only return the legacy dataset format for "
                "now. Use the default return_dataset_v2=False."
            )
        super()._set_return_dataset_v2(return_dataset_v2)

    def _init(self, name: str) -> None:
        """Initialize MC, then link the new experiment's TUID to the current run ID.

        Args:
            name: Name of the experiment.
        """
        super()._init(name)
        if self._dataset is None:
            return
        tuid = self._dataset.attrs["tuid"]
        try:
            run_id = current_run_id()
            # One synchronous write per experiment: the client is closed right
            # after, so nothing (pool, batching thread) outlives this call.
            with influxdb2_client() as client:
                ExperimentRun(tuid=tuid, run_id=run_id).write(
                    client.write_api(write_options=SYNCHRONOUS),
                    bucket_name_for_run(run_id),
                )
        except Exception:
            # No Juice run context available (not running as a Juice service,
            # no run ID has been generated yet, or InfluxDB/pubsub is unreachable).
            # This is best-effort instrumentation, so measurements must not fail
            # because of it.
            _logger.debug(
                "Not linking tuid %s to a Juice run ID (no run context available)",
                tuid,
                exc_info=True,
            )
