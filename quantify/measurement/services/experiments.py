"""Services for handling experiment-related commands and data."""

import xarray as xr

from quantify.visualization.plotmon.utils.communication import (
    StartExperimentMessage,
    StopExperimentMessage,
)


def start_experiment(
    dataset: xr.Dataset, data_source_name: str
) -> StartExperimentMessage:
    """Create a StartExperiment command from an xarray Dataset.

    Args:
        dataset: The xarray Dataset containing the experiment data.
        data_source_name: The name of the data source.

    Returns:
        A StartExperiment command with the dataset's TUID and data source name.

    """
    return StartExperimentMessage(
        tuid=dataset.attrs["tuid"],
        data_source_name=data_source_name,
    )


def stop_experiment(
    dataset: xr.Dataset, data_source_name: str
) -> StopExperimentMessage:
    """Create a StopExperiment command from an xarray Dataset.

    Args:
        dataset: The xarray Dataset containing the experiment data.
        data_source_name: The name of the data source.

    Returns:
        A StopExperiment command with the dataset's TUID and data source name.

    """
    return StopExperimentMessage(
        tuid=dataset.attrs["tuid"],
        data_source_name=data_source_name,
    )
