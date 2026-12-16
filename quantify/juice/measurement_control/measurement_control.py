# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Measurement control module for OrangeQS Juice extension."""

import asyncio
from dataclasses import dataclass
from datetime import datetime
import logging
import threading
from typing import ClassVar

from influxdb_client.client.query_api import QueryApi
from influxdb_client.client.write_api import SYNCHRONOUS
import numpy as np
from orangeqs.juice.client.influxdb2 import influxdb2_client, influxdb2_query_api
from orangeqs.juice.client.pubsub import publisher_async
from orangeqs.juice.database import Point
from orangeqs.juice.identifiers.run_id import current_run_id
import xarray as xr

from quantify.data.handling import write_dataset
from quantify.data.types import TUID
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

TEMPERATURE_DATASET_NAME = "temperature_data.hdf5"
QUERY_LIMIT: int = 20000
TIME_LIMIT_MINUTES: int = 10


class TemperatureReading(Point):
    """Schema that defines a temperature datapoint read from the database"""

    measurement: ClassVar[str] = "temperature_measurement"

    temperature: float
    unit: str = "K"
    component_id: str
    sensor_id: str


@dataclass
class TemperatureQuerySettings:
    """Settings for querying temperature data from InfluxDB"""

    database_bucket: str = ""
    """Influxdb bucket in which to look for temperature data"""

    component_id: str | None = None
    """Component ID on which to filter temperature data. If None is given,
    save data for all components"""

    sensor_id: str | None = None
    """Sensor ID on which to filter temperature data. If None is given,
    save data for all sensors"""

    query_api: QueryApi | None = None
    """API for querying temperature data from Influxdb"""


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

    def __init__(self, name: str) -> None:
        super().__init__(name=name)

        self.save_temperatures = False
        """If True, save a dataset of temperature data in the data directory"""

        self._temperature_query_settings = TemperatureQuerySettings()

    def attach_temperature_query(
        self,
        database_bucket: str,
        component_id: str | None = None,
        sensor_id: str | None = None,
    ) -> None:
        """
        Connect to Influxdb database for temperature saving.

        Args:
            database_bucket: Influxdb bucket in which to look for temperature
                data.
            component_id: Component ID on which to filter temperature data.
                If None is given, save data for all components.
            sensor_id: Sensor ID on which to filter temperature data.
                If None is given, save data for all components.
        """
        self.save_temperatures = True
        self._temperature_query_settings.database_bucket = database_bucket
        self._temperature_query_settings.component_id = component_id
        self._temperature_query_settings.sensor_id = sensor_id
        self._temperature_query_settings.query_api = influxdb2_query_api()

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

    def _finish(self) -> None:
        """Finish all settables and gettables, and save temperature data"""
        super()._finish()
        if self.save_temperatures and self._save_data:
            datetime = TUID.datetime(self._dataset.tuid)  # type: ignore
            self._query_and_save_temperatures(datetime, self._dataset.name)  # type: ignore

    def _query_and_save_temperatures(
        self, start_time: datetime, experiment_name: str
    ) -> None:
        """
        Query the temperature data from influxdb and save it in a dataset.

        Store the temperatures and their timestamps, from the start of the experiment
        to the present moment.

        Parameters
        ----------
        start_time:
            The start time for this experiment
        experiment_name:
            The name under which the experiment is saved in the data directory
        """
        if self._temperature_query_settings.query_api is None:
            raise ValueError(
                "InfluxDB query API not configured. Please run "
                "`attach_temperature_query` to enable tempearture saving."
            )

        filters = {}
        if self._temperature_query_settings.component_id is not None:
            filters["component_id"] = self._temperature_query_settings.component_id
        if self._temperature_query_settings.sensor_id is not None:
            filters["sensor_id"] = self._temperature_query_settings.sensor_id

        try:
            readings = TemperatureReading.query(
                self._temperature_query_settings.query_api,
                bucket=self._temperature_query_settings.database_bucket,
                start=int(start_time.timestamp()),  # type: ignore
                filters=filters,
                sort="asc",
                limit=QUERY_LIMIT,
            )

            if len(readings) == 0:
                _logger.warning(
                    "No temperature readings received during duration of experiment. "
                    "Querying most recent temperature reading."
                )
                readings = TemperatureReading.query(
                    self._temperature_query_settings.query_api,
                    bucket=self._temperature_query_settings.database_bucket,
                    start=f"-{TIME_LIMIT_MINUTES}m",
                    filters=filters,
                    sort="desc",
                    limit=1,
                )
        except Exception as exc:
            _logger.warning(
                f"InfluxDB temperature query failed with exception: {exc}. "
                "Temperatures will not be recorded."
            )
            return

        if len(readings) == 0:
            _logger.warning(
                f"No temperature readings found in the last {TIME_LIMIT_MINUTES} "
                "minutes, no temperature data will be recorded."
            )
            return

        sensor_ids = {
            f"{reading.component_id}.{reading.sensor_id}" for reading in readings
        }

        if len(readings) == len(sensor_ids) * QUERY_LIMIT:
            _logger.warning(
                "InfluxDB query limit reached for temperature readings. "
                f"Only saving the first {QUERY_LIMIT} readings for each sensor."
            )

        sensor_datasets = []
        for sensor in sensor_ids:
            data = xr.Dataset(
                {
                    sensor: (
                        ["time"],
                        [
                            reading.temperature
                            for reading in readings
                            if f"{reading.component_id}.{reading.sensor_id}" == sensor
                        ],
                    )
                },
                coords={
                    "time": [
                        np.datetime64(reading.time)
                        for reading in readings
                        if f"{reading.component_id}.{reading.sensor_id}" == sensor
                    ]
                },
            )
            data[sensor].attrs["long_name"] = f"Temperature: {sensor}"
            data[sensor].attrs["unit"] = "K"
            sensor_datasets.append(data)

        temperature_dataset: xr.Dataset = xr.merge(sensor_datasets)  # type: ignore
        temperature_dataset["time"].attrs["long_name"] = "Time"
        temperature_dataset["time"].attrs["time_zone"] = readings[0].time.tzname()

        temperature_dataset.attrs["name"] = "Temperature data"

        # Save the dataset
        path = (
            self._experiment._get_or_create_experiment_directory(name=experiment_name)  # type: ignore
            / TEMPERATURE_DATASET_NAME
        )
        write_dataset(path, temperature_dataset)
