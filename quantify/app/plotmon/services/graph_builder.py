"""
graph_builder module: Provides utilities for building Bokeh graph layouts for Plotmon applications.
"""
from typing import Callable, Any

from bokeh.models import Column, ColumnDataSource, DataTable, TableColumn, Row
from bokeh.plotting import figure as Figure

from quantify.app.plotmon.services.figure_builder.base_figure_builder import PlotType
from quantify.app.plotmon.services.figure_builder.figure_builder_factory import (
    FigureBuilderFactory,
)


class GraphBuilder:
    """
    Builds new figures and returns layout from given config and data sources.
    """

    # Selected TUIDs from the table to be highlighted in every plots
    selected_tuids: set[str] = set()

    def build_layout(
        self, configs: list[list[dict]], sources: dict[str, ColumnDataSource], tuids: set[str], active_tuids: set[str], selected_tuids, on_select: Callable=None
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
        rows: list[Row|DataTable] = []
        for row_config in configs:
            figures = []
            for config in row_config:
                fig = self._build_figure(config, sources, tuids, active_tuids, selected_tuids)
                figures.append(fig)
            rows.append(Row(*figures))

        table = self._create_table(sources, on_select, selected_tuids)
        rows.append(table)

        return Column(*rows)

    def create_sources(self, graph_configs: list[list[dict]], tuid: str = "") -> dict[str, ColumnDataSource]:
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
                if  plot_type in [PlotType.TWO_D.value, PlotType.ONE_D.value]:
                    source_name = self._make_source_name(tuid, config.get("plot_name", "generic_plot"))
                    sources[source_name] = ColumnDataSource(data={"x": [], "y": []})
                else:
                    raise ValueError("Config must contain either '1d', '2d' or '1d_multiline' key.")

        return sources

    def _make_source_name(self, tuid: str, plot_name: str) -> str:
        """
        Helper to construct a source name for a given TUID and plot name.
        """
        if tuid=="":
            return plot_name
        return f"{tuid}_{plot_name}"

    def _build_figure(
        self, config: dict, sources: dict[str, ColumnDataSource], tuids: set[str], active_tuids: set[str], selected_tuids: set[str]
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
        return figure_builder.build_figure(config, sources, active_tuids, selected_tuids, tuids)

    def _create_table(self, sources: dict[str, ColumnDataSource], on_select: Callable|None=None, selected_tuids: set[str]|None=None) -> DataTable:
        """
        Create a table figure based on the provided sources.

        Parameters
        ----------
        sources : dict[str, ColumnDataSource]
            Dictionary of data sources to be used in the table.

        Returns
        -------
        Figure
            A Bokeh Figure object representing the table.

        """
        all_tuids = set()
        for source in sources.values():
            tuids = source.data.get("tuid", [])
            all_tuids.update(tuids)
        table_source = ColumnDataSource({"tuid": list(all_tuids)})

        if selected_tuids:
            selected_indices = [i for i, tuid in enumerate(all_tuids) if tuid in selected_tuids]
            table_source.selected.indices = selected_indices

        if on_select:
            def on_table_select(attr: str, old: Any, new: Any):
                selected_indices = table_source.selected.indices
                selected_tuids = set([table_source.data["tuid"][i] for i in selected_indices])
                on_select(selected_tuids)
            table_source.selected.on_change("indices", on_table_select)

        return DataTable(
            source=table_source,
            height=100,
            columns=[
                TableColumn(field="tuid", title="Previous Experiments"),
            ],
            selectable="checkbox",
        )
