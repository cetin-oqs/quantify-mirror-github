import random
import string
from unittest import mock

import pytest
import xarray as xr

from quantify.measurement.client import MeasurementClient
from quantify.measurement.control import MeasurementControl
from quantify.visualization.plotmon.utils.commands import CommandType


@pytest.fixture
def client_fixture(monkeypatch):
    # Patch all MeasurementControl methods used in tests to do nothing
    monkeypatch.setattr(MeasurementControl, "_init", lambda _, __: None)
    monkeypatch.setattr(MeasurementControl, "_finish", lambda _: None)
    # You can patch more methods as needed

    # Generate a random string for the name
    random_name = "".join(random.choices(string.ascii_letters, k=10))
    return MeasurementClient(name=random_name)


def test_init_with_no_dataset_logs_warning(client_fixture, caplog):
    client_fixture._dataset = None
    with caplog.at_level("WARNING"):
        client_fixture._init("test_experiment")
    assert "Dataset not found." in caplog.text


def test_init_reconfigures_graph_and_starts_experiment(client_fixture):
    client_fixture._dataset = xr.Dataset(attrs={"tuid": "1234"})
    client_fixture._last_experiment_name = "old_experiment"
    with mock.patch.object(client_fixture, "_send_message") as mock_send:
        client_fixture._init("test_experiment")
        # Should send graph config and start messages
        assert mock_send.call_count == 2
        graph_msg = mock_send.call_args_list[0][0][0]
        start_msg = mock_send.call_args_list[1][0][0]
        assert graph_msg.event_type == CommandType.GRAPH_CONFIG
        assert start_msg.event_type == CommandType.START
        assert client_fixture._last_experiment_name == "test_experiment"


def test_init_does_not_reconfigure_if_same_experiment(client_fixture):
    client_fixture._dataset = xr.Dataset(attrs={"tuid": "1234"})
    client_fixture._last_experiment_name = "test_experiment"
    with mock.patch.object(client_fixture, "_send_message") as mock_send:
        client_fixture._init("test_experiment")
        # Should only send start message
        assert mock_send.call_count == 1
        start_msg = mock_send.call_args[0][0]
        assert start_msg.event_type == CommandType.START


def test_finish_with_no_dataset_logs_warning(client_fixture, caplog):
    client_fixture._dataset = None
    client_fixture._last_experiment_name = "test_experiment"
    with caplog.at_level("WARNING"):
        client_fixture._finish()
    assert "Dataset not found." in caplog.text


def test_finish_sends_stop_message(client_fixture):
    client_fixture._dataset = xr.Dataset(attrs={"tuid": "1234"})
    with mock.patch.object(client_fixture, "_send_message") as mock_send:
        client_fixture._finish()
        assert mock_send.call_count == 1
        stop_msg = mock_send.call_args[0][0]
        assert stop_msg.event_type == CommandType.STOP
