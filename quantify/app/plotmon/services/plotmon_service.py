"""
plotmon_service module: Contains configuration and service containers for Plotmon applications.
Provides dataclasses for managing graph building and caching services.
"""

from dataclasses import dataclass

from quantify.app.plotmon.services.graph_builder import GraphBuilder
from quantify.app.plotmon.caching.base_cache import BaseCache


@dataclass
class PlotmonConfig:
    """
    Configuration for Plotmon application, including identifiers and graph settings.
    """
    data_source_name: str
    graph_configs: list[dict]
    title: str = "Plotmon App"


@dataclass
class PlotmonServices:
    """
    Service container for Plotmon, providing graph building and caching functionality.
    """

    graph_builder: GraphBuilder
    cache: BaseCache
