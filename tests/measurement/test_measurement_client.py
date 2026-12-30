import itertools
import random
import string
from unittest import mock

import numpy as np
import pytest
from qcodes import ManualParameter, Parameter
from scipy.optimize import minimize
import xarray as xr

from quantify.data import handling as dh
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


# Live plotting of a run that returns dataset v2 (return_dataset_v2=True). The same
# measurement is run for the legacy dataset and for dataset v2, and the messages that
# Plotmon gets are compared.


class _RecordingUITool(UITool):
    def __init__(self):
        self.events = []

    def callback(self, msg):
        self.events.append(msg.event)


class _Gettable:
    """Acquires ``(1 + 2j) * read()`` on channel 0, like a schedule gettable does."""

    def __init__(
        self, read, *, batched=False, real_imag=True, trace=False, only_trace=False
    ):
        parts = ["I", "Q"] if real_imag else ["Magnitude", "Phase"]
        self.name = [f"sig_{part}" for part in parts]
        self.label = [f"Signal {part}" for part in parts]
        self.unit = ["V", "V" if real_imag else "deg"]
        self.batched = batched
        self.real_imag = real_imag
        self._read = read
        self._trace = trace or only_trace
        self._only_trace = only_trace

    def get(self):
        values = np.atleast_1d(self._read()) * (1 + 2j)
        data = {
            "0": xr.DataArray(
                values,
                dims=["acq_index_0"],
                coords={"acq_index_0": np.arange(len(values))},
                attrs={"acq_protocol": "SSBIntegrationComplex"},
            )
        }
        if self._only_trace:
            del data["0"]
        if self._trace:
            data["1"] = xr.DataArray(
                np.ones((1, 4), dtype=complex),
                dims=["acq_index_1", "trace_index_1"],
                coords={"acq_index_1": [0], "trace_index_1": np.arange(4)},
                attrs={"acq_protocol": "Trace"},
            )
        return xr.Dataset(data)


@pytest.fixture
def new_mc(tmp_path):
    """Makes MeasurementControl instances that save their data in a temporary folder."""
    previous = dh._datadir  # type: ignore
    dh.set_datadir(str(tmp_path))
    made = []

    def make():
        mc = MeasurementControl(f"mc_client_v2_{len(made)}")
        mc.verbose(False)
        made.append(mc)
        return mc

    yield make
    for mc in made:
        mc.close()
    dh._datadir = previous  # type: ignore


def _sweep(mc, ui_tool, *, dataset_v2, name="sweep", soft_avg=1, **options):
    """Runs 1D sweep of 4 points, or a grid of 3 x 2 points, and gives the dataset."""
    grid = options.pop("grid", False)
    batched = options.pop("batched", False)
    if mc._client is None:
        mc.attach_plotmon(ui_tool)
    x = ManualParameter("x", initial_value=0.0, unit="s", label="Time")
    x.batched = batched
    if grid:
        y = ManualParameter("y", initial_value=0.0, unit="V", label="Amplitude")
        y.batched = batched
        mc.settables([x, y])
        mc.setpoints_grid([np.array([0.0, 1.0, 2.0]), np.array([0.0, 10.0])])
        read = lambda: x() + y()  # noqa: E731
    else:
        mc.settables(x)
        mc.setpoints(np.linspace(0, 1, 4))
        read = x
    mc.gettables(_Gettable(read, batched=batched, **options))
    return mc.run(name, soft_avg=soft_avg, return_dataset_v2=dataset_v2)


def _kinds(events):
    return [type(event).__name__ for event in events]


def _plots_as_plotmon_collects_them(events):
    """The points of each plot by sequence id, a later message replaces an earlier."""
    plots = {}
    for event in events:
        if not isinstance(event, UpdateDataMessage):
            continue
        data = event.data.model_dump()
        ids = data.pop("sequence_ids")
        data.pop("tuid")
        points = plots.setdefault(event.plot_name, {})
        for index, seq_id in enumerate(ids):
            points[seq_id] = {key: values[index] for key, values in data.items()}
    return plots


