# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
One-dimensional figure builder for Plotmon: provides configuration and
rendering of 1D experiment plots using Bokeh.
"""

import math

from bokeh.models import ColumnDataSource, DataRange1d, HoverTool
from bokeh.models.annotations import Title
from bokeh.models.formatters import CustomJSTickFormatter
from bokeh.plotting import figure

from quantify.visualization.plotmon.services.figure_builder.base_figure_builder import (
    BaseFigureBuilder,
)
from quantify.visualization.plotmon.utils.communication import ParamInfo
from quantify.visualization.plotmon.utils.figures import (
    SI_POWER_TO_PREFIX,
    OneDFigureConfig,
)
from quantify.visualization.plotmon.utils.tuid_data import TuidData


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
        renderers = []
        # Prepare data for multi_line
        xs, ys, tuid_labels = [], [], []
        scatter_x, scatter_y, scatter_tuid = [], [], []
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
        highlight_tuid = active_tuid or selected_tuid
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

            def update_scaling(scaling_factor_exp: int, axis: str):
                """Re-assign axis formatter and axis labels based on data bounds."""

                f = CustomJSTickFormatter(
                    code=f"""
                    const value = tick;
                    if (value === 0) return "0";

                    let scaled = value / Math.pow(10, {scaling_factor_exp});
                    return scaled
                    """
                )
                prefix = SI_POWER_TO_PREFIX[scaling_factor_exp]
                if axis == "x":
                    p.xaxis.formatter = f
                    p.xaxis.axis_label = f"{config.x_label} ({prefix}{config.x_units})"
                elif axis == "y":
                    p.yaxis.formatter = f
                    p.yaxis.axis_label = f"{config.y_label} ({prefix}{config.y_units})"
                else:
                    raise ValueError("Only X and Y axes are supported for a 1D figure")

            current_scaling_exp = 0

            def update_scaling_if_necessary(_attr, _old, new):
                """Calculate maximum and minimum of the data and update scaling when:

                1. A new minimum is less than a single digit number with current scaling
                -> scaling should be lower
                2. A new maximum is a three+ digit number with current scaling
                -> scaling should be higher

                Lower scaling is preferred over higher scaling.
                """

                x_vals = new.get(config.x_key, [])
                y_vals = new.get(config.y_key, [])

                def scale_axis(raw_vals:list[int], axis: str):
                    nonlocal current_scaling_exp
                    # validate: must be non-zero and convertable to float
                    vals = []
                    for v in raw_vals:
                        try:
                            fv = float(v)
                        except (TypeError, ValueError):
                            continue
                        if math.isfinite(fv) and fv != 0:
                            vals.append(abs(fv))
                    if not vals:
                        return

                    min_val = min(vals)
                    max_val = max(vals)

                    # Values as currently displayed after applying current exponent
                    scale = 10.0**current_scaling_exp
                    scaled_min = min_val / scale
                    scaled_max = max_val / scale

                    if scaled_min < 1.0:
                        print(f"{scaled_min} for axis {axis} too small, changing scaling exp {current_scaling_exp}")
                        # find the exponent of the number in base 10
                        exp = math.floor(math.log10(scaled_min))
                        # find the smallest multiple of 3 that exceeds it
                        tentative_new_exp = exp - (exp % 3)
                        if not max_val / 10**tentative_new_exp >=1000:
                            new_exp = tentative_new_exp
                        else:
                            return
                    elif scaled_max >= 1000.0:
                        print(f"{scaled_max} for axis {axis} too large, changing scaling exp {current_scaling_exp}")
                        # find the exponent of the number in base 10
                        exp = math.floor(math.log10(scaled_max))
                        # find the largest multiple of 3 that does not exceed it
                        new_exp = exp - (exp % 3)
                    else:
                        return
                    print(f"Changed scaling to {new_exp}")

                    current_scaling_exp = new_exp
                    update_scaling(current_scaling_exp, axis)
                scale_axis(x_vals, "x")
                scale_axis(y_vals, "y")

            source.on_change("data", update_scaling_if_necessary)
            update_scaling_if_necessary("data", None, source.data)

        hover = HoverTool(
            renderers=renderers,
            tooltips=[("TUID", "@tuid")],
        )
        p.add_tools(hover)

        return p
