# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Configuration models for different types of figures used in Plotmon."""

from collections.abc import Sequence
from enum import Enum
import logging
import math
import re

from bokeh.models.annotations.legends import ColorBar
from bokeh.models.axes import Axis
from bokeh.models.formatters import CustomJSTickFormatter
import numpy as np
from pydantic import BaseModel, Field

from quantify.visualization.plotmon.utils.colors import Colors
from quantify.visualization.SI_utilities import SI_PREFIX_TO_POWER, SI_PREFIXES

_logger = logging.getLogger(__name__)


class PlotType(Enum):
    """Enumeration of supported plot types."""

    ONE_D = "1d"
    HEATMAP = "heatmap"
    ONE_D_MULTILINE = "1d_multiline"

    @staticmethod
    def from_str(label: str) -> "PlotType":
        """Convert a string to a PlotType enum member."""
        match label.lower():
            case "1d":
                return PlotType.ONE_D
            case "heatmap":
                return PlotType.HEATMAP
            case "1d_multiline":
                return PlotType.ONE_D_MULTILINE
            case _:
                raise ValueError(f"Unknown plot type: {label}")


class HeatmapConfig(BaseModel):
    """Configuration parameters for a 2D heatmap figure."""

    plot_type: str = Field(PlotType.HEATMAP.value, description="Type of the plot.")
    image_key: str = Field(
        "image",
        description="Key for the image data in the source."
        "When sending data, this should be the name under which the image data is sent."
        "Example: if image_key = 'img' => source.data = {'img': [...], ...}",
    )
    x_key: str = Field(
        "x",
        description="Key for the x-axis data in the source."
        " When sending data, this should be the name under which the x data is sent."
        "Example: if x_key = 'omega' => source.data = {'omega': [...], ...}",
    )
    y_key: str = Field(
        "y",
        description="Key for the y-axis data in the source."
        " When sending data, this should be the name under which the y data is sent."
        "Example: if y_key = 'time' => source.data = {'time': [...], ...}",
    )
    dw_key: str = Field("dw", description="Key for the width of each image pixel.")
    dh_key: str = Field("dh", description="Key for the height of each image pixel.")
    plot_name: str = Field("generic_heatmap", description="Name of the plot type.")
    x_label: str = Field("X", description="Label for the x-axis.")
    y_label: str = Field("Y", description="Label for the y-axis.")
    z_label: str = Field("Z", description="Label for the z-axis.")
    x_units: str = Field("", description="Units for the x-axis.")
    y_units: str = Field("", description="Units for the y-axis.")
    z_units: str = Field("", description="Units for the z-axis.")
    title: str = Field("2D Heatmap", description="Title of the heatmap figure.")
    width: int = Field(500, description="Width of the figure in pixels.")
    height: int = Field(400, description="Height of the figure in pixels.")
    palette: str = Field("Viridis256", description="Color palette for the heatmap.")
    grid_2d_uniformly_spaced: bool = Field(
        False,
        description="Whether the heatmap data is on a uniformly spaced 2D grid.",
    )
    grid_2d: bool = Field(
        False,
        description="Whether the heatmap should or not be displayed.",
    )
    one_d_2_settables_uniformly_spaced: bool = Field(
        False,
        description="Whether the 1D data is on a uniformly spaced grid.",
    )
    xlen: int = Field(
        0,
        description="Declared number of unique x setpoints of the sweep grid. "
        "0 means unknown.",
    )
    ylen: int = Field(
        0,
        description="Declared number of unique y setpoints of the sweep grid. "
        "0 means unknown.",
    )


class OneDFigureConfig(BaseModel):
    """Configuration parameters for a 1D figure."""

    plot_type: str = Field(PlotType.ONE_D.value, description="Type of the plot.")
    x_label: str = Field("X-axis", description="Label for the x-axis.")
    y_label: str = Field("Y-axis", description="Label for the y-axis.")
    x_units: str = Field("units", description="Units for the x-axis.")
    y_units: str = Field("units", description="Units for the y-axis.")
    title: str = Field("1D Plot", description="Title of the 1D figure.")
    width: int = Field(400, description="Width of the figure in pixels.")
    height: int = Field(350, description="Height of the figure in pixels.")
    plot_name: str = Field("generic_plot", description="Name of the plot type.")
    inactive_alpha: float = Field(1.0, description="Alpha value for inactive lines.")
    active_alpha: float = Field(1.0, description="Alpha value for the active line.")
    color: str = Field(Colors.BLUE.value, description="Color for inactive lines.")
    selection_color: str = Field(
        Colors.BLUE.value, description="Color for the selected/active line."
    )
    multi_line_color: str = Field(
        Colors.BLUE_LIGHT.value, description="Color for multi-line plots."
    )
    nonselection_color: str = Field(
        Colors.ORANGE.value, description="Color for non-selected lines."
    )
    nonselection_alpha: float = Field(
        1.0, description="Alpha value for non-selected lines."
    )
    hover_color: str = Field(
        Colors.ORANGE.value, description="Color for lines on hover."
    )
    hover_alpha: float = Field(1.0, description="Alpha value for lines on hover.")
    x_key: str = Field(
        "x",
        description="Key for the x-axis data in the source."
        " When sending data, this should be the name under which the x data is sent."
        "Example: if x_key = 'omega' => source.data = {'omega': [...], ...}",
    )
    y_key: str = Field(
        "y",
        description="Key for the y-axis data in the source."
        " When sending data, this should be the name under which the y data is sent."
        "Example: if y_key = 'signal' => source.data = {'signal': [...], ...}",
    )
    legend_title: str = Field("Experiments", description="Title for the legend.")
    legend_location: tuple[float, float] | str = Field(
        "top_right", description="Location of the legend."
    )
    legend_click_policy: str = Field("hide", description="Legend click policy.")


