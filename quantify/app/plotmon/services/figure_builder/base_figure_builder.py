"""
Abstract base class for figure builders.
"""
from abc import ABC, abstractmethod
from enum import Enum

from bokeh.models import ColumnDataSource
from bokeh.plotting import figure as Figure

class PlotType(Enum):
    """
    Enumeration of supported plot types."""
    ONE_D = "1d"
    TWO_D = "2d"
    ONE_D_MULTILINE = "1d_multiline"


class BaseFigureBuilder(ABC):
    """
    Abstract base class for building different types of figures.
    """

    @abstractmethod
    def build_figure(self, config: dict, sources: dict[str, ColumnDataSource], active_tuids: set[str], tuids: set[str]) -> Figure:
        """
        Build a figure based on the provided configuration and plot data from the sources.

        Parameters
        ----------
        config : dict
            Configuration dictionary for the figure.
        sources : dict[str, ColumnDataSource]
            Dictionary of data sources to be used in the figure.
        tuids : list[str]
            List of experiments to be plotted.

        Returns
        -------
        A Bokeh Figure object.
        """
