# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Module containing the MeasurementControl."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Sequence
from functools import reduce
import itertools
from itertools import chain
import logging
import math
from pathlib import Path
import signal
import tempfile
import threading
import time
import types
from typing import (
    TYPE_CHECKING,
    Any,
    Literal,
    Protocol,
    Self,
    TypeVar,
    cast,
)
import warnings

import adaptive
from filelock import FileLock
import numpy as np
from qcodes import validators as vals
from qcodes.instrument import Instrument, InstrumentChannel
from qcodes.parameters import InstrumentRefParameter, ManualParameter
from tqdm.auto import tqdm
import xarray as xr

from quantify.data.experiment import QuantifyExperiment
from quantify.data.handling import (
    DATASET_NAME,
    MC_POINT_DIM,
    _is_uniformly_spaced_array,
    _soft_average,
    batch_points_to_write,
    create_exp_folder,
    grow_dataset,
    grow_dataset_v2,
    index_text_labels_v2,
    initialize_dataset,
    initialize_dataset_v2,
    snapshot,
    trim_dataset,
    trim_dataset_v2,
    write_acquisition_v2,
)
from quantify.measurement.client import MeasurementClient
from quantify.measurement.services.ui_tool import QuantifyUI, UITool
from quantify.measurement.types import Gettable, Settable, is_batched
from quantify.utilities.general import call_if_has_method
from quantify.utilities.instrument_idn import QuantifyIDNMixin

if TYPE_CHECKING:
    from collections.abc import Hashable, Iterable, Sequence

    from numpy.typing import NDArray
    from xarray import Dataset

logger = logging.getLogger(__name__)


# Intended for plotting monitors that run in separate processes
_DATASET_LOCKS_DIR = Path(tempfile.gettempdir())