def _layout_without_labels(events):
    config = next(event for event in events if type(event).__name__ == "PlotmonConfig")
    return [
        {
            k: v
            for k, v in graph.model_dump().items()
            if "label" not in k and k != "title"
        }
        for row in config.graph_configs
        for graph in row
    ]


def test_run_dataset_v2_sends_the_layout_then_the_data_then_the_stop(new_mc):
    ui_tool = _RecordingUITool()

    dataset = _sweep(new_mc(), ui_tool, dataset_v2=True)

    kinds = _kinds(ui_tool.events)
    assert kinds[:2] == ["PlotmonConfig", "StartExperimentMessage"]
    assert kinds[-1] == "StopExperimentMessage"
    assert kinds.count("UpdateDataMessage") == 2 * 4  # x0_y0 and x0_y1, 4 points
    plots = _plots_as_plotmon_collects_them(ui_tool.events)
    assert list(plots) == ["x0_y0", "x0_y1"]
    np.testing.assert_allclose(
        [plots["x0_y1"][i]["y1"] for i in range(4)], 2 * dataset["x0"].values
    )


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"batched": True},
        {"grid": True},
        {"grid": True, "batched": True},
        {"real_imag": False},
    ],
    ids=["1d", "1d_batched", "2d_grid", "2d_grid_batched", "magnitude_phase"],
)
def test_run_dataset_v2_gives_plotmon_the_same_plots_as_a_legacy_run(new_mc, options):
    legacy, v2 = _RecordingUITool(), _RecordingUITool()
    _sweep(new_mc(), legacy, dataset_v2=False, **options)
    _sweep(new_mc(), v2, dataset_v2=True, **options)

    assert _layout_without_labels(v2.events) == _layout_without_labels(legacy.events)
    v2_plots = _plots_as_plotmon_collects_them(v2.events)
    legacy_plots = _plots_as_plotmon_collects_them(legacy.events)
    assert list(v2_plots) == list(legacy_plots)
    for plot_name, points in legacy_plots.items():
        assert list(v2_plots[plot_name]) == list(points)
        for seq_id, values in points.items():
            assert v2_plots[plot_name][seq_id] == pytest.approx(values), (
                plot_name,
                seq_id,
            )


def test_run_dataset_v2_with_soft_average_sends_the_first_loop_only(new_mc):
    ui_tool = _RecordingUITool()

    _sweep(new_mc(), ui_tool, dataset_v2=True, soft_avg=3)

    updates = [e for e in ui_tool.events if isinstance(e, UpdateDataMessage)]
    first_plot = [e.data.sequence_ids for e in updates if e.plot_name == "x0_y0"]
    assert first_plot == [[0], [1], [2], [3]]
    assert _kinds(ui_tool.events)[-1] == "StopExperimentMessage"


@pytest.mark.parametrize("batched", [False, True])
def test_run_dataset_v2_with_soft_average_updates_the_heatmaps(new_mc, batched):
    ui_tool = _RecordingUITool()
    mc = new_mc()
    mc.attach_plotmon(ui_tool)
    x = ManualParameter("x", initial_value=0.0, unit="s", label="Time")
    y = ManualParameter("y", initial_value=0.0, unit="V", label="Amplitude")
    x.batched = y.batched = batched
    mc.settables([x, y])
    mc.setpoints_grid([np.array([0.0, 1.0, 2.0]), np.array([0.0, 10.0])])
    # Another value in every loop, so the average differs from the first loop.
    calls = itertools.count()
    mc.gettables(
        _Gettable(lambda: np.add(x(), y()) + 100 * next(calls), batched=batched)
    )

    dataset = mc.run("average", soft_avg=3, return_dataset_v2=True)

    heatmap = _plots_as_plotmon_collects_them(ui_tool.events)["heatmap_y0"]
    np.testing.assert_allclose(
        [heatmap[i]["y0"] for i in range(6)], dataset["0"].values.real
    )
    line_ids = [
        seq_id
        for e in ui_tool.events
        if isinstance(e, UpdateDataMessage) and e.plot_name == "x0_y0"
        for seq_id in e.data.sequence_ids
    ]
    assert line_ids == list(range(6))


