"""
graph_builder module: Provides utilities for building Bokeh graph layouts for Plotmon applications.
"""
from typing import Any, Callable

from bokeh.models import Column, ColumnDataSource, DataTable, Row, TableColumn, Div, DataRange1d
from bokeh.plotting import figure as Figure

from quantify.app.plotmon.services.figure_builder.base_figure_builder import PlotType
from quantify.app.plotmon.services.figure_builder.figure_builder_factory import (
    FigureBuilderFactory,
)
from quantify.app.plotmon.services.plotmon_service import TuidData

def _create_shared_ranges(configs: list[list[dict]]) -> dict[str, DataRange1d]:
    """
    Create shared x and y ranges for plots that share the same axes.
    Parameters
    ----------
    configs : list[list[dict]]
        List of configuration dictionaries for each figure.
    Returns
    -------
    dict[tuple[str, str], dict[str, Any]]
        A dictionary mapping (x_key, y_key) tuples to shared range dictionaries.
    """

    axis_groups = {}
    for row_config in configs:
        for config in row_config:
            x_key: str = config.get("x_key", "x")
            y_key: str = config.get("y_key", "y")
            if x_key not in axis_groups:
                axis_groups[x_key] = DataRange1d()
            if y_key not in axis_groups:
                axis_groups[y_key] = DataRange1d()

    return axis_groups

def _make_source_name(tuid: str, plot_name: str) -> str:
    """
    Helper to construct a source name for a given TUID and plot name.
    """
    if tuid=="":
        return plot_name
    return f"{tuid}_{plot_name}"

def _build_figure(
    config: dict, sources: dict[str, ColumnDataSource], tuid_data: TuidData, ranges: dict[str, DataRange1d]
) -> Figure:
    """
    Build a new figure based on the given configuration and data sources.

    Parameters
    ----------
    config : dict
        Configuration dictionary for the figure.
    sources : dict[str, ColumnDataSource]
        Dictionary of data sources to be used in the figure.

    Returns
    -------
    Column
        A Bokeh Column layout containing the figure.

    """
    plot_type = PlotType(config.get("plot_type", PlotType.ONE_D))
    figure_builder = FigureBuilderFactory.get_builder(plot_type)
    return figure_builder.build_figure(config, sources, tuid_data, ranges)

def _create_table(
    sources: dict[str, ColumnDataSource],
    on_select: Callable,
    tuid_data: TuidData,
    meta_data: dict[str, dict]
    ) -> DataTable:
    """
    Create a table figure based on the provided sources. 
    The table lists all TUIDs from the sources. 
    It comes with a checkbex, which on click highlights all graphs with the selected TUID.

    Parameters
    ----------
    sources : dict[str, ColumnDataSource]
        Dictionary of data sources to be used in the table.
    on_select : Callable
        Callback function to be called when a TUID is selected.
    selected_tuids : set[str]
        Set of currently selected TUIDs.
    

    Returns
    -------
    Figure
        A Bokeh Figure object representing the table.

    """
    table_source = sources.get("table_source")
    if table_source is None:
        table_source = ColumnDataSource(data={"tuid": [], "start_date": [], "end_date": []})
        sources["table_source"] = table_source

    selected_tuids = tuid_data.selected_tuids.get(tuid_data.session_id, set())
    selected_indices = [i for i, tuid in enumerate(table_source.data["tuid"]) if tuid in selected_tuids]
    table_source.selected.indices = selected_indices

    disable_checkbox = False
    start_dates = []
    end_dates = []
    tuids = []
    for tuid in tuid_data.tuids:
        for key, meta in meta_data.items():
            if tuid in key:
                tuids.append(tuid)
                start_dates.append(meta.get("start_date", ""))
                end_dates.append(meta.get("end_date", ""))
                break

    table_source.data = {
        "tuid": list(tuids),
        "start_date": start_dates,
        "end_date": end_dates,
    }

    def on_table_select(attr: str, old: Any, new: Any):
        if old == new:
            return
        selected_indices = table_source.selected.indices
        selected_tuids = set([table_source.data["tuid"][i] for i in selected_indices])
        on_select(selected_tuids)
    table_source.selected.on_change("indices", on_table_select)

    return DataTable(
        source=table_source,
        height=100,
        columns=[
            TableColumn(field="tuid", title="Previous Experiments"),
            TableColumn(field="start_date", title="Start Date"),
            TableColumn(field="end_date", title="End Date"),
        ],
        selectable="checkbox",
    )

def build_layout(
    configs: list[list[dict]], 
    sources: dict[str, ColumnDataSource], 
    tuid_data: TuidData,
    meta_data: dict[str, dict],
    on_select: Callable
) -> Column:
    """
    Build a Bokeh layout from the given configurations and data sources.

    Parameters
    ----------
    configs : list[dict]
        List of configuration dictionaries for each figure.
    sources : dict[str, ColumnDataSource]
        Dictionary of data sources to be used in the figures.

    Returns
    -------
    Column
        A Bokeh Column layout containing all the figures.

    """
    shared_ranges = _create_shared_ranges(configs)

    rows: list[Row|DataTable] = []
    for row_config in configs:
        figures = []
        for config in row_config:
            ranges = {
                "x_range": shared_ranges[config.get("x_key", "x")],
                "y_range": shared_ranges[config.get("y_key", "y")],
            }
            fig = _build_figure(config, sources, tuid_data, ranges)
            figures.append(fig)
        rows.append(Row(*figures))

    header = Div(text='<h3>Select Experiment</h3>')
    table = _create_table(sources, on_select, tuid_data, meta_data)
    top_row = Column(header, table, sizing_mode="stretch_width")
    return Column(top_row, *rows)

def create_sources(graph_configs: list[list[dict]], tuid: str = "") -> dict[str, ColumnDataSource]:
    """
    Create data sources based on the provided graph configurations and TUID.

    Parameters
    ----------
    graph_configs : list[dict]
        List of graph configuration dictionaries.
    tuid : str
        The TUID to be used as the key for the data sources.

    Returns
    -------
    dict[str, ColumnDataSource]
        A dictionary of created data sources.

    """
    sources = {}
    for row_config in graph_configs:
        for config in row_config:
            plot_type = config.get("plot_type", None)
            if  plot_type == PlotType.ONE_D.value:
                source_name = _make_source_name(tuid, config.get("plot_name", "generic_plot"))
                sources[source_name] = ColumnDataSource(data={config.get("x_key", "x"): [],
                                                                config.get("y_key", "y"): [],
                                                                "tuid": [],})
            elif plot_type == PlotType.HEATMAP.value:
                source_name = _make_source_name(tuid, config.get("plot_name", "generic_heatmap"))
                sources[source_name] = ColumnDataSource(data={
                    config.get("image_key", "image"): [],
                    config.get("x_key", "x"): [],
                    config.get("y_key", "y"): [],
                    config.get("dw_key", "dw"): [],
                    config.get("dh_key", "dh"): [],
                    "tuid": [],
                })
            else:
                raise ValueError("Config must contain either '1d', '2d' or '1d_multiline' key.")

    sources["table_source"] = ColumnDataSource(data={"tuid": [], "start_date": [], "end_date": []})
    return sources
