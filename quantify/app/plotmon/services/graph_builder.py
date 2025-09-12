"""
graph_builder module: Provides utilities for building Bokeh graph layouts for Plotmon applications.
"""
from bokeh.models import Column, ColumnDataSource
from bokeh.plotting import figure as Figure

from quantify.app.plotmon.services.figure_builder.base_figure_builder import PlotType
from quantify.app.plotmon.services.figure_builder.figure_builder_factory import FigureBuilderFactory

class GraphBuilder:
    """
    Builds new figures and returns layout from given config and data sources.
    """

    def build_layout(
        self, configs: list[dict], sources: dict[str, ColumnDataSource], tuids: set[str], active_tuids: set[str]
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
        figures = []
        for config in configs:
            fig = self._build_figure(config, sources, tuids, active_tuids)
            figures.append(fig)

        return Column(*figures)

    def create_sources(self, graph_configs: list[dict], tuid: str) -> dict[str, ColumnDataSource]:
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
        for config in graph_configs:
            if PlotType.ONE_D in config or PlotType.TWO_D in config:
                source_name = self._make_source_name(tuid, config.get("plot_name", "generic_plot"))
                if source_name == tuid:
                    sources[source_name] = ColumnDataSource(data={"x": [], "y": []})
            else:
                raise ValueError("Config must contain either '1d', '2d' or '1d_multiline' key.")

        return sources

    def _make_source_name(self, tuid: str, plot_name: str) -> str:
        """
        Helper to construct a source name for a given TUID and plot name.
        """
        return f"{tuid}_{plot_name}"

    def _build_figure(
        self, config: dict, sources: dict[str, ColumnDataSource], tuids: set[str], active_tuids: set[str]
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
        plot_type = config.get("plot_type", PlotType.ONE_D)
        figure_builder = FigureBuilderFactory.get_builder(plot_type)
        return figure_builder.build_figure(config, sources, active_tuids, tuids)
