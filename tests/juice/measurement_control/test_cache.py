"""
Unit tests for the Cache class.

Tests the recording, saving, and loading of experiment messages.

"""

# pyright: strict, reportPrivateUsage=false
from collections.abc import Iterator
from unittest.mock import mock_open, patch

import pytest

from quantify.juice.measurement_control.cache import (
    Cache,
)
from quantify.juice.plotmon.schemas import (
    PlotmonMessageEvent,
)
from quantify.visualization.plotmon.utils.commands import CommandType
from quantify.visualization.plotmon.utils.communication import (
    PlotmonConfig,
    StartExperimentMessage,
)


@pytest.fixture(scope="function", autouse=True)
def mock_shared_runtime_path(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[None]:
    """Fixture to mock SHARED_RUNTIME_PATH to a temporary directory."""
    tmp_path = tmp_path_factory.mktemp("shared_runtime")
    with patch(
        "quantify.juice.measurement_control.cache.SHARED_RUNTIME_PATH",
        str(tmp_path),
    ):
        yield


def make_message(event_type: CommandType, idx: int = 0) -> PlotmonMessageEvent:
    """Helper to create a PlotmonMessageEvent."""
    match event_type:
        case CommandType.GRAPH_CONFIG:
            return PlotmonMessageEvent(
                timestamp="2025-10-28T12:00:00",
                event=PlotmonConfig(data_source_name="test_source", graph_configs=[]),
            )
        case _:
            return PlotmonMessageEvent(
                timestamp="2025-10-28T12:00:00",
                event=StartExperimentMessage(
                    data_source_name="test_source",
                    tuid=str(idx),
                ),
            )


def test_record_and_save_experiment_internal_logic():
    cache = Cache(max_experiments=3)
    msg1 = make_message(CommandType.GRAPH_CONFIG, 1)
    msg2 = make_message(CommandType.UPDATE_DATA, 2)
    msg3 = make_message(CommandType.UPDATE_DATA, 3)
    cache.record_experiment(msg1)
    cache.record_experiment(msg2)
    cache.record_experiment(msg3)

    with (
        patch("builtins.open", mock_open()) as mock_file,
    ):
        cache.save()
        mock_file.assert_called()

    # Check internal state
    assert len(cache._experiments_deque) == 1
    assert isinstance(cache._current_messages, type(cache._experiments_deque[0]))
    assert all(
        isinstance(m, PlotmonMessageEvent) for m in cache._current_messages.messages
    )

    # Record another experiment
    cache.record_experiment(make_message(CommandType.GRAPH_CONFIG, 4))
    cache.record_experiment(make_message(CommandType.UPDATE_DATA, 5))
    with (
        patch("builtins.open", mock_open()) as mock_file,
    ):
        cache.save()
        mock_file.assert_called()

    assert len(cache._experiments_deque) == 2
    for exp in cache._experiments_deque:
        assert hasattr(exp, "messages")
        assert all(isinstance(m, PlotmonMessageEvent) for m in exp.messages)


def test_load_current_snapshot_internal_logic():
    cache = Cache(max_experiments=2)
    # Record and save two experiments
    cache.record_experiment(make_message(CommandType.GRAPH_CONFIG, 1))
    cache.record_experiment(make_message(CommandType.UPDATE_DATA, 2))
    with (
        patch("json.dump"),
        patch("json.load", return_value={"experiments": []}),
    ):
        cache.save()
    cache.record_experiment(make_message(CommandType.GRAPH_CONFIG, 3))
    cache.record_experiment(make_message(CommandType.UPDATE_DATA, 4))
    with (
        patch("json.dump"),
        patch("json.load", return_value={"experiments": []}),
    ):
        cache.save()

    # Now mock load_snapshot to return a PlotmonSnapshot with the current snapshot id
    with patch(
        "quantify.juice.measurement_control.cache.PlotmonSnapshot"
    ) as mock_snapshot:
        mock_snapshot.model_validate_json.return_value = mock_snapshot
        snapshot_id = cache._current_snapshot
        snapshot_number = cache._max_snapshots
        result = cache.get_snapshot("test_source")
        assert result.snapshot_id == snapshot_id
        assert result.max_snapshots == snapshot_number
        assert result.data_source_name == "test_source"
