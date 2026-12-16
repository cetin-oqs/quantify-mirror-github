import random
import string
from unittest import mock

import numpy as np
import pytest
from qcodes import ManualParameter, Parameter
from scipy.optimize import minimize
import xarray as xr

from quantify.measurement import control as control_module
from quantify.measurement.client import MeasurementClient
from quantify.measurement.control import MeasurementControl
from quantify.measurement.services.ui_tool import UITool
from quantify.visualization.plotmon.utils.commands import CommandType
from quantify.visualization.plotmon.utils.communication import UpdateDataMessage


@pytest.fixture
def uitool():
    class DummyUITool(UITool):
        def callback(self, *args, **kwargs):
            pass  # Dummy implementation

    return DummyUITool()


@pytest.fixture
def client_fixture(monkeypatch, uitool):
    # Patch all MeasurementControl methods used in tests to do nothing
    monkeypatch.setattr(MeasurementControl, "_init", lambda _, __: None)
    monkeypatch.setattr(MeasurementControl, "_finish", lambda _: None)
    # You can patch more methods as needed

    # Generate a random string for the name

    random_name = "".join(random.choices(string.ascii_letters, k=10))
    mc = MeasurementControl(name=random_name)
    return MeasurementClient(mc=mc, ui_tool=uitool)


def make_test_dataset_1d():
    """Create a simple 1D xarray.Dataset for testing."""
    coords = {"x": np.arange(5)}
    data_vars = {"y": ("x", np.arange(5) * 2)}
    attrs = {"tuid": "test_tuid"}
    return xr.Dataset(data_vars, coords=coords, attrs=attrs)


def make_test_dataset_2d():
    """Create a proper 2D xarray.Dataset for testing heatmap updates."""
    x = np.arange(3)
    y = np.arange(4)
    z = np.arange(12).reshape(3, 4)
    coords = {"x": x, "y": y}
    data_vars = {"z": (("x", "y"), z)}
    attrs = {"tuid": "test_tuid"}
    return xr.Dataset(data_vars=data_vars, coords=coords, attrs=attrs)


def test_init_with_no_dataset_logs_warning(client_fixture, caplog):
    client_fixture._dataset = None
    with caplog.at_level("WARNING"):
        client_fixture._init("test_experiment")
    assert "Dataset not found." in caplog.text


def test_init_reconfigures_graph_and_starts_experiment(client_fixture):
    client_fixture.mc._dataset = xr.Dataset(attrs={"tuid": "1234"})
    client_fixture.mc._last_experiment_name = "old_experiment"
    with mock.patch.object(client_fixture, "_send_message") as mock_send:
        client_fixture._init("test_experiment")
        # Should send graph config and start messages
        assert mock_send.call_count == 2
        graph_msg = mock_send.call_args_list[0][0][0]
        start_msg = mock_send.call_args_list[1][0][0]
        assert graph_msg.event.event_type == CommandType.GRAPH_CONFIG
        assert start_msg.event.event_type == CommandType.START
        assert client_fixture._last_experiment_name == "test_experiment"


def test_init_does_not_reconfigure_if_same_experiment(client_fixture):
    client_fixture.mc._dataset = xr.Dataset(attrs={"tuid": "1234"})
    client_fixture._last_experiment_name = "test_experiment"
    with mock.patch.object(client_fixture, "_send_message") as mock_send:
        client_fixture._init("test_experiment")
        # Should only send start message
        assert mock_send.call_count == 1
        start_msg = mock_send.call_args[0][0]
        assert start_msg.event.event_type == CommandType.START


def test_finish_with_no_dataset_logs_warning(client_fixture, caplog):
    client_fixture.mc._dataset = None
    client_fixture._last_experiment_name = "test_experiment"
    with caplog.at_level("WARNING"):
        client_fixture._finish()
    assert "Dataset not found." in caplog.text


def test_finish_sends_stop_message(client_fixture):
    client_fixture.mc._dataset = xr.Dataset(attrs={"tuid": "1234"})
    with mock.patch.object(client_fixture, "_send_message") as mock_send:
        client_fixture._finish()
        assert mock_send.call_count == 1
        stop_msg = mock_send.call_args[0][0]
        assert stop_msg.event.event_type == CommandType.STOP


