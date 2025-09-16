"""
plotmon_service module: Contains configuration and service containers for Plotmon applications.
Provides dataclasses for managing graph building and caching services.
"""

from dataclasses import dataclass

from quantify.app.plotmon.caching.base_cache import BaseCache
from quantify.app.plotmon.services.graph_builder import GraphBuilder


@dataclass
class PlotmonConfig:
    """
    graph_configs: A two-dimensional list representing the configuration of graphs to be displayed.
    Each inner list corresponds to a row of graphs, and each dictionary within the inner list contains
    the configuration for an individual graph in that row. The outer list represents the columns of the graph layout.
    Example:
    [
        [ {graph1_config}, {graph2_config} ],  # Row 1
        [ {graph3_config} ]                    # Row 2
    ]
    """
    
    data_source_name: str
    graph_configs: list[list[dict]]
    title: str = "Plotmon App"


@dataclass
class PlotmonServices:
    """
    Service container for Plotmon, providing graph building and caching functionality.
    """

    graph_builder: GraphBuilder
    cache: BaseCache
