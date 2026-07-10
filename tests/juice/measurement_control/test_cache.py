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
    Data,
    PlotmonConfig,
    StartExperimentMessage,
    StopExperimentMessage,
    UpdateDataMessage,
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
            event = PlotmonConfig(data_source_name="test_source", graph_configs=[])
        case CommandType.STOP:
            event = StopExperimentMessage(data_source_name="test_source", tuid=str(idx))
        case CommandType.UPDATE_DATA:
            event = UpdateDataMessage(
                data_source_name="test_source",
                tuid=str(idx),
                plot_name="plot",
                data=Data(sequence_ids=[idx], tuid=[str(idx)]),
            )
        case _:
            event = StartExperimentMessage(
                data_source_name="test_source", tuid=str(idx)
            )
    return PlotmonMessageEvent(timestamp="2025-10-28T12:00:00", event=event)


def test_record_and_save_experiment_internal_logic():
    cache = Cache()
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
    assert cache._experiment is cache._current_messages
    assert all(
        isinstance(m, PlotmonMessageEvent) for m in cache._current_messages.messages
    )

    # Recording a new experiment replaces the sole cached experiment.
    cache.record_experiment(make_message(CommandType.GRAPH_CONFIG, 4))
    cache.record_experiment(make_message(CommandType.UPDATE_DATA, 5))
    with (
        patch("builtins.open", mock_open()) as mock_file,
    ):
        cache.save()
        mock_file.assert_called()

    assert cache._experiment is cache._current_messages
    assert all(
        isinstance(m, PlotmonMessageEvent) for m in cache._current_messages.messages
    )


def test_load_current_representation_internal_logic():
    cache = Cache()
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

    with patch(
        "quantify.juice.measurement_control.cache.PlotmonRepresentation"
    ) as mock_representation:
        mock_representation.model_validate_json.return_value = mock_representation
        representation_id = cache._current_representation
        snapshot_number = cache._max_representations
        result = cache.get_representation("test_source")
        assert result.representation_id == representation_id
        assert result.max_representations == snapshot_number
        assert result.data_source_name == "test_source"
