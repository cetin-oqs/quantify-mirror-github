# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
One-dimensional figure builder for Plotmon: provides configuration and
rendering of 1D experiment plots using Bokeh.
"""

from bokeh.models.annotations.labels import Title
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
    OneDFigureConfig,
    get_scaling_exp,
    scale_axis_or_color_bar,
)
from quantify.visualization.plotmon.utils.tuid_data import TuidData


def _largest_magnitude(values) -> list[float]:
    """The largest finite absolute value, as a list that is empty if there is none."""
    magnitudes = np.abs(np.asarray(values, dtype=float))
    finite = magnitudes[np.isfinite(magnitudes)]
    return [float(finite.max())] if finite.size else []


class OneDFigureBuilder(BaseFigureBuilder):
    """Builds a 1D figure using Bokeh, highlighting active and selected TUIDs."""

    def build_figure(
        self,
        config: ParamInfo,
        sources: dict[str, ColumnDataSource],
        tuid_data: TuidData,
        ranges: dict[str, DataRange1d],
        fig: figure | None = None,
    ) -> figure:
        """
        Build a 1D figure for experiments, highlighting active and selected TUIDs.
        Returns a Bokeh figure object.
        """
        if not isinstance(config, OneDFigureConfig):
            raise ValueError(
                f"Config must be an instance of OneDFigureConfig, "
                f"istead was type {type(config)}"
            )

        if fig is None:
            p = figure(
                name=config.plot_name,
                x_axis_label=f"{config.x_label} ({config.x_units})",
                y_axis_label=f"{config.y_label} ({config.y_units})",
                min_width=config.width,
                min_height=config.height,
                max_height=config.height,
                max_width=config.width,
                x_range=ranges["x_range"],
                y_range=ranges["y_range"],
                output_backend="webgl",
                background_fill_color="#ffffff",
                border_fill_color="#ffffff",
                outline_line_color="#e1e5e9",
            )
            title = Title(align="center", text=config.title)
            p.title = title
        else:
            p = fig
            # Remove all renderers (lines, scatters, etc.)
            p.renderers = []

        selected_tuid = tuid_data.selected_tuid.get(
            tuid_data.session_id, tuid_data.selected_tuid.get(-1, "")
        )
        active_tuid = tuid_data.active_tuid
        highlight_tuid = active_tuid or selected_tuid
        renderers = []
        # Prepare data for multi_line
        xs, ys, tuid_labels = [], [], []
        scatter_x, scatter_y, scatter_tuid = [], [], []
        # Largest values of the other measurements shown, which the axes scaling
        # takes into account, so their curves stay readable
        shown_x, shown_y = [], []
        for tuid in tuid_data.tuids:
            source_name = f"{tuid}_{config.plot_name}"
            source = sources.get(source_name)
            if source is None:
                raise ValueError(
                    f"Data source '{source_name}' not found in provided sources. "
                    f"Available: {list(sources.keys())}"
                )

            x_vals = list(source.data[config.x_key])
            y_vals = list(source.data[config.y_key])
            xs.append(x_vals)
            ys.append(y_vals)
            tuid_labels.append(tuid)

            scatter_x.extend(x_vals)
            scatter_y.extend(y_vals)
            scatter_tuid.extend([tuid] * len(x_vals))
            if tuid != highlight_tuid:
                shown_x.extend(_largest_magnitude(x_vals))
                shown_y.extend(_largest_magnitude(y_vals))

        # Multi-line for all tuids (inactive alpha)
        multi_source = ColumnDataSource(data=dict(xs=xs, ys=ys, tuid=tuid_labels))
        scatter_source = ColumnDataSource(
            data=dict(x=scatter_x, y=scatter_y, tuid=scatter_tuid)
        )
        glyph = p.multi_line(
            xs="xs",
            ys="ys",
            source=multi_source,
            line_width=2,
            alpha=config.inactive_alpha,
            color=config.multi_line_color,
            nonselection_alpha=config.nonselection_alpha,
            nonselection_color=config.nonselection_color,
            hover_alpha=config.hover_alpha,
            hover_color=config.hover_color,
            selection_color=config.nonselection_color,
        )

        scatter_glyph = p.scatter(
            x="x",
            y="y",
            source=scatter_source,
            marker="circle",
            color=config.multi_line_color,
            size=6,
            fill_alpha=config.inactive_alpha,
            line_alpha=config.inactive_alpha,
            line_color=config.multi_line_color,
            selection_alpha=config.active_alpha,
            selection_color=config.selection_color,
            nonselection_alpha=config.nonselection_alpha,
            nonselection_color=config.nonselection_color,
            hover_alpha=config.hover_alpha,
            hover_color=config.hover_color,
        )
        renderers.append(glyph)
        renderers.append(scatter_glyph)

        # Highlighted line for selected/active tuid
        if highlight_tuid:
            source_name = f"{highlight_tuid}_{config.plot_name}"
            source = sources.get(source_name)
            if source is None:
                raise ValueError(
                    f"Data source '{source_name}' not found in provided sources. "
                    f"Available: {list(sources.keys())}"
                )
            main_glyph = p.line(
                x=config.x_key,
                y=config.y_key,
                source=source,
                legend_label=highlight_tuid,
                line_width=2,
                alpha=config.active_alpha,
                color=config.selection_color,
                selection_color=config.selection_color,
                nonselection_color=config.nonselection_color,
                nonselection_alpha=config.nonselection_alpha,
                hover_color=config.hover_color,
                hover_alpha=config.hover_alpha,
            )
            renderers.append(main_glyph)
            p.scatter(
                x=config.x_key,
                y=config.y_key,
                source=source,
                marker="circle",
                color=config.selection_color,
                size=8,
                fill_alpha=config.active_alpha,
                line_alpha=config.active_alpha,
                selection_alpha=1.0,
                selection_color=config.selection_color,
                nonselection_alpha=config.nonselection_alpha,
                nonselection_color=config.nonselection_color,
                hover_alpha=config.hover_alpha,
                hover_color=config.hover_color,
            )
            # Scale axes and units
            # Start from the scaling the axes have, which persists with the figure
            current_scaling_exp = {
                "x": get_scaling_exp(p.xaxis),
                "y": get_scaling_exp(p.yaxis),
            }

            def update_axes_scaling(_attr, _old, new):
                # Scale on all data shown, not only that of the highlighted tuid
                x_vals = [*shown_x, *new.get(config.x_key, [])]
                y_vals = [*shown_y, *new.get(config.y_key, [])]
                # Keep the exponents, so the axes are only rescaled when they change
                current_scaling_exp["x"] = scale_axis_or_color_bar(
                    x_vals, p.xaxis, current_scaling_exp["x"]
                )
                current_scaling_exp["y"] = scale_axis_or_color_bar(
                    y_vals, p.yaxis, current_scaling_exp["y"]
                )

            update_axes_scaling("data", None, source.data)
            source.on_change("data", update_axes_scaling)

        hover = HoverTool(
            renderers=renderers,
            tooltips=[("TUID", "@tuid")],
        )
        p.add_tools(hover)

        return p
