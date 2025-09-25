"""
mock_graph module: Provides mock plot configurations and data sources for
testing Plotmon applications.
"""

from quantify.app.plotmon.utils.communication import PlotmonConfig
from quantify.app.plotmon.utils.figures import HeatmapConfig, OneDFigureConfig

plot_1d = {
    "plot_name": "plot1",
    "plot_type": "1d",
    "x_key": "mx",
    "title": "1D Plot",
    "x_label": "X-axis",
    "y_label": "Y-axis",
    "legend": "Data 1D",
    "width": 500,
    "height": 500,
}

plot_1d = OneDFigureConfig.model_validate(plot_1d)


plot2_1d = {
    "plot_name": "plot2",
    "plot_type": "1d",
    "x_key": "mx",
    "y_key": "my",
    "title": "2D Plot",
    "x_label": "X-axis",
    "y_label": "Y-axis",
    "legend": "Data 2D",
    "width": 500,
    "height": 500,
}

plot2_1d = OneDFigureConfig.model_validate(plot2_1d)

plot3_1d = {
    "plot_name": "heatmap_plot",
    "plot_type": "heatmap",
    "title": "Heatmap Plot",
    "x_label": "X-axis",
    "y_label": "Y-axis",
    "z_label": "Z-axis",
    "legend": "Data Heatmap",
    "x_units": "units",
    "y_units": "units",
    "z_units": "units",
    "image_key": "z",
}

data_source_name = "test_source"

plot3_1d = HeatmapConfig.model_validate(plot3_1d)


test_config = PlotmonConfig(
    graph_configs=[
        [plot_1d, plot2_1d],
        [plot3_1d],
    ],
    title="Mock Plotmon Application",
    data_source_name=data_source_name,
)

plots = [[plot_1d, plot2_1d], [plot3_1d]]
