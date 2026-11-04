from bokeh.models import ColumnDataSource, DataRange1d, PanTool
from bokeh.plotting import figure
import pytest

from quantify.visualization.plotmon.services.figure_builder.one_d_figure_builder import (  # noqa: E501
    OneDFigureBuilder,
    OneDFigureConfig,
)


@pytest.fixture
def config():
    return OneDFigureConfig()


class DummyTuidData:
    def __init__(self, tuids, selected_tuid=None, active_tuid=None, session_id=None):
        self.tuids = tuids
        self.selected_tuid = selected_tuid or {}
        self.active_tuid = active_tuid
        self.session_id = session_id if session_id is not None else -1


def make_sources(tuids, plot_name, x_key="x", y_key="y"):
    sources = {}
    for tuid in tuids:
        sources[f"{tuid}_{plot_name}"] = ColumnDataSource(
            data={
                x_key: [1, 2, 3],
                y_key: [4, 5, 6],
                "tuid": [tuid] * 3,
            }
        )
    return sources


def test_build_figure_creates_figure(config):
    builder = OneDFigureBuilder()
    tuids = ["tuid1", "tuid2"]
    sources = make_sources(tuids, "generic_plot")
    tuid_data = DummyTuidData(
        tuids=tuids,
        selected_tuid={-1: "tuid1"},
        active_tuid=None,
        session_id=-1,
    )
    ranges = {"x_range": DataRange1d(), "y_range": DataRange1d()}
    fig = builder.build_figure(config, sources, tuid_data, ranges)
    assert isinstance(fig, figure)
    assert fig.title.text == "1D Plot"
    assert len(fig.renderers) > 0


def test_build_figure_highlights_active_tuid(config):
    builder = OneDFigureBuilder()
    tuids = ["tuid1", "tuid2"]
    sources = make_sources(tuids, "generic_plot")
    tuid_data = DummyTuidData(
        tuids=tuids,
        selected_tuid={-1: "tuid1"},
        active_tuid="tuid2",
        session_id=-1,
    )
    ranges = {"x_range": DataRange1d(), "y_range": DataRange1d()}
    fig = builder.build_figure(config, sources, tuid_data, ranges)
    assert isinstance(fig, figure)
    # Check that the legend contains "tuid2"
    legend_labels = []
    for legend in fig.legend:
        for item in legend.items:
            if hasattr(item, "label") and hasattr(item.label, "value"):
                legend_labels.append(item.label.value)
    assert "tuid2" in legend_labels


def test_build_figure_reuses_existing_figure(config):
    builder = OneDFigureBuilder()
    tuids = ["tuid1"]
    sources = make_sources(tuids, "generic_plot")
    tuid_data = DummyTuidData(
        tuids=tuids,
        selected_tuid={-1: "tuid1"},
        active_tuid=None,
        session_id=-1,
    )
    ranges = {"x_range": DataRange1d(), "y_range": DataRange1d()}
    orig_fig = figure()
    # Add a valid renderer and tool
    orig_fig.line([0, 1], [0, 1])
    orig_fig.add_tools(PanTool())
    fig = builder.build_figure(config, sources, tuid_data, ranges, fig=orig_fig)
    assert fig is orig_fig


def test_build_figure_missing_source_raises(config):
    builder = OneDFigureBuilder()
    tuids = ["tuid1"]
    sources = {}  # Missing source
    tuid_data = DummyTuidData(
        tuids=tuids,
        selected_tuid={-1: "tuid1"},
        active_tuid=None,
        session_id=-1,
    )
    ranges = {"x_range": DataRange1d(), "y_range": DataRange1d()}
    with pytest.raises(ValueError):
        builder.build_figure(config, sources, tuid_data, ranges)


