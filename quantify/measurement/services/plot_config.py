"""Services for generating Plotmon configurations from measurement data."""

from typing import Any, TypedDict

import xarray as xr

from quantify.visualization.plotmon.utils.communication import PlotmonConfig
from quantify.visualization.plotmon.utils.figures import HeatmapConfig, OneDFigureConfig


class _AttrsDict(TypedDict):
    """TypedDict for xarray attribute extraction results."""

    name: str
    long_name: str
    units: str


def _extract_attrs(array: xr.DataArray) -> _AttrsDict:
    """Extracts name, long_name, and units from xarray attributes."""
    name = str(array.attrs.get("name", ""))
    long_name = str(array.attrs.get("long_name", name))
    units = str(array.attrs.get("units", ""))
    return {"name": name, "long_name": long_name, "units": units}


def _create_one_d_figures(
    gettable_array: xr.DataArray, settables: list[xr.DataArray]
) -> list[OneDFigureConfig]:
    """Creates 1D figure configs for a gettable against all settables."""
    gettable_attrs = _extract_attrs(gettable_array)
    configs = []
    for settable_array in settables:
        settable_attrs = _extract_attrs(settable_array)
        config = OneDFigureConfig(
            plot_name=f"{settable_attrs['name']}_{gettable_attrs['name']}",
            x_key=settable_attrs["name"],
            y_key=gettable_attrs["name"],
            title=f"{gettable_attrs['long_name']} vs {settable_attrs['long_name']}",
            x_label=settable_attrs["long_name"],
            y_label=gettable_attrs["long_name"],
            x_units=settable_attrs["units"],
            y_units=gettable_attrs["units"],
        )  # type: ignore
        configs.append(config)
    return configs


def _create_heatmap_figures(
    gettable_arrays: list[Any], settable_arrays: list[Any]
) -> list[HeatmapConfig]:
    """Creates heatmap configs for each gettable against two settables."""
    settable_attrs_1 = _extract_attrs(settable_arrays[0])
    settable_attrs_2 = _extract_attrs(settable_arrays[1])
    configs = []
    for gettable_array in gettable_arrays:
        gettable_attrs = _extract_attrs(gettable_array)
        config = HeatmapConfig(
            plot_name=f"heatmap_{gettable_attrs['name']}",
            x_key=settable_attrs_1["name"],
            y_key=settable_attrs_2["name"],
            image_key=gettable_attrs["name"],
            title=f"{gettable_attrs['long_name']} vs"
            f" {settable_attrs_1['long_name']} and"
            f" {settable_attrs_2['long_name']}",
            x_label=settable_attrs_1["long_name"],
            y_label=settable_attrs_2["long_name"],
            z_label=gettable_attrs["long_name"],
            x_units=settable_attrs_1["units"],
            y_units=settable_attrs_2["units"],
            z_units=gettable_attrs["units"],
        )  # type: ignore
        configs.append(config)
    return configs


def get_config_from_dataset(
    dataset: xr.Dataset, data_source_name: str
) -> PlotmonConfig:
    """
    Generate a PlotmonConfig from an xarray Dataset.
    Each data variable (gettable) is plotted against each coordinate (settable)
    as a 1D plot. If there are exactly two coordinates, a heatmap is also created
    for each data variable against the two coordinates.

    Args:
        dataset: The xarray Dataset containing data variables and coordinates.
        data_source_name: The name of the data source for Plotmon.

    Returns:
        A PlotmonConfig object with the generated plot configurations.

    """
    settables = list(dataset.coords.values())
    gettables = list(dataset.data_vars.values())

    graph_configs: list[list[Any]] = [
        _create_one_d_figures(gettable, settables) for gettable in gettables
    ]

    if len(settables) == 2:
        graph_configs.append(_create_heatmap_figures(gettables, settables))

    return PlotmonConfig(
        graph_configs=graph_configs,
        data_source_name=data_source_name,
        title=str(dataset.attrs.get("name", "experiment")),
    )
