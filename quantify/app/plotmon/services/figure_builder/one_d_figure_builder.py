"""
One-dimensional figure builder for Plotmon: provides configuration and rendering of 1D experiment plots using Bokeh.
"""
from typing import Union
from dataclasses import dataclass

from bokeh.models import ColumnDataSource, HoverTool, Range, Legend
from bokeh.plotting import figure as Figure

from quantify.app.plotmon.services.figure_builder.base_figure_builder import (
    BaseFigureBuilder,
)
from quantify.app.plotmon.utils.colors import Colors
from quantify.app.plotmon.services.plotmon_service import TuidData

@dataclass
class OneDFigureConfig:
    """
    Configuration parameters for a 1D figure.
    """
    x_label: str = "X-axis"
    y_label: str = "Y-axis"
    x_units: str = "units"
    y_units: str = "units"
    title: str = "1D Plot"
    width: int = 750
    height: int = 600
    plot_name: str = "generic_plot"
    inactive_alpha: float = 0.3
    active_alpha: float = 1.0
    color: str = Colors.BLUE.value
    selection_color: str = Colors.BLUE.value
    nonselection_color: str = Colors.ORANGE.value
    nonselection_alpha: float = 0.08
    hover_color: str = Colors.ORANGE.value
    hover_alpha: float = 1.0
    x_key: str = "x"
    y_key: str = "y"
    legend_title: str = "Experiments"
    legend_location: Union[tuple[float, float], str] = "top_right"
    legend_click_policy: str = "hide"


class OneDFigureBuilder(BaseFigureBuilder):
    """
    Builds a 1D figure using Bokeh, highlighting active and selected TUIDs.
    """
    def build_figure(
        self,
        config: dict,
        sources: dict[str, ColumnDataSource],
        tuid_data: TuidData,
        ranges: dict[str, Range]
    ) -> Figure:
        """
        Build a 1D figure for experiments, highlighting active and selected TUIDs.
        Returns a Bokeh Figure object.
        """
        cfg = self._extract_config(config)
        p = Figure(
            title=cfg.title,
            x_axis_label=f"{cfg.x_label} ({cfg.x_units})",
            y_axis_label=f"{cfg.y_label} ({cfg.y_units})",
            width=cfg.width,
            height=cfg.height,
            x_range=ranges["x_range"],
            y_range=ranges["y_range"],
            output_backend="webgl",
        )

        selected_tuids = tuid_data.selected_tuids.get(tuid_data.session_id, set())
        for tuid in tuid_data.tuids:
            source_name = f"{tuid}_{cfg.plot_name}"
            source = sources.get(source_name)
            if source is None:
                raise ValueError(f"Data source '{source_name}' not found in provided sources. Available: {list(sources.keys())}")

            alpha = cfg.inactive_alpha
            if tuid in tuid_data.active_tuids or tuid in selected_tuids:
                alpha = cfg.active_alpha

            glyph = p.line(
                x=cfg.x_key,
                y=cfg.y_key,
                source=source,
                legend_label=tuid,
                line_width=2,
                alpha=alpha,
                line_join="miter",
                color=cfg.color,
                selection_color=cfg.selection_color,
                nonselection_color=cfg.nonselection_color,
                nonselection_alpha=cfg.nonselection_alpha,
                hover_color=cfg.hover_color,
                hover_alpha=cfg.hover_alpha,
            )

            p.scatter(
                x=cfg.x_key,
                y=cfg.y_key,
                source=source,
                marker="circle",
                color=cfg.color,
                size=4,
                fill_alpha=0.12,
                line_alpha=0.12,
                selection_alpha=1.0,
                selection_color=cfg.selection_color,
                nonselection_alpha=cfg.nonselection_alpha,
                nonselection_color=cfg.nonselection_color,
                hover_alpha=cfg.hover_alpha,
                hover_color=cfg.hover_color,
            )

            hover = HoverTool(
                renderers=[glyph],
                tooltips=[("TUID", "@tuid")],
            )
            p.add_tools(hover)
        legend_items = []
        if hasattr(p.legend, "items"):
            try:
                legend_items = p.legend.items
            except AttributeError:
                legend_items = []
        legend = Legend(
            items=legend_items,
            location=cfg.legend_location,
            title=cfg.legend_title,
            click_policy=cfg.legend_click_policy

        )
        p.add_layout(legend)

        # p.legend.click_policy = "hide"
        # p.legend.title = cfg.legend_title
        # p.legend.location = cfg.legend_location
        # p.legend.click_policy = cfg.legend_click_policy
        return p

    @staticmethod
    def _extract_config(config: dict) -> OneDFigureConfig:
        """Extract and group config values with defaults using dataclass."""
        return OneDFigureConfig(
            x_label=config.get("x_label", OneDFigureConfig.x_label),
            y_label=config.get("y_label", OneDFigureConfig.y_label),
            x_units=config.get("x_units", OneDFigureConfig.x_units),
            y_units=config.get("y_units", OneDFigureConfig.y_units),
            title=config.get("title", OneDFigureConfig.title),
            width=config.get("width", OneDFigureConfig.width),
            height=config.get("height", OneDFigureConfig.height),
            plot_name=config.get("plot_name", OneDFigureConfig.plot_name),
            inactive_alpha=config.get("inactive_alpha", OneDFigureConfig.inactive_alpha),
            active_alpha=config.get("active_alpha", OneDFigureConfig.active_alpha),
            color=config.get("color", OneDFigureConfig.color),
            selection_color=config.get("selection_color", OneDFigureConfig.selection_color),
            nonselection_color=config.get("nonselection_color", OneDFigureConfig.nonselection_color),
            nonselection_alpha=config.get("nonselection_alpha", OneDFigureConfig.nonselection_alpha),
            hover_color=config.get("hover_color", OneDFigureConfig.hover_color),
            hover_alpha=config.get("hover_alpha", OneDFigureConfig.hover_alpha),
            x_key=config.get("x_key", OneDFigureConfig.x_key),
            y_key=config.get("y_key", OneDFigureConfig.y_key),
            legend_title=config.get("legend_title", OneDFigureConfig.legend_title),
            legend_location=config.get("legend_location", OneDFigureConfig.legend_location),
            legend_click_policy=config.get("legend_click_policy", OneDFigureConfig.legend_click_policy),
        )