"""Services for generating Plotmon configurations from measurement data."""

import xarray as xr

from quantify.visualization.plotmon.utils.communication import PlotmonConfig
from quantify.visualization.plotmon.utils.figures import HeatmapConfig, OneDFigureConfig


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
    settables = dataset.coords.values()

    graph_configs = []
    for gettable_array in dataset.data_vars.values():
        rows = []
        gettable_name = str(gettable_array.attrs.get("name"))
        gettable_long_name = gettable_array.attrs.get("long_name", gettable_name)
        gettable_units = gettable_array.attrs.get("units", "")

        for settable_array in settables:
            settable_name = str(settable_array.attrs.get("name"))
            settable_long_name = settable_array.attrs.get("long_name", settable_name)
            settable_units = settable_array.attrs.get("units", "")
            config = OneDFigureConfig(
                plot_name=f"{settable_name}_{gettable_name}",
                x_key=settable_name,
                y_key=gettable_name,
                title=f"{gettable_long_name} vs {settable_long_name}",
                x_label=settable_long_name,
                y_label=gettable_long_name,
                x_units=settable_units,
                y_units=gettable_units,
            )  # type: ignore
            rows.append(config)

        graph_configs.append(rows)

    if len(settables) == 2:
        settable_array_1, settable_array_2 = settables
        settable_name_1 = str(settable_array_1.attrs.get("name"))
        settable_long_name_1 = settable_array_1.attrs.get("long_name", settable_name_1)
        settable_units_1 = settable_array_1.attrs.get("units", "")

        settable_name_2 = str(settable_array_2.attrs.get("name"))
        settable_long_name_2 = settable_array_2.attrs.get("long_name", settable_name_2)
        settable_units_2 = settable_array_2.attrs.get("units", "")

        row = []
        for gettable_array in dataset.data_vars.values():
            gettable_name = str(gettable_array.attrs.get("name"))
            gettable_long_name = gettable_array.attrs.get("long_name", gettable_name)
            gettable_units = gettable_array.attrs.get("units", "")
            config = HeatmapConfig(
                plot_name=f"heatmap_{settable_name_1}_{settable_name_2}_{gettable_name}",
                x_key=settable_name_1,
                y_key=settable_name_2,
                image_key=gettable_name,
                title=f"{gettable_long_name} vs"
                f"{settable_long_name_1} and {settable_long_name_2}",
                x_label=settable_long_name_1,
                y_label=settable_long_name_2,
                z_label=gettable_long_name,
                x_units=settable_units_1,
                y_units=settable_units_2,
                z_units=gettable_units,
            )  # type: ignore
            row.append(config)

        graph_configs.append(row)

    return PlotmonConfig(
        graph_configs=graph_configs,
        data_source_name=data_source_name,
        title=str(dataset.attrs.get("name", "experiment")),
    )
