# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Module containing the interpolation analysis abstract base class."""

import matplotlib.pyplot as plt
import xarray as xr

from quantify.analysis import base_analysis as ba
from quantify.data.handling import _to_legacy_dataset
from quantify.visualization import mpl_plotting as qpl
from quantify.visualization.plot_interpolation import interpolate_heatmap


class InterpolationAnalysis2D(ba.BaseAnalysis):
    """
    An analysis class which generates a 2D interpolating plot for each yi variable in
    the dataset.

    For a dataset v2 the variables are the real variables of a legacy dataset that a
    dataset v2 is converted to. A complex channel gives two plots: its real and
    imaginary part, or its magnitude and phase, as its attribute ``real_imag`` says
    (``True`` if it has none). A real channel gives one plot, and so does a channel of
    the protocol ``TriggerCount``, ``Timetag`` or ``ThresholdedAcquisition``.
    ``create_figures`` raises a ``ValueError`` if a channel has other dimensions than
    ``mc_point``.

    The id of a figure is the ``long_name`` of its variable followed by
    ``interpolating``, so two variables with the same ``long_name`` give one figure.
    The coordinates ``x0`` and ``x1`` have to be there.
    """

    def create_figures(self) -> None:
        """Create a 2D interpolating figure for each yi."""
        if not isinstance(self.dataset, xr.Dataset):
            raise TypeError(
                f"self.dataset must be of type xr.Dataset but is {type(self.dataset)}"
            )
        dataset = _to_legacy_dataset(self.dataset)
        for y_variable in dataset.data_vars:
            variable_name = dataset[y_variable].attrs["long_name"]
            unit = dataset[y_variable].units
            fig_id = f"{variable_name} interpolating"

            x_values_0 = dataset["x0"].values
            x_values_1 = dataset["x1"].values
            y_values = dataset[y_variable].values

            fig, ax = plt.subplots()
            # Interpolated 2D heatmap
            extent = (
                min(x_values_0),
                max(x_values_0),
                min(x_values_1),
                max(x_values_1),
            )
            interpolated_datset = interpolate_heatmap(
                x_values_0,
                x_values_1,
                y_values,
                interp_method="linear",
            )
            mappable = ax.imshow(
                interpolated_datset[2],
                extent=extent,
                aspect="auto",
                origin="lower",
            )
            cbar = fig.colorbar(mappable, ax=ax)

            # Scatter plot of measured datapoints
            ax.plot(
                x_values_0,
                x_values_1,
                marker=".",
                linewidth=0.5,
                linestyle="",
                markerfacecolor="red",
                markeredgecolor="red",
                markersize=3,
                c="white",
                alpha=1,
            )

            qpl.set_xlabel(dataset["x0"].attrs["long_name"], dataset["x0"].units, ax)
            qpl.set_ylabel(dataset["x1"].attrs["long_name"], dataset["x1"].units, ax)
            qpl.set_cbarlabel(cbar, variable_name, unit)
            qpl.set_suptitle_from_dataset(
                fig, dataset, f"{variable_name} interpolating analysis:"
            )

            self.figs_mpl[fig_id] = fig  # type: ignore
            self.axs_mpl[fig_id] = ax  # type: ignore
