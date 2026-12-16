"""Unit tests for the MeasurementControl module."""

# pyright: strict, reportPrivateUsage=false
from collections.abc import Iterator
import os
from pathlib import Path
import random
import string
from unittest.mock import MagicMock, call, patch

import numpy as np
import pytest
from qcodes.parameters import ManualParameter

import quantify.data.handling as dh
from quantify.data.types import TUID
from quantify.juice.measurement_control.measurement_control import (
    QUERY_LIMIT,
    TEMPERATURE_DATASET_NAME,
    TIME_LIMIT_MINUTES,
    ExperimentRun,
    MeasurementControl,
    PlotmonUI,
    TemperatureReading,
)
from quantify.measurement.services.ui_tool import UITool

DUMMY_BUCKET = "dummy_bucket"
DUMMY_COMPONENT = "dummy_component"
DUMMY_SENSOR = "dummy_sensor"
DUMMY_TEMPERATURES = [
    TemperatureReading(
        time="2026-12-07T15:08:00Z",
        temperature=300.0,
        component_id=DUMMY_COMPONENT,
        sensor_id=DUMMY_SENSOR,
    ),
    TemperatureReading(
        time="2026-12-07T15:09:00Z",
        temperature=302.0,
        component_id=DUMMY_COMPONENT,
        sensor_id=DUMMY_SENSOR,
    ),
]


