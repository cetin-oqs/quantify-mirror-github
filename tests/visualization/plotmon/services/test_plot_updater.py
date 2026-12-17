from datetime import UTC, datetime
import threading
from unittest import mock

from bokeh.models import ColumnDataSource
import pytest

from quantify.visualization.plotmon.caching.experiment_store import ExperimentStore
from quantify.visualization.plotmon.caching.in_memory_cache import InMemoryCache
from quantify.visualization.plotmon.services import plot_updater
from quantify.visualization.plotmon.services.plot_updater import PlotUpdater
from quantify.visualization.plotmon.utils.communication import PlotmonConfig
from quantify.visualization.plotmon.utils.figures import OneDFigureConfig


@pytest.fixture
def config():
    return PlotmonConfig(
        graph_configs=[
            [
                OneDFigureConfig(
                    plot_name="test_plot", plot_type="1d", x_key="x", y_key="y"
                )
            ]
        ],
        data_source_name="ds",
    )


@pytest.fixture
def updater():
    return PlotUpdater(ExperimentStore(InMemoryCache(), "ds"))


def test_plot_names(config):
    assert plot_updater.plot_names(config) == ["test_plot"]
    assert plot_updater.plot_names(None) == []


def test_plot_type_returns_type_and_config(config):
    plot_type, param = plot_updater.plot_type(config, "test_plot")
    assert plot_type.name.lower() == "one_d"
    assert param.plot_name == "test_plot"


def test_plot_type_raises_for_unknown(config):
    with pytest.raises(ValueError):
        plot_updater.plot_type(config, "unknown_plot")
    with pytest.raises(ValueError):
        plot_updater.plot_type(None, "test_plot")


def test_source_name():
    assert plot_updater.source_name("tuid", "plot") == "tuid_plot"


def test_drain_schedules_current_data_and_skips_stale(updater, config):
    updater.last_updated["new"] = datetime.fromtimestamp(10, UTC)
    updater.enqueue(
        "test_plot", "new", {"x": [1], "timestamp": [datetime.fromtimestamp(11, UTC)]}
    )
    updater.enqueue(
        "test_plot", "new", {"x": [2], "timestamp": [datetime.fromtimestamp(9, UTC)]}
    )
    updater.enqueue(
        "test_plot", "gone", {"x": [3], "timestamp": [datetime.fromtimestamp(11, UTC)]}
    )
    scheduled = []
    update = mock.Mock()

    updater.drain(config, schedule=scheduled.append, update=update, reload=mock.Mock())
    for fn in scheduled:
        fn()

    update.assert_called_once_with("test_plot", {"x": [1]}, "new")
    assert updater.data_queue.empty()


def test_enqueue_on_full_queue_returns_and_drain_reloads(updater, config):
    # Enqueue runs in the event loop that drains the queue: blocking on a full
    # queue would deadlock it.
    filler = threading.Thread(
        target=lambda: [
            updater.enqueue("test_plot", "tuid", {"x": [1]})
            for _ in range(updater.MAX_QUEUE_SIZE + 1)
        ],
        daemon=True,
    )
    filler.start()
    filler.join(timeout=5)
    assert not filler.is_alive()
    assert updater.data_queue.qsize() == updater.MAX_QUEUE_SIZE
    scheduled = []
    reload = mock.Mock()

    updater.drain(config, schedule=scheduled.append, update=mock.Mock(), reload=reload)

    assert scheduled == [reload]
    assert updater.data_queue.empty()


def test_drain_reloads_when_queue_overflows(updater, config):
    for _ in range(updater.MAX_ITEMS_FOR_SCHEDULING + 1):
        updater.enqueue("test_plot", "tuid", {"x": [1]})
    scheduled = []
    reload = mock.Mock()

    updater.drain(config, schedule=scheduled.append, update=mock.Mock(), reload=reload)

    assert scheduled == [reload]
    assert updater.data_queue.empty()


def test_apply_streams_one_d_data(updater, config):
    source = ColumnDataSource(data={"x": [], "y": []})
    with mock.patch.object(
        plot_updater.data_processor, "process", return_value={"x": [1], "y": [2]}
    ):
        updater.apply(config, {"tuid_test_plot": source}, "test_plot", {}, "tuid")
    assert source.data == {"x": [1], "y": [2]}


def test_apply_without_source_does_nothing(updater, config):
    with mock.patch.object(plot_updater.data_processor, "process") as process:
        updater.apply(config, {}, "test_plot", {}, "tuid")
    process.assert_not_called()


def test_load_from_cache_records_last_updated(updater, config):
    updater.store.set_last_updated("tuid", "2024-01-01T00:00:00+00:00")
    updater.load_from_cache(config, {}, {"tuid"})
    assert updater.last_updated["tuid"] == datetime(2024, 1, 1, tzinfo=UTC)