@pytest.mark.parametrize(
    "batch_size, expected", [(None, [[0, 1, 2, 3, 4]]), (2, [[0, 1], [2, 3], [4]])]
)
def test_run_adaptive_batched_dataset_v2_sends_each_point_once(
    new_mc, batch_size, expected
):
    ui_tool = _RecordingUITool()
    mc = new_mc()
    mc.attach_plotmon(ui_tool)
    x = ManualParameter("x", initial_value=0.0, unit="V")
    x.batched = True
    if batch_size:
        x.batch_size = batch_size
    mc.settables(x)
    mc.gettables(_Gettable(x, batched=True))

    def one_batch(measure):
        measure([np.linspace(0, 1, 5)])

    mc.run_adaptive(
        "batched_adaptive", {"adaptive_function": one_batch}, return_dataset_v2=True
    )

    sent = [
        e.data.sequence_ids
        for e in ui_tool.events
        if isinstance(e, UpdateDataMessage) and e.plot_name == "x0_y0"
    ]
    assert sent == expected


def test_run_adaptive_batched_dataset_v2_sends_the_data_of_a_repeated_batch(new_mc):
    ui_tool = _RecordingUITool()
    mc = new_mc()
    mc.attach_plotmon(ui_tool)
    x = ManualParameter("x", initial_value=0.0, unit="V")
    x.batched, x.batch_size = True, 3
    mc.settables(x)
    calls = itertools.count()

    def fail_on_the_second_call():
        if next(calls) == 1:
            raise RuntimeError("instrument timeout")
        return np.atleast_1d(x())

    mc.gettables(_Gettable(fail_on_the_second_call, batched=True))

    def retry(measure):
        try:
            measure([np.arange(1.0, 7.0)])
        except RuntimeError:
            measure([np.arange(7.0, 10.0)])  # written over the first three points

    mc.run_adaptive("retry", {"adaptive_function": retry}, return_dataset_v2=True)

    sent = [
        e.data.model_dump()["x0"]
        for e in ui_tool.events
        if isinstance(e, UpdateDataMessage) and e.plot_name == "x0_y0"
    ]
    assert sent == [[1.0, 2.0, 3.0], [7.0, 8.0, 9.0]]


def test_run_dataset_v2_sends_the_data_of_a_rerun_of_one_batch(new_mc):
    # Both runs make the same single write.
    ui_tool = _RecordingUITool()
    mc = new_mc()

    _sweep(mc, ui_tool, dataset_v2=True, batched=True)
    ui_tool.events.clear()
    _sweep(mc, ui_tool, dataset_v2=True, batched=True)

    assert "UpdateDataMessage" in _kinds(ui_tool.events)


def test_run_dataset_v2_does_not_send_the_layout_again_for_the_same_plots(new_mc):
    ui_tool = _RecordingUITool()
    mc = new_mc()

    _sweep(mc, ui_tool, dataset_v2=True)
    ui_tool.events.clear()
    mc.settables(ManualParameter("x", initial_value=0.0, unit="s", label="Time"))
    mc.setpoints(np.linspace(0, 1, 4))
    mc.run("sweep", return_dataset_v2=True)

    kinds = _kinds(ui_tool.events)
    assert "PlotmonConfig" not in kinds
    assert kinds[0] == "StartExperimentMessage"


