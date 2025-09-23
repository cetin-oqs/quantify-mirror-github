from typing import Tuple
import logging

from bokeh.models import ColorBar, ColumnDataSource, HoverTool, LinearColorMapper, Range, CustomJS
from bokeh.plotting import figure as Figure
import numpy as np

from quantify.app.plotmon.services.figure_builder.base_figure_builder import (
    BaseFigureBuilder,
)
from quantify.app.plotmon.services.plotmon_service import TuidData

class HeatmapFigureBuilder(BaseFigureBuilder):
    """
    Builds a 2D heatmap figure using Bokeh for finished experiments.
    Displays a heatmap for a selected or single finished experiment TUID.
    """

    def build_figure(
        self,
        config: dict,
        sources: dict[str, ColumnDataSource],
        tuid_data: TuidData,
        ranges: dict[str, Range],
        figure: Figure|None = None
    ) -> Figure:
        """
        Build a 2D heatmap figure for finished experiments.
        Returns a Bokeh Figure object.
        """        
        source_tuid = self._select_source_tuid(tuid_data)
        cfg = self._extract_config(config)
        source = self._get_source(source_tuid, cfg["plot_name"], sources, cfg)
        
        fig = Figure(
            title=cfg["title"] + (f" - TUID: {source_tuid}" if source_tuid else ""),
            x_axis_label=f"{cfg['x_label']} ({cfg['x_units']})",
            y_axis_label=f"{cfg['y_label']} ({cfg['y_units']})",
            width=cfg["width"],
            height=cfg["height"],
            output_backend="webgl",
        )

        color_mapper = LinearColorMapper(palette=cfg["palette"])
        image_renderer = fig.image(
            image=cfg["image_key"],
            x=cfg["x_key"],
            y=cfg["y_key"],
            dw=cfg["dw_key"],
            dh=cfg["dh_key"],
            source=source,
        )
        # Attach color_mapper to the image glyph renderer
        image_renderer.glyph.color_mapper = color_mapper

        color_bar = ColorBar(color_mapper=color_mapper, padding=3)
        color_bar.title = f"{cfg['z_label']} ({cfg['z_units']})"
        color_bar.title_text_font_style = "normal"
        color_bar.title_standoff = 5
        color_bar.title_text_font_size = "15px"
        color_bar.title_text_baseline = "middle"
        fig.add_layout(color_bar, "right")

        hover = HoverTool(
            renderers=[image_renderer],
            tooltips=[
                ("TUID", "@tuid"),
                (f"{cfg['x_label']} ({cfg['x_units']})", "$x"),
                (f"{cfg['y_label']} ({cfg['y_units']})", "$y"),
                (f"{cfg['z_label']} ({cfg['z_units']})", f"@{cfg['image_key']}"),
            ],
        )
        fig.add_tools(hover)
        figure.destroy() if figure else None
        
        return fig

    @staticmethod
    def _select_source_tuid(
        tuid_data: TuidData
    ) -> str | None:
        """Select the TUID to use for the heatmap source."""
        selected_tuid = tuid_data.selected_tuid.get(
            tuid_data.session_id,
            tuid_data.selected_tuid.get(-1, "")
        )
        
        if selected_tuid != "":
            return selected_tuid
        if tuid_data.active_tuid != "":
            return tuid_data.active_tuid
        return None

    @staticmethod
    def _extract_config(config: dict) -> dict:
        """Extract and group config values with defaults."""
        return {
            "image_key": config.get("image_key", "image"),
            "x_key": config.get("x_key", "x"),
            "y_key": config.get("y_key", "y"),
            "dw_key": config.get("dw_key", "dw"),
            "dh_key": config.get("dh_key", "dh"),
            "plot_name": config.get("plot_name", "generic_heatmap"),
            "x_label": config.get("x_label", "X"),
            "y_label": config.get("y_label", "Y"),
            "z_label": config.get("z_label", "Z"),
            "x_units": config.get("x_units", ""),
            "y_units": config.get("y_units", ""),
            "z_units": config.get("z_units", ""),
            "title": config.get("title", "2D Heatmap"),
            "width": config.get("width", 750),
            "height": config.get("height", 600),
            "palette": config.get("palette", "Viridis256"),
        }

    @staticmethod
    def _get_source(
        source_tuid: str | None,
        plot_name: str,
        sources: dict[str, ColumnDataSource],
        cfg: dict,
    ) -> ColumnDataSource:
        """Get the ColumnDataSource for the heatmap, or an empty one if not found."""
        if source_tuid:
            source_name = f"{source_tuid}_{plot_name}"
            source = sources.get(source_name)
            if source is None:
                logging.warning(
                    "ColumnDataSource for '%s' not found in sources. "
                    "Available sources: %s",
                    source_name,
                    list(sources.keys())
                )
                source = sources[plot_name] # Empty source

            return source
        placeholder_image = np.full((1, 1), np.nan)  # 1x1 array of NaN
        return ColumnDataSource(
            data={
                cfg["image_key"]: [placeholder_image],
                cfg["x_key"]: [0],
                cfg["y_key"]: [0],
                cfg["dw_key"]: [1],
                cfg["dh_key"]: [1],
                "tuid": [""],
            }
        )
