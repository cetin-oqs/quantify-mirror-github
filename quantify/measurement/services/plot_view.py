# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""The part of a dataset v2 that Plotmon plots, in the shape of a legacy dataset."""

import xarray as xr

from quantify.data.handling import MC_POINT_DIM, _to_legacy_dataset


def unplottable_channels(dataset: xr.Dataset) -> list[str]:
    """Give the channels of a dataset v2 that Plotmon cannot plot.

    Plotmon plots one number for each point of the sweep. A channel that has other
    dimensions than ``mc_point``, for example the samples of a trace, has more.
    """
    return [
        str(name)
        for name, values in dataset.data_vars.items()
        if values.dims != (MC_POINT_DIM,)
    ]


def _is_settable(name: object, coord: xr.DataArray) -> bool:
    """Tell if a coordinate is a settable of a dataset v2, one of x0, x1, ..."""
    return (
        isinstance(name, str)
        and name[:1] == "x"
        and name[1:].isdigit()
        and coord.dims == (MC_POINT_DIM,)
    )


def plot_view(
    dataset: xr.Dataset, first_point: int = 0, n_points: int | None = None
) -> xr.Dataset:
    """Give points of a dataset v2 as Plotmon plots them.

    The result has the shape that Plotmon reads from a legacy dataset: the settables
    ``x0``, ``x1``, ... are its only coordinates, and its variables are the real
    variables ``y0``, ``y1``, ... that a legacy dataset has.
    Channels that Plotmon cannot plot (see :func:`unplottable_channels`) are left out.
    Points that are not written yet are NaN.

    Parameters
    ----------
    dataset
        A dataset v2.
    first_point
        The first point to give.
    n_points
        The number of points to give, all points from ``first_point`` if ``None``.

    Returns
    -------
    :
        The dataset with real variables, of the requested points only. Its attributes,
        such as ``tuid``, are those of ``dataset``.

    """
    stop = None if n_points is None else first_point + n_points
    points = dataset.isel({MC_POINT_DIM: slice(first_point, stop)})
    points = points.drop_vars(unplottable_channels(points))
    others = [
        name for name, coord in points.coords.items() if not _is_settable(name, coord)
    ]
    return _to_legacy_dataset(points.drop_vars(others))