class MeasurementControl(QuantifyIDNMixin, Instrument):  # pylint: disable=too-many-instance-attributes
    """
    Instrument responsible for controlling the data acquisition loop.

    MeasurementControl (MC) is based on the notion that every experiment consists of
    the following steps:

        1. Set some parameter(s)            (settable_pars)
        2. Measure some other parameter(s)  (gettable_pars)
        3. Store the data.

    Example:

        .. code-block:: python

            meas_ctrl.settables(mw_source1.freq)
            meas_ctrl.setpoints(np.arange(5e9, 5.2e9, 100e3))
            meas_ctrl.gettables(pulsar_QRM.signal)
            dataset = meas_ctrl.run(name="Frequency sweep")


    MC exists to enforce structure on experiments. Enforcing this structure allows:

        - Standardization of data storage.
        - Providing basic real-time visualization.

    MC imposes minimal constraints and allows:

    - Iterative loops, experiments in which setpoints are processed step by step.
    - Batched loops, experiments in which setpoints are processed in batches.
    - Adaptive loops, setpoints are determined based on measured values.

    .. seealso:: :ref:`Measurement Control How-To <howto-measurement-control>`

    Parameters
    ----------
    name
        name of this instrument.

    """

    def __init__(self, name: str) -> None:
        super().__init__(name=name)

        # Parameters are attributes included in logging and which the user can change.

        self.lazy_set = ManualParameter(
            vals=vals.Bool(),
            initial_value=False,
            name="lazy_set",
            instrument=self,
        )
        """If set to ``True``, only set any settable if the setpoint differs
        from the previous setpoint. Note that this parameter is overridden by the
        ``lazy_set`` argument passed to the :meth:`.run` and :meth:`.run_adaptive`
        methods."""

        self.verbose = ManualParameter(
            vals=vals.Bool(),
            initial_value=True,
            instrument=self,
            name="verbose",
        )
        """If set to ``True``, prints to ``std_out`` during experiments."""

        self.on_progress_callback = ManualParameter(
            vals=vals.Callable(),
            instrument=self,
            name="on_progress_callback",
        )
        """A callback to communicate progress. This should be a callable accepting
        floats between 0 and 100 indicating the percentage done."""

        self.instr_plotmon = InstrumentRefParameter(
            vals=vals.MultiType(vals.Strings(), vals.Enum(None)),
            instrument=self,
            name="instr_plotmon",
        )
        """Instrument responsible for live plotting. Can be set to ``None`` to disable
        live plotting."""

        self.metadata_compression = ManualParameter(
            vals=vals.Enum(None, "bz2", "gzip", "lzma"),
            initial_value=None,
            instrument=self,
            name="metadata_compression",
        )
        """Compression algorithm used for saving metadata/snapshot files."""

        self.update_interval = ManualParameter(
            initial_value=0.5,
            vals=vals.Numbers(min_value=0.1),
            instrument=self,
            name="update_interval",
        )
        """Interval for updates during the data acquisition loop, every time more than
        :attr:`.update_interval` time has elapsed when acquiring new data points, data
        is written to file (and the live monitoring detects updated)."""

        # Add experiment_data submodule to allow user to save custom metadata
        experiment_data = InstrumentChannel(self, "experiment_data")
        self.add_submodule("experiment_data", experiment_data)

        self._soft_avg_validator = vals.Ints(1, int(1e8)).validate

        # variables that are set before the start of any experiment.
        self._settable_pars: list[Settable] = []
        """Parameter(s) to be set during the acquisition loop."""
        self._setpoints: list[np.ndarray] = []
        """An (M, N) matrix of N setpoints for M settables."""
        self._setpoints_input: Iterable[np.ndarray] = []
        """The values to loop over in the experiment."""
        self._gettable_pars: list[Gettable] = []
        """Parameter(s) to be get during the acquisition loop."""

        # variables used for book keeping during acquisition loop.
        self._soft_avg = 1
        self._return_dataset_v2 = False
        self._nr_acquired_values = 0
        self._adaptive_acquired_values = 0
        self._is_adaptive_run = False
        self._loop_count = 0
        self._begintime = time.time()
        self._last_upd = time.time()
        self._batch_size_last = None
        self._dataarray_cache: dict[str, Any] | None = None
        # The first point and the number of points of the latest write to a dataset v2.
        # A consumer of live data, like Plotmon, can build its slice of data from it.
        self._last_write: tuple[int, int] | None = None
        # The numbers of the gettables since the start of an adaptive measure() call,
        # which are what the adaptive function gets. None when they are not needed.
        self._latest_numbers: dict[int, list[NDArray]] | None = None

        # variables used for persistence, plotting and data handling
        self._dataset = None
        self._client: MeasurementClient | None = None
        self._exp_folder: Path = None
        self._experiment = None
        self._plotmon_name = ""
        # attributes named as if they are python attributes, e.g. dset.drid_2d == True
        self._plot_info = {
            "grid_2d": False,
            "grid_2d_uniformly_spaced": False,
            "1d_2_settables_uniformly_spaced": False,
        }

        # properly handling KeyboardInterrupts
        self._interrupt_manager = _KeyboardInterruptManager()

        warnings.warn(
            "MeasurementControl processes gettable xarray data into a legacy "
            "historical dataset format. Some structure/metadata can be dropped "
            "during conversion; see debug logs for channel-level details.",
            UserWarning,
            stacklevel=2,
        )

    def __repr__full__(self):
        str_out = super().__repr__() + "\n"

        # hasattr is necessary in case the instrument was closed
        if hasattr(self, "_settable_pars"):
            settable_names = [p.name for p in self._settable_pars]
            str_out += f"    settables: {settable_names}\n"

        if hasattr(self, "_gettable_pars"):
            gettable_names = [p.name for p in self._gettable_pars]
            str_out += f"    gettables: {gettable_names}\n"

        if hasattr(self, "_setpoints_input") and self._setpoints_input is not None:
            input_shapes = [
                np.asarray(points).shape for points in self._setpoints_input
            ]
            str_out += f"    setpoints_grid input shapes: {input_shapes}\n"

        # Report the transposed shape to keep consistency with the UI (self.setpoints).
        if hasattr(self, "_setpoints") and self._setpoints is not None:
            try:
                setpoints_shape = (
                    len(self._setpoints[0]),
                    len(self._setpoints),
                )
            except IndexError:
                setpoints_shape = (0, 0)
            str_out += f"    setpoints shape: {setpoints_shape}\n"

        return str_out

    def __repr__(self) -> str:
        """
        Returns a string containing a summary of this object regarding settables,
        gettables and setpoints.

        Intended, for example, to give a more useful representation in interactive
        shells.
        """
        return self.__repr__full__()

    def show(self) -> None:
        """Print short representation of the object to stdout."""
        print(self.__repr__full__())

    def set_experiment_data(
        self, experiment_data: dict[str, Any], overwrite: bool = True
    ) -> None:
        """
        Populates the experiment_data submodule with experiment_data parameters.

        Parameters
        ----------
        experiment_data:
            Dict specifying the names of the experiment_data parameters and their
            values. Follows the format:

            .. code-block:: python

                {
                    "parameter_name": {
                        "value": 10.2
                        "label": "parameter label"
                        "unit": "Hz"
                    }
                }

        overwrite:
            If True, clear all previously saved experiment_data parameters and save new
            ones.
            If False, keep all previously saved experiment_data parameters and change
            their values if necessary

        """
        if overwrite:
            self.clear_experiment_data()

        for name, parameter in experiment_data.items():
            if name not in self.experiment_data.parameters:
                self.experiment_data.add_parameter(
                    name=name, parameter_class=ManualParameter
                )

            self.experiment_data.parameters[name](parameter.get("value"))
            self.experiment_data.parameters[name].label = parameter.get("label", name)
            self.experiment_data.parameters[name].unit = parameter.get("unit", "")

    def clear_experiment_data(self) -> None:
        """Remove all experiment_data parameters from the experiment_data submodule."""
        self.experiment_data.parameters = {}

    @staticmethod
    def _reshape_data(
        acq_protocol: str, vals: NDArray, real_imag: bool
    ) -> list[NDArray]:
        """Convert an array of complex numbers into two arrays of real numbers."""
        if acq_protocol == "TriggerCount":
            return [vals.real.astype(np.uint64)]
        if acq_protocol == "Timetag":
            return [vals.real.astype(np.float64)]
        if acq_protocol == "ThresholdedAcquisition":
            # Not type-casted. The type will be determined by quantify as it
            # depends on the bin mode.
            return [vals.real]
        if acq_protocol in (
            "Trace",
            "SSBIntegrationComplex",
            "ThresholdedAcquisition",
            "WeightedIntegratedSeparated",
            "NumericalSeparatedWeightedIntegration",
            "NumericalWeightedIntegration",
            "WeightedThresholdedAcquisition",
        ):
            ret_val = []
            if real_imag:
                ret_val.append(vals.real)
                ret_val.append(vals.imag)
                return ret_val
            else:
                ret_val.append(np.abs(vals))
                ret_val.append(np.angle(vals, deg=True))
                return ret_val

        raise NotImplementedError(
            f"Acquisition protocol {acq_protocol} is not supported."
        )

    @classmethod
    def _process_acquired_data(
        cls,
        acquired_data: Dataset,
        batched: bool,
        real_imag: bool,
    ) -> tuple[NDArray[np.float64], ...]:
        """
        Reshapes the data as returned from the gettable into the form
        accepted by the measurement control.

        Parameters
        ----------
        acquired_data
            Data that is returned by gettable.

        batched
            Parameter to distinct iterative and batched experiment.

        real_imag:
            If true, the gettable returns I, Q values. Otherwise, magnitude and phase
        (degrees) are returned.

        Returns
        -------
        :
            A tuple of data, casted to a historical conventions on data format.

        """
        # retrieve the acquisition results

        return_data = []
        # We sort acquisition channels so that the user
        # has control over the order of the return data.
        sorted_acq_channels: list[Hashable] = sorted(acquired_data.data_vars)
        for idx, acq_channel in enumerate(sorted_acq_channels):
            acq_channel_data = acquired_data[acq_channel]
            acq_protocol = acq_channel_data.attrs["acq_protocol"]

            num_dims = len(acq_channel_data.dims)
            if acq_protocol == "Trace" and num_dims != 2:
                raise ValueError(
                    f"Data returned by a gettable for "
                    f"{acq_protocol} acquisition protocol is expected to be an "
                    f"array of complex numbers with with two dimensions: "
                    f"acquisition index and trace index. This is not the case for "
                    f"acquisition channel {acq_channel}, that has data "
                    f"type {acq_channel_data.dtype} and {num_dims} dimensions: "
                    f"{', '.join(str(dim) for dim in acq_channel_data.dims)}."
                )
            if acq_protocol in (
                "SSBIntegrationComplex",
                "WeightedIntegratedSeparated",
                "NumericalSeparatedWeightedIntegration",
                "NumericalWeightedIntegration",
                "ThresholdedAcquisition",
                "WeightedThresholdedAcquisition",
            ) and num_dims not in (1, 2):
                raise ValueError(
                    f"Data returned by an gettable for "
                    f"{acq_protocol} acquisition protocol is expected to be an "
                    f"array of complex numbers with with one or two dimensions: "
                    f"acquisition index and optionally repetition index. This is not "
                    f"the case for acquisition channel {acq_channel}, that has data "
                    f"type {acq_channel_data.dtype} and {num_dims} dimensions: "
                    f"{', '.join(str(dim) for dim in acq_channel_data.dims)}."
                )
            if acq_protocol == "Trace" and acq_channel_data.shape[0] != 1:
                raise ValueError(
                    "Trace acquisition protocol with several acquisitions on the "
                    "same acquisition channel is not supported by "
                    "a ScheduleGettable"
                )
            if acq_protocol not in (
                "TriggerCount",
                "Timetag",
                "Trace",
                "SSBIntegrationComplex",
                "WeightedIntegratedSeparated",
                "NumericalSeparatedWeightedIntegration",
                "NumericalWeightedIntegration",
                "ThresholdedAcquisition",
                "WeightedThresholdedAcquisition",
            ):
                raise ValueError(f"ScheduleGettable does not support {acq_protocol}.")

            dropped_information = []

            vals = acq_channel_data.to_numpy().reshape((-1,))

            if (
                acq_protocol
                in (
                    "TriggerCount",
                    "Timetag",
                    "ThresholdedAcquisition",
                )
                and np.iscomplexobj(vals)
                and np.any(np.imag(vals) != 0)
            ):
                dropped_information.append(
                    "imaginary component is discarded for this acquisition protocol"
                )

            if acq_protocol == "TriggerCount":
                real_vals = np.real(vals)
                if np.any(real_vals < 0) or np.any(real_vals % 1 != 0):
                    dropped_information.append(
                        "values are cast to uint64; negative or non-integer values "
                        "may be truncated or overflow"
                    )

            if dropped_information:
                logger.warning(
                    "Converting acquisition data to historical MeasurementControl "
                    "format drops information for acquisition channel "
                    "'%s' (%s): %s.",
                    acq_channel,
                    acq_protocol,
                    "; ".join(dropped_information),
                )

            if not batched and len(vals) != 1:
                raise ValueError(
                    f"For iterative mode, only one value is expected for each "
                    f"acquisition channel. Got {len(vals)} values for acquisition "
                    f"channel '{acq_channel}' instead."
                )
            return_data.extend(cls._reshape_data(acq_protocol, vals, real_imag))

        logger.debug(f"Returning {len(return_data)} values.")
        return tuple(return_data)

    ############################################
    # Methods used to control the measurements #
    ############################################

    def _reset(self, save_data=True) -> None:
        """Resets all experiment specific variables for a new run."""
        self._nr_acquired_values = 0
        self._adaptive_acquired_values = 0
        self._is_adaptive_run = False
        self._loop_count = 0
        self._begintime = time.time()
        self._batch_size_last = None
        self._save_data = save_data
        self._dataarray_cache = None
        self._last_write = None
        self._latest_numbers = None

    def _set_return_dataset_v2(self, return_dataset_v2: bool) -> None:
        """
        Validates and stores the dataset format requested for the next run.

        A subclass that cannot return dataset v2 raises here, before anything is
        created, so that a rejected call leaves the instance unchanged.
        """
        self._return_dataset_v2 = return_dataset_v2

    def _warn_if_live_plotting_is_unsupported(self) -> None:
        """Warns that the old plotmon instrument gets no data from a dataset v2 run."""
        if not self._return_dataset_v2 or not self.instr_plotmon():
            return
        warnings.warn(
            "Live plotting with instr_plotmon does not support dataset v2, so no data "
            "is sent to it during this run. Use attach_plotmon for live plots of "
            "dataset v2. The saved dataset is not affected.",
            UserWarning,
            stacklevel=3,  # The caller of run() or run_adaptive()
        )

    def _clear_plot_info(self) -> None:
        """
        Clears the plot info, which describes the setpoints.

        New setpoints clear the plot info, because the plot info of the old setpoints
        does not hold for the new setpoints. A run does not clear the plot info,
        because the setpoints stay after a run.
        """
        self._plot_info = {
            "grid_2d": False,
            "grid_2d_uniformly_spaced": False,
            "1d_2_settables_uniformly_spaced": False,
        }

    def _reset_post(self) -> None:
        """Cleans up after `.run()`."""
        # Make sure tqdm progress bar attribute is closed and removed if mc is
        # interrupted and shot down gracefully
        if self.verbose() and hasattr(self, "pbar"):
            self.pbar.close()
            del self.pbar

    def _make_empty_dataset(self, name: str) -> xr.Dataset:
        """Initializes the empty dataset, in the format that the run returns."""
        if self._return_dataset_v2:
            # The plot info cannot be a nested dict, so it is flat.
            return initialize_dataset_v2(
                self._settable_pars,
                self._setpoints,
                experiment_attrs={"name": name, **self._plot_info},
            )
        dataset = initialize_dataset(
            self._settable_pars, self._setpoints, self._gettable_pars
        )
        dataset.attrs["name"] = name
        # cannot add it as a separate (nested) dict so make it flat.
        dataset.attrs.update(self._plot_info)
        return dataset

    def _init(self, name) -> None:
        """Initializes MC, such as creating the Dataset, experiment folder and such."""
        # needs to be calculated here because we need the settables' `.batched`
        if self._setpoints is None:
            self._setpoints = grid_setpoints(self._setpoints_input, self._settable_pars)

        # initialize an empty dataset
        self._dataset = self._make_empty_dataset(name)

        tuid = self._dataset.attrs["tuid"]

        self._experiment = QuantifyExperiment(tuid=tuid)
        if self._save_data:
            self._exp_folder = Path(create_exp_folder(tuid=tuid, name=name))
            self._safe_write_dataset()  # Write the empty dataset

            snap = snapshot(update=False, clean=True)  # Save a snapshot of all
            self._experiment.save_snapshot(
                snap, compression=self.metadata_compression()
            )
        else:
            self._exp_folder = None

        if self.instr_plotmon() and not self._return_dataset_v2:
            # Tell plotmon to start monitoring the new dataset
            self.instr_plotmon.get_instr().update(tuid=tuid)

    def run(
        self,
        name: str = "",
        soft_avg: int = 1,
        lazy_set: bool | None = None,
        save_data: bool = True,
        *,
        return_dataset_v2: bool = False,
    ) -> xr.Dataset:
        """
        Starts a data acquisition loop.

        Parameters
        ----------
        name
            Name of the measurement. It is included in the name of the data files.
        soft_avg
            Number of software averages to be performed by the measurement control.
            E.g. if `soft_avg=3` the full dataset will be measured 3 times and the
            measured values will be averaged element-wise, the averaged dataset is then
            returned.
        lazy_set
            If ``True`` and a setpoint equals the previous setpoint, the ``.set`` method
            of the settable will not be called for that iteration.
            If this argument is ``None``, the ``.lazy_set()`` ManualParameter is used
            instead (which by default is ``False``).

            .. warning:: This feature is not available yet when running in batched mode.
        save_data
            If ``True`` that the measurement data is stored.
        return_dataset_v2
            If ``True``, return the dataset in the v2 format: the settables are the
            coordinates ``x0``, ``x1``, ... along the dimension ``mc_point``, and every
            acquisition channel is a data variable that keeps its complex values and
            its attributes. Its name is kept too, except that an integer name such as
            ``0`` becomes the text ``"0"``, with the original in the attribute
            ``acq_channel`` (see
            :func:`~quantify.data.handling.write_acquisition_v2`). Every gettable has
            to return its acquisition as an :class:`xarray.Dataset`, for example a
            :class:`~quantify.gettables.ScheduleGettable` that was made with
            ``return_xarray=True``. A text coordinate (a label such as ``quadrature``)
            is stored once and can be selected with ``sel``. The live plots of
            :meth:`attach_plotmon` show this format, but the old ``instr_plotmon``
            gets no data from it. The default ``False`` returns the legacy dataset
            format.

        """
        self._set_return_dataset_v2(return_dataset_v2)
        self._warn_if_live_plotting_is_unsupported()
        with self._interrupt_manager:
            lazy_set = lazy_set if lazy_set is not None else self.lazy_set()
            self._soft_avg_validator(soft_avg)  # validate first
            self._soft_avg = soft_avg
            self._reset(save_data=save_data)
            self._init(name)

            self._prepare_settables()

            try:
                if self._get_is_batched():
                    if self.verbose():
                        print("Starting batched measurement...")
                    self._run_batched()
                else:
                    if self.verbose():
                        print("Starting iterative measurement...")
                    self._run_iterative(lazy_set)
            except KeyboardInterrupt:
                print("\nInterrupt signaled, exiting gracefully...")

            if self._save_data:
                self._safe_write_dataset()  # Wrap up experiment and store data
            self._finish()
            self._reset_post()

        return self._dataset_to_return()

    def run_adaptive(
        self,
        name,
        params,
        lazy_set: bool | None = None,
        return_all_gettables: bool = False,
        verbose_batched: bool = False,
        *,
        return_dataset_v2: bool = False,
    ) -> xr.Dataset:
        """
        Starts a data acquisition loop using an adaptive function.

        .. warning ::
            The functionality of this mode can be complex - it is recommended to read
            the relevant long form documentation.

        Parameters
        ----------
        name
            Name of the measurement. This name is included in the name of the data
            files.
        params
            Key value parameters describe the adaptive function to use, and any further
            parameters for that function.
        lazy_set
            If ``True`` and a setpoint equals the previous setpoint, the ``.set`` method
            of the settable will not be called for that iteration.
            If this argument is ``None``, the ``.lazy_set()`` ManualParameter is used
            instead (which by default is ``False``).
        return_all_gettables
            If ``True``, all data variables are returned for each adaptive function
            evaluation. If ``False``, only the first data variable (``y0``) will be
            returned instead.
        verbose_batched
            If ``True``, prints the update messages of of each batched experiment. Since
            this can pollute the output, it is recommended to keep this ``False``.
        return_dataset_v2
            If ``True``, return the dataset in the v2 format, as described for
            :meth:`.run`. The adaptive function still gets the same numbers as with
            the legacy dataset, converted from the acquisitions of the gettables, so it
            can only measure what an adaptive run with the legacy dataset can measure.
            The default ``False`` returns the legacy dataset format.

        """
        self._set_return_dataset_v2(return_dataset_v2)
        self._warn_if_live_plotting_is_unsupported()
        lazy_set = lazy_set if lazy_set is not None else self.lazy_set()

        def measure(vec) -> float | NDArray[np.floating]:
            """
            This function executes the measurement and is passed to the adaptive
            function (often a minimization algorithm) to be evaluated many times.

            Although the measure function acquires (and stores) all gettable parameters,
            only the values of the first gettable are returned to match the function
            signature for a valid measurement function.

            The returned data type depends on the mode of the measurement:
            - Scalar for iterative mode
            - 1D array for batched mode, one value per setpoint

            ``vec`` is either:

            - A scalar, in case of 1D iterative optimization (the most regular use case)
            - A 1D array, in case of ND iterative optimization (the same as above, but
              with multiple settables)
            - A 1D array, in case of 1D batched optimization
            - A 2D array, in case of multi-dimensional optimization. In this case, the
              for axis represents the settables, and the second axis represents the
              setpoints.
            """
            if self._dataset is None:
                raise ValueError("Dataset must be initialized before adaptive loop.")
            is_batched = self._get_is_batched()
            nr_settables = len(self._settable_pars)
            if np.isscalar(vec):
                # 1D sweep of iterable settable return a single value, wrap in a list
                vec = [vec]
            elif is_batched and np.ndim(vec) == 1 and nr_settables == 1:
                # 1D sweep of batched settable returns a single vector. Turn into a 2D
                # array of shape (Nsettables, Nsetpoints)
                vec = [vec]
            elif is_batched and np.ndim(vec) == 2:
                if len(vec) != nr_settables:
                    # Batched mode optimization requires (Nsettables, Nsetpoints) shape,
                    # so we raise an exception if this is the case. Else, just pass
                    raise ValueError(
                        "Batched mode `run_adaptive` requires the length of the "
                        f"setpoints ({len(vec)}) to equal the number of settables "
                        f"({nr_settables})."
                    )
            elif not is_batched and np.ndim(vec) == 1 and nr_settables > 1:
                # Single vector of one setpoint per iterable (iterative ND optimization)
                # No need to change shape
                pass
            elif np.ndim(vec) > 2:
                raise ValueError("Expect vector of points to be at most dim 2")
            else:
                raise ValueError(
                    "The setpoints must be a scalar, a 1D array or a 2D array."
                    f"but got {np.ndim(vec)} dimensions instead."
                )

            # The determine the indices for this new set of datapoints.
            required_new_points = np.shape(vec)[1] if is_batched else 1
            batch_index_start = self._adaptive_acquired_values
            batch_index_end = batch_index_start + required_new_points

            # Grow dataset until it fits all new datapoints
            self._grow_dataset_until_it_fits(batch_index_end)

            # With dataset v2, the numbers for the adaptive function are collected from
            # the acquisitions of this call
            self._latest_numbers = {} if self._return_dataset_v2 else None

            # Run the requested data point(s)
            if is_batched:
                # Reset the number of acquired value for this subrun
                self._nr_acquired_values = 0

                # Run the experiment in batched mode. Setting _setpoints is required to
                # make them accessible in self._run_batched()
                self._setpoints = vec  # pyright: ignore
                if self._return_dataset_v2:
                    # The points of a dataset v2 are readable as soon as they are
                    # written, so their setpoints have to be there before.
                    self._store_batched_setpoints(
                        vec, batch_index_start, batch_index_end
                    )
                self._run_batched(batch_index_start, verbose=verbose_batched)

                # Update the setpoints in the dataset. self._iterative_set_and_get does
                # this already for iterative mode, but self._run_batched does not, so we
                # need to do it here
                self._store_batched_setpoints(vec, batch_index_start, batch_index_end)
            else:
                # Iterative measurement
                self._iterative_set_and_get(vec, batch_index_start, lazy_set)

            # Count the points before the update, because the update reads the counter
            self._adaptive_acquired_values += required_new_points
            self._update(".")
            self._interrupt_manager.raise_if_interrupted()

            if self._return_dataset_v2:
                return self._adaptive_values_v2(
                    return_all=return_all_gettables, is_batched=is_batched
                )
            # Select the data corresponding to these last setpoints
            ret = self._dataset.isel(dim_0=slice(batch_index_start, batch_index_end))
            return reshape_adaptive_measure_return(
                ret, return_all=return_all_gettables, is_batched=is_batched
            )

        def subroutine() -> None:
            self._prepare_settables()
            self._prepare_gettables()

            adaptive_function = params.get("adaptive_function")
            af_pars_copy = dict(params)

            # if the adaptive function is part of the python adaptive library
            if isinstance(adaptive_function, type) and issubclass(
                adaptive_function, adaptive.learner.BaseLearner
            ):
                goal = af_pars_copy["goal"]
                unusued_pars = ["adaptive_function", "goal"]
                for unusued_par in unusued_pars:
                    af_pars_copy.pop(unusued_par, None)
                learner = adaptive_function(measure, **af_pars_copy)
                adaptive.runner.simple(learner, goal)

            # any object that is callable
            elif callable(adaptive_function):
                unused_pars = ["adaptive_function"]
                for unused_par in unused_pars:
                    af_pars_copy.pop(unused_par, None)
                adaptive_function(measure, **af_pars_copy)
            else:
                raise TypeError(
                    "The adaptive_function must either be a BaseLearner subclass,"
                    + " or be callable."
                )

        with self._interrupt_manager:
            self._reset()
            self._is_adaptive_run = True
            self.setpoints(
                np.zeros((64, len(self._settable_pars)))
            )  # block out some space in the dataset
            # The zero placeholder looks uniform, adaptive sampling never is.
            self._plot_info["1d_2_settables_uniformly_spaced"] = False
            self._init(name)

            try:
                if self.verbose():
                    print("Running adaptively...")
                subroutine()
            except KeyboardInterrupt:
                print("\nInterrupt signaled, exiting gracefully...")

            self._finish()
            self._dataset = self._trim_adaptive_dataset()
            self._safe_write_dataset()  # Wrap up experiment and store data

        return self._dataset_to_return()

    def _dataset_to_return(self) -> xr.Dataset:
        """Gives the dataset that a run returns.

        A dataset v2 gets the index of its text labels, so that ``sel`` works on them.
        The saved file has no index.
        """
        if self._return_dataset_v2:
            return index_text_labels_v2(self._dataset)
        return self._dataset

    def _run_iterative(self, lazy_set: bool = False) -> None:
        while self._get_fracdone() < 1.0:
            self._prepare_gettables()

            self._dataarray_cache = {}
            for idx in range(len(self._setpoints[0])):
                self._iterative_set_and_get(
                    [spt[idx] for spt in self._setpoints],
                    self._curr_setpoint_idx(),
                    lazy_set,
                )
                self._nr_acquired_values += 1
                self._update()
                self._interrupt_manager.raise_if_interrupted()
            self._dataarray_cache = None
            self._loop_count += 1

    def _run_batched(
        self, gettable_index_offset: int = 0, verbose: bool | None = None
    ) -> None:  # pylint: disable=too-many-locals
        batch_size = self._get_batch_size()
        where_batched = self._get_where_batched()
        where_iterative = self._get_where_iterative()
        batched_settables = self._get_batched_settables()
        iterative_settables = self._get_iterative_settables()

        verbose = self.verbose() if verbose is None else verbose

        if verbose:
            print(
                "Iterative settable(s) [outer loop(s)]:\n\t",
                ", ".join(par.name for par in iterative_settables) or "--- (None) ---",
                "\nBatched settable(s):\n\t",
                ", ".join(par.name for par in batched_settables),
                f"\nBatch size limit: {batch_size:d}\n",
            )
        while self._get_fracdone() < 1.0:
            setpoint_idx = self._curr_setpoint_idx()
            self._batch_size_last = batch_size
            slice_len = setpoint_idx + self._batch_size_last
            for i, spar in enumerate(iterative_settables):
                # Here ensure that all setpoints of each iterative settable are the same
                # within each batch
                val, iterator = next(
                    itertools.groupby(
                        self._setpoints[where_iterative[i]][setpoint_idx:slice_len]
                    )
                )
                spar.set(val)
                # We also determine the size of each next batch
                self._batch_size_last = min(self._batch_size_last, len(tuple(iterator)))

            slice_len = setpoint_idx + self._batch_size_last
            for i, spar in enumerate(batched_settables):
                pnts = self._setpoints[where_batched[i]][setpoint_idx:slice_len]
                spar.set(pnts)
            # Update for `print_progress`
            self._batch_size_last = min(self._batch_size_last, len(pnts))

            self._prepare_gettables()

            if self._return_dataset_v2:
                self._acquire_batch_v2(
                    setpoint_idx + gettable_index_offset, int(self._batch_size_last)
                )
                self._update(verbose=verbose)
                self._interrupt_manager.raise_if_interrupted()
                continue

            y_off = 0
            for gpar in self._gettable_pars:
                new_data_raw = gpar.get()  # return xarray dataset
                if isinstance(new_data_raw, xr.Dataset):
                    batched = gpar.batched
                    real_imag = gpar.real_imag

                    new_data = self._process_acquired_data(
                        new_data_raw, batched, real_imag
                    )  # can return (N, M)
                else:
                    new_data = new_data_raw

                # if we get a simple array, shape it to (1, M)
                if len(np.shape(new_data)) == 1:
                    new_data = new_data.reshape(1, (len(new_data)))

                for row in new_data:
                    yi_name = f"y{y_off}"
                    slice_start = setpoint_idx + gettable_index_offset
                    slice_len = slice_start + len(row)  # the slice we will be updating
                    old_vals = self._dataset[yi_name].values[slice_start:slice_len]
                    old_vals[np.isnan(old_vals)] = (
                        0  # will be full of NaNs on the first iteration, change to 0
                    )
                    self._dataset[yi_name].values[slice_start:slice_len] = (
                        self._build_data(row, old_vals)
                    )
                    y_off += 1

            self._nr_acquired_values += np.shape(new_data)[1]
            self._update(verbose=verbose)
            self._interrupt_manager.raise_if_interrupted()

    def _build_data(self, new_data, old_data):
        if self._soft_avg == 1:
            return old_data + new_data

        return (new_data + old_data * self._loop_count) / (1 + self._loop_count)

    def _iterative_set_and_get(
        self,
        setpoints: np.ndarray | list[np.number | float | int],
        idx: int,
        lazy_set: bool = False,
    ) -> None:
        """
        Processes one row of setpoints. Sets all settables, gets all gettables, encodes
        new data in dataset.

        If lazy_set==True and any setpoint equals the corresponding previous setpoint,
        that setpoint is not set in its corresponding settable.

        .. note ::

            Note: some lines in this function are redundant depending on mode (sweep vs
            adaptive). Specifically:

                - in sweep, the x dimensions are already filled
                - in adaptive, soft_avg is always 1
        """
        assert self._dataset is not None

        # set all individual setparams
        for setpar_idx, (spar, spt) in enumerate(zip(self._settable_pars, setpoints)):
            xi_name = f"x{setpar_idx}"
            if self._dataarray_cache is None:
                xi_dataarray_values = self._dataset[xi_name].values
            else:
                if xi_name not in self._dataarray_cache:
                    self._dataarray_cache[xi_name] = self._dataset[xi_name].values
                xi_dataarray_values = self._dataarray_cache[xi_name]
            xi_dataarray_values[idx] = spt
            prev_spt = xi_dataarray_values[idx - 1] if idx else None
            # if lazy_set==True and the setpoint equals the previous setpoint, do not
            # set the setpoint.
            if not (lazy_set and spt == prev_spt):
                spar.set(spt)

        if self._return_dataset_v2:
            acquisitions = [gpar.get() for gpar in self._gettable_pars]
            self._write_acquisitions_v2(acquisitions, idx, 1, batched=False)
            return

        # get all data points
        y_offset = 0
        for gpar in self._gettable_pars:
            new_data_raw = gpar.get()  # return xarray dataset
            if isinstance(new_data_raw, xr.Dataset):
                batched = gpar.batched
                real_imag = gpar.real_imag

                new_data = self._process_acquired_data(
                    new_data_raw, batched, real_imag
                )  # can return (N, M)
            else:
                new_data = new_data_raw

            # if the gettable returned a float, cast to list
            if np.isscalar(new_data):
                new_data = [new_data]
            # iterate through the data list, each element is different y for these
            # x coordinates
            for val in new_data:
                yi_name = f"y{y_offset}"
                if self._dataarray_cache is None:
                    yi_dataarray_values = self._dataset[yi_name].values
                else:
                    if yi_name not in self._dataarray_cache:
                        self._dataarray_cache[yi_name] = self._dataset[yi_name].values
                    yi_dataarray_values = self._dataarray_cache[yi_name]
                old_val = yi_dataarray_values[idx]
                if self._soft_avg == 1 or np.isnan(old_val):
                    if isinstance(val, np.ndarray) and val.size == 1:
                        # This branch avoids usage of deprecated code
                        yi_dataarray_values[idx] = val.item()
                    else:
                        # This is deprecated if val is an np.ndarray with ndim > 0
                        yi_dataarray_values[idx] = val
                else:
                    averaged = (val + old_val * self._loop_count) / (
                        1 + self._loop_count
                    )
                    yi_dataarray_values[idx] = averaged
                y_offset += 1

    def _points_left_in_group(self, first_point: int) -> int:
        """Counts the setpoints from ``first_point`` that keep the iterative values.

        These are the consecutive setpoints in which every iterative settable keeps
        the setpoint value that it has at ``first_point``. A batch never goes beyond
        this group, because the iterative settables are set once for the batch. The
        count goes over the rest of the setpoints, not only over one batch. Without
        an iterative settable, the group is the rest of the sweep.
        """
        n_setpoints = len(self._setpoints[0])
        group_end = n_setpoints
        for index in self._get_where_iterative():
            values = np.asarray(self._setpoints[index])[first_point:]
            changes = np.flatnonzero(values != values[0])
            if changes.size:
                group_end = min(group_end, first_point + int(changes[0]))
        return group_end - first_point

    def _acquire_batch_v2(self, first_point: int, n_points: int) -> None:
        """Gets the acquisitions of one batch and writes them into the dataset v2.

        A sweep run accepts more values than the batch has points, as far as they fit
        the points left in the group of the iterative settables. An adaptive run asks
        the adaptive function for exactly the points of the batch.
        """
        acquisitions = [gpar.get() for gpar in self._gettable_pars]
        if self._is_adaptive_run:
            n_written = n_points
        else:
            n_written = batch_points_to_write(
                self._dataset,
                acquisitions,
                first_point,
                n_points,
                self._points_left_in_group(first_point),
            )
        self._write_acquisitions_v2(
            acquisitions,
            first_point,
            n_written,
            batched=True,
            group_by_tags=not self._is_adaptive_run,
        )
        self._nr_acquired_values += n_written

    def _write_acquisitions_v2(
        self,
        acquisitions: list[xr.Dataset],
        first_point: int,
        n_points: int,
        *,
        batched: bool,
        group_by_tags: bool = True,
    ) -> None:
        """Writes the acquisitions of all gettables into the dataset v2."""
        assert self._dataset is not None
        self._dataset = write_acquisition_v2(
            self._dataset,
            [
                _with_real_imag(acquisition, gettable)
                for acquisition, gettable in zip(
                    acquisitions, self._gettable_pars, strict=True
                )
            ],
            first_point,
            n_points,
            batched=batched,
            loop_count=self._loop_count,
            group_by_tags=group_by_tags,
        )
        self._last_write = (first_point, n_points)
        if self._latest_numbers is not None:
            numbers = self._numbers_of_acquisitions(acquisitions)
            earlier = self._latest_numbers.get(first_point)
            if earlier is not None:
                # The same points in a later soft average loop: average like the
                # legacy dataset does.
                numbers = [
                    _soft_average(old, new, self._loop_count)
                    for old, new in zip(earlier, numbers, strict=True)
                ]
            self._latest_numbers[first_point] = numbers

    def _numbers_of_acquisitions(self, acquisitions: list[xr.Dataset]) -> list[NDArray]:
        """Converts the acquisitions to the numbers that the legacy dataset holds."""
        numbers: list[NDArray] = []
        for gettable, acquisition in zip(
            self._gettable_pars, acquisitions, strict=True
        ):
            numbers.extend(
                self._process_acquired_data(
                    acquisition, gettable.batched, gettable.real_imag
                )
            )
        return numbers

    def _store_batched_setpoints(self, vec, first_point: int, stop: int) -> None:
        """Writes the setpoints of a batch of an adaptive run into the dataset."""
        for i, setpoints in enumerate(vec):
            self._dataset[f"x{i}"].values[first_point:stop] = setpoints

    def _grow_dataset_until_it_fits(self, n_points: int) -> None:
        """Doubles the size of the dataset until it has room for ``n_points`` points."""
        assert self._dataset is not None
        if self._return_dataset_v2:
            point_dim, grow = MC_POINT_DIM, grow_dataset_v2
        else:
            point_dim, grow = "dim_0", grow_dataset
        while self._dataset.sizes[point_dim] < n_points:
            self._dataset = grow(self._dataset)

    def _trim_adaptive_dataset(self) -> xr.Dataset:
        """Trims the dataset of an adaptive run to the points that were measured."""
        assert self._dataset is not None
        if self._return_dataset_v2:
            # The points are written one after the other, so the last write ends at
            # the number of points that were written, also in an interrupted run.
            n_written = 0 if self._last_write is None else sum(self._last_write)
            return trim_dataset_v2(self._dataset, n_written)
        return trim_dataset(self._dataset)

    def _adaptive_values_v2(
        self, *, return_all: bool, is_batched: bool
    ) -> float | NDArray[np.floating]:
        """
        Gives the adaptive function the numbers of the latest ``measure`` call.

        These are the numbers that the legacy dataset would hold: the acquisitions are
        converted with :meth:`_process_acquired_data`, so an adaptive run can only
        measure what an adaptive run with the legacy dataset can measure.
        """
        if self._latest_numbers is None:
            raise RuntimeError(
                "The numbers of the latest measure() call were not collected."
            )
        # One legacy variable y0, y1, ... for each converted array, over all batches.
        # The legacy dataset holds float64, also for the unsigned integers that a
        # TriggerCount gives, which would wrap around in a subtraction.
        legacy_view = xr.Dataset(
            {
                f"y{idx}": ("dim_0", np.concatenate(chunks).astype(np.float64))
                for idx, chunks in enumerate(
                    zip(*self._latest_numbers.values(), strict=True)
                )
            }
        )
        return reshape_adaptive_measure_return(
            legacy_view, return_all=return_all, is_batched=is_batched
        )

    ############################################
    # Methods used to control the measurements #
    ############################################

    def _update(  # pylint: disable=method-hidden
        self, print_message: str | None = None, verbose: bool | None = None
    ) -> None:
        """Do any updates to/from external systems, such as saving, plotting, etc."""
        update = (
            time.time() - self._last_upd > self.update_interval()
            or self._nr_acquired_values == self._get_max_setpoints()
        )
        if update:
            self.print_progress(print_message, verbose=verbose)

            if self._save_data:
                self._safe_write_dataset()

            self._last_upd = time.time()

    def _prepare_gettables(self) -> None:
        """Call prepare() on the Gettable, if prepare() exists."""
        for getpar in self._gettable_pars:
            call_if_has_method(getpar, "prepare")

    def _prepare_settables(self) -> None:
        """Call prepare() on all Settable, if prepare() exists."""
        for setpar in self._settable_pars:
            call_if_has_method(setpar, "prepare")

    def _finish(self) -> None:
        """Call finish() on all Settables and Gettables, if finish() exists."""
        for par in self._gettable_pars + self._settable_pars:
            call_if_has_method(par, "finish")

    def _get_batched_mask(self):
        return tuple(is_batched(spar) for spar in self._settable_pars)

    def _get_where_batched(self):
        # Indices to select correct entries in results data
        return np.where(self._get_batched_mask())[0]

    def _get_where_iterative(self):
        return np.where(tuple(not m for m in self._get_batched_mask()))[0]

    def _get_iterative_settables(self):
        return tuple(spar for spar in self._settable_pars if not is_batched(spar))

    def _get_batched_settables(self):
        return tuple(spar for spar in self._settable_pars if is_batched(spar))

    def _get_batch_size(self):
        # np.inf is not supported by the JSON schema, but we keep the code robust
        min_with_inf = min(
            getattr(par, "batch_size", np.inf)
            for par in chain.from_iterable((self._settable_pars, self._gettable_pars))
        )
        return min(min_with_inf, len(self._setpoints[0]))

    def _get_is_batched(self) -> bool:
        if any(
            is_batched(gpar) for gpar in chain(self._gettable_pars, self._settable_pars)
        ):
            if not all(is_batched(gpar) for gpar in self._gettable_pars):
                raise RuntimeError(
                    "Control mismatch; all Gettables must have batched Control Mode, "
                    "i.e. all gettables must have `.batched=True`."
                )
            if not any(is_batched(spar) for spar in self._settable_pars):
                raise RuntimeError(
                    "Control mismatch; At least one settable must have "
                    "`settable.batched=True`, if the gettables are batched."
                )
            return True

        return False

    def _get_max_setpoints(self) -> int:
        """The total number of setpoints to examine."""
        try:
            return len(self._setpoints[0]) * self._soft_avg
        except IndexError:
            return 0

    def _curr_setpoint_idx(self) -> int:
        """
        Current position through the sweep.

        Returns
        -------
        int
            setpoint_idx

        """
        acquired = self._nr_acquired_values
        setpoint_idx = acquired % len(self._setpoints[0])
        self._loop_count = acquired // len(self._setpoints[0])
        return setpoint_idx

    def _get_fracdone(self) -> float:
        """Returns the fraction of the experiment that is completed."""
        return self._nr_acquired_values / self._get_max_setpoints()

    def print_progress(
        self, progress_message: str | None = None, verbose: bool | None = None
    ) -> None:
        """
        Prints the provided `progress_messages` or displays tqdm progress bar; and calls
        the callback specified by `on_progress_callback`.

        NB: if called with no progress message (progress bar is used),
            `self.pbar` attribute should be closed and removed.

        Printing and progress bar display can be suppressed with `.verbose(False)`.
        """
        # There are no points initialized, progress does not make sense
        if self._get_max_setpoints() == 0:
            raise ValueError("No setpoints available, progress cannot be defined")

        verbose = self.verbose() if verbose is None else verbose

        # by checking if `progress_message` is None we make sure we change print
        # behavior for adaptive run
        if verbose and not hasattr(self, "pbar") and progress_message is None:
            # when you use `unit` instead of `postfix` it removes unintended comma
            # see https://github.com/tqdm/tqdm/issues/712
            custom_bar_format = "{l_bar}{bar} [ elapsed time: {elapsed} | time left: {remaining} ] {unit}"  # noqa: E501
            self.pbar = tqdm(total=100, desc="Completed", bar_format=custom_bar_format)

        progress_percent = self._get_fracdone() * 100

        if verbose and progress_message is None:
            progress_diff = math.floor(progress_percent) - self.pbar.n
            if self._batch_size_last is not None:
                self.pbar.unit = f" last batch size: {self._batch_size_last}"
            else:
                # if no unit attribute provided `custom_bar_format` breaks with extra
                # `it` output
                self.pbar.unit = ""
            self.pbar.update(progress_diff)

        if verbose and hasattr(self, "pbar") and math.floor(progress_percent) >= 100:
            self.pbar.close()
            del self.pbar

        if self.on_progress_callback() is not None:
            self.on_progress_callback()(progress_percent)

        if verbose and progress_message is not None:
            print(progress_message, end="")

    def _safe_write_dataset(self) -> None:
        """
        Uses a lock when writing the file to stay safe for multiprocessing.
        Locking files are written into a temporary dir to avoid polluting
        the experiment container.
        """
        # Multiprocess safe
        lockfile = (
            _DATASET_LOCKS_DIR / f"{self._dataset.attrs['tuid']}-{DATASET_NAME}.lock"
        )
        with FileLock(lockfile, 5):
            self._experiment.write_dataset(self._dataset)

    ####################################
    # Non-parameter get/set functions  #
    ####################################

    def settables(self, settable_pars) -> None:
        """
        Define the settable parameters for the acquisition loop.

        The :class:`.Settable` helper class defines the
        requirements for a Settable object.

        Parameters
        ----------
        settable_pars
            parameter(s) to be set during the acquisition loop, accepts a list or tuple
            of multiple Settable objects or a single Settable object.

        """
        # for native nD compatibility we treat this like a list of settables.
        if not isinstance(settable_pars, list | tuple):
            settable_pars = [settable_pars]

        self._settable_pars = []
        for settable in settable_pars:
            self._settable_pars.append(Settable(settable))

    def setpoints(self, setpoints: np.ndarray) -> None:
        """
        Set setpoints that determine values to be set in acquisition loop.

        .. tip::

            Use :func:`~numpy.column_stack` to reshape multiple
            1D arrays when setting multiple settables.

        Parameters
        ----------
        setpoints :
            An array that defines the values to loop over in the experiment.
            The shape of the array has to be either (N,) or (N,1) for a 1D loop;
            or (N, M) in the case of an MD loop.

        """
        is_uniform = False
        if len(np.shape(setpoints)) == 1:
            setpoints = setpoints.reshape((len(setpoints), 1))
        elif len(np.shape(setpoints)) == 2:
            # used in plotmon to detect need for interpolation in 2d plot
            is_uniform = all(
                _is_uniformly_spaced_array(setpoints_i) for setpoints_i in setpoints.T
            )

        # Only now, so that a call that fails leaves the plot info unchanged.
        self._clear_plot_info()
        self._plot_info["1d_2_settables_uniformly_spaced"] = is_uniform

        # UI is to provide an (N, M) array, but internally we store an (M, N) array
        self._setpoints = setpoints.T
        # `.setpoints()` and `.setpoints_grid()` cannot be used at the same time
        self._setpoints_input = None

    def setpoints_grid(self, setpoints: Iterable[np.ndarray]) -> None:
        """
        Makes a grid from the provided `setpoints` assuming each array element
        corresponds to an orthogonal dimension.
        The resulting gridded points determine values to be set in the acquisition loop.

        The gridding is such that the inner most loop corresponds to the batched
        settable with the smallest `.batch_size`.

        .. seealso:: :ref:`Measurement Control How-To <howto-measurement-control>`

        Parameters
        ----------
        setpoints
            The values to loop over in the experiment. The grid is reshaped in the same
            order.

        """
        self._clear_plot_info()
        self._setpoints = None  # assigned later in the `._init()`
        self._setpoints_input = setpoints

        if len(setpoints) == 2:
            self._plot_info["xlen"] = len(setpoints[0])
            self._plot_info["ylen"] = len(setpoints[1])
            self._plot_info["grid_2d"] = True
            is_uniform = all(  # used in plotmon to detect need for interpolation
                _is_uniformly_spaced_array(setpoints[i]) for i in (0, 1)
            )
            self._plot_info["grid_2d_uniformly_spaced"] = is_uniform

    def gettables(self, gettable_pars) -> None:
        """
        Define the parameters to be acquired during the acquisition loop.

        The :class:`.Gettable` helper class defines the
        requirements for a Gettable object.

        Parameters
        ----------
        gettable_pars
            parameter(s) to be get during the acquisition loop, accepts:
                 - list or tuple of multiple Gettable objects
                 - a single Gettable object

        """
        if not isinstance(gettable_pars, list | tuple):
            gettable_pars = [gettable_pars]

        self._gettable_pars = []
        for gpar in gettable_pars:
            self._gettable_pars.append(Gettable(gpar))

    def measurement_description(self) -> dict[str, Any]:
        """Return a serializable description of the latest measurement.

        Users can add additional information to the description manually.

        Returns
        -------
        :
            Dictionary with description of the measurement

        """
        experiment_description = {
            "name": self._dataset.attrs["name"],
            "settables": [str(s) for s in self._settable_pars],
        }
        experiment_description["gettables"] = [str(s) for s in self._gettable_pars]
        # Report the transposed shape to keep consistency with the UI (self.setpoints).
        try:
            experiment_description["setpoints_shape"] = (
                len(self._setpoints[0]),
                len(self._setpoints),
            )
        except IndexError:
            experiment_description["setpoints_shape"] = (0, 0)
        experiment_description["soft_avg"] = self._soft_avg
        experiment_description["acquired_dataset"] = {"tuid": self._dataset.tuid}

        return experiment_description

    def attach_plotmon(self, ui_tool: UITool = QuantifyUI()) -> None:
        """Attaches plotmon and start its server."""
        self._client = MeasurementClient(self, ui_tool=ui_tool)
        self._init = self._client._init
        self._update = self._client._update
        self._finish = self._client._finish