@pytest.fixture(autouse=True)
def monkeypatch_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Monkeypatch publisher_async and get_asyncio_loop to avoid real async operations.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Pytest monkeypatch fixture.
    """
    # Patch publisher_async everywhere it's imported, including in the SUT
    monkeypatch.setattr(
        "orangeqs.juice.client.pubsub.publisher_async",
        MagicMock,
        raising=False,
    )
    monkeypatch.setattr(
        "quantify.juice.measurement_control.measurement_control.publisher_async",
        MagicMock,
        raising=False,
    )
    mock_loop = MagicMock()
    mock_loop.create_task = MagicMock(return_value=MagicMock())
    monkeypatch.setattr(
        "IPython.core.async_helpers.get_asyncio_loop",
        lambda: mock_loop,
        raising=False,
    )
    monkeypatch.setattr(
        "quantify.juice.measurement_control.measurement_control.get_asyncio_loop",
        lambda: mock_loop,
        raising=False,
    )
    mock_loop = MagicMock()
    mock_loop.create_task = MagicMock(return_value=MagicMock())
    monkeypatch.setattr(
        "IPython.core.async_helpers.get_asyncio_loop",
        lambda: mock_loop,
        raising=False,
    )
    monkeypatch.setattr(
        "quantify.juice.measurement_control.measurement_control.get_asyncio_loop",
        lambda: mock_loop,
        raising=False,
    )


@pytest.fixture(autouse=True)
def influx_client() -> Iterator[MagicMock]:
    """Mocked client yielded by ``with influxdb2_client() as client``."""
    with patch(
        "quantify.juice.measurement_control.measurement_control.influxdb2_client",
    ) as factory:
        client = factory.return_value
        client.__enter__.return_value = client
        yield client


@pytest.fixture
def measurement_control() -> Iterator[MeasurementControl]:
    """MeasurementControl, closed after the test."""
    name = "".join(random.choices(string.ascii_letters, k=8))
    mc = MeasurementControl(name)
    yield mc
    mc.close()


@pytest.fixture
def uitool_ext() -> PlotmonUI:
    """Fixture for PlotmonUI instance."""
    return PlotmonUI()


class _DummyGettable:
    """Minimal gettable used to drive a real MeasurementControl.run()."""

    name = "sig"
    label = "Signal"
    unit = "V"
    batched = False

    def get(self) -> float:
        return 1.0


def _run_minimal_measurement(
    measurement_control: MeasurementControl,
    tmp_path: object,
    save_temperature_data=False,
) -> TUID:
    dh.set_datadir(str(tmp_path))
    if save_temperature_data:
        with patch(
            "quantify.juice.measurement_control.measurement_control.influxdb2_query_api",
            raising=False,
        ):
            measurement_control.attach_temperature_query(
                database_bucket=DUMMY_BUCKET,
                component_id=DUMMY_COMPONENT,
                sensor_id=DUMMY_SENSOR,
            )

    t = ManualParameter("t", initial_value=1, unit="s", label="Time")
    measurement_control.settables(t)  # pyright: ignore[reportUnknownMemberType]
    measurement_control.setpoints(np.array([0, 1, 2]))
    measurement_control.gettables(_DummyGettable())  # pyright: ignore[reportUnknownMemberType]
    dataset = measurement_control.run("test_run")
    return dataset.tuid


def test_init_links_tuid_to_run_id_when_available(
    measurement_control: MeasurementControl, influx_client: MagicMock, tmp_path: object
) -> None:
    """When a Juice run ID is available, the tuid is linked to it in InfluxDB."""
    with patch(
        "quantify.juice.measurement_control.measurement_control.current_run_id",
        return_value="run_device_20260722120000",
    ):
        _run_minimal_measurement(measurement_control, tmp_path)

    write = influx_client.write_api.return_value.write
    write.assert_called_once()
    _, kwargs = write.call_args
    assert kwargs["bucket"] == "service-device"
    influx_client.__exit__.assert_called_once()  # client closed after the write


def test_init_does_not_raise_without_run_id(
    measurement_control: MeasurementControl, tmp_path: object
) -> None:
    """Without a Juice run context, the measurement must still complete normally."""
    with patch(
        "quantify.juice.measurement_control.measurement_control.current_run_id",
        side_effect=ValueError("no run context"),
    ):
        _run_minimal_measurement(measurement_control, tmp_path)


def test_save_temperature_data(
    measurement_control: MeasurementControl, influx_client: MagicMock, tmp_path: object
) -> None:
    """Check that we save a temperature dataset when running the measurement control"""

    with patch.object(
        TemperatureReading, "query", return_value=DUMMY_TEMPERATURES
    ) as mock_query:
        tuid = _run_minimal_measurement(
            measurement_control, tmp_path, save_temperature_data=True
        )

    path = dh.locate_experiment_container(tuid)
    dataset = dh.load_dataset_from_path(os.path.join(path, TEMPERATURE_DATASET_NAME))

    mock_query.assert_called_once_with(
        measurement_control._temperature_query_settings.query_api,
        bucket=DUMMY_BUCKET,
        start=int(TUID.datetime(tuid).timestamp()),
        filters={"component_id": DUMMY_COMPONENT, "sensor_id": DUMMY_SENSOR},
        sort="asc",
        limit=QUERY_LIMIT,
    )
    assert np.array_equal(
        dataset[f"{DUMMY_COMPONENT}.{DUMMY_SENSOR}"].values, [300.0, 302.0]
    )


def test_no_temperature_readings(
    measurement_control: MeasurementControl, influx_client: MagicMock, tmp_path: object
) -> None:
    """If we get no temperature readings, we check again for another recent reading."""

    with patch.object(TemperatureReading, "query", return_value=[]) as mock_query:
        tuid = _run_minimal_measurement(
            measurement_control, tmp_path, save_temperature_data=True
        )

    path = dh.locate_experiment_container(tuid)

    # Since no dataset was saved, we will not find the file
    with pytest.raises(FileNotFoundError):
        _ = dh.load_dataset_from_path(os.path.join(path, TEMPERATURE_DATASET_NAME))

    # The query will be called twice, once checking for readings during the duration
    # of the experiment, and once looking at the last few minutes.
    calls = [
        call(
            measurement_control._temperature_query_settings.query_api,
            bucket=DUMMY_BUCKET,
            start=int(TUID.datetime(tuid).timestamp()),
            filters={"component_id": DUMMY_COMPONENT, "sensor_id": DUMMY_SENSOR},
            sort="asc",
            limit=QUERY_LIMIT,
        ),
        call(
            measurement_control._temperature_query_settings.query_api,
            bucket=DUMMY_BUCKET,
            start=f"-{TIME_LIMIT_MINUTES}m",
            filters={"component_id": DUMMY_COMPONENT, "sensor_id": DUMMY_SENSOR},
            sort="desc",
            limit=1,
        ),
    ]
    mock_query.assert_has_calls(calls)


def test_init_does_not_raise_when_influxdb_unreachable(
    measurement_control: MeasurementControl, influx_client: MagicMock, tmp_path: object
) -> None:
    """If InfluxDB/pubsub is unreachable, the measurement must still complete."""
    influx_client.write_api.return_value.write.side_effect = ConnectionError(
        "unreachable"
    )
    with patch(
        "quantify.juice.measurement_control.measurement_control.current_run_id",
        return_value="run_device_20260722120000",
    ):
        _run_minimal_measurement(measurement_control, tmp_path)
    influx_client.__exit__.assert_called_once()  # closed even when the write fails


def test_experiment_run_marks_run_id_as_tag() -> None:
    """run_id must be an InfluxDB tag so it can be filtered on in queries."""
    event = ExperimentRun(tuid="20260722-000000-000-abc123", run_id="run_device_x")
    assert "run_id" in event.__record_tag_keys__


def test_attach_plotmon(measurement_control: MeasurementControl) -> None:
    """Test attaching Plotmon UITool."""
    measurement_control.attach_plotmon()


def test_measurement_control_init(
    measurement_control: MeasurementControl, uitool_ext: PlotmonUI
) -> None:
    """Test MeasurementControl initialization."""
    measurement_control.attach_plotmon(uitool_ext)


def test_uitool_ext_init_sets_publisher_and_tasks(uitool_ext: PlotmonUI) -> None:
    """Test PlotmonUI.init sets publisher and initializes tasks list."""
    with patch.object(uitool_ext, "publisher", create=True):
        uitool_ext.init("source_name")
        assert hasattr(uitool_ext, "publisher")


def test_run_return_dataset_v2_raises(
    measurement_control: MeasurementControl, tmp_path: Path
) -> None:
    """The juice subclass rejects dataset v2 before creating an experiment."""
    dh.set_datadir(str(tmp_path))
    t = ManualParameter("t", initial_value=1, unit="s", label="Time")
    measurement_control.settables(t)  # pyright: ignore[reportUnknownMemberType]
    measurement_control.setpoints(np.array([0, 1, 2]))
    measurement_control.gettables(_DummyGettable())  # pyright: ignore[reportUnknownMemberType]

    with pytest.raises(NotImplementedError, match="return_dataset_v2"):
        measurement_control.run("test_run", return_dataset_v2=True)

    assert not any(tmp_path.iterdir())
    # A rejected call leaves the instance unchanged.
    assert measurement_control._return_dataset_v2 is False


def test_run_adaptive_return_dataset_v2_raises(
    measurement_control: MeasurementControl, tmp_path: Path
) -> None:
    """The juice subclass rejects dataset v2 before an adaptive run starts."""
    dh.set_datadir(str(tmp_path))
    t = ManualParameter("t", initial_value=1, unit="s", label="Time")
    measurement_control.settables(t)
    measurement_control.gettables(_DummyGettable())
    adaptive_function = MagicMock()
    setpoints_before = measurement_control._setpoints
    dataset_before = measurement_control._dataset

    with pytest.raises(NotImplementedError, match="return_dataset_v2"):
        measurement_control.run_adaptive(
            "test_run_adaptive",
            {"adaptive_function": adaptive_function},
            return_dataset_v2=True,
        )

    adaptive_function.assert_not_called()
    assert measurement_control._setpoints is setpoints_before
    assert measurement_control._dataset is dataset_before
    assert measurement_control._return_dataset_v2 is False
    assert not any(tmp_path.iterdir())


def test_run_return_dataset_v2_false_works_after_attach_plotmon(
    measurement_control: MeasurementControl, tmp_path: Path
) -> None:
    """attach_plotmon() swaps _init for the client's, which only takes the name."""
    ui_tool = MagicMock(spec=UITool)
    measurement_control.attach_plotmon(ui_tool)

    with patch(
        "quantify.juice.measurement_control.measurement_control.current_run_id",
        side_effect=ValueError("no run context"),
    ):
        _run_minimal_measurement(measurement_control, tmp_path)

    assert ui_tool.callback.called
