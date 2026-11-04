# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
2D Heatmap figure builder for Plotmon: provides configuration and
rendering of 2D heatmaps using Bokeh.
"""

import logging

from bokeh.models.annotations.labels import Title
from bokeh.models.annotations.legends import ColorBar
from bokeh.models.mappers import LinearColorMapper
from bokeh.models.ranges import DataRange1d
from bokeh.models.sources import ColumnDataSource
from bokeh.models.tools import HoverTool
from bokeh.plotting import figure
import numpy as np

from quantify.visualization.plotmon.services.figure_builder.base_figure_builder import (
    BaseFigureBuilder,
)
from quantify.visualization.plotmon.utils.communication import ParamInfo
from quantify.visualization.plotmon.utils.figures import (
    HeatmapConfig,
    get_scaling_exp,
    label_with_scaling_prefix,
    scale_axis_or_color_bar,
)
from quantify.visualization.plotmon.utils.tuid_data import TuidData


class HeatmapFigureBuilder(BaseFigureBuilder):
    """
    Builds a 2D image placeholder, the given source is linked to the image data.
    If no TUID is selected or active, a placeholder image with NaN values is shown.
    """

    def build_figure(
        self,
        config: ParamInfo,
        sources: dict[str, ColumnDataSource],
        tuid_data: TuidData,
        ranges: dict[str, DataRange1d],
        fig: figure | None = None,
    ) -> figure:
        """
        Build a 2D heatmap figure for finished experiments.
        Returns a Bokeh figure object.
        """
        if not isinstance(config, HeatmapConfig):
            raise ValueError(
                "Config must be an instance of HeatmapConfig, istead was type %s",
                type(config),
            )

        source_tuid = self._select_source_tuid(tuid_data)
        source = self._get_source(source_tuid, config, sources)
        ranges.clear()
        if fig is None:
            fig = figure(
                name=config.plot_name,
                title=config.title,
                x_axis_label=f"{config.x_label} ({config.x_units})",
                y_axis_label=f"{config.y_label} ({config.y_units})",
                min_width=config.width,
                min_height=config.height,
                max_height=config.height,
                max_width=config.width,
                output_backend="webgl",
                background_fill_color="#ffffff",
                border_fill_color="#ffffff",
                outline_line_color="#818589",
                sizing_mode="stretch_width",
            )

            title = Title(align="center", text=config.title)
            fig.title = title
        else:
            if fig.title is not None:
                if isinstance(fig.title, Title):
                    fig.title.text = config.title
                else:
                    fig.title = config.title
            # The axes keep their scaling, so the labels keep its prefix too
            fig.xaxis.axis_label = label_with_scaling_prefix(
                f"{config.x_label} ({config.x_units})", fig.xaxis
            )
            fig.yaxis.axis_label = label_with_scaling_prefix(
                f"{config.y_label} ({config.y_units})", fig.yaxis
            )
            fig.renderers = []
            fig.right = [r for r in fig.right if not isinstance(r, ColorBar)]
            fig.tools = [t for t in fig.tools if not isinstance(t, HoverTool)]

        # Scale axes and units
        # Start from the scaling the axes have, which persists with the figure
        current_scaling_exp = {
            "x": get_scaling_exp(fig.xaxis),
            "y": get_scaling_exp(fig.yaxis),
        }

        def update_axes_scaling(_attr, _old, new):
            x0 = new.get(config.x_key, [0])[0]
            dw = new.get(config.dw_key, [0])[0]
            y0 = new.get(config.y_key, [0])[0]
            dh = new.get(config.dh_key, [0])[0]
            x_vals = [x0, x0 + dw]
            y_vals = [y0, y0 + dh]
            # Keep the exponents, so the axes are only rescaled when they change
            current_scaling_exp["x"] = scale_axis_or_color_bar(
                x_vals, fig.xaxis, current_scaling_exp["x"]
            )
            current_scaling_exp["y"] = scale_axis_or_color_bar(
                y_vals, fig.yaxis, current_scaling_exp["y"]
            )

        update_axes_scaling("data", None, source.data)
        source.on_change("data", update_axes_scaling)

        color_mapper = LinearColorMapper(palette=config.palette)
        image_renderer = fig.image(
            image=config.image_key,
            x=config.x_key,
            y=config.y_key,
            dw=config.dw_key,
            dh=config.dh_key,
            source=source,
            color_mapper=color_mapper,  # type: ignore[call-arg]
        )

        color_bar = ColorBar(color_mapper=color_mapper, padding=3)
        color_bar.title = f"{config.z_label} ({config.z_units})"
        color_bar.title_text_font_style = "normal"
        color_bar.title_standoff = 5
        color_bar.title_text_font_size = "15px"
        color_bar.title_text_baseline = "middle"

        current_color_bar_scaling_exp = {"z": get_scaling_exp(color_bar)}

        def update_color_bar_scaling(_attr, _old, new):
            vals = new.get(config.image_key, [])
            current_color_bar_scaling_exp["z"] = scale_axis_or_color_bar(
                vals, color_bar, current_color_bar_scaling_exp["z"]
            )

        update_color_bar_scaling("data", None, source.data)
        source.on_change("data", update_color_bar_scaling)

        fig.add_layout(color_bar, "right")

        hover = HoverTool(
            renderers=[image_renderer],
            tooltips=[
                ("TUID", "@tuid"),
                (f"{config.x_label} ({config.x_units})", "$x"),
                (f"{config.y_label} ({config.y_units})", "$y"),
                (f"{config.z_label} ({config.z_units})", f"@{config.image_key}"),
            ],
        )
        fig.add_tools(hover)
        return fig

    @staticmethod
    def _select_source_tuid(tuid_data: TuidData) -> str | None:
        """Select the TUID to use for the heatmap source."""
        selected_tuid = tuid_data.selected_tuid.get(
            tuid_data.session_id, tuid_data.selected_tuid.get(-1, "")
        )

        if selected_tuid != "":
            return selected_tuid
        if tuid_data.active_tuid != "":
            return tuid_data.active_tuid
        return None

    @staticmethod
    def _get_source(
        source_tuid: str | None,
        config: HeatmapConfig,
        sources: dict[str, ColumnDataSource],
    ) -> ColumnDataSource:
        """Get the ColumnDataSource for the heatmap, or a placeholder if not found."""
        if source_tuid:
            source_name = f"{source_tuid}_{config.plot_name}"
            source = sources.get(source_name)
            if source is None:
                logging.info(
                    "ColumnDataSource for '%s' not found in sources. "
                    "Available sources: %s",
                    source_name,
                    list(sources.keys()),
                )
                source = sources.get(config.plot_name)  # fallback to base source

            if source is not None:
                return source

        # Return placeholder source if no TUID selected or source missing
        placeholder_image = np.full((1, 1), np.nan)
        return ColumnDataSource(
            data={
                config.image_key: [placeholder_image],
                config.x_key: [0],
                config.y_key: [0],
                config.dw_key: [1],
                config.dh_key: [1],
                "tuid": [""],
            }
        )