def test_run_dataset_v2_sends_the_layout_again_for_another_experiment(new_mc):
    ui_tool = _RecordingUITool()
    mc = new_mc()

    _sweep(mc, ui_tool, dataset_v2=True)
    ui_tool.events.clear()
    mc.settables(ManualParameter("x", initial_value=0.0, unit="s", label="Time"))
    mc.setpoints(np.linspace(0, 1, 4))
    mc.run("other", return_dataset_v2=True)

    assert _kinds(ui_tool.events)[0] == "PlotmonConfig"


def test_run_dataset_v2_sends_the_layout_again_if_the_plots_changed(new_mc):
    ui_tool = _RecordingUITool()
    mc = new_mc()

    _sweep(mc, ui_tool, dataset_v2=True)
    ui_tool.events.clear()
    _sweep(mc, ui_tool, dataset_v2=True, real_imag=False)

    assert _kinds(ui_tool.events)[0] == "PlotmonConfig"


def test_run_dataset_v2_leaves_out_a_channel_with_other_dimensions(new_mc, caplog):
    ui_tool = _RecordingUITool()

    with caplog.at_level("WARNING"):
        dataset = _sweep(new_mc(), ui_tool, dataset_v2=True, trace=True)

    assert dataset.sizes["mc_point"] == 4
    assert list(_plots_as_plotmon_collects_them(ui_tool.events)) == ["x0_y0", "x0_y1"]
    assert "['1']" in caplog.text
    assert "other dimensions" in caplog.text


def test_run_dataset_v2_goes_on_if_the_plot_messages_cannot_be_made(
    new_mc, monkeypatch, caplog
):
    def broken(*args, **kwargs):
        raise RuntimeError("broken plots")
        yield  # pragma: no cover, makes this a generator like the real one

    monkeypatch.setattr("quantify.measurement.client.update_experiment_v2", broken)
    ui_tool = _RecordingUITool()

    with caplog.at_level("ERROR"):
        dataset = _sweep(new_mc(), ui_tool, dataset_v2=True)

    assert dataset.sizes["mc_point"] == 4
    assert not np.isnan(dataset["0"].values).any()
    assert caplog.text.count("Failed to make live plot messages") == 1
    assert "UpdateDataMessage" not in _kinds(ui_tool.events)


def test_finish_of_a_run_without_a_write_sends_no_stop(client_fixture):
    client_fixture.mc._return_dataset_v2 = True
    client_fixture.mc._dataset = xr.Dataset(attrs={"tuid": "1234"})
    client_fixture._init("test_experiment")

    with mock.patch.object(client_fixture, "_send_message") as mock_send:
        client_fixture._finish()

    mock_send.assert_not_called()


# The dataset of an adaptive run has room for 64 points, and grows if it is full.
@pytest.mark.parametrize("max_points", [12, 70])
def test_run_adaptive_dataset_v2_gives_plotmon_the_same_points_as_a_legacy_run(
    new_mc, max_points
):
    def run(ui_tool, *, dataset_v2):
        mc = new_mc()
        mc.attach_plotmon(ui_tool)
        x = ManualParameter("x", initial_value=1.0, unit="V")
        y = ManualParameter("y", initial_value=1.0, unit="V")
        mc.settables([x, y])
        mc.gettables(_Gettable(lambda: x() ** 2 + y() ** 2))
        af_pars = {
            "adaptive_function": minimize,
            "x0": [1.0, 1.0],
            "method": "Nelder-Mead",
            "options": {"maxfev": max_points, "xatol": 0, "fatol": 0},
        }
        mc.run_adaptive("adaptive", af_pars, return_dataset_v2=dataset_v2)

    legacy, v2 = _RecordingUITool(), _RecordingUITool()
    run(legacy, dataset_v2=False)
    run(v2, dataset_v2=True)

    assert _layout_without_labels(v2.events) == _layout_without_labels(legacy.events)
    legacy_plots = _plots_as_plotmon_collects_them(legacy.events)
    v2_plots = _plots_as_plotmon_collects_them(v2.events)
    assert list(v2_plots) == list(legacy_plots)
    for plot_name, points in legacy_plots.items():
        # A heatmap has the not yet measured points as NaN, and only those.
        measured = {
            i: values
            for i, values in points.items()
            if not any(np.isnan(v) for v in values.values() if v is not None)
        }
        assert len(measured) >= max_points - 1
        for seq_id, values in measured.items():
            assert v2_plots[plot_name][seq_id] == pytest.approx(values), (
                plot_name,
                seq_id,
            )


