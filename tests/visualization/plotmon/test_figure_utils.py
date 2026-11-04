from bokeh.models.annotations.legends import ColorBar
from bokeh.models.formatters import BasicTickFormatter
from bokeh.plotting import figure
import pytest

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
    # The exponent is absolute, independent of the current scaling
    assert p.yaxis.axis_label == "Mock axis (μOranges)"
    # Should produce ticks like [-0.4, -0.5, -0.7, -2]
    assert p.yaxis.formatter.args == {"sfexp": -6}  # pyright: ignore[reportAttributeAccessIssue]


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


@pytest.mark.parametrize(
    ("label", "first", "expected_first", "new", "expected_second", "expected_exp"),
    [
        ("Response (V)", [0.2], "Response (mV)", [6.0], "Response (V)", 0),
        # The scale is defined by the largest value, so a smaller one keeps 'GHz'
        ("Frequency (Hz)", [1e9], "Frequency (GHz)", [500.0], "Frequency (GHz)", 9),
    ],
    ids=["milli-to-none", "giga-stays-giga"],
)
def test_scale_axis_follows_largest_value(
    label, first, expected_first, new, expected_second, expected_exp
):
    # Regression: going back to exponent 0 reset the ticks, but kept the prefix in
    # the label, as "" was not a known prefix
    p = figure(y_axis_label=label)
    exp = scale_axis_or_color_bar(first, p.yaxis, 0)
    assert p.yaxis.axis_label == expected_first

    # Like the figure builders, pass all values on the axis, not only the new ones
    exp = scale_axis_or_color_bar(first + new, p.yaxis, exp)

    assert exp == expected_exp
    assert p.yaxis.axis_label == expected_second
    assert p.yaxis.formatter.args == {"sfexp": expected_exp}  # pyright: ignore[reportAttributeAccessIssue]


def test_scale_colorbar_back_to_no_prefix():
    c = ColorBar(title="Color Bar (V)")
    exp = scale_axis_or_color_bar([3e-6], c, 0)
    assert c.title == "Color Bar (μV)"

    exp = scale_axis_or_color_bar([3.0], c, exp)

    assert exp == 0
    assert c.title == "Color Bar (V)"
    assert c.formatter.args == {"sfexp": 0}  # pyright: ignore[reportAttributeAccessIssue]
