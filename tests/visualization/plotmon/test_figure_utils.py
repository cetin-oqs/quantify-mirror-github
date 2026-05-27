from bokeh.models.annotations.legends import ColorBar
from bokeh.models.formatters import BasicTickFormatter
from bokeh.plotting import figure

from quantify.visualization.plotmon.utils.figures import scale_axis_or_color_bar


def test_scale_axis_change_scaling():
    p = figure(
        x_axis_label="Mock axis (Apple Syrup)", y_axis_label="Mock axis (Oranges)"
    )

    x_raw_vals = [10e5, 9e5, 8e5, 7e5]
    scale_axis_or_color_bar(x_raw_vals, p.xaxis, 0)

    y_raw_vals = [-4e-7, -5e-7, -7e-7, -20e-7]
    scale_axis_or_color_bar(y_raw_vals, p.yaxis, 3)
    assert p.xaxis.axis_label == "Mock axis (MApple Syrup)"
    # Should produce ticks like [1, 0.9, 0.8, 0.7]
    assert p.xaxis.formatter.args == {"sfexp": 6}  # pyright: ignore[reportAttributeAccessIssue]
    assert p.yaxis.axis_label == "Mock axis (nOranges)"
    # Should produce ticks like [-40, -50, -70, -200]
    assert p.yaxis.formatter.args == {"sfexp": -9}  # pyright: ignore[reportAttributeAccessIssue]


def test_scale_axis_keep_scaling():
    x_raw_vals = [900e9, 80e9, 7e9, 0.06e9, 0.0005e9]
    x_old_scaling_exp = 9
    p = figure(x_axis_label="Mock axis (GX)")
    scale_axis_or_color_bar(x_raw_vals, p.xaxis, x_old_scaling_exp)
    # Axis label is the same
    assert p.xaxis.axis_label == "Mock axis (GX)"
    # No CustomTickFormatter has been set
    assert isinstance(p.xaxis.formatter, BasicTickFormatter)


def test_scale_colorbar():
    c = ColorBar()
    c.title = "Color Bar (V)"

    raw_vals = [3.6e-20, 9.1e-20, 2.8e-20, 7.7e-20]
    scale_axis_or_color_bar(raw_vals, c, 0)

    assert c.title == "Color Bar (zV)"
    # Should produce ticks like [36, 91, 28, 77]
    assert c.formatter.args == {"sfexp": -21}  # pyright: ignore[reportAttributeAccessIssue]


def test_scale_colorbar_empty_axis_name():
    c = ColorBar()
    raw_vals = [3.6e-20, 9.1e-20, 2.8e-20, 7.7e-20]
    scale_axis_or_color_bar(raw_vals, c, 0)
    assert c.formatter.args == {"sfexp": -21}  # pyright: ignore[reportAttributeAccessIssue]


def test_scale_colorbar_nonstandard_axis_name():
    c = ColorBar()
    c.title = "I am a nonstandard axis"

    raw_vals = [3.6e-20, 9.1e-20, 2.8e-20, 7.7e-20]
    scale_axis_or_color_bar(raw_vals, c, 0)
    assert c.title == "I am a nonstandard axis"
    assert c.formatter.args == {"sfexp": -21}  # pyright: ignore[reportAttributeAccessIssue]