def test_update_sends_update_data_messages_1d(client_fixture):
    client_fixture.mc._dataset = make_test_dataset_1d()
    client_fixture.mc._nr_acquired_values = 5
    client_fixture.mc._batch_size_last = 2

    with mock.patch.object(client_fixture, "_send_message") as mock_send:
        client_fixture._update()
        update_calls = [
            call
            for call in mock_send.call_args_list
            if call[0][0].event.event_type == CommandType.UPDATE_DATA
        ]
        assert len(update_calls) > 0
        for call in update_calls:
            msg = call[0][0]
            assert msg.event.event_type == CommandType.UPDATE_DATA
            assert hasattr(msg.event, "plot_name")
            assert hasattr(msg.event, "data")


def test_update_sends_heatmap_update_message_2d(client_fixture):
    client_fixture.mc._dataset = make_test_dataset_2d()
    client_fixture.mc._nr_acquired_values = 12
    client_fixture.mc._batch_size_last = 4

    with mock.patch.object(client_fixture, "_send_message") as mock_send:
        client_fixture._update()
        update_calls = [
            call
            for call in mock_send.call_args_list
            if call[0][0].event.event_type == CommandType.UPDATE_DATA
        ]
        assert len(update_calls) > 0
        msg = update_calls[-1][0][0]
        assert msg.event.event_type == CommandType.UPDATE_DATA
        assert msg.event.plot_name.startswith("heatmap_")


def test_run_adaptive_streams_every_point_to_1d_plots():
    events = []

    class CaptureUITool(UITool):
        def callback(self, msg):
            events.append(msg.event)

    mc = MeasurementControl("mc_adaptive_stream")
    try:
        mc.verbose(False)
        mc.attach_plotmon(CaptureUITool())
        x = ManualParameter("x", initial_value=1.0, unit="V")
        y = ManualParameter("y", initial_value=1.0, unit="V")
        mc.settables([x, y])
        mc.gettables(Parameter("z", unit="V", get_cmd=lambda: x() ** 2 + y() ** 2))
        af_pars = {
            "adaptive_function": minimize,
            "x0": [1.0, 1.0],
            "method": "Nelder-Mead",
            "options": {"maxfev": 20},
        }
        dset = mc.run_adaptive("adaptive_stream", af_pars)
    finally:
        mc.close()

    streamed = {}
    for event in events:
        if isinstance(event, UpdateDataMessage) and event.plot_name == "x0_y0":
            data = event.data.model_dump()
            streamed.update(zip(data["sequence_ids"], data["x0"]))

    assert sorted(streamed) == list(range(dset.sizes["dim_0"]))
    np.testing.assert_allclose([streamed[i] for i in sorted(streamed)], dset.x0.values)


@pytest.mark.parametrize("verbose", [True, False])
def test_update_forwards_verbose_to_measurement_control(client_fixture, verbose):
    client_fixture.mc._dataset = make_test_dataset_1d()
    client_fixture.mc._nr_acquired_values = 5
    client_fixture._mc_update = mock.Mock()

    with mock.patch.object(client_fixture, "_send_message"):
        client_fixture._update("msg", verbose=verbose)

    client_fixture._mc_update.assert_called_once_with("msg", verbose=verbose)


@pytest.mark.parametrize("verbose_batched", [True, False])
def test_run_adaptive_batched_with_plotmon_respects_verbose_batched(
    monkeypatch, verbose_batched
):
    """With plotmon attached, ``_update`` is the client's: it must pass verbose on."""
    tqdm_spy = mock.Mock(side_effect=control_module.tqdm)
    monkeypatch.setattr(control_module, "tqdm", tqdm_spy)

    class SilentUITool(UITool):
        def callback(self, msg):
            pass

    def adaptive_batched(cost_func, max_iterations):
        for _ in range(max_iterations):
            cost_func([np.linspace(-1, 1, 5)])

    mc = MeasurementControl("mc_adaptive_verbose_batched")
    try:
        mc.verbose(True)
        mc.attach_plotmon(SilentUITool())
        x = ManualParameter("x", initial_value=0.0, unit="V")
        x.batched = True
        y = Parameter("y", unit="V", get_cmd=lambda: x() ** 2)
        y.batched = True
        mc.settables(x)
        mc.gettables(y)
        max_iterations = 2
        mc.run_adaptive(
            "adaptive_verbose_batched",
            {"adaptive_function": adaptive_batched, "max_iterations": max_iterations},
            verbose_batched=verbose_batched,
        )
    finally:
        mc.close()

    assert tqdm_spy.call_count == (max_iterations if verbose_batched else 0)