def _with_real_imag(acquisition: xr.Dataset, gettable: Any) -> xr.Dataset:
    """Gives every channel of an acquisition the ``real_imag`` of its gettable.

    A gettable without the attribute leaves the acquisition as it is, and so does a
    return value that is not a dataset: the write refuses it with a clear message. The
    acquisition that the gettable returned is not changed: the channels are on a
    shallow copy.
    """
    if not hasattr(gettable, "real_imag") or not isinstance(acquisition, xr.Dataset):
        return acquisition
    real_imag = bool(gettable.real_imag)
    labelled = acquisition.copy(deep=False)
    for variable in labelled.data_vars.values():
        variable.attrs = {**variable.attrs, "real_imag": real_imag}
    return labelled


def grid_setpoints(
    setpoints: Sequence[Sequence],
    settables: Iterable | None = None,
) -> list[np.ndarray]:
    """
    Make gridded setpoints.

    If ``settables`` is provided, the gridding is such that the inner most loop
    corresponds to the batched settable with the smallest ``.batch_size``.

    Parameters
    ----------
    setpoints
        A list of arrays that defines the values to loop over in the experiment for each
        orthogonal dimension. The grid is reshaped in the same order.
    settables
        A list of settable objects to which the elements in the `setpoints` correspond
        to. Used to correctly grid data when mixing batched and iterative settables.

    Returns
    -------
    list[np.ndarray]
        A 2D array where the first axis corresponds to the settables, and the second
        axis to individual setpoints.

    """
    if settables is None:
        settables = [None] * len(setpoints)

    coordinates_batched = [i for i, spar in enumerate(settables) if is_batched(spar)]
    coordinates_iterative = [
        i for i, spar in enumerate(settables) if not is_batched(spar)
    ][::-1]

    stack_order = coordinates_iterative
    if coordinates_batched:
        batch_sizes = [
            getattr(spar, "batch_size", np.inf)
            for spar in settables
            if is_batched(spar)
        ]
        inner_coord = coordinates_batched[np.argmin(batch_sizes)]
        coordinates_batched.remove(inner_coord)
        # The inner most coordinate must correspond to the batched settable with
        # min `.batch_size`
        stack_order += coordinates_batched[::-1] + [inner_coord]

    order_of_order = np.argsort(stack_order)

    stacked_dset = _cartesian_product_transposed(*(setpoints[i] for i in stack_order))
    stacked_dset = [stacked_dset[i] for i in order_of_order]
    return stacked_dset


