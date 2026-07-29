"""Unit tests for the tuids_for_run query helper."""

# pyright: strict, reportPrivateUsage=false
from unittest.mock import MagicMock

import pytest

from quantify.juice.measurement_control._schemas import ExperimentRun
from quantify.juice.measurement_control._utilities import tuids_for_run


def test_tuids_for_run_queries_service_bucket_filtered_by_run_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """tuids_for_run must query the run's own service-<name> bucket, by run_id tag."""
    run_id = "run_device_20260722120000"
    events = [
        ExperimentRun(tuid="20260722-120001-000-aaaaaa", run_id=run_id),
        ExperimentRun(tuid="20260722-120002-000-bbbbbb", run_id=run_id),
    ]
    query_api = MagicMock()
    mock_query = MagicMock(return_value=events)
    monkeypatch.setattr(ExperimentRun, "query", mock_query)

    result = tuids_for_run(run_id, query_api=query_api)

    assert result == [
        "20260722-120001-000-aaaaaa",
        "20260722-120002-000-bbbbbb",
    ]
    mock_query.assert_called_once()
    _, kwargs = mock_query.call_args
    assert kwargs["bucket"] == "service-device"
    assert kwargs["filters"] == {"run_id": run_id}
    assert kwargs["query_api"] is query_api