# Scaling functions
def get_scaling_exp(axis_or_color_bar: ColorBar | Axis | Sequence[Axis]) -> int:
    """
    The exponent of the scaling an axis or color bar currently displays.

    The scaling is stored in the tick formatter set by
    :func:`scale_axis_or_color_bar`, so it persists with the figure, e.g. when the
    figure is reused for a new measurement.

    Parameters
    ----------
    axis_or_color_bar
        The axis or color bar, or a list of axes such as ``fig.xaxis``, in which case
        the first axis is used.

    Returns
    -------
    :
        The exponent, e.g. 9 for GHz, or 0 if the axis or color bar is not scaled.

    """
    item = (
        axis_or_color_bar
        if isinstance(axis_or_color_bar, ColorBar | Axis)
        else next(iter(axis_or_color_bar), None)
    )
    formatter = getattr(item, "formatter", None)
    if isinstance(formatter, CustomJSTickFormatter):
        return int(formatter.args.get("sfexp", 0))
    return 0


def label_with_scaling_prefix(
    label: str, axis_or_color_bar: ColorBar | Axis | Sequence[Axis]
) -> str:
    """A label with units, e.g. 'Frequency (Hz)', with the SI prefix of the scaling
    the axis or color bar currently displays, e.g. 'Frequency (GHz)'."""
    exponent = get_scaling_exp(axis_or_color_bar)
    return _update_si_prefix(label, SI_PREFIXES[exponent]) if exponent else label


def scale_axis_or_color_bar(
    raw_vals: list[int | float],
    axis_or_color_bar: ColorBar | Axis,
    old_scaling_exp: int,
):
    """Calculate maximum of the data and update scaling when:

    1. A new maximum is less than a single digit number with current scaling
    -> scaling should be lower
    2. A new maximum is a three+ digit number with current scaling
    -> scaling should be higher

    Lower scaling (smaller units) is preferred over higher scaling.
    """
    # validate: must be non-zero and convertable to float
    vals = []
    raw_vals = list(np.asarray(raw_vals).flatten())
    for v in raw_vals:
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(fv) and fv != 0:
            vals.append(abs(fv))
    if not vals:
        return old_scaling_exp

    max_val = max(vals)

    # Values as currently displayed after applying current exponent
    scale = 10.0**old_scaling_exp
    scaled_max = abs(max_val / scale)

    if scaled_max >= 1000.0 or scaled_max < 1.0:
        # find the exponent of the number in base 10, of the value itself rather
        # than of the currently displayed (scaled) value, as the result is absolute
        exp = math.floor(math.log10(max_val))
        # find the largest multiple of 3 that does not exceed it
        new_exp = exp - (exp % 3)
        if old_scaling_exp == new_exp:
            return old_scaling_exp
        _update_scaling(new_exp, axis_or_color_bar)
        return new_exp
    return old_scaling_exp


def _update_si_prefix(label: str, new_prefix: str) -> str:
    """Update prefix for a label with format 'SOMETHING (PREFIX UNITS)'."""
    match = re.search(r"\(([^)]+)\)\s*$", label)

    if not match:
        _logger.warning(f"Label `{label}` must contain units in parentheses")
        _logger.warning("Label prefix will not be changed.")
        return label
    if new_prefix not in SI_PREFIX_TO_POWER:
        _logger.warning(f"Invalid SI prefix: {new_prefix}")
        _logger.warning("Label prefix will not be changed.")
        return label

    unit = match.group(1)

    # If the first character is a known prefix, strip it
    if len(unit) == 1:
        base_unit = unit
    else:
        base_unit = (
            unit[1:] if unit[:1] in SI_PREFIX_TO_POWER and unit[:1] != "" else unit
        )

    new_unit = f"{new_prefix}{base_unit}"
    return label[: match.start(1)] + new_unit + label[match.end(1) :]


def _update_scaling(scaling_factor_exp: int, axis_or_color_bar: ColorBar | Axis):
    """Re-assign axis formatter and axis labels based on data bounds."""

    f = CustomJSTickFormatter(
        args={"sfexp": scaling_factor_exp},
        code="""
        const value = tick;
        if (value === 0) return "0";

        let scaled = value / Math.pow(10, sfexp);
        return parseFloat(scaled.toFixed(5))
        """,
    )
    prefix = SI_PREFIXES[scaling_factor_exp]
    if isinstance(axis_or_color_bar, ColorBar):
        color_bar = axis_or_color_bar
        color_bar.formatter = f
        color_bar.title = _update_si_prefix(str(color_bar.title), prefix)
    else:
        axis = axis_or_color_bar
        axis.formatter = f
        axis.axis_label = _update_si_prefix(str(axis.axis_label), prefix)