class _SupportsMul(Protocol):
    """A type that supports multiplication (*)."""

    def __mul__(self, other): ...

    def __rmul__(self, other): ...


T = TypeVar("T", bound=_SupportsMul)


def _prod(iter_: Iterable[T]) -> T:
    return reduce(lambda x, y: x * y, iter_)


def _cartesian_product_transposed(*setpoints: Sequence) -> list[np.ndarray]:
    lengths = [len(arr) for arr in setpoints]
    out = []
    for i, arr in enumerate(setpoints):
        row = np.array(arr)
        if i < len(setpoints) - 1:
            row = np.repeat(row, _prod(lengths[i + 1 :]))
        if i > 0:
            row = np.tile(row, _prod(lengths[:i]))
        out.append(row)
    return out


Handler = Callable[[int, types.FrameType | None], Any]


class _KeyboardInterruptManager:
    """Support class for handling keyboard interrupts in a controlled way."""

    def __init__(self, n_forced: int = 5) -> None:
        self._n_forced = n_forced
        self.n_interrupts = 0
        self._previous_handler: Handler | None = None

    def __enter__(self) -> Self:
        self.n_interrupts = 0
        if threading.current_thread() is threading.main_thread():
            # Signal handlers can only be installed in main thread,
            # do nothing in other thread.
            self._previous_handler = cast(
                "Handler", signal.signal(signal.SIGINT, self._handle_interrupt)
            )
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: types.TracebackType | None,
    ) -> Literal[False]:
        if self._previous_handler is not None:
            signal.signal(signal.SIGINT, self._previous_handler)
            if self.n_interrupts > 0:  # call outside handler on exit
                self._previous_handler(signal.SIGINT, None)
            self.n_interrupts = 0
            self._previous_handler = None
        return False

    def _handle_interrupt(self, sig: int, frame: types.FrameType | None) -> None:
        del sig, frame  # unused arguments
        self.n_interrupts += 1
        if self.n_interrupts >= self._n_forced:
            raise KeyboardInterrupt("Measurement interruption forced")
        print(
            f"\n\n[!!!] {self.n_interrupts} interruption(s) signaled. "
            "Stopping after this iteration/batch.\n"
            f"[Send {self._n_forced - self.n_interrupts} more interruptions to force"
            f"stop (not safe!)].\n"
        )

    def raise_if_interrupted(self) -> None:
        """
        Verifies if the user has signaled the interruption of the experiment.

        Intended to be used after each iteration or after each batch of data.
        """
        if self.n_interrupts > 0:
            raise KeyboardInterrupt("Measurement interrupted")


