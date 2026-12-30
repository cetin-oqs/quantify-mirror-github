# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Services for handling experiment-related commands and data."""

from collections.abc import Generator, Hashable
from typing import Any

import numpy as np
import xarray as xr

from quantify.measurement.services.plot_view import plot_view
from quantify.visualization.plotmon.utils.communication import (
    Data,
    StartExperimentMessage,
    StopExperimentMessage,
    UpdateDataMessage,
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


def _get_first_nan_index(array: list[float]) -> int:
    """Return the index of the first NaN in the array, or -1 if none found."""
    nan_mask = np.isnan(array)
    if nan_mask.any():
        return int(np.argmax(nan_mask))
    return -1


def _generate_update_messages(
    settables: list[tuple[Hashable, Any]],
    gettables: list[tuple[str, Any]],
    tuid: str,
    data_source_name: str,
    nr_acquired_values: int,
    batch_size_last: int,
    first_sequence_id: int = 0,
) -> Generator[UpdateDataMessage, None, None]:
    """Generate UpdateDataMessage for 1D plots.

    The sequence ids of the points start at ``first_sequence_id`` plus their index in
    the arrays.
    """
    nr_val = nr_acquired_values

    if not nr_val:
        return

    batch_size = batch_size_last
    for settable_key, settable_array in settables:
        for gettable_key, gettable_array in gettables:
            plot_name = f"{settable_key}_{gettable_key}"
            first_nan_index = _get_first_nan_index(settable_array.values)
            if first_nan_index != -1:
                pass
            else:
                len(settable_array.values)
            settable_values = settable_array.values[nr_val - batch_size : nr_val]
            gettable_values = gettable_array.values[nr_val - batch_size : nr_val]

            data = Data(
                sequence_ids=list(
                    range(
                        first_sequence_id + nr_val - batch_size,
                        first_sequence_id + nr_val,
                    )
                ),
                tuid=[tuid] * batch_size,
                **{
                    settable_key: settable_values.tolist(),
                    gettable_key: gettable_values.tolist(),
                },
            )

            if data:
                yield UpdateDataMessage(
                    data_source_name=data_source_name,
                    plot_name=plot_name,
                    data=data,
                    tuid=tuid,
                )


def _generate_heatmap_messages(
    settables: list[tuple[Hashable, Any]],
    gettables: list[tuple[str, Any]],
    tuid: str,
    data_source_name: str,
    first_sequence_id: int = 0,
) -> Generator[UpdateDataMessage, None, None]:
    """Generate UpdateDataMessage for heatmap plots (2D).

    The sequence ids of the points start at ``first_sequence_id``.
    """
    (x_key, x_array), (y_key, y_array) = settables
    for gettable_key, gettable_array in gettables:
        plot_name = f"heatmap_{gettable_key}"
        x_values = x_array.values
        y_values = y_array.values
        z_values = gettable_array.values

        data = Data(
            sequence_ids=list(
                range(first_sequence_id, first_sequence_id + len(z_values))
            ),
            tuid=[tuid] * (len(z_values)),
            **{
                x_key: x_values.tolist(),
                y_key: y_values.tolist(),
                gettable_key: z_values.tolist(),
            },
        )

        if data:
            yield UpdateDataMessage(
                data_source_name=data_source_name,
                plot_name=plot_name,
                data=data,
                tuid=tuid,
            )


def update_experiment(
    dataset: xr.Dataset,
    data_source_name: str,
    nr_aquired_values: int,
    batch_size_last: int,
) -> Generator[UpdateDataMessage, None, None]:
    """
    Yields UpdateDataMessage objects for new data only.

    Args:
        dataset: The xarray Dataset containing experiment data.
        data_source_name: The name of the data source.
        nr_aquired_values: The total number of acquired values in the dataset.
        batch_size_last: The number of new values acquired since the last update.

    Yields:
        UpdateDataMessage for each new data chunk.

    """
    settables = list(dataset.coords.items())
    gettables = list(dataset.data_vars.items())
    tuid = dataset.attrs["tuid"]

    # 1D updates
    yield from _generate_update_messages(
        settables,  # pyright: ignore
        gettables,  # pyright: ignore
        tuid,
        data_source_name,
        nr_aquired_values,
        batch_size_last,
    )

    # 2D heatmap updates (only if there are exactly two coordinates)
    if len(settables) == 2:
        yield from _generate_heatmap_messages(
            settables,  # pyright: ignore
            gettables,  # pyright: ignore
            tuid,
            data_source_name,
        )


def update_experiment_v2(
    dataset: xr.Dataset,
    data_source_name: str,
    first_point: int,
    n_points: int,
    *,
    heatmaps_only: bool = False,
) -> Generator[UpdateDataMessage, None, None]:
    """
    Yields UpdateDataMessage objects for the points of one write into a dataset v2.

    The messages are those of :func:`update_experiment` for the legacy dataset that
    has the same points, except for the heatmap, and the plots have the same names.
    Their sequence ids are the indices of the points in the sweep.

    A heatmap gets only the new points, because Plotmon collects the points of a
    heatmap, but the first update of the run gives it all setpoints. For a grid with
    evenly spaced setpoints, the image then has its final size from the start, as
    with a legacy dataset, and the points that are not measured yet are NaN.

    Args:
        dataset: A dataset v2 (see :func:`~quantify.data.handling.is_dataset_v2`).
        data_source_name: The name of the data source.
        first_point: The first point of the write.
        n_points: The number of points of the write.
        heatmaps_only: Leave out the line plots.

    Yields:
        UpdateDataMessage for each plot that the write changes.

    """
    tuid = dataset.attrs["tuid"]
    written = plot_view(dataset, first_point, n_points)
    settables = list(written.coords.items())

    if not heatmaps_only:
        yield from _generate_update_messages(
            settables,  # pyright: ignore
            list(written.data_vars.items()),  # pyright: ignore
            tuid,
            data_source_name,
            n_points,
            n_points,
            first_sequence_id=first_point,
        )

    if len(settables) == 2:
        is_first_update = first_point == 0
        heatmap_points = plot_view(dataset) if is_first_update else written
        yield from _generate_heatmap_messages(
            list(heatmap_points.coords.items()),  # pyright: ignore
            list(heatmap_points.data_vars.items()),  # pyright: ignore
            tuid,
            data_source_name,
            first_sequence_id=first_point,
        )
