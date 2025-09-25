"""
Abstract base class for figure builders.
"""
from abc import ABC, abstractmethod
from typing import Tuple

from bokeh.models import ColumnDataSource, Range
from bokeh.plotting import figure as Figure

from quantify.app.plotmon.utils.tuid_data import TuidData
from quantify.app.plotmon.utils.communication import ParamInfo


class BaseFigureBuilder(ABC):
    """
    Abstract base class for building different types of figures.
    """

    @abstractmethod
    def build_figure(self, config: ParamInfo, sources: dict[str, ColumnDataSource], tuid_data: TuidData, ranges: dict[str, Range], figure: Figure|None) -> Figure:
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