def test_run_dataset_v2_does_not_send_the_layout_again_for_a_rerun_of_a_grid(new_mc):
    # The setpoints of a grid are set once and the run is repeated, as when a cell of
    # a notebook is run again.
    ui_tool = _RecordingUITool()
    mc = new_mc()

    _sweep(mc, ui_tool, dataset_v2=True, grid=True)
    ui_tool.events.clear()
    mc.run("sweep", return_dataset_v2=True)

    assert "PlotmonConfig" not in _kinds(ui_tool.events)
    assert "UpdateDataMessage" in _kinds(ui_tool.events)


def _two_settables(mc, ui_tool):
    mc.attach_plotmon(ui_tool)
    x = ManualParameter("x", initial_value=0.0, unit="s", label="Time")
    y = ManualParameter("y", initial_value=0.0, unit="V", label="Amplitude")
    mc.settables([x, y])
    mc.gettables(_Gettable(lambda: x() + y()))


def _heatmap_config(events):
    """The heatmap of the last layout that was sent."""
    config = [event for event in events if type(event).__name__ == "PlotmonConfig"][-1]
    return next(
        graph for row in config.graph_configs for graph in row if hasattr(graph, "xlen")
    )


def test_run_dataset_v2_sends_the_layout_again_for_a_grid_of_another_size(new_mc):
    # Same name and plots, but the grid is set again with other sizes: the heatmap of
    # Plotmon needs the new sizes.
    ui_tool = _RecordingUITool()
    mc = new_mc()
    _two_settables(mc, ui_tool)
    mc.setpoints_grid([np.linspace(0, 1, 3), np.linspace(0, 1, 2)])
    mc.run("scan", return_dataset_v2=True)
    ui_tool.events.clear()

    mc.setpoints_grid([np.linspace(0, 1, 2), np.linspace(0, 1, 4)])
    mc.run("scan", return_dataset_v2=True)

    heatmap = _heatmap_config(ui_tool.events)
    assert (heatmap.xlen, heatmap.ylen) == (2, 4)


def test_run_dataset_v2_keeps_the_grid_when_the_layout_is_sent_again(new_mc):
    # The setpoints of the grid are set once. The layout is sent again when the plots
    # change, and when a legacy run follows a dataset v2 run.
    ui_tool = _RecordingUITool()
    mc = new_mc()
    _two_settables(mc, ui_tool)
    mc.setpoints_grid([np.linspace(0, 1, 3), np.linspace(0, 1, 2)])

    for dataset_v2, real_imag in [(True, True), (True, False), (False, True)]:
        mc.gettables(_Gettable(lambda: 1.0, real_imag=real_imag))
        ui_tool.events.clear()
        mc.run("scan", return_dataset_v2=dataset_v2)

        heatmap = _heatmap_config(ui_tool.events)
        assert (heatmap.xlen, heatmap.ylen) == (3, 2), (dataset_v2, real_imag)


def test_run_dataset_v2_sends_the_layout_again_when_the_setpoints_become_a_grid(
    new_mc,
):
    ui_tool = _RecordingUITool()
    mc = new_mc()
    _two_settables(mc, ui_tool)
    mc.setpoints(np.column_stack([np.linspace(0, 1, 6), np.linspace(0, 1, 6) ** 2]))
    mc.run("scan", return_dataset_v2=True)
    ui_tool.events.clear()

    mc.setpoints_grid([np.linspace(0, 1, 3), np.linspace(0, 1, 2)])
    mc.run("scan", return_dataset_v2=True)

    heatmap = _heatmap_config(ui_tool.events)
    assert (heatmap.grid_2d, heatmap.xlen, heatmap.ylen) == (True, 3, 2)


