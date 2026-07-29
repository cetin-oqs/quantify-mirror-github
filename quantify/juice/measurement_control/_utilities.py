# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Utilities for linking quantify experiments to Juice runs."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

from orangeqs.juice.identifiers import parse_id

from quantify.juice.measurement_control._schemas import ExperimentRun

if TYPE_CHECKING:
    from influxdb_client.client.query_api import QueryApi


# TODO: Migrate this to OrangeQS Juice core, see orangeqs-juice#182.
# Duplicated from superconducting_qubit_tools/juice/_util.py and grace/juice/_util.py.
def bucket_name_for_run(run_id: str) -> str:
    """Get the InfluxDB bucket name for the service that owns a given Juice run ID.

    Parameters
    ----------
    run_id : str
        The Juice run ID.

    Returns
    -------
    str
        The corresponding InfluxDB bucket name.
    """
    _, service_name, _ = parse_id(run_id)
    return f"service-{service_name}"


def tuids_for_run(
    run_id: str,
    /,
    *,
    query_api: QueryApi,
    start: str | None = None,
    limit: int = 10_000,
) -> list[str]:
    """Return the TUIDs of all quantify experiments linked to the given Juice run ID.

    Parameters
    ----------
    run_id : str
        The Juice run ID to look up.
    query_api : QueryApi
        The InfluxDB query API client to use.
        Can be instantiated using `orangeqs.juice.client.influxdb2.influxdb2_query_api`.
    start : str | None, optional
        The start time for the query. If None, uses the run ID's own timestamp to
        determine the start time.
    limit : int, optional
        The maximum number of TUIDs to return, by default 10_000.

    Returns
    -------
    list[str]
        The TUIDs of the experiments created during the given run.
    """
    if start is None:
        _, _, timestamp = parse_id(run_id)
        timestamp -= datetime.timedelta(seconds=1)  # Account for rounding
        start = str(int(timestamp.timestamp()))

    events = ExperimentRun.query(
        query_api=query_api,
        bucket=bucket_name_for_run(run_id),
        filters={"run_id": run_id},
        limit=limit,
        start=start,
    )
    return [event.tuid for event in events]