def reshape_adaptive_measure_return(
    dataset: Dataset, *, return_all: bool, is_batched: bool
) -> np.ndarray | float:
    """
    Reshape the dataset returned by the adaptive measurement to the correct shape.

    The returned data has any of the following shapes, depending on the and number
    of data variables in the dataset.

    |             | Do not return all or 1 var | Return all and multiple vars      |
    | ----------- | -------------------------- | --------------------------------- |
    | Not batched | 0D (float)                 | 1D ``(N_gettables,)``             |
    | Batched     | 1D ``(N_setpoints,)``      | 2D ``(N_gettables, N_setpoints)`` |

    Parameters
    ----------
    dataset
        The dataset returned by the adaptive measurement, with just the datapoints
        corresponding to the latest batch.
    return_all
        If ``True``, all data variables are returned for each adaptive function
        evaluation. If ``False``, only the first data variable (``y0``) will be
        returned instead. If only one data variable is present in the dataset, this
        parameter has no effect, and the returned data will be as if ``return_all`` was
        ``False``.
    is_batched
        If ``True``, the measurement was run in batched mode. If ``False``, the
        measurement was run in iterative mode. This affects the shape of the returned
        data.

    Returns
    -------
    np.ndarray | float
        The reshaped dataset.
    """
    ret_data_vars = ["y0"] if not return_all else list(dataset.data_vars)
    ret = np.array([dataset[data_var].values for data_var in ret_data_vars])

    # Return single value for iterative mode, or array for batched mode
    if not is_batched and not return_all:
        # Return scalar
        return float(ret[0, 0])
    elif is_batched and return_all and len(ret_data_vars) > 1:
        # Keep as 2D array
        return ret
    else:
        # Cast to 1D array of shape (N_setpoints,) or (N_gettables,)
        return ret.reshape(-1)
