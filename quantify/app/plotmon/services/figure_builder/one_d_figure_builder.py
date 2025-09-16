from bokeh.models import ColumnDataSource, HoverTool
from bokeh.plotting import figure as Figure

from quantify.app.plotmon.services.figure_builder.base_figure_builder import (
    BaseFigureBuilder,
)
from quantify.app.plotmon.utils.colors import Colors


class OneDFigureBuilder(BaseFigureBuilder):
    """
    Concrete implementation of BaseFigureBuilder for 1D plots.
    """

    def build_figure(self, config: dict, sources: dict[str, ColumnDataSource], active_tuids: set[str], selected_tuids: set[str], tuids: set[str]) -> Figure:
        """
        Builds a 1D figures, where active tuids are more visible than the inactive ones. Which means we first plot all tuids at a lower alpha value, and then plot the active tuids on top of them with a higher alpha value.

        Parameters
        ----------
        config : dict
            Configuration dictionary for the figure.
        sources : dict[str, ColumnDataSource]
            Dictionary of data sources to be used in the figure.
        tuids : list[str]
            List of experiments to be plotted.
        active_tuids : list[str]
            List of active experiments to be highlighted.

        Returns
        -------
        A Bokeh Figure object.

        """
        p = Figure(
            title=config.get("title", "1D Plot"),
            x_axis_label=config.get("x_label", "X-Axis"),
            y_axis_label=config.get("y_label", "Y-Axis"),
        )

        plot_name = config.get("plot_name", "generic_plot")

        for tuid in tuids:

            source_name = f"{tuid}_{plot_name}"

            if source_name not in sources:
                raise ValueError("Specified data sources not found in provided sources.")

            source = sources[source_name]

            alpha = config.get("inactive_alpha", 0.3)
            if tuid in active_tuids or tuid in selected_tuids:
                alpha = config.get("active_alpha", 1.0)


            color = config.get("color", Colors.BLUE.value)  # oqs_orange
            selection_color = config.get("selection_color", Colors.BLUE.value)  # oqs_orange

            nonselection_color = config.get("nonselection_color", Colors.ORANGE.value)  # oqs_orange
            nonselection_alpha = config.get("nonselection_alpha", 0.08)

            hover_color = config.get("hover_color", Colors.ORANGE.value)  # oqs_orange
            hover_alpha = config.get("hover_alpha", 1.0)

            glyph = p.line(
                x="x",
                y="y",
                source=source,
                legend_label=tuid,
                line_width=2,
                alpha=alpha,
                line_join="miter",  # Ensures lines do not connect between segments
                color=color,
                selection_color=selection_color,
                nonselection_color=nonselection_color,
                nonselection_alpha=nonselection_alpha,
                hover_color=hover_color,
                hover_alpha=hover_alpha,
            )

            p.scatter(
                x="x",
                y="y",
                source=source,
                marker="circle",
                color=color,
                size=4,
                fill_alpha=0.12,
                line_alpha=0.12,
                selection_alpha=1.0,
                selection_color=selection_color,
                nonselection_alpha=nonselection_alpha,
                nonselection_color=nonselection_color,
                hover_alpha=hover_alpha,
                hover_color=hover_color,
            )

            hover = HoverTool(
                renderers=[glyph],
                tooltips=[("TUID", "@tuid")],
            )
            p.add_tools(hover)

        p.legend.click_policy = "hide"
        p.legend.title = config.get("legend_title", "Experiments")
        p.legend.location = config.get("legend_location", "top_right")
        p.legend.click_policy = config.get("legend_click_policy", "hide")

        return p
