# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Module containing the optimization analysis abstract base class."""

import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from quantify.analysis import base_analysis as ba
from quantify.data.handling import (
    _settable_names_v2,
    _to_legacy_dataset,
    is_dataset_v2,
)
from quantify.visualization import mpl_plotting as qpl
from quantify.visualization.SI_utilities import (
    adjust_axeslabels_SI,
    format_value_string,
)


def _settables(dataset: xr.Dataset) -> list:
    """
    The coordinates of the settables. A legacy dataset has no other coordinates. A
    dataset v2 can have others, which come from the acquisitions and which are not
    optimized.
    """
    if is_dataset_v2(dataset):
        return _settable_names_v2(dataset)
    return list(dataset.coords)


class OptimizationAnalysis(ba.BaseAnalysis):
    """
    An analysis class which extracts the optimal quantities from an N-dimensional
    interpolating experiment.

    The optimum is searched in ``y0``. For a dataset v2 ``y0`` is the first real
    variable of a legacy dataset that a dataset v2 is converted to: the real part or
    the magnitude of the first channel if it is complex, otherwise the channel itself.
    A dataset v2 does not say which gettable gave a channel, so with several gettables
    ``y0`` can be another channel than in a legacy dataset.
    ``process_data`` raises a ``ValueError`` if a channel has other dimensions than
    ``mc_point``.

    The optimum of ``y0`` is saved under its attribute ``name``. A legacy dataset has
    the name of the gettable there. A dataset v2 has no gettable, so the name is made
    from the channel, for example ``Voltage 0 I`` for a complex channel.
    """

    @property
    def _legacy_dataset(self) -> xr.Dataset:
        """The dataset with the variables ``y0``, ``y1``, ... of a legacy dataset."""
        if not isinstance(self.dataset, xr.Dataset):
            raise TypeError(
                f"self.dataset must be of type xr.Dataset but is {type(self.dataset)}"
            )
        return _to_legacy_dataset(self.dataset)

    # Override the run method so that we can add the new optional arguments
    # pylint: disable=attribute-defined-outside-init, arguments-differ
    def run(self, minimize: bool = True):
        """
        Parameters
        ----------
        minimize
            Boolean which determines whether to report the minimum or the maximum.
            True for minimize.
            False for maximize.

        Returns
        -------
        :class:`~quantify.analysis.optimization_analysis.OptimizationAnalysis`:
            The instance of this analysis.

        """  # NB the return type need to be specified manually to avoid circular import
        self.minimize = minimize
        return super().run()

    def process_data(self) -> None:
        """
        Finds the optimal (minimum or maximum) for y0 and saves the xi and y0
        values in the :code:`quantities_of_interest`.
        """
        dataset = self._legacy_dataset
        text_msg = "Summary\n"

        arg_optimum_function = np.argmin if self.minimize else np.argmax
        optimum_function = np.min if self.minimize else np.max
        optimum_text = "minimum" if self.minimize else "maximum"

        # Go through every y variable and find the optimal point
        y_variable = "y0"

        text_msg += "\n"
        variable_name = dataset[y_variable].attrs["long_name"]
        text_msg += f"{variable_name} {optimum_text}:\n"

        # Find the optimum for each x coordinate
        for x_variable in _settables(dataset):
            optimum = float(
                dataset[x_variable][
                    arg_optimum_function(dataset[y_variable].values)
                ].values
            )

            self.quantities_of_interest[dataset[x_variable].attrs["name"]] = optimum

            text_msg += format_value_string(
                dataset[x_variable].attrs["long_name"],
                optimum,
                end_char="\n",
                unit=dataset[x_variable].units,
            )

        # Find the corresponding optimal y value
        optimum = float(optimum_function(dataset[y_variable].values))

        self.quantities_of_interest[dataset[y_variable].attrs["name"]] = optimum

        text_msg += format_value_string(
            dataset[y_variable].attrs["long_name"],
            optimum,
            end_char="\n",
            unit=dataset[y_variable].units,
        )

        self.quantities_of_interest["plot_msg"] = text_msg

    def create_figures(self) -> None:
        """Plot each of the x variables against each of the y variables."""
        figs, axs = iteration_plots(self._legacy_dataset, self.quantities_of_interest)
        self.figs_mpl.update(figs)  # type: ignore
        self.axs_mpl.update(axs)  # type: ignore


def iteration_plots(dataset, quantities_of_interest):
    """
    For every x and y variable, plot a graph of that variable vs
    the iteration index.
    """
    figs = {}
    axs = {}
    all_variables = [(name, dataset.coords[name]) for name in _settables(dataset)]
    all_variables += list(dataset.data_vars.items())
    for variable, values in all_variables:
        variable_name = dataset[variable].attrs["long_name"]

        fig, ax = plt.subplots()
        fig_id = f"Line plot {variable_name} vs iteration"

        ax.plot(values, marker=".", linewidth="0.5", markersize="4.5")
        adjust_axeslabels_SI(ax)

        qpl.set_ylabel(variable_name, dataset[variable].units, axis=ax)
        qpl.set_xlabel("iteration index", axis=ax)

        qpl.set_suptitle_from_dataset(
            fig, dataset, f"{variable_name} vs iteration number:"
        )

        qpl.plot_textbox(ax, quantities_of_interest["plot_msg"])

        # add the figure and axis to the dicts for saving
        figs[fig_id] = fig
        axs[fig_id] = ax

    return figs, axs
