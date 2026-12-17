from datetime import UTC, datetime

import pytest

from quantify.visualization.plotmon.caching.experiment_store import ExperimentStore
from quantify.visualization.plotmon.caching.in_memory_cache import InMemoryCache
from quantify.visualization.plotmon.utils.commands import ExperimentState
from quantify.visualization.plotmon.utils.communication import PlotmonConfig
from quantify.visualization.plotmon.utils.figures import OneDFigureConfig


@pytest.fixture
def store():
    return ExperimentStore(InMemoryCache(), "ds")


def test_keys(store):
    assert store.config_key() == "ds_config"
    assert store.experiments_key() == "ds_experiments"
    assert store.meta_key("tuid") == "ds_tuid_meta"
    assert store.points_key("tuid", "plot") == "ds_tuid_plot"


def test_config_round_trip(store):
    assert store.get_config() is None
    config = PlotmonConfig(
        graph_configs=[
            [OneDFigureConfig(plot_name="p", plot_type="1d", x_key="x", y_key="y")]
        ],
        data_source_name="ds",
    )
    store.set_config(config)
    assert store.cache.get("ds_config") == config.model_dump()
    assert store.get_config() == config


def test_log_experiment_appends(store):
    store.log_experiment("t1", "a", ExperimentState.STARTED)
    store.log_experiment("t2", "a", ExperimentState.FINISHED)
    assert store.experiments() == {
        "t1": ("a", ExperimentState.STARTED),
        "t2": ("a", ExperimentState.FINISHED),
    }


def test_record_start_sets_start_date_and_last_updated(store):
    store.cache.set("ds_a_meta", {"other": 1})
    store.record_start("a", "2024-01-01_00-00-00.000")
    assert store.get_meta("a") == {
        "other": 1,
        "start_date": "2024-01-01_00-00-00.000",
        "last_updated": "2024-01-01T00:00:00",
    }


def test_set_end_date_overwrite(store):
    store.set_end_date("a", "first")
    store.set_end_date("a", "second")
    assert store.get_meta("a") == {"end_date": "second"}
    store.set_end_date("a", "third", overwrite=False)
    assert store.get_meta("a") == {"end_date": "second"}
    store.set_end_date("b", "only", overwrite=False)
    assert store.get_meta("b") == {"end_date": "only"}


def test_last_updated(store):
    with pytest.raises(ValueError):
        store.last_updated("a")
    store.set_start_date("a", "now")
    assert store.last_updated("a") == datetime.fromtimestamp(0, UTC)
    store.set_last_updated("a", "2024-01-01T00:00:00+00:00")
    assert store.last_updated("a") == datetime(2024, 1, 1, tzinfo=UTC)


def test_add_points_replaces_same_sequence_id(store):
    assert store.get_points("a", "p") == {}
    store.add_points("a", "p", {"0": {"x": 1}, "1": {"x": 2}})
    store.add_points("a", "p", {"1": {"x": 3}})
    assert store.get_points("a", "p") == {"0": {"x": 1}, "1": {"x": 3}}


def test_all_meta(store):
    store.set_start_date("a", "now")
    store.add_points("a", "p", {"0": {"x": 1}})
    assert store.all_meta() == {"ds_a_meta": {"start_date": "now"}}