def test_run_dataset_v2_does_not_send_the_layout_again_for_a_rerun_of_2d_setpoints(
    new_mc,
):
    ui_tool = _RecordingUITool()
    mc = new_mc()
    _two_settables(mc, ui_tool)
    mc.setpoints(np.column_stack([np.linspace(0, 1, 6), np.linspace(0, 2, 6)]))
    mc.run("scan", return_dataset_v2=True)
    ui_tool.events.clear()

    mc.run("scan", return_dataset_v2=True)

    assert "PlotmonConfig" not in _kinds(ui_tool.events)
    assert "UpdateDataMessage" in _kinds(ui_tool.events)


@pytest.mark.parametrize(
    ("first_is_v2", "second_is_v2"),
    [(False, True), (True, False)],
    ids=["to_v2", "to_legacy"],
)
def test_the_layout_follows_the_runs_if_the_formats_are_mixed(
    new_mc, first_is_v2, second_is_v2
):
    # The same name with other plots, in the other format: Plotmon must get the layout.
    ui_tool = _RecordingUITool()
    mc = new_mc()

    _sweep(mc, ui_tool, dataset_v2=first_is_v2, name="mixed")
    _sweep(mc, ui_tool, dataset_v2=second_is_v2, name="mixed", grid=True)
    ui_tool.events.clear()
    _sweep(mc, ui_tool, dataset_v2=first_is_v2, name="mixed")

    assert _kinds(ui_tool.events)[0] == "PlotmonConfig"


def test_run_dataset_v2_labels_the_plots_with_the_labels_of_the_dataset(new_mc):
    legacy, v2 = _RecordingUITool(), _RecordingUITool()
    _sweep(new_mc(), legacy, dataset_v2=False)
    dataset = _sweep(new_mc(), v2, dataset_v2=True)

    def graphs(ui_tool):
        config = next(e for e in ui_tool.events if type(e).__name__ == "PlotmonConfig")
        return [graph for row in config.graph_configs for graph in row]

    long_name = dataset["0"].attrs["long_name"]
    assert [g.y_label for g in graphs(v2)] == [f"{long_name} I", f"{long_name} Q"]
    # The label and the units of the settable are those of a legacy run.
    for legacy_graph, v2_graph in zip(graphs(legacy), graphs(v2), strict=True):
        assert (v2_graph.x_label, v2_graph.x_units) == ("Time", "s")
        assert (v2_graph.x_label, v2_graph.x_units) == (
            legacy_graph.x_label,
            legacy_graph.x_units,
        )


def test_run_dataset_v2_sends_nothing_if_no_channel_can_be_plotted(new_mc, caplog):
    ui_tool = _RecordingUITool()

    with caplog.at_level("WARNING"):
        dataset = _sweep(new_mc(), ui_tool, dataset_v2=True, only_trace=True)

    assert dataset.sizes["mc_point"] == 4
    assert not ui_tool.events
    assert caplog.text.count("other dimensions") == 1


def test_run_dataset_v2_sends_data_again_after_a_run_that_failed(new_mc, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("broken plots")
        yield  # pragma: no cover, makes this a generator like the real one

    ui_tool = _RecordingUITool()
    mc = new_mc()
    with monkeypatch.context() as patch:
        patch.setattr("quantify.measurement.client.update_experiment_v2", broken)
        _sweep(mc, ui_tool, dataset_v2=True)
    ui_tool.events.clear()

    _sweep(mc, ui_tool, dataset_v2=True, name="again")

    assert _kinds(ui_tool.events).count("UpdateDataMessage") == 2 * 4
    assert _kinds(ui_tool.events)[-1] == "StopExperimentMessage"