def test_axis_is_only_rescaled_when_the_prefix_changes():
    config = OneDFigureConfig(x_label="Frequency", x_units="Hz")
    sources = make_sources(["tuid1"], "generic_plot")
    source = sources["tuid1_generic_plot"]
    source.data = {"x": [1e8, 2e8], "y": [4, 5], "tuid": ["tuid1"] * 2}
    tuid_data = DummyTuidData(tuids=["tuid1"], active_tuid="tuid1")
    ranges = {"x_range": DataRange1d(), "y_range": DataRange1d()}
    fig = OneDFigureBuilder().build_figure(config, sources, tuid_data, ranges)
    formatter = fig.xaxis[0].formatter
    assert fig.xaxis[0].axis_label == "Frequency (MHz)"

    # Same prefix: replacing the formatter would make Bokeh walk the whole document
    source.stream({"x": [3e8], "y": [6], "tuid": ["tuid1"]})
    assert fig.xaxis[0].formatter is formatter

    source.stream({"x": [3e10], "y": [7], "tuid": ["tuid1"]})
    assert fig.xaxis[0].formatter is not formatter
    assert fig.xaxis[0].axis_label == "Frequency (GHz)"

    # A smaller value keeps the prefix, as the scale follows the largest value
    formatter = fig.xaxis[0].formatter
    source.stream({"x": [500.0], "y": [8], "tuid": ["tuid1"]})
    assert fig.xaxis[0].formatter is formatter
    assert fig.xaxis[0].axis_label == "Frequency (GHz)"


def test_scaling_persists_when_figure_shows_a_new_measurement():
    config = OneDFigureConfig(x_label="Frequency", x_units="Hz")
    builder = OneDFigureBuilder()
    ranges = {"x_range": DataRange1d(), "y_range": DataRange1d()}
    sources = make_sources(["tuid1", "tuid2"], "generic_plot")
    sources["tuid1_generic_plot"].data = {
        "x": [1e9, 2e9],
        "y": [4, 5],
        "tuid": ["tuid1"] * 2,
    }
    first = DummyTuidData(tuids=["tuid1"], active_tuid="tuid1")
    fig = builder.build_figure(config, sources, first, ranges)
    formatter = fig.xaxis[0].formatter
    assert fig.xaxis[0].axis_label == "Frequency (GHz)"

    # A new measurement reuses the figure, before any of its data is acquired
    new_source = sources["tuid2_generic_plot"]
    new_source.data = {"x": [], "y": [], "tuid": []}
    second = DummyTuidData(tuids=["tuid1", "tuid2"], active_tuid="tuid2")
    assert builder.build_figure(config, sources, second, ranges, fig=fig) is fig
    assert fig.xaxis[0].axis_label == "Frequency (GHz)"

    # Data on the same scale keeps the scaling of the previous measurement
    new_source.stream({"x": [3e9], "y": [6], "tuid": ["tuid2"]})
    assert fig.xaxis[0].formatter is formatter
    assert fig.xaxis[0].axis_label == "Frequency (GHz)"


def test_scaling_follows_all_measurements_shown():
    config = OneDFigureConfig(x_label="Frequency", x_units="Hz")
    builder = OneDFigureBuilder()
    ranges = {"x_range": DataRange1d(), "y_range": DataRange1d()}
    sources = make_sources(["tuid1", "tuid2"], "generic_plot")
    sources["tuid1_generic_plot"].data = {
        "x": [1e9, 2e9],
        "y": [4, 5],
        "tuid": ["tuid1"] * 2,
    }
    first = DummyTuidData(tuids=["tuid1"], active_tuid="tuid1")
    fig = builder.build_figure(config, sources, first, ranges)
    formatter = fig.xaxis[0].formatter
    assert fig.xaxis[0].axis_label == "Frequency (GHz)"

    # A smaller second measurement keeps GHz, as the first one is still shown
    new_source = sources["tuid2_generic_plot"]
    new_source.data = {"x": [], "y": [], "tuid": []}
    second = DummyTuidData(tuids=["tuid1", "tuid2"], active_tuid="tuid2")
    builder.build_figure(config, sources, second, ranges, fig=fig)
    new_source.stream({"x": [1e8, 2e8], "y": [6, 7], "tuid": ["tuid2"] * 2})
    assert fig.xaxis[0].formatter is formatter
    assert fig.xaxis[0].axis_label == "Frequency (GHz)"

    # Once only the smaller measurement is shown, the axis scales down to it
    only_second = DummyTuidData(tuids=["tuid2"], active_tuid="tuid2")
    builder.build_figure(config, sources, only_second, ranges, fig=fig)
    assert fig.xaxis[0].axis_label == "Frequency (MHz)"
